"""Calculo de la posicion de una persiana por tiempo (sin depender de HA).

El recorrido se guarda en un solo numero, z:
  -1      cerrada del todo, lamas juntas
  -1..0   tocando abajo, lamas separandose o juntandose
   0      tocando abajo, lamas separadas (aqui avisa el sensor al bajar)
   0..1   altura de la persiana
   1      arriba del todo
"""

from __future__ import annotations

SUBIR = 1
BAJAR = -1


def altura(z: float, curva: float) -> float:
    """Altura real (0..1) segun el tiempo: el rollo engorda y arriba va mas rapido."""
    return z if z <= 0 else z * (1 - curva) + curva * z * z


def recorrido(h: float, curva: float) -> float:
    """Lo contrario de altura()."""
    if h <= 0 or abs(curva) < 1e-6:
        return h
    b = 1 - curva
    return (-b + (b * b + 4 * curva * h) ** 0.5) / (2 * curva)


class Modelo:
    """Posicion estimada de una persiana."""

    def __init__(self, lamas: float, subida: float, bajada: float) -> None:
        self.lamas = lamas
        self.subida = subida
        self.bajada = bajada
        self.z: float = -1.0
        self.conocida = False
        self.dir = 0
        self.t0 = 0.0
        self.provisional = False
        self.firme = False

    def fijar(self, z: float) -> None:
        """Pone una posicion segura, con la persiana parada."""
        self.z = max(-1.0, min(1.0, z))
        self.conocida = True
        self.dir = 0
        self.provisional = False

    def olvidar(self) -> None:
        """La posicion deja de ser fiable."""
        self.conocida = False
        self.dir = 0
        self.provisional = False

    def en(self, t: float) -> float:
        """Posicion en el instante t."""
        dt = t - self.t0
        z = self.z
        if not self.dir or dt <= 0:
            return z
        if self.dir == SUBIR:
            if z < 0:
                falta = -z * self.lamas
                if dt < falta:
                    return z + dt / self.lamas
                dt -= falta
                z = 0.0
            return min(1.0, z + dt / self.subida)
        if z > 0:
            falta = z * self.bajada
            if dt < falta:
                return z - dt / self.bajada
            dt -= falta
            z = 0.0
        return max(-1.0, z - dt / self.lamas)

    def segundos(self, desde: float, hasta: float) -> float:
        """Tiempo de motor para ir de una posicion a otra."""
        arriba, abajo = max(desde, hasta), min(desde, hasta)
        tramo = self.subida if hasta > desde else self.bajada
        altura = max(arriba, 0.0) - max(abajo, 0.0)
        lamas = min(arriba, 0.0) - min(abajo, 0.0)
        return altura * tramo + lamas * self.lamas

    def sobra(self, t: float) -> float:
        """Segundos de motor desde que el calculo llego al extremo."""
        if not self.dir:
            return 0.0
        return t - self.t0 - self.segundos(self.z, float(self.dir))

    def arrancar(self, direccion: int, t: float, provisional: bool = False) -> None:
        """El motor empieza a moverse."""
        if self.dir == direccion:
            if self.provisional and not provisional:
                # Confirmado por Tuya. Su hora vale mas que la supuesta, pero
                # menos que un paso real por el sensor.
                if not self.firme:
                    self.t0 = t
                self.provisional = False
            return
        if self.dir:
            self.parar(t)
        if not self.conocida:
            # Peor caso: todo el recorrido por delante.
            self.z = -1.0 if direccion == SUBIR else 1.0
        self.dir = direccion
        self.t0 = t
        self.provisional = provisional
        self.firme = False

    def parar(self, t: float) -> None:
        """El motor se para."""
        if not self.dir:
            return
        self.z = self.en(t)
        if abs(self.z) == 1.0:
            self.conocida = True
        self.dir = 0
        self.provisional = False

    def anular(self) -> None:
        """El arranque supuesto no llego a ocurrir."""
        self.dir = 0
        self.provisional = False

    def sensor_abajo(self, t: float) -> None:
        """El sensor avisa de que la persiana toca abajo."""
        if self.dir == SUBIR:
            return
        z = self.en(t)
        if self.dir == BAJAR:
            # Si ya se sabia que las lamas estaban a medio juntar, no se toca.
            if not self.conocida or z > -0.5:
                z = 0.0
            self.z = z
            self.t0 = t
            self.conocida = True
            self.firme = True
        elif not self.conocida or z > 0:
            # Aun no ha llegado el aviso del motor: viene bajando.
            self.z = 0.0
            self.conocida = True
            self.dir = BAJAR
            self.t0 = t
            self.provisional = True
            self.firme = True

    def sensor_suelta(self, t: float) -> None:
        """El sensor se suelta: lamas separadas, la persiana empieza a subir."""
        if self.dir == BAJAR:
            return
        if not self.dir:
            # El sensor es mas rapido que la nube de Tuya.
            self.dir = SUBIR
            self.provisional = True
        self.z = 0.0
        self.t0 = t
        self.conocida = True
        self.firme = True
