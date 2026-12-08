"""Dejar de preguntar un rato a un servicio externo que no contesta (L72).

PTB procesa los updates de uno en uno. Con lols.bot o CAS caídos, cada entrada y cada
primer mensaje esperaban el tope entero (4 y 5 s) y frenaban a todos los demás. A los
tres fallos seguidos se deja de preguntar cinco minutos, y después se prueba otra vez.

Saltarse la consulta es «no se sabe», nunca «limpio»: quien lo usa no guarda nada.
"""
from __future__ import annotations

import logging
import time

log = logging.getLogger(__name__)

FALLOS = 3
PAUSA_S = 300


class Cortacircuitos:
    def __init__(self, nombre: str, fallos: int = FALLOS, pausa_s: float = PAUSA_S):
        self.nombre, self.fallos, self.pausa_s = nombre, fallos, pausa_s
        self.reiniciar()

    def reiniciar(self) -> None:
        self.seguidos = 0          # fallos desde la última respuesta buena
        self.saltadas = 0          # consultas que no se han hecho en este corte
        self._hasta: float | None = None

    @property
    def sano(self) -> bool:
        """¿Contestó la última vez? Si no, un «no está» no significa nada."""
        return self.seguidos == 0

    def saltar(self) -> bool:
        """¿Está en pausa? Cada True es una consulta que no se hace."""
        if self._hasta is None or time.monotonic() >= self._hasta:
            return False
        self.saltadas += 1
        return True

    def fallo(self, motivo: str) -> None:
        self.seguidos += 1
        if self.seguidos < self.fallos:
            return
        # Tras la pausa basta un fallo más para volver a ella. Se apunta cada vez: como
        # mucho una línea cada cinco minutos, y un corte largo se ve en el log.
        self._hasta = time.monotonic() + self.pausa_s
        log.warning("%s no responde (%d fallos seguidos, %s): no se le pregunta en %d min",
                    self.nombre, self.seguidos, motivo, self.pausa_s // 60)

    def bien(self) -> None:
        if self._hasta is not None:
            log.warning("%s vuelve a responder (%d consultas saltadas)", self.nombre, self.saltadas)
        self.reiniciar()
