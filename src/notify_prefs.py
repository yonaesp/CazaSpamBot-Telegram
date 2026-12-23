"""Tipos de aviso INFORMATIVO que el admin puede silenciar o reactivar en runtime
(desde un botón junto al propio aviso, o con /alertas), sin tocar el .env.

No incluye las acciones antispam en sí (esos avisos son el núcleo del bot); solo
los avisos informativos que a algunos no les interesan.
"""
from __future__ import annotations

from contextvars import ContextVar

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from .i18n import t

# clave -> clave i18n de su etiqueta legible. El valor por defecto (si nunca se tocó
# el botón) lo aporta el llamador desde el .env/cfg; aquí solo mapeamos clave -> texto.
# NO se traduce al importar: el idioma se resuelve al arrancar y se puede cambiar en
# caliente con /idioma, así que la etiqueta se pide en cada uso (ver `label`).
NOTIFY_TYPES: dict[str, str] = {
    "self_delete": "notify.self_delete",
    "manual_ban": "notify.manual_ban",
    "bot_removed": "notify.bot_removed",
    "bot_demoted": "notify.bot_demoted",
    "bot_overlap": "notify.bot_overlap",
    "trust_skip": "notify.trust_skip",
    "ocr_review": "notify.ocr_review",
    "version_nueva": "notify.version_nueva",
}


def label(key: str) -> str:
    """Etiqueta legible del aviso `key`, en el idioma actual."""
    return t(NOTIFY_TYPES.get(key, key))


def is_enabled(db, key: str, default: bool) -> bool:
    """¿Debe enviarse este aviso? Usa la preferencia runtime si existe; si no, el
    default (que viene del .env/cfg)."""
    v = db.get_pref(f"notify_{key}")
    return default if v is None else v


def mute_button(key: str) -> InlineKeyboardButton:
    """Botón '🔕 Silenciar' para adjuntar al aviso del tipo `key`."""
    return InlineKeyboardButton(t("notify.mute_button"), callback_data=f"npref:off:{key}")


def sin_silenciar(botones) -> InlineKeyboardMarkup | None:
    """El teclado de un aviso sin su botón de silenciar: lo demás aún se puede decidir (L86)."""
    if not isinstance(botones, InlineKeyboardMarkup):
        return None
    filas = [[b for b in fila if not str(b.callback_data or "").startswith("npref:off:")]
             for fila in botones.inline_keyboard]
    filas = [f for f in filas if f]
    return InlineKeyboardMarkup(filas) if filas else None


def default_for(key: str, cfg=None) -> bool:
    """Valor por defecto de cada aviso (si el admin nunca lo tocó), desde el .env/cfg."""
    import os
    if key == "self_delete":
        return os.getenv("NOTIFY_SELF_DELETES", "false").strip().lower() in ("1", "true", "yes", "on")
    if key == "bot_removed":
        return bool(getattr(cfg, "notify_bot_removed", True))
    if key == "version_nueva":  # UPDATE_CHECK del .env; el botón del aviso manda sobre él
        from . import actualizaciones
        return actualizaciones.activado()
    return True  # manual_ban y demás: activados por defecto


def effective(db, key: str, cfg=None) -> bool:
    """Estado real de un aviso: preferencia runtime si existe, si no el default."""
    return is_enabled(db, key, default_for(key, cfg))


# ===== Sonido de los avisos por privado (aparte de si se mandan o no) =====
#
# Telegram deja mandar un mensaje sin sonido (`disable_notification`). Petición del
# admin (25-oct-2026): que suene lo que tiene riesgo y llegue callado lo leve. Hasta
# entonces sonaba casi todo, y lo que suena siempre se acaba ignorando.
#   importante → necesita que decidas, o un grupo se ha quedado con menos protección
#   informativo → ya está resuelto (el bot actuó) o es leve
# Lo que contesta a una orden tuya (/scan, acuses) no entra: lo estás esperando.
SONIDO_MODOS = ("importante", "todo", "nada")
SONIDO_PREF = "notify_sonido"


def modo_sonido(db) -> str:
    """'importante' (defecto), 'todo' o 'nada'."""
    try:
        v = db.get_text_pref(SONIDO_PREF)
    except Exception:  # noqa: BLE001 — sin poder leerlo, el defecto
        return "importante"
    return v if v in SONIDO_MODOS else "importante"


# Lo importante del último aviso decidido en esta tarea. Las copias del equipo (L78)
# suenan según el gusto de cada admin, y para eso hace falta saber si el aviso era
# importante, no solo si al dueño le suena. Se lee justo después de evaluar los
# argumentos de `equipo.enviar`, que siempre llevan `sin_sonido(...)` en línea (test).
_IMPORTANTE: ContextVar[bool | None] = ContextVar("aviso_importante", default=None)


def ultimo_importante() -> bool | None:
    """¿Era importante el aviso cuyo sonido se acaba de decidir? None si no se sabe."""
    return _IMPORTANTE.get()


def sin_sonido_con_modo(modo: str, importante: bool) -> bool:
    """`disable_notification` para quien tiene ese modo de sonido."""
    if modo == "todo":
        return False
    if modo == "nada":
        return True
    return not importante


def sin_sonido(db, importante: bool) -> bool:
    """Valor de `disable_notification` para un aviso al admin."""
    _IMPORTANTE.set(bool(importante))
    modo = modo_sonido(db)
    if modo == "todo":
        return False
    if modo == "nada":
        return True
    return not importante
