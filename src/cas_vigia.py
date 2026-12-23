"""CAS apagado sin que nadie lo sepa: se avisa al admin (L65).

En noviembre de 2026 la API de CAS empezó a pedir una clave en cada consulta. El bot
tomaba el rechazo («API key required») por «no está en la lista» y lo guardaba como
limpio: una lista entera apagada sin una sola línea de aviso. Al arrancar y cada seis
horas se comprueba que CAS contesta de verdad.

La clave es opcional (decisión del admin, 19-nov-2026). Sin clave, el admin recibe un
privado callado, una sola vez, con los pasos por si la quiere. Si hay clave y CAS la
rechaza, eso sí es un fallo: el privado suena, una vez por motivo. Otro cuando vuelve.

Un corte de unas horas no se cuenta. Más de un día sin contestar, sí (L85): el 22-dic-2026
`cas.chat` empezó a redirigir a otra web y nadie se habría enterado.
"""
from __future__ import annotations

import html
import logging
import time

from telegram.error import TelegramError

from . import fechas, notify_prefs
from .detectors import cas
from .i18n import t

log = logging.getLogger("antispam.cas_vigia")

PREF_AVISADO = "_cas_aviso"
SIN_CLAVE = "sin_clave"
BIEN = "bien"
CAIDA = "sin_respuesta"
CADA_S = 6 * 3600
CAIDA_S = 24 * 3600
# Solo si CAS no ha contestado nunca aquí: desde cuándo se intenta.
PREF_PRIMER_INTENTO = "_cas_primer_intento"
# Una cuenta que existe siempre (la de avisos de Telegram): solo importa si CAS contesta.
_ID_DE_PRUEBA = 777000


async def _avisar_sin_clave(context) -> bool:
    """Callado: no tener clave es una elección, no un fallo."""
    cfg, db = context.bot_data["cfg"], context.bot_data["db"]
    try:
        await context.bot.send_message(
            chat_id=cfg.admin_notify_chat_id, text=t("cas.sin_clave"), parse_mode="HTML",
            disable_web_page_preview=True,
            disable_notification=notify_prefs.sin_sonido(db, importante=False),
        )
    except TelegramError as exc:
        log.warning("cas_vigia: no se pudo avisar al admin: %s", exc)
        return False
    return True


async def _avisar_rechazada(context, motivo: str) -> bool:
    """Suena: el admin puso una clave y CAS no la acepta."""
    cfg, db = context.bot_data["cfg"], context.bot_data["db"]
    try:
        await context.bot.send_message(
            chat_id=cfg.admin_notify_chat_id,
            text=t("cas.rechazada", motivo=html.escape(motivo)), parse_mode="HTML",
            disable_web_page_preview=True,
            disable_notification=notify_prefs.sin_sonido(db, importante=True),
        )
    except TelegramError as exc:
        log.warning("cas_vigia: no se pudo avisar al admin: %s", exc)
        return False
    return True


async def _avisar_caida(context, desde: float, motivo: str) -> bool:
    """Callado: no hay nada que decidir, pero el grupo tiene una lista menos."""
    cfg, db = context.bot_data["cfg"], context.bot_data["db"]
    try:
        await context.bot.send_message(
            chat_id=cfg.admin_notify_chat_id,
            text=t("cas.caida", desde=fechas.cuando(desde), motivo=html.escape(motivo),
                   horas=CADA_S // 3600),
            parse_mode="HTML", disable_web_page_preview=True,
            disable_notification=notify_prefs.sin_sonido(db, importante=False),
        )
    except TelegramError as exc:
        log.warning("cas_vigia: no se pudo avisar al admin: %s", exc)
        return False
    return True


def _callado_desde(db) -> float:
    """La última respuesta buena de CAS o, si nunca la hubo, el primer intento."""
    ultima = db.cas_ultima_respuesta()
    if ultima is not None:
        return float(ultima)
    primero = db.get_text_pref(PREF_PRIMER_INTENTO)
    if primero is None:
        primero = str(time.time())
        db.set_text_pref(PREF_PRIMER_INTENTO, primero)
    return float(primero)


async def _avisar_vuelve(context) -> bool:
    cfg, db = context.bot_data["cfg"], context.bot_data["db"]
    try:
        await context.bot.send_message(
            chat_id=cfg.admin_notify_chat_id, text=t("cas.vuelve"), parse_mode="HTML",
            disable_notification=notify_prefs.sin_sonido(db, importante=False),
        )
    except TelegramError as exc:
        log.warning("cas_vigia: no se pudo avisar al admin: %s", exc)
        return False
    return True


async def comprobar_job(context) -> None:
    """Al arrancar y cada `CADA_S`: ¿contesta CAS de verdad?"""
    cfg, db = context.bot_data["cfg"], context.bot_data["db"]
    session = context.bot_data.get("http")
    if not cfg.cas_enabled or not cfg.admin_notify_chat_id:
        return
    avisado = db.get_text_pref(PREF_AVISADO) or ""
    if not cas.clave():
        log.info("CAS no se consulta: su API pide clave y no hay CAS_API_KEY (es opcional)")
        if avisado != SIN_CLAVE and await _avisar_sin_clave(context):
            db.set_text_pref(PREF_AVISADO, SIN_CLAVE)
        return
    if session is None:
        return
    resultado, offenses, motivo = await cas.consultar(_ID_DE_PRUEBA, session)
    if resultado == cas.SIN_RESPUESTA:
        # No se sabe: no se da por bueno, y solo se avisa si ya dura más de un día.
        log.warning("cas_vigia: CAS no contesta a la prueba (%s)", motivo)
        desde = _callado_desde(db)
        if (avisado != CAIDA and time.time() - desde >= CAIDA_S
                and await _avisar_caida(context, desde, motivo)):
            db.set_text_pref(PREF_AVISADO, CAIDA)
        return
    if resultado == cas.RECHAZADA:
        log.warning("CAS apagado: rechaza la clave (%s)", motivo)
        marca = f"rechazada:{motivo}"[:120]
        if avisado != marca and await _avisar_rechazada(context, motivo):
            db.set_text_pref(PREF_AVISADO, marca)
        return
    db.cas_store(_ID_DE_PRUEBA, offenses)  # que conste cuándo contestó, aunque no entre nadie
    if avisado and avisado != BIEN and await _avisar_vuelve(context):
        log.info("cas_vigia: CAS vuelve a contestar")
    db.set_text_pref(PREF_AVISADO, BIEN)
