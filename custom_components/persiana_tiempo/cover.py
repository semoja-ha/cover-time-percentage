"""Persiana o toldo con porcentaje calculado por tiempo, con o sin sensor de abajo.

Con una persiana de Tuya, cada movimiento lo confirma el interruptor. Con
cualquier otra (por ejemplo, una de plantilla que manda ordenes por radio)
nadie confirma nada: se da por hecho que obedece al mandar la orden.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
import re
import time
from typing import Any

try:  # Home Assistant cambio de biblioteca a finales de 2026.
    import probatio as vol
except ImportError:
    import voluptuous as vol

from homeassistant.components.cover import (
    ATTR_POSITION,
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_CALL_SERVICE, STATE_OFF, STATE_ON
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_platform, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.restore_state import RestoreEntity

from .calibracion import Calibracion, Error
from .const import (
    ANTICIPO,
    CONF_ANTICIPO,
    CONF_BAJADA,
    CONF_COVER,
    CONF_CURVA,
    CONF_LAMAS,
    CONF_RECALIBRAR,
    CONF_RETRASO,
    CONF_SENSOR,
    CONF_SUBIDA,
    CONF_TIPO,
    DOMAIN,
    RETRASO,
    TOLDO,
)
from .modelo import BAJAR, SUBIR, Modelo, altura, recorrido

_LOGGER = logging.getLogger(__name__)

# Nombre de la senal interna de la integracion oficial de Tuya.
SENAL_TUYA = "tuya_entry_update"
# Tiempo maximo para que Tuya confirme un movimiento supuesto.
ESPERA_CONFIRMACION = 6.0
# Retraso maximo creible de la hora que envia Tuya.
RETRASO_MAXIMO = 8.0
# Un aviso que llega justo tras una orden propia no trae retraso.
RESPUESTA_PROPIA = 6.0
# Lo que tarda como minimo el motor en reaccionar a una orden.
REACCION = 0.3
# Motor de sobra para dar por seguro que ha llegado a un extremo.
HOLGURA = 0.5
HOLGURA_RECALIBRAR = 2.0
# El interruptor suele cortar justo al final: esa parada es la del extremo.
MARGEN_CORTE = 1.0
# En movimientos muy cortos, la parada no puede adelantar a la orden de mover.
PARADA_MINIMA = 1.5
# Un paso de la calibracion no puede durar mas.
ESPERA_CALIBRAR = 180.0
# Sin confirmacion: dos ordenes iguales tan seguidas son la misma.
ECO_PROPIO = 1.0
# Sin confirmacion: margen tras el recorrido completo en que aun puede moverse.
MARGEN_MARCHA = 5.0
# Sin confirmacion y con sensor: si al salir no se suelta en este tiempo (o en
# lo de las lamas mas 3 s, si es mas), la orden de radio no ha llegado.
ESPERA_SUELTA = 4.0

ORDENES = {"open_cover": "open", "close_cover": "close", "stop_cover": "stop"}
SERVICIOS = {orden: servicio for servicio, orden in ORDENES.items()}


def _fallo(clave: str) -> HomeAssistantError:
    """Error con su texto en translations/, en el idioma de cada usuario."""
    return HomeAssistantError(translation_domain=DOMAIN, translation_key=clave)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: Any
) -> None:
    """Crea la persiana."""
    entity_platform.async_get_current_platform().async_register_entity_service(
        "calibrar",
        {
            vol.Required("accion"): vol.In(
                [
                    "empezar",
                    "mover",
                    "marcar",
                    "medidas",
                    "saltar",
                    "guardar",
                    "cancelar",
                ]
            ),
            vol.Optional("paso"): str,
            vol.Optional("total_cm"): vol.Coerce(float),
            vol.Optional("abierto_cm"): vol.Coerce(float),
        },
        "async_calibrar",
    )
    async_add_entities([Persiana(entry)])


class Persiana(CoverEntity, RestoreEntity):
    """Persiana con posicion estimada."""

    _attr_should_poll = False
    _attr_device_class = CoverDeviceClass.SHUTTER
    _unrecorded_attributes = frozenset({"calibracion"})
    # Sin SET_TILT_POSITION: con dos ajustes de 0 a 100, Alexa pregunta cual.
    _attr_supported_features = (
        CoverEntityFeature.OPEN
        | CoverEntityFeature.CLOSE
        | CoverEntityFeature.STOP
        | CoverEntityFeature.SET_POSITION
        | CoverEntityFeature.OPEN_TILT
        | CoverEntityFeature.CLOSE_TILT
        | CoverEntityFeature.STOP_TILT
    )

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = entry.entry_id
        self._attr_name = entry.title
        self._cover: str = entry.data[CONF_COVER]
        self._toldo = entry.data.get(CONF_TIPO) == TOLDO
        if self._toldo:
            # Un toldo no tiene lamas: sin rendijas.
            self._attr_device_class = CoverDeviceClass.AWNING
            self._attr_supported_features = (
                CoverEntityFeature.OPEN
                | CoverEntityFeature.CLOSE
                | CoverEntityFeature.STOP
                | CoverEntityFeature.SET_POSITION
            )
        self._tuya_id: str | None = None
        # Sin Tuya nadie confirma: hasta esta hora puede seguir moviendose.
        self._marcha_hasta = 0.0
        # Sin Tuya: ordenes repetidas porque el sensor dice que no llegaron.
        self._reintentos = 0
        self._quitar_soltar: Any = None
        self._codigo = "control"
        self._hora_orden = 0.0
        self._ultima_orden: str | None = None
        # Ultima orden a la persiana de Tuya dada por otros desde Home Assistant
        # (automatizaciones, Alexa, otras tarjetas): llega sin el retraso de la pared.
        self._orden_ha: str | None = None
        self._hora_ha = 0.0
        self._ultimo_aviso: str | None = None
        self._destino: float | None = None
        self._pendiente: float | None = None  # Destino tras recalibrar.
        self._movimientos = 0  # Desde la ultima posicion segura.
        self._cal: Calibracion | None = None
        self._quitar_parada: Any = None
        self._quitar_espera: Any = None
        self._quitar_refresco: Any = None
        self._quitar_paso: Any = None
        self._leer_opciones()

    def _leer_opciones(self) -> None:
        o = self._entry.options
        self._sensor: str | None = o.get(CONF_SENSOR)
        self._calibrada = CONF_SUBIDA in o
        self._curva: float = o.get(CONF_CURVA, 0.0)
        self._anticipo: float = o.get(CONF_ANTICIPO, ANTICIPO)
        self._retraso: float = o.get(CONF_RETRASO, RETRASO)
        self._recalibrar = int(o.get(CONF_RECALIBRAR, 0))
        self._m = Modelo(
            o.get(CONF_LAMAS, 3.0), o.get(CONF_SUBIDA, 15.0), o.get(CONF_BAJADA, 15.0)
        )

    # --- Estado que ve Home Assistant ---

    @property
    def available(self) -> bool:
        """Disponible mientras lo este la persiana de Tuya."""
        estado = self.hass.states.get(self._cover)
        return estado is not None and estado.state != "unavailable"

    def _z(self) -> float | None:
        if not self._calibrada or self._cal or not self._m.conocida:
            return None
        return self._m.en(time.time())

    @property
    def current_cover_position(self) -> int | None:
        """Altura, de 0 a 100."""
        z = self._z()
        if z is None:
            return None
        if z <= 0:
            return 0
        return max(1, round(altura(z, self._curva) * 100))

    @property
    def current_cover_tilt_position(self) -> int | None:
        """Lamas: 0 juntas, 100 separadas."""
        z = self._z()
        return None if z is None or self._toldo else round(min(z + 1, 1) * 100)

    @property
    def _radio(self) -> bool:
        """Nadie confirma los movimientos (no es una persiana de Tuya)."""
        return self._tuya_id is None

    @property
    def is_closed(self) -> bool | None:
        """Cerrada es tocando abajo."""
        z = self._z()
        return None if z is None else z <= 0

    @property
    def is_opening(self) -> bool:
        """Subiendo."""
        return self._m.dir == SUBIR

    @property
    def is_closing(self) -> bool:
        """Bajando."""
        return self._m.dir == BAJAR

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Datos para la tarjeta y para recordar la posicion al reiniciar."""
        z = self._z()
        if self._cal:
            fase = "calibrando"
        elif not self._calibrada:
            fase = "sin calibrar"
        elif self._pendiente is not None:
            fase = "poniéndose a cero"
        elif z is None:
            fase = "posición desconocida"
        elif self._toldo:
            if self._m.dir == SUBIR:
                fase = "saliendo"
            elif self._m.dir == BAJAR:
                fase = "recogiéndose"
            elif z <= 0:
                fase = "recogido"
            elif z >= 1:
                fase = "fuera del todo"
            else:
                fase = "parado"
        elif self._m.dir == SUBIR:
            fase = "separando lamas" if z < 0 else "subiendo"
        elif self._m.dir == BAJAR:
            fase = "juntando lamas" if z <= 0 else "bajando"
        elif z <= -0.97:
            fase = "cerrada del todo"
        elif z <= 0:
            fase = "abajo con rendijas"
        elif z >= 1:
            fase = "abierta del todo"
        else:
            fase = "parada"
        destino = self._pendiente if self._pendiente is not None else self._destino
        return {
            "fase": fase,
            "calibrada": self._calibrada,
            "altura": None if z is None else round(altura(z, self._curva), 3),
            "recorrido": None if z is None else round(z, 3),
            "destino": None
            if destino is None
            else round(max(altura(destino, self._curva), 0) * 100),
            "movimientos": self._movimientos,
            "calibracion": {**self._cal.publicar(), "sensor": bool(self._sensor)}
            if self._cal
            else None,
            "ultimo_aviso": self._ultimo_aviso,
            "sensor_abajo": self._sensor,
            "tipo": TOLDO if self._toldo else "persiana",
            "confirma": not self._radio,
        }

    # --- Arranque ---

    async def async_added_to_hass(self) -> None:
        """Recupera la posicion y se suscribe a los avisos."""
        await super().async_added_to_hass()

        registro = er.async_get(self.hass).async_get(self._cover)
        # La integracion Tuya usa "tuya.<aparato><codigo>" como identificador.
        partes = registro and re.fullmatch(
            r"tuya\.(.+?)(control(?:_\d)?)", registro.unique_id
        )
        if not partes:
            _LOGGER.info(
                "%s is not a Tuya cover: its movements will not be confirmed",
                self._cover,
            )
        else:
            self._tuya_id, self._codigo = partes.groups()
            self.async_on_remove(
                async_dispatcher_connect(
                    self.hass, f"{SENAL_TUYA}_{self._tuya_id}", self._aviso_tuya
                )
            )

        self._recuperar(await self.async_get_last_state())

        if self._sensor:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, self._sensor, self._aviso_sensor
                )
            )
        self.async_on_remove(
            async_track_state_change_event(self.hass, self._cover, self._aviso_cover)
        )
        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_CALL_SERVICE, self._orden_de_ha)
        )
        self.async_on_remove(self._limpiar)

    def _recuperar(self, anterior: Any) -> None:
        sensor = self.hass.states.get(self._sensor) if self._sensor else None
        abajo = sensor.state if sensor else None
        z = None
        if anterior and anterior.state not in ("opening", "closing"):
            z = anterior.attributes.get("recorrido")
            self._movimientos = anterior.attributes.get("movimientos") or 0
        if z is not None:
            if abajo == STATE_OFF and z > 0:
                z = -1.0
            elif abajo == STATE_ON and z <= -0.97:
                z = None  # La movieron con Home Assistant apagado.
        elif abajo == STATE_OFF:
            z = -1.0
        if z is not None:
            self._m.fijar(float(z))

    @callback
    def _limpiar(self) -> None:
        for nombre in (
            "_quitar_parada",
            "_quitar_espera",
            "_quitar_refresco",
            "_quitar_paso",
            "_quitar_soltar",
        ):
            self._cancelar(nombre)

    @callback
    def _cancelar(self, nombre: str) -> None:
        if quitar := getattr(self, nombre):
            quitar()
            setattr(self, nombre, None)

    # --- Avisos que llegan ---

    @callback
    def _aviso_cover(self, evento: Event[EventStateChangedData]) -> None:
        self.async_write_ha_state()

    @callback
    def _orden_de_ha(self, evento: Event) -> None:
        """Alguien manda abrir, cerrar o parar la persiana de Tuya desde Home Assistant."""
        datos = evento.data
        if datos.get("domain") != "cover" or datos.get("service") not in ORDENES:
            return
        ids = (datos.get("service_data") or {}).get("entity_id") or []
        if isinstance(ids, str):
            ids = [ids]
        if self._cover not in ids:
            return
        orden = ORDENES[datos["service"]]
        ahora = time.time()
        if not self._radio:
            self._orden_ha = orden
            self._hora_ha = ahora
        elif not (orden == self._ultima_orden and ahora - self._hora_orden < ECO_PROPIO):
            # Sin confirmacion, la orden de otro (una automatizacion) es el aviso.
            self._aviso(orden, ahora, ahora, propia=False, de_ha=True, creible=True)

    @callback
    def _aviso_tuya(
        self,
        propiedades: list[str] | None = None,
        horas: dict[str, int] | None = None,
    ) -> None:
        """Tuya informa de open, close o stop."""
        if not propiedades or self._codigo not in propiedades:
            return
        orden = self._leer_control()
        if orden not in SERVICIOS:
            return
        ahora = time.time()
        hora = None
        if horas and (marca := horas.get(self._codigo)):
            hora = marca / 1000 if marca > 1e11 else float(marca)
        creible = hora is not None and 0 <= ahora - hora <= RETRASO_MAXIMO
        aviso = hora if creible else ahora
        propia = (
            orden == self._ultima_orden and ahora - self._hora_orden < RESPUESTA_PROPIA
        )
        de_ha = (
            not propia
            and orden == self._orden_ha
            and ahora - self._hora_ha < RESPUESTA_PROPIA
        )
        self._aviso(orden, aviso, hora, propia=propia, de_ha=de_ha, creible=creible)

    @callback
    def _aviso(
        self,
        orden: str,
        aviso: float,
        hora: float | None,
        *,
        propia: bool,
        de_ha: bool,
        creible: bool,
    ) -> None:
        """Se sabe que el motor arranca o para (por Tuya, o sin confirmar)."""
        ahora = time.time()
        if self._radio:
            entero = max(self._m.subida, self._m.bajada) if self._calibrada else 120.0
            self._marcha_hasta = (
                0.0 if orden == "stop" else ahora + entero + MARGEN_MARCHA
            )
            self._cancelar("_quitar_soltar")
            if orden == "open" and not self._cal and self._estado_sensor() == STATE_OFF:
                # Si el sensor no se suelta, la orden no ha llegado.
                # Hasta soltarse tarda lo de las "lamas", mas un margen.
                self._quitar_soltar = async_call_later(
                    self.hass, max(ESPERA_SUELTA, self._m.lamas + 3.0), self._sin_soltar
                )
        # Desde la pared el interruptor avisa tarde; desde Home Assistant, no.
        t = aviso if propia or de_ha else aviso - self._retraso
        self._ultimo_aviso = (
            f"{orden}: {ahora - aviso:.1f} s, "
            f"{'orden propia' if propia else 'desde Home Assistant' if de_ha else 'desde fuera'}"
            f"{'' if creible else ', sin hora'}"
        )
        if self._es_anterior(orden, hora, ahora):
            self._ultimo_aviso += ", ignorado por antiguo"
            self.async_write_ha_state()
            return

        if self._cal:
            self._aviso_calibrando(orden, aviso, propia)
            return

        if orden == "stop":
            self._destino = None
            if self._m.dir and not propia and self._m.sobra(aviso) >= -MARGEN_CORTE:
                self._m.fijar(float(self._m.dir))
                self._movimientos = 0
                if self._pendiente is not None:
                    self._seguir_pendiente()
            elif self._m.dir:
                self._movimientos += 1
                self._m.parar(t)
                self._pendiente = None  # La han parado.
        else:
            direccion = SUBIR if orden == "open" else BAJAR
            if self._m.dir == -direccion and not propia:
                self._destino = None  # Alguien ha cambiado el sentido.
                self._pendiente = None
                self._movimientos += 1
            self._m.arrancar(direccion, t)
        self._actualizar()

    def _es_anterior(self, orden: str, hora: float | None, ahora: float) -> bool:
        """El aviso es de antes de la ultima orden de mover.

        El interruptor manda su "stop" al cortar, aunque la persiana ya haya
        llegado. Si cae junto a una orden nueva, no es para ella.
        """
        if self._ultima_orden not in ("open", "close") or orden == self._ultima_orden:
            return False
        if hora is not None:
            return hora < self._hora_orden + REACCION
        sin_confirmar = self._m.provisional or not self._m.dir
        return sin_confirmar and ahora - self._hora_orden < RESPUESTA_PROPIA

    def _leer_control(self) -> str | None:
        registro = er.async_get(self.hass).async_get(self._cover)
        if not registro or not registro.config_entry_id:
            return None
        entrada = self.hass.config_entries.async_get_entry(registro.config_entry_id)
        try:
            aparato = entrada.runtime_data.manager.device_map[self._tuya_id]
            return aparato.status.get(self._codigo)
        except (AttributeError, KeyError):
            _LOGGER.error("The Tuya integration has changed: cannot read the motor")
            return None

    @callback
    def _aviso_sensor(self, evento: Event[EventStateChangedData]) -> None:
        """El sensor de abajo cambia (off es tocando abajo)."""
        viejo, nuevo = evento.data["old_state"], evento.data["new_state"]
        if viejo is None or nuevo is None:
            return
        ahora = time.time()
        toca = viejo.state == STATE_ON and nuevo.state == STATE_OFF
        suelta = viejo.state == STATE_OFF and nuevo.state == STATE_ON
        if toca or suelta:
            self._reintentos = 0
            self._cancelar("_quitar_soltar")
        if self._cal:
            paso = self._cal.paso
            if self._cal.inicio is not None and (
                (toca and paso == "tocar") or (suelta and paso == "despegar")
            ):
                self._cal.marcar(ahora, preciso=True)
                self.async_write_ha_state()
            elif suelta:
                self._cal.soltar(ahora)  # Solo cuenta en un toldo, saliendo.
            return
        if toca:
            self._m.sensor_abajo(ahora)
            self._movimientos = 0
        elif suelta:
            self._m.sensor_suelta(ahora)
            self._movimientos = 0
        elif viejo.state not in (STATE_ON, STATE_OFF) and not self._m.dir:
            # El sensor vuelve (reinicio o corte): se comprueba que cuadre.
            z = self._m.z
            if nuevo.state == STATE_OFF and (not self._m.conocida or z > 0):
                self._m.fijar(-1.0)
            elif nuevo.state == STATE_ON and self._m.conocida and z <= -0.97:
                self._m.olvidar()
        else:
            return
        self._actualizar()

    # --- Temporizadores ---

    @callback
    def _actualizar(self) -> None:
        """Reprograma la parada y el refresco segun el estado actual."""
        self._cancelar("_quitar_parada")
        self._cancelar("_quitar_espera")

        if self._m.dir:
            if self._quitar_refresco is None:
                self._quitar_refresco = async_track_time_interval(
                    self.hass, self._refrescar, timedelta(seconds=0.5)
                )
            if self._m.provisional:
                self._quitar_espera = async_call_later(
                    self.hass, ESPERA_CONFIRMACION, self._sin_confirmar
                )
            # Al 100 % no hace falta parar: el motor tiene su tope.
            if self._destino is not None and self._destino < 1:
                ahora = time.time()
                falta = self._m.segundos(self._m.en(ahora), self._destino)
                # Sin confirmar se espera: al llegar el aviso se vuelve a calcular.
                minimo = PARADA_MINIMA if self._m.provisional else 0.0
                self._quitar_parada = async_call_later(
                    self.hass, max(minimo, falta - self._anticipo), self._parada_destino
                )
        else:
            self._cancelar("_quitar_refresco")
        self.async_write_ha_state()

    @callback
    def _refrescar(self, _: datetime) -> None:
        ahora = time.time()
        holgura = HOLGURA if self._pendiente is None else HOLGURA_RECALIBRAR
        if not self._m.provisional and self._m.sobra(ahora) >= holgura:
            # El motor para solo en los extremos.
            bajaba = self._m.dir == BAJAR
            self._m.parar(ahora)
            self._movimientos = 0
            self._destino = None
            if bajaba and self._no_llego_abajo():
                self._pendiente = None
                self._cancelar("_quitar_refresco")
                self.async_write_ha_state()
                return
            if self._pendiente is not None:
                self._seguir_pendiente()
            self._actualizar()
            return
        self.async_write_ha_state()

    def _estado_sensor(self) -> str | None:
        estado = self._sensor and self.hass.states.get(self._sensor)
        return estado.state if estado else None

    @callback
    def _no_llego_abajo(self) -> bool:
        """Sin confirmacion: ya deberia tocar abajo, pero el sensor dice que no.

        La orden de bajar o recoger se ha perdido: se repite una vez.
        """
        if not self._radio or self._cal or self._estado_sensor() != STATE_ON:
            return False
        self._m.olvidar()
        if self._reintentos < 1:
            self._reintentos += 1
            _LOGGER.warning("%s: not at the bottom yet, closing again", self.name)
            self.hass.async_create_task(self._mover(BAJAR))
        else:
            _LOGGER.warning("%s: does not reach the bottom", self.name)
        return True

    async def _sin_soltar(self, _: datetime) -> None:
        """Sin confirmacion: mandada a subir, el sensor de abajo no se suelta."""
        self._quitar_soltar = None
        if self._m.dir != SUBIR or self._estado_sensor() != STATE_OFF:
            return
        destino = self._destino
        self._m.fijar(-1.0)  # Sigue abajo: la orden no ha llegado.
        if self._reintentos < 1:
            self._reintentos += 1
            _LOGGER.warning("%s: did not start, opening again", self.name)
            await self._mover(SUBIR, destino)
            return
        _LOGGER.warning("%s: does not start moving", self.name)
        self._destino = None
        self._pendiente = None
        self._actualizar()

    async def _parada_destino(self, _: datetime) -> None:
        self._quitar_parada = None
        self._destino = None
        await self._orden("stop_cover")

    async def _sin_confirmar(self, _: datetime) -> None:
        """Tuya no ha confirmado el movimiento."""
        self._quitar_espera = None
        _LOGGER.warning("%s: Tuya has not confirmed the movement", self.name)
        habia_destino = self._destino is not None or self._pendiente is not None
        self._destino = None
        self._pendiente = None
        self._m.anular()
        if habia_destino:
            # Por si se esta moviendo sin avisar.
            self._m.olvidar()
            await self._orden("stop_cover")
        self._actualizar()

    # --- Ordenes ---

    async def _orden(self, servicio: str) -> None:
        self._hora_orden = time.time()
        self._ultima_orden = orden = ORDENES[servicio]
        await self.hass.services.async_call(
            "cover",
            servicio,
            {"entity_id": self._cover},
            blocking=True,
            context=self._context,
        )
        if self._radio:
            # Nadie lo va a confirmar: se da por hecho desde que se mando.
            t = self._hora_orden
            self._aviso(orden, t, t, propia=True, de_ha=False, creible=True)

    async def _parar_si_se_mueve(self) -> None:
        """Parada de seguridad. Sin confirmacion, solo si puede estar en marcha:
        en algunos motores de radio, parar estando quieto lo lleva a otra posicion."""
        if not self._radio or time.time() < self._marcha_hasta:
            await self._orden("stop_cover")

    async def _mover(self, direccion: int, destino: float | None = None) -> None:
        self._cancelar("_quitar_paso")
        self._destino = destino
        if self._m.dir == direccion:
            self._actualizar()
            return
        if self._m.dir:
            self._movimientos += 1
        # Las automatizaciones tienen que ver el destino antes de que arranque.
        self.async_write_ha_state()
        try:
            await self._orden("open_cover" if direccion == SUBIR else "close_cover")
        except HomeAssistantError:
            self._destino = None
            self._pendiente = None
            raise
        self._m.arrancar(direccion, time.time(), provisional=True)
        self._actualizar()

    def _comprobar(self) -> None:
        if self._cal:
            raise _fallo("calibrando")
        self._reintentos = 0  # Orden nueva de alguien: vuelve a poder repetir.

    async def _ir_a(self, destino: float) -> None:
        if not self._calibrada:
            raise _fallo("sin_calibrar")
        if not self._m.conocida:
            raise _fallo("posicion_desconocida")
        actual = self._m.en(time.time())
        if self._m.segundos(actual, destino) <= self._anticipo:
            if self._m.dir:
                await self.async_stop_cover()
            return
        if 0 < self._recalibrar <= self._movimientos and not self._m.dir:
            s = self._m.segundos
            por_arriba = s(actual, 1.0) + s(1.0, destino)
            por_abajo = s(actual, -1.0) + s(-1.0, destino)
            self._pendiente = destino
            await self._mover(SUBIR if por_arriba < por_abajo else BAJAR)
            return
        await self._mover(SUBIR if destino > actual else BAJAR, destino)

    @callback
    def _seguir_pendiente(self) -> None:
        """Ya esta en el extremo: suelta el motor y va al destino pedido."""
        self._movimientos = 0
        self._cancelar("_quitar_paso")

        async def seguir(_: datetime) -> None:
            self._quitar_paso = None
            destino, self._pendiente = self._pendiente, None
            if destino is not None:
                await self._ir_a(destino)

        self._quitar_paso = async_call_later(self.hass, 1.5, seguir)

    async def async_open_cover(self, **kwargs: Any) -> None:
        """Sube del todo."""
        self._comprobar()
        self._pendiente = None
        await self._mover(SUBIR)

    async def async_close_cover(self, **kwargs: Any) -> None:
        """Baja del todo y junta las lamas."""
        self._comprobar()
        self._pendiente = None
        await self._mover(BAJAR)

    async def async_stop_cover(self, **kwargs: Any) -> None:
        """Para el motor. Tambien cancela la calibracion."""
        if self._cal:
            await self._cancelar_calibracion()
            return
        self._destino = None
        self._pendiente = None
        self._cancelar("_quitar_parada")
        self._cancelar("_quitar_paso")
        await self._orden("stop_cover")
        self.async_write_ha_state()

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        """Va a un porcentaje de altura."""
        self._comprobar()
        self._pendiente = None
        posicion = kwargs[ATTR_POSITION]
        if posicion >= 100:
            await self._mover(SUBIR, 1.0)
        elif posicion <= 0:
            await self._mover(BAJAR)
        else:
            await self._ir_a(recorrido(posicion / 100, self._curva))

    async def async_open_cover_tilt(self, **kwargs: Any) -> None:
        """Abajo con rendijas."""
        self._comprobar()
        self._pendiente = None
        await self._ir_a(0.0)

    async def async_close_cover_tilt(self, **kwargs: Any) -> None:
        """Lamas juntas: cierre completo."""
        await self.async_close_cover()

    async def async_stop_cover_tilt(self, **kwargs: Any) -> None:
        """Para el motor."""
        await self.async_stop_cover()

    # --- Calibracion ---

    async def async_calibrar(
        self,
        accion: str,
        paso: str | None = None,
        total_cm: float | None = None,
        abierto_cm: float | None = None,
    ) -> None:
        """Un paso del asistente."""
        if accion == "empezar":
            if self._m.dir:
                raise _fallo("espera_parada")
            self._limpiar()
            self._destino = None
            self._pendiente = None
            self._m.olvidar()
            self._cal = Calibracion(toldo=self._toldo)
            self.async_write_ha_state()
            return
        cal = self._cal
        if not cal:
            raise _fallo("no_calibrando")
        if accion == "cancelar":
            await self._cancelar_calibracion()
            return
        if paso and paso != cal.paso:
            return  # Pulsado sobre un paso que ya ha cambiado.

        ahora = time.time()
        try:
            if accion == "mover":
                await self._orden(SERVICIOS[cal.mover()])
                if not self._radio:
                    self._quitar_espera = async_call_later(
                        self.hass, ESPERA_CONFIRMACION, self._calibrar_sin_aviso
                    )
            elif accion == "marcar" and cal.paso == "pared":
                cal.pulsar_pared(ahora)
                await self._tras_pared()
            elif accion == "marcar":
                parar = cal.marcar(ahora)
                if cal.paso == "error":
                    await self._parar_si_se_mueve()
                elif parar and not self._radio:
                    # Sin Tuya no se corta el rele: el motor ya para solo en su tope.
                    await self._orden("stop_cover")
            elif accion == "medidas":
                cal.medidas(total_cm or 0, abierto_cm or 0)
            elif accion == "saltar":
                en_marcha = cal.paso == "medir" and cal.z_medida is None
                cal.saltar()
                if en_marcha:
                    self._cancelar("_quitar_parada")
                    await self._parar_si_se_mueve()
            elif accion == "guardar":
                await self._guardar_calibracion()
                return
        except Error as e:
            raise _fallo(str(e)) from e
        if self._radio and cal.paso == "pared":
            # Sin avisos no se puede medir el retraso de la pared.
            cal.saltar()
        self._vigilar_paso()
        self.async_write_ha_state()

    @callback
    def _aviso_calibrando(self, orden: str, t: float, propia: bool) -> None:
        cal = self._cal
        if orden == "stop":
            if cal.paso == "medir" and cal.z_medida is None:
                self._cancelar("_quitar_parada")
                cal.parada_mitad(t)
            elif not propia:
                cal.paro(t)
        elif propia:
            self._cancelar("_quitar_espera")
            cal.arranco(t)
            if cal.paso == "medir":
                falta = cal.segundos_mitad() - (time.time() - t) - self._anticipo
                self._quitar_parada = async_call_later(
                    self.hass, max(0.0, falta), self._parada_destino
                )
        elif cal.paso == "pared":
            try:
                cal.aviso_pared(t)
            except Error:
                pass  # Sigue en el paso: se repite.
            self.hass.async_create_task(self._tras_pared())
        else:
            cal.fallar("ajena")
            self.hass.async_create_task(self._parar_si_se_mueve())
        self._vigilar_paso()
        self.async_write_ha_state()

    async def _tras_pared(self) -> None:
        """Medido el retraso, se para el motor."""
        if self._cal and self._cal.paso == "fin":
            await self._orden("stop_cover")
            self.async_write_ha_state()

    @callback
    def _vigilar_paso(self) -> None:
        """Nadie deja el motor ni el asistente a medias."""
        self._cancelar("_quitar_paso")
        if self._cal and self._cal.paso in ("despegar", "arriba", "tocar", "cerrar_2"):
            self._quitar_paso = async_call_later(
                self.hass, ESPERA_CALIBRAR, self._calibrar_caducado
            )

    async def _calibrar_sin_aviso(self, _: datetime) -> None:
        self._quitar_espera = None
        await self._fallo_calibracion("sin_aviso")

    async def _calibrar_caducado(self, _: datetime) -> None:
        self._quitar_paso = None
        await self._fallo_calibracion("caducado")

    async def _fallo_calibracion(self, motivo: str) -> None:
        if self._cal:
            self._cal.fallar(motivo)
            await self._parar_si_se_mueve()
            self.async_write_ha_state()

    async def _cancelar_calibracion(self) -> None:
        self._cal = None
        self._limpiar()
        self._m.olvidar()  # Hasta que toque un extremo no se sabe donde esta.
        self.async_write_ha_state()
        await self._parar_si_se_mueve()

    async def _guardar_calibracion(self) -> None:
        if self._cal.paso != "fin":
            raise Error("faltan_pasos")
        opciones = {**self._entry.options, **self._cal.datos}
        self.hass.config_entries.async_update_entry(self._entry, options=opciones)
        self._cal = None
        self._limpiar()
        self._leer_opciones()
        self._movimientos = 0
        # Baja del todo para empezar desde una posicion segura.
        await self._mover(BAJAR)
