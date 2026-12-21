"""Asistente de calibracion (sin depender de Home Assistant).

Orden de los pasos. En los de "esperar" se pulsa para mover; en los de "marcar"
se pulsa cuando pasa lo que se pide:

  bajar      esperar   bajar del todo para empezar
  cerrar_1   marcar    ya esta cerrada
  subir      esperar
  despegar   marcar    las lamas se han separado y despega   (o el sensor)
  arriba     marcar    ya esta arriba
  bajar_2    esperar
  tocar      marcar    ya toca abajo                         (o el sensor)
  cerrar_2   marcar    ya esta cerrada
  mitad      esperar   subir hacia la mitad               (se puede saltar)
  medir      medidas   centimetros                        (se puede saltar)
  pared      marcar    a la vez que se pulsa en la pared  (se puede saltar)
  fin        guardar
  error

Un toldo no tiene lamas ni metro: bajar, cerrar_1, subir, arriba, bajar_2,
tocar (ya recogido del todo, o el sensor) y fin.
"""

from __future__ import annotations

from typing import Any

# Lo que tarda una persona en pulsar, con la red incluida.
REACCION = 0.4
# Paso de "esperar" -> (orden, paso siguiente).
MOVER = {
    "bajar": ("close", "cerrar_1"),
    "subir": ("open", "despegar"),
    "bajar_2": ("close", "tocar"),
    "mitad": ("open", "medir"),
}
MARCAR = {
    "cerrar_1": "subir",
    "despegar": "arriba",
    "arriba": "bajar_2",
    "tocar": "cerrar_2",
    "cerrar_2": "mitad",
}
# Al terminar estos pasos el motor ya esta en su tope: se manda parar.
PARAR = ("cerrar_1", "arriba", "cerrar_2")
SALTAR = {"mitad": "pared", "medir": "pared", "pared": "fin"}
MOVER_TOLDO = {
    "bajar": ("close", "cerrar_1"),
    "subir": ("open", "arriba"),
    "bajar_2": ("close", "tocar"),
}
MARCAR_TOLDO = {"cerrar_1": "subir", "arriba": "bajar_2", "tocar": "fin"}
# Lo que se da a un toldo como "lamas": casi nada, solo para que el modelo sirva.
LAMAS_TOLDO = 0.1


class Error(Exception):
    """Aviso para quien calibra: lleva la clave de su texto en translations/."""


class Calibracion:
    """Va guardando las horas de cada paso."""

    def __init__(self, toldo: bool = False) -> None:
        self.toldo = toldo
        self._mover = MOVER_TOLDO if toldo else MOVER
        self._marcar = MARCAR_TOLDO if toldo else MARCAR
        self.paso = "bajar"
        self.error: str | None = None
        self.inicio: float | None = None  # Hora confirmada de arranque.
        self.corte: float | None = None  # El interruptor corto el solo.
        self.horas: dict[str, float] = {}
        self.datos: dict[str, float] = {}
        self.z_medida: float | None = None
        self.corte_justo = False
        self._pulsado: float | None = None
        self._aviso: float | None = None

    def fallar(self, motivo: str) -> None:
        """Termina con un error."""
        self.paso = "error"
        self.error = motivo

    def mover(self) -> str:
        """Devuelve la orden que hay que mandar y pasa de paso."""
        if self.paso not in self._mover:
            raise Error("no_toca_mover")
        orden, self.paso = self._mover[self.paso]
        self.inicio = None
        self.corte = None
        return orden

    def arranco(self, t: float) -> None:
        """Tuya confirma que el motor se mueve."""
        if self.inicio is None:
            self.inicio = t

    def paro(self, t: float) -> None:
        """El motor se para sin que lo haya pedido el asistente."""
        if self.paso in ("despegar", "tocar"):
            self.fallar("corte")
        elif self.paso in ("cerrar_1", "arriba", "cerrar_2"):
            # Puede ser el corte normal, con la persiana ya en su tope.
            self.corte = t

    def marcar(self, t: float, preciso: bool = False) -> bool:
        """Ha ocurrido lo que se esperaba. Devuelve si hay que parar el motor."""
        paso = self.paso
        if paso not in self._marcar:
            raise Error("nada_que_marcar")
        if self.inicio is None:
            raise Error("sin_arranque")
        if not preciso:
            t -= REACCION
        if self.corte is not None:
            t = min(t, self.corte)
            self.corte_justo = self.corte_justo or paso != "cerrar_1"
        self.horas[paso] = t
        if paso == ("arriba" if self.toldo else "despegar"):
            self.horas["inicio_subir"] = self.inicio
        if paso == "tocar":
            self.horas["inicio_bajar"] = self.inicio
        self.paso = self._marcar[paso]
        if paso == ("tocar" if self.toldo else "cerrar_2"):
            self._calcular()
        return paso in PARAR

    def soltar(self, t: float) -> None:
        """Toldo con sensor: al salir, el sensor de recogido se suelta.

        Lo que tarda desde la orden hace de "lamas": el toldo ya se mueve, pero
        el sensor aun no lo nota. Al recoger pasa igual, tras tocar.
        """
        if self.toldo and self.paso == "arriba" and self.inicio is not None:
            self.horas.setdefault("suelta", t)

    def _calcular_toldo(self) -> None:
        h = self.horas
        lamas = LAMAS_TOLDO
        if "suelta" in h:
            lamas = max(LAMAS_TOLDO, h["suelta"] - h["inicio_subir"])
        subida = h["arriba"] - h["inicio_subir"] - lamas
        bajada = h["tocar"] - h["inicio_bajar"]
        if not (3 <= subida <= 120 and 3 <= bajada <= 120):
            self.fallar("recorrido")
        elif not 0.6 <= bajada / subida <= 1.7:
            self.fallar("distintos")
        elif lamas > 20:
            self.fallar("recorrido")
        else:
            self.datos = {
                "segundos_lamas": round(lamas, 2),
                "segundos_subida": round(subida, 2),
                "segundos_bajada": round(bajada, 2),
                "curva": 0.0,
            }

    def _calcular(self) -> None:
        if self.toldo:
            self._calcular_toldo()
            return
        h = self.horas
        lamas_sube = h["despegar"] - h["inicio_subir"]
        lamas_baja = h["cerrar_2"] - h["tocar"]
        subida = h["arriba"] - h["despegar"]
        bajada = h["tocar"] - h["inicio_bajar"]
        if not (3 <= subida <= 120 and 3 <= bajada <= 120):
            self.fallar("recorrido")
        elif not 0.6 <= bajada / subida <= 1.7:
            self.fallar("distintos")
        elif max(lamas_sube, lamas_baja) > 20 or abs(lamas_sube - lamas_baja) > 2.5:
            self.fallar("lamas")
        else:
            self.datos = {
                "segundos_lamas": round(max(0.1, (lamas_sube + lamas_baja) / 2), 2),
                "segundos_subida": round(subida, 2),
                "segundos_bajada": round(bajada, 2),
                "curva": 0.0,
            }

    def segundos_mitad(self) -> float:
        """Tiempo de motor desde cerrada hasta medio recorrido."""
        return self.datos["segundos_lamas"] + self.datos["segundos_subida"] / 2

    def parada_mitad(self, t: float) -> None:
        """El motor ha parado hacia la mitad."""
        if self.inicio is None:
            return
        subido = t - self.inicio - self.datos["segundos_lamas"]
        self.z_medida = subido / self.datos["segundos_subida"]

    def medidas(self, total: float, abierto: float) -> None:
        """Saca la curva de velocidad de los centimetros medidos."""
        if self.paso != "medir" or self.z_medida is None:
            raise Error("espera_parada")
        if not 0 < abierto < total:
            raise Error("abierto_mayor")
        z = self.z_medida
        if not 0.2 < z < 0.8:
            raise Error("lejos_mitad")
        curva = (z - abierto / total) / (z - z * z)
        if not -0.5 <= curva <= 0.8:
            raise Error("medidas_raras")
        self.datos["curva"] = round(curva, 3)
        self.paso = "pared"

    def pulsar_pared(self, t: float) -> None:
        """Se ha pulsado el boton a la vez que el interruptor."""
        self._pulsado = t
        self._medir_pared()

    def aviso_pared(self, t: float) -> None:
        """Llega el aviso de que la han movido desde la pared."""
        self._aviso = t
        self._medir_pared()

    def _medir_pared(self) -> None:
        if self._pulsado is None or self._aviso is None:
            return
        retraso = self._aviso - self._pulsado
        self._pulsado = self._aviso = None
        if not -1 <= retraso <= 8:
            raise Error("no_coinciden")
        self.datos["retraso_pared"] = round(max(0.0, retraso), 2)
        self.paso = "fin"

    def saltar(self) -> None:
        """Pasa de largo un paso opcional."""
        if self.paso not in SALTAR:
            raise Error("no_saltable")
        self.paso = SALTAR[self.paso]

    def publicar(self) -> dict[str, Any]:
        """Lo que necesita la tarjeta."""
        return {
            "paso": self.paso,
            "error": self.error,
            "en_marcha": self.inicio is not None,
            "parada": self.z_medida is not None,
            "corte_justo": self.corte_justo,
            "datos": dict(self.datos),
        }
