"""Qué mensaje de una persona se juzga: «primer mensaje», «segundo mensaje»… (L80).

Las reglas de los primeros mensajes miran los `FIRST_MSG_WINDOW` (3) primeros, y su
texto decía «primer mensaje» en los tres. El 21-dic-2026 un aviso llamó «primer
mensaje» al sticker que alguien mandó 10 s después de su pregunta: era el segundo.
"""
from __future__ import annotations

from .i18n import t

_ORDINALES = {1: "orden.mensaje.1", 2: "orden.mensaje.2", 3: "orden.mensaje.3"}


def cual_mensaje(n: int | None = None, _lang: str | None = None) -> str:
    """«primer mensaje», «segundo mensaje», «tercer mensaje» o «mensaje n.º N».

    Sin un número válido, «primer mensaje»: es lo que piden `/scan` y los demás
    llamadores que juzgan un mensaje «como si fuera el primero».
    """
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        n = 1
    clave = _ORDINALES.get(n)
    return t(clave, _lang) if clave else t("orden.mensaje.n", _lang, n=n)
