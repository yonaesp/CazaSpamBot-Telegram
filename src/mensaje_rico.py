"""El texto de los mensajes escritos con el editor nuevo de Telegram (L90).

Desde el 14-jul-2026 cualquier usuario Premium puede escribir con el «editor enriquecido»
(títulos, tablas, fotos entre el texto, hasta 32.768 caracteres). Ese mensaje llega SIN
`text` ni `caption`: todo va en `Message.rich_message` (Bot API 10.1), que PTB 22.8 deja
en `api_kwargs`. Ningún detector lo veía: el mismo anuncio que escrito normal es ban
pasaba limpio (medido en el simulador con cuatro anuncios, 31-dic-2026).

A diferencia de una encuesta (`contenido_extra`), esto SÍ lo ha escrito la persona. Por
eso no se envuelve el mensaje a mitad de camino: se rellenan `text` y `entities` (o el pie
y la foto) nada más llegar, antes que cualquier otro handler, y a partir de ahí es un
mensaje como los demás, también para `/spam`, `/scan` y los comandos. Aquí no se decide
nada ni puntúa que venga del editor nuevo.
"""
from __future__ import annotations

import logging

from telegram import (
    Animation,
    Audio,
    Document,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    MessageEntity,
    PhotoSize,
    Update,
    User,
    Video,
    Voice,
)

from .contenido_extra import _sin_marcar, _utf16

log = logging.getLogger(__name__)

# Telegram limita el anidamiento; esto es solo para que un JSON raro no agote la pila.
_FONDO_MAX = 40
# El texto NO se recorta: los detectores tardan lo mismo por carácter (medido con 32.768:
# 0,3 s en total) y un recorte dejaría un hueco donde esconder el anuncio.

_TIPOS = {
    "hashtag": MessageEntity.HASHTAG, "cashtag": MessageEntity.CASHTAG,
    "bot_command": MessageEntity.BOT_COMMAND, "email_address": MessageEntity.EMAIL,
    "phone_number": MessageEntity.PHONE_NUMBER, "code": MessageEntity.CODE,
}
_ADJUNTOS = {"photo": PhotoSize, "video": Video, "animation": Animation,
             "document": Document, "audio": Audio, "voice_note": Voice}


class _Lector:
    """Recorre los bloques y va juntando el texto, sus entidades y los adjuntos."""

    def __init__(self, bot=None):
        self.bot = bot
        self.trozos: list[str] = []
        self.pos = 0                       # en unidades UTF-16, como las entidades
        self.ents: list[MessageEntity] = []
        self.botones: list[InlineKeyboardButton] = []
        self.adjuntos: dict[str, object] = {}

    def _pon(self, s: str) -> None:
        if s:
            self.trozos.append(s)
            self.pos += _utf16(s)

    def _salto(self, sep: str = "\n") -> None:
        if self.trozos and not self.trozos[-1].endswith(("\n", sep)):
            self._pon(sep)

    # ---- texto dentro de un bloque ----
    def texto(self, t, fondo: int = 0) -> None:
        if t is None or fondo > _FONDO_MAX:
            return
        if isinstance(t, str):
            self._pon(t)
            return
        if isinstance(t, (list, tuple)):
            for x in t:
                self.texto(x, fondo + 1)
            return
        if not isinstance(t, dict):
            return
        tipo = t.get("type")
        if tipo == "button":
            self._boton(t.get("button"))
            return
        ini, n = self.pos, len(self.trozos)
        if tipo == "custom_emoji":
            self._pon(t.get("alternative_text") or "")
        elif tipo == "mathematical_expression":
            self._pon(t.get("expression") or "")
        else:
            self.texto(t.get("text"), fondo + 1)
        self._entidad(tipo, t, ini, n)

    def _entidad(self, tipo, t: dict, ini: int, n: int) -> None:
        largo = self.pos - ini
        if largo <= 0:
            return
        visible = self._desde(n)
        if tipo == "url" and t.get("url"):
            url = t["url"]
            if visible.strip().lower() in (url.lower(), url.lower().split("://", 1)[-1].rstrip("/")):
                self.ents.append(MessageEntity(MessageEntity.URL, ini, largo))
            else:
                self.ents.append(MessageEntity(MessageEntity.TEXT_LINK, ini, largo, url=url))
        elif tipo == "mention":
            nombre = (t.get("username") or "").lstrip("@")
            if not nombre or visible.lstrip("@").lower() == nombre.lower() and visible.startswith("@"):
                self.ents.append(MessageEntity(MessageEntity.MENTION, ini, largo))
            else:
                self.ents.append(MessageEntity(MessageEntity.TEXT_LINK, ini, largo,
                                               url=f"https://t.me/{nombre}"))
        elif tipo == "text_mention" and t.get("user"):
            self.ents.append(MessageEntity(MessageEntity.TEXT_MENTION, ini, largo,
                                           user=User.de_json(t["user"], self.bot)))
        elif tipo == "custom_emoji" and t.get("custom_emoji_id"):
            self.ents.append(MessageEntity(MessageEntity.CUSTOM_EMOJI, ini, largo,
                                           custom_emoji_id=t["custom_emoji_id"]))
        elif tipo in _TIPOS:
            self.ents.append(MessageEntity(_TIPOS[tipo], ini, largo))

    def _desde(self, n: int) -> str:
        """El texto desde el trozo `n` (no se junta todo en cada entidad)."""
        return "".join(self.trozos[n:])

    def _boton(self, b) -> None:
        if not isinstance(b, dict):
            return
        self._salto(" ")
        ini, n = self.pos, len(self.trozos)
        self.texto(b.get("text"))
        rotulo = self._desde(n)
        url = b.get("url")
        if url and self.pos > ini:
            self.ents.append(MessageEntity(MessageEntity.TEXT_LINK, ini, self.pos - ini, url=url))
        if rotulo:
            self.botones.append(InlineKeyboardButton(rotulo, url=url) if url
                                else InlineKeyboardButton(rotulo, callback_data="-"))

    # ---- bloques ----
    def bloques(self, bs, fondo: int = 0) -> None:
        if fondo > _FONDO_MAX:
            return
        for b in bs if isinstance(bs, (list, tuple)) else ():
            if isinstance(b, dict):
                self._salto()
                self._bloque(b, fondo)

    def _bloque(self, b: dict, fondo: int) -> None:
        tipo = b.get("type")
        if tipo in _ADJUNTOS and b.get(tipo):
            self.adjuntos.setdefault(tipo, b[tipo])
        if tipo == "pre":
            ini = self.pos
            self.texto(b.get("text"))
            if self.pos > ini:
                self.ents.append(MessageEntity(MessageEntity.PRE, ini, self.pos - ini))
            return
        if tipo == "mathematical_expression":
            self._pon(b.get("expression") or "")
        self.texto(b.get("summary"))
        if b.get("summary"):
            self._salto()
        self.texto(b.get("text"))
        self.bloques(b.get("blocks"), fondo + 1)
        for item in b.get("items") or ():
            if isinstance(item, dict):
                self._salto()
                if item.get("label"):
                    self._pon(f"{item['label']} ")
                # Sin salto: el primer bloque va en la línea de su etiqueta.
                dentro = item.get("blocks") or ()
                for i, sub in enumerate(dentro):
                    if isinstance(sub, dict):
                        if i:
                            self._salto()
                        self._bloque(sub, fondo + 1)
        for fila in b.get("cells") or ():
            self._salto()
            for celda in fila if isinstance(fila, (list, tuple)) else ():
                if isinstance(celda, dict) and celda.get("text"):
                    self._salto(" ")
                    self.texto(celda["text"])
        for boton in b.get("buttons") or ():
            self._boton(boton)
        # `caption` es un RichBlockCaption (texto y crédito) o, en las tablas, texto suelto.
        pie = b.get("caption")
        if pie:
            self._salto()
            if isinstance(pie, dict) and "type" not in pie:
                self.texto(pie.get("text"))
                if pie.get("credit"):
                    self._salto()
                    self.texto(pie["credit"])
            else:
                self.texto(pie)
        if b.get("credit"):
            self._salto()
            self.texto(b["credit"])


def crudo(msg) -> dict | None:
    """El `rich_message` tal cual lo da la Bot API, lo entienda PTB o no."""
    dato = (getattr(msg, "api_kwargs", None) or {}).get("rich_message")
    if dato is None:
        dato = getattr(msg, "rich_message", None)      # cuando PTB lo soporte
        if hasattr(dato, "to_dict"):
            dato = dato.to_dict()
    return dato if isinstance(dato, dict) and dato.get("blocks") else None


def leer(dato: dict, bot=None) -> _Lector:
    """Recorre un `rich_message`. El texto sale en `.trozos`."""
    lector = _Lector(bot)
    lector.bloques(dato.get("blocks"))
    return lector


def _adjuntos_ptb(crudos: dict, msg) -> dict[str, object]:
    """Los adjuntos como objetos de PTB. Uno ilegible se salta: el texto se lee igual."""
    out: dict[str, object] = {}
    for tipo, valor in crudos.items():
        clase = _ADJUNTOS[tipo]
        try:
            hecho = tuple(clase.de_list(valor, msg._bot)) if tipo == "photo" else clase.de_json(valor, msg._bot)
        except Exception as exc:  # noqa: BLE001
            log.warning("editor nuevo: adjunto %s ilegible msg=%s: %s", tipo, msg.message_id, exc)
            continue
        if hecho:
            out["voice" if tipo == "voice_note" else tipo] = hecho
    return out


def _hasta(e: MessageEntity, fin: int) -> MessageEntity:
    return MessageEntity(e.type, e.offset, fin - e.offset, url=e.url, user=e.user, custom_emoji_id=e.custom_emoji_id)


def preparar(msg) -> bool:
    """Rellena texto, entidades y adjunto de un mensaje del editor nuevo. ¿Había algo?

    Idempotente: con `text` o `caption` ya puestos no toca nada.
    """
    if not isinstance(msg, Message) or msg.text or msg.caption:
        return False
    dato = crudo(msg)
    if dato is None:
        return False
    lector = leer(dato, msg._bot)
    texto = "".join(lector.trozos)
    ents = lector.ents
    # Lo que Telegram no marca (`noautolink`), salvo dentro del código, igual que en un mensaje normal.
    codigo = [(e.offset, e.offset + e.length) for e in ents if e.type in (MessageEntity.CODE, MessageEntity.PRE)]
    ents = ents + [e for e in _sin_marcar(texto, ents)
                   if not any(a <= e.offset < b for a, b in codigo)]
    # Un adjunto al final deja un salto suelto: fuera, sin que ninguna entidad se salga.
    texto = texto.rstrip()
    fin = _utf16(texto)
    ents = sorted((e if e.offset + e.length <= fin else _hasta(e, fin) for e in ents if e.offset < fin),
                  key=lambda e: (e.offset, e.length))
    if not texto:
        texto, ents = "", []
    adjuntos = _adjuntos_ptb(lector.adjuntos, msg)
    with msg._unfrozen():
        for attr, valor in adjuntos.items():
            if not getattr(msg, attr, None):
                setattr(msg, attr, valor)
        if texto and adjuntos:
            msg.caption, msg.caption_entities = texto, tuple(ents)
        elif texto:
            msg.text, msg.entities = texto, tuple(ents)
        # Los botones solo los pone un bot. En un mensaje de una persona ya cuentan como enlaces.
        if lector.botones and msg.reply_markup is None and (
                msg.via_bot is not None or (msg.from_user is not None and msg.from_user.is_bot)):
            msg.reply_markup = InlineKeyboardMarkup([lector.botones])
    log.info("mensaje del editor nuevo user=%s chat=%s msg=%s: %d caracteres, %d enlaces o menciones, "
             "adjuntos=%s, botones=%d", getattr(msg.from_user, "id", None), msg.chat_id, msg.message_id,
             len(texto), len(ents), sorted(adjuntos), len(lector.botones))
    return bool(texto or adjuntos)


def preparar_update(update: Update) -> None:
    """El mensaje, su edición y aquel al que responden (`/spam`, `/scan`, `/ban`)."""
    for msg in (update.message, update.edited_message):
        for m in (msg, getattr(msg, "reply_to_message", None)):
            try:
                preparar(m)
            except Exception as exc:  # noqa: BLE001 — leerlo no puede tumbar la moderación
                log.warning("editor nuevo: no se pudo leer msg=%s: %s",
                            getattr(m, "message_id", "?"), exc, exc_info=True)


async def al_llegar(update: Update, context) -> None:
    """Handler del grupo -1: corre antes que todos los demás y no corta ninguno."""
    preparar_update(update)


# ---- Lo mismo, leído con la cuenta secundaria (Telethon) ----
_CAMPOS_MTPROTO = ("title", "text", "texts", "alt", "source", "blocks", "items", "rows", "cells",
                   "caption", "credit", "author")


def texto_mtproto(m) -> str:
    """El texto de un mensaje de Telethon, venga donde venga. Sin formato: solo para leer."""
    normal = getattr(m, "message", None)
    if isinstance(normal, str) and normal.strip():
        return normal
    bloques = getattr(getattr(m, "rich_message", None), "blocks", None)
    if not isinstance(bloques, (list, tuple)):
        return normal if isinstance(normal, str) else ""
    lineas: list[str] = []

    def anda(x, fondo: int) -> str:
        if x is None or fondo > _FONDO_MAX:
            return ""
        if isinstance(x, str):
            return x
        if isinstance(x, (list, tuple)):
            return "".join(anda(y, fondo + 1) for y in x)
        nombre = type(x).__name__
        dentro = "".join(anda(getattr(x, c, None), fondo + 1) for c in _CAMPOS_MTPROTO)
        url = getattr(x, "url", None)
        if nombre == "TextUrl" and isinstance(url, str) and url not in dentro:
            dentro += f" ({url})"
        return dentro + ("\n" if nombre.startswith(("PageBlock", "PageListItem", "PageListOrdered", "PageTableRow"))
                         else " " if nombre == "PageTableCell" else "")

    for b in bloques:
        lineas.append(anda(b, 0).strip())
    return "\n".join(x for x in lineas if x)
