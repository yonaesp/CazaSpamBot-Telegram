"""«Ir al mensaje» deja de prometer un mensaje que ya no está (L86).

Pedido del admin (23-dic-2026). Los avisos por privado enlazan al mensaje del grupo, y si
alguien lo borra el enlace abre el grupo por cualquier sitio. La cuenta secundaria se
entera de cada borrado (`telethon_bridge`), así que el aviso se edita: donde estaba el
enlace pone «Mensaje ya borrado», con sus botones intactos.

La Bot API no deja leer un mensaje ya mandado, y editarlo sin pasar los botones los quita.
Por eso se guarda de cada aviso lo que dice y qué botones lleva, y lo ponen al día quienes
lo cambian: la firma de una decisión y las correcciones (`equipo`), y el botón de silenciar.

Sin la cuenta secundaria no hay forma de saberlo y el enlace se queda como estaba.
"""
from __future__ import annotations

import html
import json
import logging
import re
from collections import OrderedDict

from telegram import InlineKeyboardMarkup
from telegram.error import TelegramError

from .i18n import t

log = logging.getLogger(__name__)

# Los últimos borrados. Otro bot puede borrar el mensaje antes de que salga el aviso, y ese
# borrado ya no se repite: al apuntar el aviso se mira si su mensaje está aquí.
_MAX_RECIENTES = 1000
_recientes: OrderedDict[tuple[int, int], None] = OrderedDict()


def _sin_enlace(texto: str, url: str) -> str:
    """El aviso con «Mensaje ya borrado» en la línea del enlace a `url`."""
    linea = r'(?m)^[^\n]*<a href="' + re.escape(html.escape(url)) + r'">[^\n]*$'
    return re.sub(linea, lambda _: t("hdl.msg_borrado"), texto, count=1)


async def apuntar(bot, db, enviado, chat_id: int, message_id: int | None, url: str | None,
                  texto: str, botones=None) -> None:
    """Recuerda que ese aviso enlaza a ese mensaje. Nunca lanza: el aviso ya salió."""
    if not url or not message_id or enviado is None:
        return
    try:
        aviso = (int(enviado.chat_id), int(enviado.message_id))
        db.apuntar_enlace(*aviso, int(chat_id), int(message_id), url, texto, _a_json(botones))
        if (int(chat_id), int(message_id)) in _recientes:
            await _poner_al_dia(bot, db, db.enlace_de_aviso(*aviso))
    except Exception as exc:  # noqa: BLE001
        log.warning("mensaje_borrado: no se pudo apuntar el aviso de %s/%s: %s",
                    chat_id, message_id, exc)


async def al_borrar(bot, db, chat_id: int, message_ids: list[int]) -> int:
    """Se han borrado esos mensajes: pone al día los avisos que enlazan a ellos."""
    for m in message_ids:
        _recientes[(int(chat_id), int(m))] = None
    while len(_recientes) > _MAX_RECIENTES:
        _recientes.popitem(last=False)
    hechos = 0
    for fila in db.enlaces_a_mensajes(chat_id, message_ids):
        hechos += await _poner_al_dia(bot, db, fila)
    if hechos:
        log.info("mensaje_borrado: %d aviso(s) puestos al día en chat=%s", hechos, chat_id)
    return hechos


async def _poner_al_dia(bot, db, fila) -> bool:
    from . import equipo
    aviso = (fila["aviso_chat"], fila["aviso_msg"])
    db.marcar_enlace_borrado(*aviso)
    if db.decision_a_medias(*aviso):
        return False   # alguien acaba de pulsar un botón: lo pone la firma (`al_dia`)
    texto = _sin_enlace(fila["texto"], fila["url"])
    botones = _de_json(fila["botones"], bot)
    hecho = False
    for chat_id, message_id in db.copias_de_aviso(*aviso) or [aviso]:
        suyos = botones if (chat_id, message_id) == aviso else equipo.sin_botones_del_dueño(botones)
        try:
            await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=texto,
                                        parse_mode="HTML", reply_markup=suyos,
                                        disable_web_page_preview=True)
            hecho = True
        except TelegramError as exc:
            log.info("mensaje_borrado: no se pudo editar el aviso %s/%s: %s", chat_id, message_id, exc)
    return hecho


def al_dia(db, aviso: tuple[int, int], texto: str) -> str:
    """`texto` sin el enlace si el mensaje de ese aviso ya se borró. Nunca lanza."""
    try:
        fila = db.enlace_de_aviso(*aviso)
        return _sin_enlace(texto, fila["url"]) if fila is not None and fila["borrado"] else texto
    except Exception as exc:  # noqa: BLE001 — es un detalle del aviso, no la decisión
        log.debug("mensaje_borrado: no se pudo mirar el aviso %s: %s", aviso, exc)
        return texto


def cambiado(db, aviso: tuple[int, int], texto: str | None, botones=None) -> None:
    """El aviso dice ahora `texto` (None = lo mismo) y lleva `botones`. Nunca lanza."""
    try:
        db.cambiar_enlace(*aviso, texto, _a_json(botones))
    except Exception as exc:  # noqa: BLE001
        log.debug("mensaje_borrado: no se pudo guardar el cambio de %s: %s", aviso, exc)


def sin_silenciar(db, mensaje, quedan) -> None:
    """El dueño ha silenciado ese tipo de aviso: su botón no vuelve al editarlo."""
    aviso = (getattr(mensaje, "chat_id", None), getattr(mensaje, "message_id", None))
    if all(isinstance(x, int) for x in aviso):
        cambiado(db, aviso, None, quedan)


def _a_json(botones) -> str | None:
    return json.dumps(botones.to_dict()) if isinstance(botones, InlineKeyboardMarkup) else None


def _de_json(crudo: str | None, bot) -> InlineKeyboardMarkup | None:
    return InlineKeyboardMarkup.de_json(json.loads(crudo), bot) if crudo else None
