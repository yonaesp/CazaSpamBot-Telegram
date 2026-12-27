"""Fechas de las bienvenidas de temporada, también las que cambian de día cada año (L87).

El nombre del fichero dice cuándo valen sus frases: `<chat_id>.<desde>_<hasta>.txt`. Cada
lado es un día fijo (`12-24`, mes y día) o una fiesta que se mueve, con días de más o de
menos si hacen falta: `pascua-7_pascua` es la Semana Santa entera.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

# Mes y día del Año Nuevo chino. Tabla y no cálculo: el calendario chino de ICU (el de los
# navegadores y Node) falla en 2027 y en 2030, porque esa luna nueva cae a menos de diez
# minutos de la medianoche de Pekín.
_ANO_NUEVO_CHINO = {
    2026: (2, 17), 2027: (2, 6), 2028: (1, 26), 2029: (2, 13), 2030: (2, 3), 2031: (1, 23),
    2032: (2, 11), 2033: (1, 31), 2034: (2, 19), 2035: (2, 8), 2036: (1, 28), 2037: (2, 15),
    2038: (2, 4), 2039: (1, 24), 2040: (2, 12), 2041: (2, 1), 2042: (1, 22), 2043: (2, 10),
    2044: (1, 30), 2045: (2, 17), 2046: (2, 6), 2047: (1, 26), 2048: (2, 14), 2049: (2, 2),
    2050: (1, 23),
}

_LADO_RE = re.compile(r"(?:(\d\d)-(\d\d)|([a-z]+)([+-]\d{1,3})?)")


def _pascua(anio: int) -> date:
    """Domingo de Resurrección (algoritmo gregoriano anónimo)."""
    a, b, c = anio % 19, anio // 100, anio % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * k) // 451
    mes, dia = divmod(h + k - 7 * m + 114, 31)
    return date(anio, mes, dia + 1)


def _dia_de_semana(anio: int, mes: int, semana: int, orden: int) -> date:
    """El `orden`-ésimo día de la semana de un mes (lunes = 0)."""
    primero = date(anio, mes, 1)
    return primero + timedelta(days=(semana - primero.weekday()) % 7 + 7 * (orden - 1))


def _ano_nuevo_chino(anio: int) -> date | None:
    dia = _ANO_NUEVO_CHINO.get(anio)
    return date(anio, *dia) if dia else None


MOVILES = {
    "pascua": _pascua,
    "anochino": _ano_nuevo_chino,
    # Día de la Madre en España: primer domingo de mayo.
    "madre": lambda anio: _dia_de_semana(anio, 5, 6, 1),
    # El viernes que sigue al cuarto jueves de noviembre.
    "blackfriday": lambda anio: _dia_de_semana(anio, 11, 3, 4) + timedelta(days=1),
}


def _dia(lado: str, anio: int) -> date | None:
    """El día que dice un lado del nombre en ese año. None si ese año no se sabe;
    ValueError si no se entiende."""
    m = _LADO_RE.fullmatch(lado)
    if not m or (m[3] and m[3] not in MOVILES):
        raise ValueError(f"no entiendo la fecha «{lado}»")
    if m[3]:
        base = MOVILES[m[3]](anio)
        return base + timedelta(days=int(m[4] or 0)) if base else None
    mes, dia = int(m[1]), int(m[2])
    if (mes, dia) == (2, 29):
        # En un año normal, el 29 de febrero es el 28: un tramo que acaba ahí no se pierde.
        return date(anio, 3, 1) - timedelta(days=1)
    return date(anio, mes, dia)


def duracion_si_toca(tramo: str, hoy: date) -> int | None:
    """Cuántos días dura `tramo` («12-01_01-06») si `hoy` cae dentro, los dos extremos
    incluidos; None si no toca. Si el final cae antes que el principio, el tramo cruza el
    fin de año. ValueError si el nombre no se entiende."""
    desde, _, hasta = tramo.partition("_")
    for anio in (hoy.year, hoy.year - 1):
        d, h = _dia(desde, anio), _dia(hasta, anio)
        if d and h and h < d:
            h = _dia(hasta, anio + 1)
        if d and h and d <= hoy <= h:
            return (h - d).days + 1
    return None
