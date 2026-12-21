"""Pruebas con un Home Assistant y una persiana simulados.

La persiana simulada tiene su propia fisica (no usa modelo.py): asi se compara
lo que calcula el complemento con lo que de verdad haria la persiana.
"""

import enum
import inspect
import random
import sys
import time
import types

NS = types.SimpleNamespace


class Reloj:
    ahora = 1_797_235_000.0


time.time = lambda: Reloj.ahora


# --- Home Assistant simulado ---


def _mod(nombre, **cosas):
    m = types.ModuleType(nombre)
    m.__dict__.update(cosas)
    m.__path__ = []
    sys.modules[nombre] = m


class _Gen:
    def __class_getitem__(cls, _):
        return cls


class _Feat(enum.IntFlag):
    OPEN = 1
    CLOSE = 2
    SET_POSITION = 4
    STOP = 8
    OPEN_TILT = 16
    CLOSE_TILT = 32
    STOP_TILT = 64
    SET_TILT_POSITION = 128


class _Entidad:
    _context = None
    hass = None

    @property
    def name(self):
        return self._attr_name

    def async_write_ha_state(self):
        self.hass.escrituras += 1
        self.hass.atributos = self.extra_state_attributes
        _ = (self.available, self.current_cover_position, self.is_closed)

    def async_on_remove(self, f):
        pass


class _Restaura:
    anterior = None

    async def async_added_to_hass(self):
        pass

    async def async_get_last_state(self):
        return self.anterior


class Fallo(Exception):
    def __init__(self, *a, translation_key=None, translation_domain=None):
        super().__init__(*(a or (translation_key,)))


def despues(hass, s, f, cada=None):
    clave = object()
    hass.timers.append([Reloj.ahora + s, f, cada, clave])

    def quitar():
        hass.timers[:] = [x for x in hass.timers if x[3] is not clave]

    return quitar


def _conectar(donde):
    def f(hass, clave, cb):
        getattr(hass, donde)[clave] = cb
        return lambda: None

    return f


_mod("homeassistant")
_mod("homeassistant.components")
_mod(
    "homeassistant.components.cover",
    ATTR_POSITION="position",
    CoverDeviceClass=NS(SHUTTER="shutter", AWNING="awning"),
    CoverEntity=_Entidad,
    CoverEntityFeature=_Feat,
)
_mod("homeassistant.config_entries", ConfigEntry=object)
_mod("homeassistant.const", EVENT_CALL_SERVICE="call_service", STATE_OFF="off", STATE_ON="on")
_mod(
    "homeassistant.core",
    Event=_Gen,
    EventStateChangedData=object,
    HomeAssistant=object,
    callback=lambda f: f,
)
_mod("homeassistant.exceptions", HomeAssistantError=Fallo)
_er = NS(
    async_get=lambda h: NS(
        async_get=lambda i: NS(unique_id=h.uid, config_entry_id="c")
    )
)
_mod("homeassistant.helpers", entity_platform=NS(), entity_registry=_er)
_mod("homeassistant.helpers.dispatcher", async_dispatcher_connect=_conectar("senales"))
_mod(
    "homeassistant.helpers.event",
    async_call_later=lambda h, s, f: despues(h, s, f),
    async_track_state_change_event=_conectar("cambios"),
    async_track_time_interval=lambda h, f, d: despues(
        h, d.total_seconds(), f, d.total_seconds()
    ),
)
_mod("homeassistant.helpers.restore_state", RestoreEntity=_Restaura)
_mod("probatio")

paquete = types.ModuleType("pt")
paquete.__path__ = ["/pt"]
sys.modules["pt"] = paquete

from pt.cover import Persiana  # noqa: E402


class Casa:
    """Motor, interruptor, nube de Tuya y Home Assistant."""

    def __init__(
        self,
        z=-1.0,
        lamas=3.1,
        subida=13.9,
        bajada=14.7,
        curva=0.35,
        corte=20.0,
        retraso=2.0,
        sensor=False,
        ruido=0.1,
        horas=True,
        opciones=None,
        anterior=None,
        azar=1,
        radio=False,
        tipo="persiana",
        perdidas=0.0,
    ):
        # Por radio: nadie confirma, y alguna orden se puede perder.
        self.radio, self.perdidas = radio, perdidas
        self.uid = "template.toldo" if radio else "tuya.tidcontrol"
        self.r = random.Random(azar)
        self.lamas, self.subida, self.bajada = lamas, subida, bajada
        self.curva, self.corte, self.retraso = curva, corte, retraso
        self.con_sensor, self.ruido, self.horas = sensor, ruido, horas
        self.conectado = True
        self.z, self.dir, self.t = z, 0, Reloj.ahora
        self.encendido = 0
        self.timers, self.senales, self.cambios, self.ordenes = [], {}, {}, []
        self.escrituras, self.atributos = 0, {}
        self.estado = {"control": "stop"}
        self.valores = {"cover.p": "unknown"}
        if sensor:
            self.valores["binary_sensor.s"] = "off" if z <= 0 else "on"
        self.states = NS(get=lambda e: NS(state=self.valores[e]))
        self.services = NS(async_call=self._servicio)
        self.oyentes = []
        self.bus = NS(async_listen=lambda tipo, f: self.oyentes.append(f) or (lambda: None))
        manager = NS(device_map={"tid": NS(status=self.estado)})
        entrada = NS(runtime_data=NS(manager=manager))
        self.config_entries = NS(
            async_get_entry=lambda _: entrada, async_update_entry=self._guardar
        )
        o = dict(opciones or {})
        if sensor:
            o["sensor_abajo"] = "binary_sensor.s"
        self.entry = NS(
            entry_id="e",
            title="Prueba",
            data={"cover": "cover.p", "tipo": tipo},
            options=o,
        )
        self.p = Persiana(self.entry)
        self.p.hass = self
        self.p.anterior = anterior

    async def lista(self):
        await self.p.async_added_to_hass()
        return self

    def _guardar(self, entry, options):
        entry.options = options

    def async_create_task(self, tarea):
        async def f(_):
            await tarea

        despues(self, 0, f)

    # Fisica

    def _azar(self, x):
        return max(0.0, x + self.r.uniform(-self.ruido, self.ruido))

    def avanza(self, hasta):
        while self.t < hasta - 1e-9:
            dt = min(0.01, hasta - self.t)
            self.t += dt
            # Al pasar por 0 no se salta de tramo (con lamas muy cortas, un
            # paso de 0,01 s se llevaria un buen trozo del recorrido).
            if self.dir > 0:
                if self.z < 0:
                    self.z = min(0.0, self.z + dt / self.lamas)
                else:
                    self.z += dt / self.subida
            elif self.dir < 0:
                if self.z > 0:
                    self.z = max(0.0, self.z - dt / self.bajada)
                else:
                    self.z -= dt / self.lamas
            self.z = max(-1.0, min(1.0, self.z))
            if self.con_sensor:
                v = "off" if self.z <= 0 else "on"
                if v != self.valores["binary_sensor.s"]:
                    return v
        return None

    @property
    def real(self):
        """Porcentaje que mediria un metro."""
        z = max(self.z, 0)
        return 100 * (z * (1 - self.curva) + self.curva * z * z)

    def _rele(self, orden, hora):
        self.encendido += 1
        turno = self.encendido
        self.dir = {"open": 1, "close": -1, "stop": 0}[orden]
        if self.radio:
            return  # El motor para solo en sus topes y no avisa a nadie.

        def nube(_):
            if self.conectado:
                self.estado["control"] = orden
                h = {"control": int(hora * 1000)} if self.horas else None
                self.senales["tuya_entry_update_tid"](["control"], h)

        despues(self, hora - Reloj.ahora + self._azar(0.4), nube)
        if self.dir:

            def cortar(_):
                if turno == self.encendido:
                    self._rele("stop", Reloj.ahora)

            despues(self, self.corte, cortar)

    async def _servicio(self, dominio, servicio, datos, **kw):
        # Como Home Assistant: cada llamada se anuncia en el bus.
        for f in self.oyentes:
            f(NS(data={"domain": dominio, "service": servicio, "service_data": datos}))
        ids = datos.get("entity_id")
        if "cover.p" not in (ids if isinstance(ids, list) else [ids]):
            return  # Es para otra persiana.
        self.ordenes.append(servicio)
        orden = servicio.split("_")[0]
        if self.radio and self.r.random() < self.perdidas:
            self.perdidas_hechas = getattr(self, "perdidas_hechas", 0) + 1
            return  # La orden de radio no ha llegado.
        if self.conectado:
            despues(
                self, self._azar(0.3), lambda _: self._rele(orden, Reloj.ahora)
            )

    def pared(self, orden):
        self._rele(orden, Reloj.ahora + self.retraso)

    async def calibra_toldo(self):
        """Calibracion corta de un toldo: sin lamas, metro ni pared."""
        await self.p.async_calibrar("empezar")
        await self.pulsa("mover")
        await self.pasar(1.5)
        await self.ver(lambda: self.z == -1)
        await self.pulsa("marcar")
        await self.pasar(3)
        await self.pulsa("mover")
        await self.ver(lambda: self.z == 1)
        await self.pulsa("marcar")
        await self.pasar(3)
        await self.pulsa("mover")
        if self.con_sensor:
            await self.pasar(hasta=lambda: self.paso != "tocar")
        else:
            await self.ver(lambda: self.z == -1)
            await self.pulsa("marcar")
        await self.pasar(1)
        if self.paso == "fin":
            await self.pulsa("guardar")
            await self.pasar(60)

    async def pasar(self, segundos=0.0, hasta=None):
        """Avanza el tiempo, o hasta que se cumpla algo en la persiana real."""
        fin = Reloj.ahora + (segundos if hasta is None else 200)
        while Reloj.ahora < fin - 1e-9:
            if hasta and hasta():
                return
            paso = min(fin, Reloj.ahora + 0.02)
            prox = min((x[0] for x in self.timers), default=paso)
            paso = max(Reloj.ahora, min(paso, prox))
            cambio = self.avanza(paso)
            Reloj.ahora = self.t
            if cambio:
                viejo = self.valores["binary_sensor.s"]
                self.valores["binary_sensor.s"] = cambio
                self.cambios["binary_sensor.s"](
                    NS(
                        data={
                            "old_state": NS(state=viejo),
                            "new_state": NS(state=cambio),
                        }
                    )
                )
                continue
            for x in sorted((x for x in self.timers if x[0] <= Reloj.ahora + 1e-9), key=lambda i: i[0]):
                if x not in self.timers:
                    continue
                self.timers.remove(x)
                if x[2]:
                    self.timers.append([Reloj.ahora + x[2], x[1], x[2], x[3]])
                res = x[1](None)
                if inspect.isawaitable(res):
                    await res

    # Persona que calibra

    @property
    def paso(self):
        c = self.p.extra_state_attributes["calibracion"]
        return c and c["paso"]

    async def pulsa(self, accion, **datos):
        await self.p.async_calibrar(accion, paso=self.paso, **datos)

    async def ver(self, condicion):
        """Espera a verlo y tarda un poco en pulsar."""
        await self.pasar(hasta=condicion)
        await self.pasar(self._azar(0.4))

    async def calibra(self, metro=True, pared=True, sube=None):
        p = self.p
        await p.async_calibrar("empezar")
        await self.pulsa("mover")
        await self.pasar(1.5)
        await self.ver(lambda: self.z == -1)
        await self.pulsa("marcar")
        await self.pasar(4)
        await self.pulsa("mover")
        if self.con_sensor:
            await self.pasar(hasta=lambda: self.paso != "despegar")
        else:
            await self.ver(lambda: self.z > 0)
            await self.pulsa("marcar")
        await self.ver(lambda: self.z == 1)
        await self.pulsa("marcar")
        await self.pasar(4)
        await self.pulsa("mover")
        if self.con_sensor:
            await self.pasar(hasta=lambda: self.paso != "tocar")
        else:
            await self.ver(lambda: self.z <= 0)
            await self.pulsa("marcar")
        await self.ver(lambda: self.z == -1)
        await self.pulsa("marcar")
        await self.pasar(4)
        if self.paso == "error":
            return
        if metro:
            await self.pulsa("mover")
            await self.pasar(hasta=lambda: self.atributos["calibracion"]["parada"])
            await self.pasar(3)
            await self.pulsa("medidas", total_cm=108, abierto_cm=round(self.real * 1.08))
        else:
            await self.pulsa("saltar")
        if pared:
            self.pared("open")
            await self.pasar(0.1)
            await self.pulsa("marcar")
            await self.pasar(5)
        elif self.paso == "pared":  # Por radio ya se lo salta solo.
            await self.pulsa("saltar")
        await self.pasar(1)
        if self.paso == "fin":
            await self.pulsa("guardar")
            await self.pasar(50)


salida = []


def mira(nombre, bien, detalle=""):
    salida.append(f"{'BIEN' if bien else 'MAL '} {nombre} {detalle}")


OPC = {
    "segundos_lamas": 3.1,
    "segundos_subida": 13.9,
    "segundos_bajada": 14.7,
    "curva": 0.35,
    "retraso_pared": 2.4,
}


def ant(z, estado="open", mov=0):
    return NS(state=estado, attributes={"recorrido": z, "movimientos": mov})


async def falla(tarea):
    try:
        await tarea
    except Fallo as e:
        return str(e)
    return None


async def todo():
    # 1. Sin calibrar: se mueve, pero no admite porcentajes.
    c = await Casa().lista()
    p = c.p
    e = await falla(p.async_set_cover_position(position=50))
    await p.async_open_cover()
    await c.pasar(30)
    mira("sin calibrar sube", c.z == 1 and p.current_cover_position is None)
    mira("sin calibrar avisa", e == "sin_calibrar", e)

    # 2. Calibracion completa, sin sensor, con cuatro persianas distintas.
    for nombre, fis in [
        ("tipica", {}),
        ("corta y rapida", dict(lamas=1.5, subida=8, bajada=7.5, curva=0.2, corte=15)),
        ("grande y lenta", dict(lamas=5, subida=28, bajada=30, curva=0.45, corte=45)),
        ("tuya sin horas", dict(horas=False)),
    ]:
        c = await Casa(z=0.4, azar=7, **fis).lista()
        p = c.p
        await c.calibra()
        o = c.entry.options
        bien = "curva" in o and (
            abs(o["segundos_lamas"] - c.lamas) < 0.4
            and abs(o["segundos_subida"] - c.subida) < 0.4
            and abs(o["segundos_bajada"] - c.bajada) < 0.5
            and abs(o["curva"] - c.curva) < 0.15
        )
        mira(
            f"calibra {nombre}",
            bien and p.current_cover_position == 0 and c.z == -1,
            " ".join(f"{k.split('_')[-1]}={v}" for k, v in o.items()),
        )
        peor = 0
        for pos in (50, 25, 75, 40, 60):
            await p.async_set_cover_position(position=pos)
            await c.pasar(40)
            peor = max(peor, abs(c.real - pos))
        mira(f"  5 porcentajes seguidos", peor <= 8, f"peor error {peor:.1f} puntos")
        await p.async_close_cover()
        await c.pasar(60)
        mira(
            "  al cerrar se pone a cero",
            c.z == -1
            and p.extra_state_attributes["movimientos"] == 0
            and p.current_cover_position == 0,
        )

    # 3. Con sensor de abajo: marca solo los pasos.
    c = await Casa(z=0.4, sensor=True, azar=3).lista()
    await c.calibra()
    o = c.entry.options
    mira(
        "calibra con sensor",
        abs(o.get("segundos_lamas", 0) - 3.1) < 0.3 and o["sensor_abajo"] == "binary_sensor.s",
        f"lamas={o.get('segundos_lamas')} subida={o.get('segundos_subida')}",
    )

    # 4. Saltando metro y pared.
    c = await Casa(azar=4).lista()
    await c.calibra(metro=False, pared=False)
    mira("calibra saltando pasos", c.entry.options.get("curva") == 0.0)

    # 5. El interruptor corta antes de llegar arriba.
    c = await Casa(z=0.2, corte=10).lista()
    await c.p.async_calibrar("empezar")
    await c.pulsa("mover")
    await c.pasar(9)
    await c.pulsa("marcar")
    await c.pasar(4)
    await c.pulsa("mover")
    await c.pasar(12)
    await c.pasar(1)
    cal = c.p.extra_state_attributes["calibracion"]
    mira("corte corto: falla en despegar", cal["paso"] == "error" and cal["error"] == "corte")
    await c.p.async_calibrar("empezar")
    mira("se puede repetir tras un error", c.paso == "bajar")

    # 6. Corte justo despues del tope: vale y avisa.
    c = await Casa(corte=17.2, azar=5).lista()
    await c.p.async_calibrar("empezar")
    await c.pulsa("mover")
    await c.pasar(5)
    await c.pulsa("marcar")
    await c.pasar(3)
    await c.pulsa("mover")
    await c.ver(lambda: c.z > 0)
    await c.pulsa("marcar")
    await c.pasar(hasta=lambda: c.dir == 0)
    await c.pasar(1.2)
    await c.pulsa("marcar")
    cal = c.p.extra_state_attributes["calibracion"]
    mira("corte justo: sigue y avisa", cal["paso"] == "bajar_2" and cal["corte_justo"])

    # 7. Interruptor sin conexion.
    c = await Casa().lista()
    c.conectado = False
    await c.p.async_calibrar("empezar")
    await c.pulsa("mover")
    await c.pasar(8)
    cal = c.p.extra_state_attributes["calibracion"]
    mira("sin aviso: falla y manda parar", cal["error"] == "sin_aviso" and c.ordenes[-1] == "stop_cover")

    # 8. Parar cancela; una pulsacion sobre un paso viejo no cuenta.
    c = await Casa(opciones=OPC, anterior=ant(-1, "closed")).lista()
    await c.p.async_calibrar("empezar")
    e = await falla(c.p.async_set_cover_position(position=50))
    await c.p.async_calibrar("marcar", paso="cerrar_1")
    quieto = c.paso == "bajar"
    await c.pulsa("mover")
    await c.pasar(2)
    await c.p.async_stop_cover()
    await c.pasar(3)
    mira("calibrando no admite porcentajes", bool(e))
    mira("pulsacion vieja ignorada", quieto)
    mira(
        "parar cancela y conserva lo anterior",
        c.paso is None and c.dir == 0 and c.entry.options["segundos_subida"] == 13.9,
    )

    # 9. Alguien la mueve desde la pared mientras se calibra.
    c = await Casa().lista()
    await c.p.async_calibrar("empezar")
    await c.pulsa("mover")
    await c.pasar(5)
    await c.pulsa("marcar")
    await c.pasar(3)
    await c.pulsa("mover")
    await c.pasar(2)
    c.pared("close")
    await c.pasar(4)
    cal = c.p.extra_state_attributes["calibracion"]
    mira("movida por otro: falla y para", cal["error"] == "ajena" and c.dir == 0)

    # 10. Ordenes desde la pared.
    c = await Casa(opciones=OPC, anterior=ant(-1, "closed")).lista()
    p = c.p
    c.pared("open")
    await c.pasar(9)
    c.pared("stop")
    await c.pasar(5)
    mira(
        "pared: sube y para",
        abs(p.current_cover_position - c.real) <= 4,
        f"calcula {p.current_cover_position}, real {c.real:.0f}",
    )
    c.pared("close")
    await c.pasar(5)
    await p.async_set_cover_position(position=60)
    await c.pasar(20)
    mira(
        "pared y luego porcentaje",
        abs(c.real - 60) <= 6,
        f"real {c.real:.0f}",
    )

    # 11. El corte llega justo tras una orden nueva.
    for horas in (True, False):
        c = await Casa(
            z=0.5, corte=18, horas=horas, opciones=OPC, anterior=ant(0.5)
        ).lista()
        p = c.p
        await p.async_close_cover()
        await c.pasar(18.35)
        await p.async_set_cover_position(position=25)
        await c.pasar(25)
        mira(
            f"corte atrasado {'con' if horas else 'sin'} hora",
            abs(c.real - 25) <= 5,
            f"real {c.real:.0f}",
        )

    # 12. Corte muy ajustado: aun asi llega a saber donde esta.
    for corte in (17.9, 17.3):
        c = await Casa(z=1.0, corte=corte, opciones=OPC).lista()
        await c.p.async_close_cover()
        await c.pasar(25)
        mira(
            f"corte ajustado {corte}",
            c.p.current_cover_position == 0 and not c.p.is_closing,
        )

    # 13. Recalibrado automatico.
    for z, pos, lado in [(0.8, 70, "arriba"), (0.2, 30, "abajo")]:
        c = await Casa(
            z=z, opciones={**OPC, "recalibrar_cada": 3}, anterior=ant(z - 0.08, mov=3)
        ).lista()
        p = c.p
        await p.async_set_cover_position(position=pos)
        destino = p.extra_state_attributes["destino"]
        tope = 1 if lado == "arriba" else -1
        llego = False
        for _ in range(60):
            await c.pasar(1)
            llego = llego or c.z == tope
        mira(
            f"recalibra por {lado}",
            llego and destino == pos and abs(c.real - pos) <= 4,
            f"real {c.real:.0f}",
        )
    c = await Casa(
        z=0.8, corte=18, opciones={**OPC, "recalibrar_cada": 1}, anterior=ant(0.8, mov=2)
    ).lista()
    await c.p.async_set_cover_position(position=70)
    await c.pasar(1)
    await c.p.async_stop_cover()
    n = len(c.ordenes)
    await c.pasar(40)
    mira("parar anula el recalibrado", len(c.ordenes) == n and c.dir == 0)

    # 14. Muchos movimientos seguidos sin ponerse a cero: cuanto se va.
    for nombre, mal, auto in [
        ("bien calibrada", 0.0, 0),
        ("mal calibrada 0,2 s", 0.2, 0),
        ("mal calibrada, recalibrando cada 4", 0.2, 4),
    ]:
        peores = []
        for azar in range(8):
            o = {**OPC, "segundos_subida": 13.9 + mal, "segundos_bajada": 14.7 - mal}
            o["recalibrar_cada"] = auto
            c = await Casa(opciones=o, anterior=ant(-1, "closed"), azar=azar).lista()
            r = random.Random(azar)
            peor = 0
            for _ in range(10):
                await c.p.async_set_cover_position(position=r.randrange(15, 90))
                await c.pasar(50)
                peor = max(peor, abs(c.real - c.p.current_cover_position))
            peores.append(peor)
        mira(
            f"10 movimientos, {nombre}",
            max(peores) <= 15,
            "peor desvio: " + ", ".join(f"{x:.0f}" for x in peores),
        )

    # 14b. Movimientos muy cortos.
    c = await Casa(z=0.5, ruido=0.25, opciones=OPC, anterior=ant(0.5)).lista()
    for pos in (43, 41, 43, 45, 42, 44):
        await c.p.async_set_cover_position(position=pos)
        await c.pasar(25)
    mira(
        "movimientos muy cortos",
        abs(c.real - 44) <= 8 and c.dir == 0,
        f"real {c.real:.0f}, calcula {c.p.current_cover_position}",
    )

    # 15. Reinicios y sentido contrario.
    c = await Casa(z=0.4, opciones=OPC, anterior=ant(0.4, mov=2)).lista()
    mira(
        "recuerda al reiniciar",
        c.p.current_cover_position == 32
        and c.p.extra_state_attributes["movimientos"] == 2,
        str(c.p.current_cover_position),
    )
    await c.p.async_set_cover_position(position=90)
    await c.pasar(3)
    await c.p.async_set_cover_position(position=20)
    await c.pasar(25)
    mira("cambia de idea a medias", abs(c.real - 20) <= 5, f"real {c.real:.0f}")
    c = await Casa(z=0.4, opciones=OPC, anterior=ant(0.4, "opening")).lista()
    e = await falla(c.p.async_set_cover_position(position=30))
    mira("reinicio en marcha: lo dice", e == "posicion_desconocida", e)
    c = await Casa(z=-1, sensor=True, opciones=OPC, anterior=ant(0.4)).lista()
    mira("reinicio: manda el sensor", c.p.current_cover_position == 0)
    await c.p.async_open_cover_tilt()
    await c.pasar(25)
    mira("rendijas", -0.4 < c.z <= 0.03, f"z {c.z:.2f}")
    mira("no quedan relojes en marcha", not c.timers, str(len(c.timers)))

    # 16. Sube desde la pared y una automatizacion la para a medias (caso real).
    for nombre, quien, arreglo in [
        ("pared", "pared", True),
        ("otra tarjeta", "ha", True),
        ("SIN EL ARREGLO (debe fallar): pared", "pared", False),
    ]:
        peor = 0
        for azar in range(6):
            c = await Casa(opciones=OPC, anterior=ant(-1, "closed"), azar=azar).lista()
            if not arreglo:
                c.oyentes.clear()  # Como la version 0.1.0: no ve las ordenes de HA.
            if quien == "pared":
                c.pared("open")
            else:
                await c.services.async_call("cover", "open_cover", {"entity_id": "cover.p"})
            await c.pasar(hasta=lambda: c.real >= 58)
            await c.services.async_call("cover", "stop_cover", {"entity_id": ["cover.p"]})
            await c.pasar(6)
            peor = max(peor, abs(c.p.current_cover_position - c.real))
        mira(
            f"{nombre} sube y una automatizacion la para",
            (peor <= 4) == arreglo,
            f"peor error {peor:.1f} puntos, ultimo aviso: {c.p.extra_state_attributes['ultimo_aviso']}",
        )
    # Una orden a otra persiana no cuenta como suya.
    c = await Casa(opciones=OPC, anterior=ant(-1, "closed")).lista()
    c.pared("open")
    await c.services.async_call("cover", "stop_cover", {"entity_id": "cover.otra"})
    await c.pasar(9)
    c.pared("stop")
    await c.pasar(5)
    mira(
        "orden a otra persiana no cuenta",
        abs(c.p.current_cover_position - c.real) <= 4,
        f"calcula {c.p.current_cover_position}, real {c.real:.0f}",
    )

    # 17. Toldo por radio: nadie confirma, el motor para solo en sus topes.
    TOLDO = dict(radio=True, tipo="toldo", lamas=0.05, subida=24, bajada=22, curva=0.0, corte=999)
    OPT = {"segundos_lamas": 0.1, "segundos_subida": 24.0, "segundos_bajada": 22.0, "curva": 0.0}
    for sensor in (False, True):
        nombre = "con sensor" if sensor else "sin sensor"
        c = await Casa(z=0.3, sensor=sensor, azar=11, **TOLDO).lista()
        p = c.p
        await c.calibra_toldo()
        o = c.entry.options
        bien = (
            abs(o.get("segundos_subida", 0) - 24) < 0.8
            and abs(o.get("segundos_bajada", 0) - 22) < 0.8
            and (o.get("segundos_lamas") < 0.6 if sensor else o.get("segundos_lamas") == 0.1)
        )
        mira(
            f"toldo calibra {nombre}",
            bien and p.current_cover_position == 0 and c.z == -1,
            f"subida={o.get('segundos_subida')} bajada={o.get('segundos_bajada')}",
        )
        mira(
            f"  sin paradas en los topes al calibrar ({nombre})",
            "stop_cover" not in c.ordenes,
            str(c.ordenes),
        )
        peor = 0
        for pos in (50, 25, 75, 40, 60, 100, 30):
            await p.async_set_cover_position(position=pos)
            await c.pasar(40)
            peor = max(peor, abs(c.real - pos))
        mira(f"  7 porcentajes seguidos ({nombre})", peor <= 6, f"peor error {peor:.1f} puntos")
        mira(
            f"  es un toldo, sin rendijas ({nombre})",
            p.extra_state_attributes["tipo"] == "toldo"
            and not p.extra_state_attributes["confirma"]
            and p.current_cover_tilt_position is None
            and p.extra_state_attributes["fase"] in ("parado", "fuera del todo"),
            p.extra_state_attributes["fase"],
        )

    # 17b. Caso real (21/12): el sensor de recogido se suelta ~4,7 s despues de
    # arrancar; los toldos tardan unos 41 s en salir y 39 en recogerse.
    REAL = dict(TOLDO, lamas=4.7, subida=36.8, bajada=34.7)
    c = await Casa(z=0.3, sensor=True, azar=21, **REAL).lista()
    p = c.p
    await c.calibra_toldo()
    o = c.entry.options
    mira(
        "toldo real calibra el arranque hasta soltar",
        abs(o.get("segundos_lamas", 0) - 4.7) < 0.5
        and abs(o.get("segundos_subida", 0) - 36.8) < 1.0
        and abs(o.get("segundos_bajada", 0) - 34.7) < 1.0,
        f"lamas={o.get('segundos_lamas')} subida={o.get('segundos_subida')} bajada={o.get('segundos_bajada')}",
    )
    n = len(c.ordenes)
    peor = 0
    for pos in (50, 25, 75, 0, 40, 100, 0, 60):
        await p.async_set_cover_position(position=pos)
        await c.pasar(70)
        peor = max(peor, abs(c.real - pos))
    mira(
        "  sin ordenes repetidas y con buen porcentaje",
        peor <= 5 and c.ordenes[n:].count("open_cover") == 5,
        f"peor error {peor:.1f} puntos, ordenes {c.ordenes[n:]}",
    )

    # 18. Una automatizacion manda directamente a la persiana de plantilla.
    c = await Casa(anterior=ant(-1, "closed"), opciones=OPT, **TOLDO).lista()
    await c.services.async_call("cover", "open_cover", {"entity_id": "cover.p"})
    await c.pasar(10)
    await c.services.async_call("cover", "stop_cover", {"entity_id": "cover.p"})
    await c.pasar(3)
    mira(
        "toldo: sigue las ordenes de una automatizacion",
        abs(c.p.current_cover_position - c.real) <= 4,
        f"calcula {c.p.current_cover_position}, real {c.real:.0f}",
    )

    # 19. Se pierden ordenes de radio: con sensor se nota y se repiten.
    c = await Casa(sensor=True, anterior=ant(-1, "closed"), opciones=OPT, **TOLDO).lista()
    c.perdidas = 1.0
    await c.p.async_set_cover_position(position=50)  # Se pierde.
    c.perdidas = 0.0
    await c.pasar(30)
    mira(
        "toldo: al salir no se suelta el sensor y repite",
        abs(c.real - 50) <= 6 and abs(c.p.current_cover_position - c.real) <= 6,
        f"real {c.real:.0f}, calcula {c.p.current_cover_position}",
    )
    c.perdidas = 1.0
    await c.p.async_close_cover()  # Se pierde.
    c.perdidas = 0.0
    await c.pasar(60)
    mira(
        "toldo: al recoger no llega abajo y repite",
        c.z == -1 and c.p.current_cover_position == 0,
        f"z {c.z:.2f}, calcula {c.p.current_cover_position}",
    )
    c.perdidas = 1.0
    n = len(c.ordenes)
    await c.p.async_open_cover()
    await c.pasar(30)
    mira(
        "toldo: si no hay manera, se rinde y sigue recogido",
        c.z == -1
        and c.p.current_cover_position == 0
        and c.ordenes[n:] == ["open_cover", "open_cover"],
        f"ordenes {c.ordenes[n:]}",
    )
    c.perdidas = 0.0
    peores = []
    for azar in range(6):
        c = await Casa(
            sensor=True, anterior=ant(-1, "closed"), opciones=OPT, azar=azar, **TOLDO
        ).lista()
        c.perdidas = 0.15
        r = random.Random(azar)
        for _ in range(8):
            await c.p.async_set_cover_position(position=r.randrange(15, 95))
            await c.pasar(50)
        await c.p.async_close_cover()
        await c.pasar(80)
        peores.append(c.z == -1 and c.p.current_cover_position == 0)
    mira(
        "toldo: 15 % de ordenes perdidas, al recoger acaba bien",
        all(peores),
        str(peores),
    )
    mira("toldo: no quedan relojes en marcha", not c.timers, str(len(c.timers)))

    # 20. Persiana por radio (no toldo): calibracion completa sin pared.
    c = await Casa(z=0.4, radio=True, corte=999, azar=12).lista()
    await c.calibra(pared=False)
    o = c.entry.options
    mira(
        "persiana por radio calibra",
        abs(o.get("segundos_subida", 0) - 13.9) < 0.6 and "retraso_pared" not in o,
        f"lamas={o.get('segundos_lamas')} subida={o.get('segundos_subida')} curva={o.get('curva')}",
    )
