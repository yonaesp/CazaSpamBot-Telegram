"""Guarda las fotos que lee el OCR para compararlo con otro lector, sin decidir nada (L91).

Solo si existe `data/ocr_prueba/cola`: quien no monte la prueba no nota nada. Otro proceso, fuera
del bot, las lee por la noche y las borra. Aquí no se carga ningún modelo: la prueba no puede
gastar memoria del bot ni tumbar la moderación.
"""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

log = logging.getLogger(__name__)

COLA = Path("data/ocr_prueba/cola")
# Si nadie las recoge, no se llena el disco: 60 fotos de 5 MB como mucho.
MAX_FOTOS = 60


def guardar(chat_id: int, message_id: int, user_id: int, datos: bytes,
            texto: str, hits: list, agotada: bool) -> bool:
    """Deja la foto y lo que sacó Tesseract. Nunca lanza."""
    try:
        if not COLA.is_dir():
            return False
        base = COLA / f"{chat_id}_{message_id}"
        if not base.with_suffix(".jpg").exists() and len(list(COLA.glob("*.jpg"))) >= MAX_FOTOS:
            log.warning("prueba de OCR: la cola está llena, nadie recoge las fotos")
            return False
        ficha = {"ts": round(time.time()), "user_id": user_id, "tesseract": {
            "texto": texto[:1500], "agotada": agotada, "hits": [[h.rule, h.score] for h in hits if h]}}
        # La ficha antes que la foto: el lector busca fotos, y así ninguna va sin su ficha.
        for ruta, contenido in ((base.with_suffix(".json"), json.dumps(ficha, ensure_ascii=False).encode()),
                                (base.with_suffix(".jpg"), datos)):
            with open(os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
                f.write(contenido)
        return True
    except Exception as exc:  # noqa: BLE001 — una prueba jamás tumba la moderación
        log.warning("prueba de OCR: no se pudo guardar la foto: %s", exc)
        return False
