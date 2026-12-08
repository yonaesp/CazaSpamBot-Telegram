"""El texto que un mensaje lleva FUERA de `text` y `caption` (L71).

Los detectores leen `msg.text or msg.caption`. Una encuesta, una lista de tareas o un
lugar llevan su texto en otro campo, así que llegaban vacíos: cualquier anuncio escrito
como encuesta pasaba sin que nadie lo mirara. Y la vista previa puede apuntar a una
dirección que no está escrita en el mensaje (`link_preview_options.url`).

Aquí no se decide nada: se envuelve el mensaje para que lo juzguen los MISMOS detectores
con sus mismos umbrales. Que haya encuesta, o que la vista previa no esté en el texto, no
puntúa por sí solo.
"""
from __future__ import annotations

import re

from telegram import Checklist, LinkPreviewOptions, MessageEntity, Poll, Venue

from .admin_report import _ADMIN_RE
from .detectors import trozo_entidad
from .story_reader import MensajeConTextoDeHistoria

# En la pregunta y las opciones Telegram solo marca los emojis propios: un «t.me/+abc»
# llega sin entidad, y los detectores de enlaces y menciones solo miran entidades.
_URL_RE = re.compile(
    r"(?:https?|tg)://[^\s<>\"']+|(?<![\w@./-])(?:[a-z0-9-]+\.)+[a-z]{2,}/[^\s<>\"']+", re.IGNORECASE)
_MENCION_RE = re.compile(r"(?<![\w@./])@[A-Za-z]\w{3,31}\b", re.ASCII)
_DE_ENLACE = (MessageEntity.URL, MessageEntity.TEXT_LINK, MessageEntity.MENTION, MessageEntity.TEXT_MENTION)


class MensajeConVistaPrevia:
    """El mensaje real, con la dirección de la vista previa como un enlace más."""

    __slots__ = ("_real", "caption_entities", "entities")

    def __init__(self, real, url: str):
        texto = real.text or real.caption or ""
        extra = MessageEntity(MessageEntity.TEXT_LINK, _utf16(texto), 0, url=url)
        propias, del_pie = tuple(real.entities or ()), tuple(real.caption_entities or ())
        object.__setattr__(self, "_real", real)
        object.__setattr__(self, "entities", (*propias, extra) if real.text else propias)
        object.__setattr__(self, "caption_entities", del_pie if real.text else (*del_pie, extra))

    def __getattr__(self, nombre):
        if nombre == "_real":
            raise AttributeError(nombre)
        return getattr(self._real, nombre)


def _utf16(texto: str) -> int:
    return len(texto.encode("utf-16-le")) // 2


def _partes(msg) -> list[tuple[str, tuple]]:
    """[(texto, entidades)] de la encuesta, la lista o el lugar. Vacío si no hay."""
    # isinstance y no «si tiene algo»: solo el objeto de verdad trae estos campos.
    encuesta = getattr(msg, "poll", None)
    if isinstance(encuesta, Poll):
        return [(encuesta.question, encuesta.question_entities),
                (encuesta.description, encuesta.description_entities),
                *((o.text, o.text_entities) for o in encuesta.options),
                (encuesta.explanation, encuesta.explanation_entities)]
    lista = getattr(msg, "checklist", None)
    if isinstance(lista, Checklist):
        return [(lista.title, lista.title_entities), *((x.text, x.text_entities) for x in lista.tasks)]
    lugar = getattr(msg, "venue", None)
    if isinstance(lugar, Venue):
        return [(lugar.title, ()), (lugar.address, ())]
    return []


def _sin_marcar(texto: str, marcadas: list[MessageEntity]) -> list[MessageEntity]:
    """Los enlaces y menciones escritos a pelo que Telegram no ha marcado."""
    ocupado = [(e.offset, e.offset + e.length) for e in marcadas if e.type in _DE_ENLACE]
    nuevas: list[MessageEntity] = []
    for tipo, patron in ((MessageEntity.URL, _URL_RE), (MessageEntity.MENTION, _MENCION_RE)):
        for m in patron.finditer(texto):
            ini, largo = _utf16(texto[:m.start()]), _utf16(m.group())
            if any(ini < fin and desde < ini + largo for desde, fin in ocupado):
                continue
            ocupado.append((ini, ini + largo))
            nuevas.append(MessageEntity(tipo, ini, largo))
    return nuevas


def leer(msg) -> tuple[str, tuple[MessageEntity, ...]] | None:
    """(texto, entidades) de la encuesta, la lista o el lugar; None si no hay nada que leer."""
    texto, ents = "", []
    for trozo, suyas in _partes(msg):
        if not trozo:
            continue
        if texto:
            texto += "\n"
        ents += MessageEntity.shift_entities(_utf16(texto), list(suyas or ()))
        texto += trozo
    if not texto.strip():
        return None
    ents += _sin_marcar(texto, ents)
    # «@admin» no es mencionar a alguien de fuera.
    ents = [e for e in ents if not (e.type == MessageEntity.MENTION and _ADMIN_RE.fullmatch(
        trozo_entidad(texto, e.offset, e.length) or ""))]
    lugar = getattr(msg, "venue", None)
    if (isinstance(lugar, Venue) and (lugar.google_place_id or lugar.foursquare_id)
            and not any(e.type in _DE_ENLACE for e in ents)):
        # Un sitio del mapa: el nombre y la dirección los pone el mapa, en el alfabeto del
        # país, y no dicen nada de quien lo comparte.
        return None
    return texto, tuple(ents)


def _igualar(url: str) -> str:
    u = re.sub(r"^[a-z]+://", "", url.strip().lower()).removeprefix("www.")
    return u.rstrip("/")


def url_de_vista_previa(msg) -> str | None:
    """La dirección de la vista previa, solo si no está ya entre los enlaces del mensaje."""
    opciones = getattr(msg, "link_preview_options", None)
    if not isinstance(opciones, LinkPreviewOptions) or not opciones.url or opciones.is_disabled:
        return None
    texto = msg.text or msg.caption or ""
    for e in tuple(msg.entities or ()) + tuple(msg.caption_entities or ()):
        escrita = e.url if e.type == MessageEntity.TEXT_LINK else (
            trozo_entidad(texto, e.offset, e.length) if e.type == MessageEntity.URL else None)
        if escrita and _igualar(escrita) == _igualar(opciones.url):
            return None
    return opciones.url


def completar(msg):
    """`(mensaje para los detectores, ¿el texto sale de una encuesta, lista o lugar?)`.

    Sin nada que añadir devuelve el mismo mensaje.
    """
    if not (msg.text or msg.caption):
        leido = leer(msg)
        return (MensajeConTextoDeHistoria(msg, *leido), True) if leido else (msg, False)
    url = url_de_vista_previa(msg)
    return (MensajeConVistaPrevia(msg, url), False) if url else (msg, False)
