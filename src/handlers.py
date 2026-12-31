"""Handlers PTB v21: mensajes, joins, reacciones, my_chat_member."""
from __future__ import annotations

from . import fechas
import asyncio
import dataclasses
import hashlib
from types import SimpleNamespace
import html as _h
import logging
import re
import time
from collections import deque

import aiohttp
from telegram import (
    ChatInviteLink,
    ChatMemberUpdated,
    MessageEntity,
    Update,
)
from telegram.constants import ChatMemberStatus, ChatType
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from . import borrado_diferido
from . import bots_invitados
from . import temas
from . import antiraid
from . import channel_reader
from . import cuenta_robada, equipo
from . import contenido_extra
from . import desofuscar
from . import destinos
from . import orden
from . import link_reader
from . import llm_veto
from . import mensaje_borrado
from . import admin_report, autoaprendizaje, enlaces, errata_mencion, gentle_warning, greetings, learning, notify_prefs, quips, rule_explain, story_reader, trust as _trust, user_signals, verification
from .config import Config
from .db import DB
from .detectors import Hit, trozo_entidad
from .i18n import t
from .detectors import cas as cas_det
from .detectors import external_mention as ext_det
from .detectors import first_msg_media as media_det
from .detectors import story_share as story_det
from .detectors import forward_first_msg as fwd_det
from .detectors import inline_buttons as buttons_det
from .detectors import commercial_ad as comad_det
from .detectors import investment_scam as invscam_det
from .detectors import contact_spam as contact_det
from .detectors import cross_post as crosspost_det
from .detectors import oleada as oleada_det
from .detectors import calentamiento as calentamiento_det
from .detectors import external_reply as extreply_det
from .detectors import photos_batch as photos_batch_det
from .detectors import bio_spam as bio_spam_det
from .detectors import perfil_anuncio as perfil_anuncio_det
from .detectors import personal_channel as personal_channel_det
from .detectors import dormant_bot_mention as dormant_bot_det
from .detectors import emoji_only as emoji_only_det
from .detectors import jfm_delta as jfm_det
from .detectors import link_target as link_target_det
from .detectors import offplatform_contact as offplat_det
from .detectors import lols_bot as lols_det
from .detectors import premium_new_link as premium_det
from .detectors import reaction_farming as react_det
from .detectors import tg_deeplink as tgdeep_det
from .detectors import unicode_script as script_det
from .detectors import url_blocklist as url_det
from .detectors import web_spam as web_spam_det
from .federation import ban_en_un_grupo, federate_ban, no_era_spam, retirar_reacciones, unfederate_ban
from .notifier import Notifier
from .scoring import Decision, decide

log = logging.getLogger(__name__)

# Con money_guard='soft' un hit de dinero/trabajo solo sobrevive si es MUY claro.
# El umbral de los detectores es 60; aquí exigimos bastante más para que solo caigan
# los casos evidentes y los borderline (trabajo/dinero legítimo dudoso) pasen.
_LOLS_CACHE_MAX = 5000
# Cuánto vale lo que CAS dijo de alguien para SUMARLO a su perfil (`perfil_anuncio`):
# la semana que se vigila a un recién llegado. El repaso lo refresca en cada vuelta.
CAS_SUMA_S = 7 * 24 * 3600
_LOLS_CACHE_TTL = 3600  # segundos; el mismo plazo que se comprueba al leerla

_MONEY_SOFT_MIN_SCORE = 100


def _chat_allowed_scripts(db: DB, chat_id: int, cfg) -> list[str]:
    """Alfabetos permitidos en este chat, cayendo a ALLOWED_SCRIPTS del .env.

    `chat_settings.allowed_scripts` guarda un CSV ('latin,cyrillic') y su NULL
    significa «no se ha decidido aquí» → manda el .env. Esa herencia es lo que
    permite que una instalación que ya permitía cirílico no empiece a marcar a sus
    usuarios al actualizar.

    Ante cualquier problema de lectura se cae al .env: quedarse sin lista sería
    peor que usar la global, porque una lista vacía marca CUALQUIER alfabeto.
    """
    return verification.allowed_scripts_de(db, chat_id, cfg)


def _chat_money_guard(db: DB, chat_id: int) -> str:
    """Modo money_guard del chat: 'normal' | 'soft' | 'off'. A prueba de fallos."""
    try:
        s = db.get_chat_settings(chat_id)
        return (s["money_guard"] if s is not None else None) or "normal"
    except Exception:  # noqa: BLE001 — chat sin settings, columna vieja, BD ocupada
        return "normal"


def _apply_money_guard(hit: Hit, mode: str) -> Hit:
    """Modula un hit de commercial_ad/investment_scam según el ajuste del chat.

    'normal' lo deja igual; 'off' lo anula; 'soft' solo lo conserva si el score es
    muy alto (caso claro), dejando pasar los borderline. Nunca sube la agresividad.
    """
    if not hit or mode == "normal":
        return hit
    if mode == "off":
        return Hit.none()
    if mode == "soft" and hit.score < _MONEY_SOFT_MIN_SCORE:
        return Hit.none()
    return hit


def permisos_perdidos(old, new) -> list[str]:
    """Qué podía hacer el bot y ya no, sin haber salido del grupo.

    Se compara ANTES contra DESPUÉS en vez de mirar solo el estado nuevo, porque lo
    que hay que avisar es el CAMBIO: un bot que nunca fue admin en un grupo no debe
    generar un aviso cada vez que alguien toca cualquier otra cosa del chat.
    """
    dentro = ("member", "restricted", "administrator", "creator", "owner")
    if new is None or getattr(new, "status", None) not in dentro:
        return []                      # ya no está dentro: de eso avisa el otro aviso
    if old is None or getattr(old, "status", None) not in dentro:
        return []                      # acaba de entrar, no ha perdido nada
    perdidos: list[str] = []
    era_admin = getattr(old, "status", None) in ("administrator", "creator", "owner")
    es_admin = getattr(new, "status", None) in ("administrator", "creator", "owner")
    if era_admin and not es_admin:
        return ["admin"]               # lo engloba todo, no hace falta detallar más
    if _can_delete(old) and not _can_delete(new):
        perdidos.append("borrar")
    if _can_restrict(old) and not _can_restrict(new):
        perdidos.append("restringir")
    return perdidos


async def _avisar_si_le_recortan(context, db: DB, cfg: Config, chat, old, new, actor) -> None:
    perdidos = permisos_perdidos(old, new)
    if not perdidos:
        return
    log.warning("permisos recortados en chat=%s (%s): %s", chat.id, chat.title, perdidos)
    if not cfg.admin_notify_chat_id or not notify_prefs.effective(db, "bot_demoted", cfg):
        return
    actor_label = "?"
    if actor is not None:
        actor_label = f"@{actor.username}" if actor.username else (actor.first_name or str(actor.id))
    from telegram import InlineKeyboardMarkup
    try:
        await context.bot.send_message(
            chat_id=cfg.admin_notify_chat_id,
            text=t("hdl.bot_demoted",
                   chat=_h.escape(str(chat.title or chat.id)),
                   actor=_h.escape(str(actor_label)),
                   perdidos=" · ".join(t(f"hdl.bot_demoted.{p}") for p in perdidos)),
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[notify_prefs.mute_button("bot_demoted")]]),
            disable_notification=notify_prefs.sin_sonido(db, importante=True),
        )
    except TelegramError as exc:
        log.warning("aviso de permisos recortados fallo: %s", exc)


# Reglas de severidad máxima: ni el trust las degrada ni el modo suave las ablanda.
#
# `link_target_spam` entra aquí porque no es una heurística sobre el mensaje: es lo
# que el chat enlazado dice de sí mismo. Justo el caso que el trust dejaba escapar
# (cuenta veterana, probablemente robada, publicando un canal de packs): con el
# atajo por trust alto el enlace se quedaba en el grupo. `adult_link`, por lo
# mismo con una web: el anuncio porno de una cuenta de 2025 con trust 64 (Elxufas,
# 20-oct-2026) se quedó tres veces en el grupo.
# Cada cuánto se repite el aviso de «algo raro de alguien de confianza» para la
# misma persona, regla y chat. Ver `_send_trust_notice`.
_AVISO_TRUST_CADA_S = 30 * 60
_CLAVE_AVISO_TRUST = "_aviso_trust_visto"

HARD_RULES_BAN = frozenset({
    "cas_match", "lols_match", "federation_known_ban", "reaction_farming",
    "link_target_spam", "adult_link", "via_bot_referral",
})


def _modo_suave(db: DB, chat_id: int, cfg) -> bool:
    """¿Este chat silencia en vez de expulsar? NULL en la columna = hereda el .env."""
    try:
        s = db.get_chat_settings(chat_id)
        v = s["soft_ban"] if s is not None else None
    except Exception:  # noqa: BLE001 — chat sin settings, columna vieja, BD ocupada
        return bool(getattr(cfg, "soft_ban", False))
    if v is None:
        return bool(getattr(cfg, "soft_ban", False))
    return bool(v)


def _enlace_al_mensaje(msg, message_id: int | None = None) -> str | None:
    """Permalink al mensaje. Ver `enlaces.al_mensaje` para las tres formas.

    `message_id` aparte para cuando el aviso habla de OTRO mensaje (el reportado),
    no del que lo provocó.
    """
    return enlaces.al_mensaje(getattr(msg, "chat", None),
                              message_id or getattr(msg, "message_id", None))


async def _reenviar_si_no_se_cita(context, db: DB, cfg: Config, msg) -> bool:
    """Un sticker, una foto o un audio no caben en la cita de un aviso: se reenvía el mensaje
    encima (pedido del admin, L86). True si se ha reenviado. Nunca lanza `TelegramError`."""
    if (msg.text or msg.caption) and not getattr(msg, "effective_attachment", None):
        return False
    try:
        await equipo.reenviar(context.bot, db, cfg, msg.chat_id, msg.message_id,
                              disable_notification=notify_prefs.sin_sonido(db, importante=False))
        return True
    except TelegramError as exc:   # ya borrado, o protegido: el aviso sale igual
        log.info("aviso: no se pudo reenviar msg=%s de chat=%s: %s", msg.message_id, msg.chat_id, exc)
        return False


def _enlaces_tg_de(hits: list[Hit]) -> list[str]:
    """URLs t.me que ya han disparado un hit, para ir a mirar a dónde llevan.

    Se leen del payload de `external_mention_or_link` en vez de volver a recorrer
    el mensaje: así el destino solo se consulta cuando el enlace YA es sospechoso,
    y nunca por un t.me al propio grupo (que ese detector ya descarta).
    """
    urls: list[str] = []
    for hit in hits:
        for url in (hit.payload or {}).get("external_tg_links") or []:
            if url not in urls:
                urls.append(url)
    return urls


async def _mirar_canal_personal(client, sig, user, *, allowed_scripts) -> Hit:
    """El canal enlazado en el perfil, juzgado primero por el rótulo y, si hace
    falta, por lo que publica.

    En dos pasadas a propósito. La primera es gratis: el título ya viene con las
    señales del perfil, sin ninguna llamada de red. Solo cuando el título NO ha
    bastado para decidir se paga la lectura del canal, que es una llamada más
    contra Telegram en la ruta caliente del join.

    El motivo de existir de la segunda pasada: el título lo elige el spammer
    sabiendo que se ve, y esta red lo renombra en cuanto se le caza. Los posts
    son donde de verdad dice a qué se dedica. Caso medido: un título que sumaba
    85 de 100 puntos y se libraba por tener foto de perfil, con un primer post
    que era una confesión completa de blanqueo.
    """
    comun = dict(
        first_name=user.first_name, last_name=user.last_name, username=user.username,
        allowed_scripts=allowed_scripts,
        has_photo=sig.photo_count > 0, has_bio=bool(sig.bio), bio=sig.bio,
    )
    hit = personal_channel_det.check(sig.personal_channel_title, **comun)
    if hit:
        return hit

    texto = await channel_reader.leer(
        client, sig.personal_channel_entity, sig.personal_channel_id or 0)
    if not texto:
        return Hit.none()
    return personal_channel_det.check(
        sig.personal_channel_title, channel_text=texto, **comun)


def _sin_tumbar(fn, que: str):
    """Ejecuta un detector sin que su fallo aborte la moderación del mensaje.

    Lección de un caso real (10-ago-2026, Windows 11): `premium_new_link`
    arrastraba un `tuple + list` desde que python-telegram-bot pasó las
    entidades a tuplas. Vivía dentro de un `try/except` que lo tragaba con un
    `log.debug`, así que el detector llevaba meses muerto sin que se notara.
    Al sacarlo de ese `try` en una refactorización, el TypeError empezó a
    propagarse y **abortó `on_message` entero**: el mensaje —publicidad de
    servicios de hackeo— no pasó por NINGÚN detector y lo tuvo que borrar un
    admin a mano doce minutos después.

    Las dos mitades de la lección, y por eso esto es como es:
    - un detector que revienta no puede llevarse por delante a los otros
      veinte, así que se aísla y el mensaje se sigue evaluando;
    - pero se registra con **WARNING y traza**, nunca con `debug`. Tragarse
      el fallo en silencio es lo que dejó el detector roto tanto tiempo.
    """
    try:
        return fn()
    except Exception:  # noqa: BLE001
        log.warning("detector %s falló; se sigue sin él", que, exc_info=True)
        return Hit.none()


# Puntuación a partir de la cual una imagen que NO llega a acción merece que la
# mire una persona. Coincide con `mute_score` a propósito: es la franja que el bot
# ya considera «algo hay aquí» pero no lo bastante para actuar solo.
_OCR_DUDA_MIN = 40
_AVISO_OCR_CADA_S = 30 * 60
_CLAVE_AVISO_OCR = "_aviso_ocr_visto"


async def _avisar_imagen_dudosa(context, db: DB, cfg: Config, msg, user,
                                texto: str, puntos: int, motivo: str,
                                sin_leer: bool = False) -> None:
    """Aviso privado por una imagen que no llegó a acción pero deja dudas.

    Lo pidió el admin: «si el OCR no detecta texto pero tiene sospechas, que mande
    aviso por privado para revisar si es o no spam». Son los dos casos que el bot
    no puede resolver solo:

    - el texto del cartel puntúa en la franja gris (ni limpio ni suficiente);
    - no hay texto que leer, pero quien la manda es un desconocido con el perfil
      dudoso, y una imagen sin una sola letra en un primer mensaje es justo la
      forma de esquivar todos los detectores de contenido.

    **Solo avisa, nunca actúa**, y va únicamente por privado: un aviso público
    sobre alguien a quien el bot ha decidido no tocar haría más daño que la propia
    imagen. Los botones son los MISMOS del aviso de confianza (nada / avisar /
    banear), así que la decisión pasa por una máquina ya probada en vez de una
    nueva.
    """
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    if not notify_prefs.effective(db, "ocr_review", cfg):
        return
    admin_dm = cfg.admin_notify_chat_id
    if not admin_dm:
        return
    # Mismo freno que el aviso de confianza: quien manda varias imágenes seguidas
    # no puede convertir el privado en un buzón de repeticiones.
    cache = context.bot_data.setdefault(_CLAVE_AVISO_OCR, {})
    ahora = time.time()
    if ahora - cache.get((msg.chat_id, user.id), 0.0) < _AVISO_OCR_CADA_S:
        return
    cache[(msg.chat_id, user.id)] = ahora
    for k, visto in list(cache.items()):
        if ahora - visto > _AVISO_OCR_CADA_S * 4:
            del cache[k]

    _url_ocr = _enlace_al_mensaje(msg)
    info = t(
        "hdl.ocr_review_dm",
        enlace=t("hdl.enlace_al_msg", url=_url_ocr) if _url_ocr else "",
        uid=user.id,
        name=_h.escape((user.first_name or "user")[:40]),
        chat=_h.escape(str(msg.chat.title or msg.chat_id)),
        # Los puntos ya van dentro del motivo cuando vienen al caso: pasarlos
        # aparte dejaría un parámetro sin usar en la plantilla.
        motivo=_h.escape(motivo),
        # El texto sale de una imagen que elige el spammer: se escapa igual que
        # todo lo demás, o un cartel con «<b>» dejaría el HTML abierto y Telegram
        # rechazaría el aviso entero.
        texto=(_h.escape(texto[:500]) if texto
               else t("hdl.ocr_no_leida" if sin_leer else "hdl.ocr_sin_texto")),
    )
    base = f"{msg.chat_id}:{user.id}:{msg.message_id}"
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton(t("hdl.btn.tn_nothing"), callback_data=f"tnote:nada:{base}"),
        InlineKeyboardButton(t("hdl.btn.tn_warn"), callback_data=f"tnote:warn:{base}"),
        InlineKeyboardButton(t("hdl.btn.tn_ban"), callback_data=f"tnote:ban:{base}"),
    ], [notify_prefs.mute_button("ocr_review")]])
    await _reenviar_si_no_se_cita(context, db, cfg, msg)
    try:
        enviado = await equipo.enviar(
            context.bot, db, cfg, msg.chat_id, text=info, parse_mode="HTML",
            reply_markup=kb, disable_web_page_preview=True,
            disable_notification=notify_prefs.sin_sonido(db, importante=False))
        await mensaje_borrado.apuntar(context.bot, db, enviado, msg.chat_id, msg.message_id,
                                      _url_ocr, info, kb)
        log.info("OCR: aviso de imagen dudosa user=%s (%s, %d pts)", user.id, motivo, puntos)
    except TelegramError as exc:
        log.warning("OCR: no se pudo avisar de la imagen dudosa: %s", exc)


def _ocr_activo(db: DB, chat_id: int) -> bool:
    """¿Se leen las imágenes en este chat? Defecto: sí.

    Ante un ajuste ilegible se devuelve el defecto y no el lado restrictivo,
    porque aquí «restrictivo» sería dejar de mirar: el OCR no castiga a nadie por
    sí mismo, solo aporta texto a los detectores de siempre.
    """
    try:
        s = db.get_chat_settings(chat_id)
        return True if s is None else bool(s["ocr_enabled"])
    except Exception as exc:  # noqa: BLE001
        log.debug("ocr_enabled ilegible chat=%s: %s", chat_id, exc)
        return True


def _retraso_desde_la_entrada(seen_row, msg) -> float | None:
    """Segundos entre la entrada y ESTE mensaje, con la hora de Telegram en los dos lados.

    `join_ts` es la hora del evento (caso Yorscluni): la de este mensaje, igual.
    """
    if not seen_row or not seen_row["join_ts"] or not getattr(msg, "date", None):
        return None
    return max(0.0, msg.date.timestamp() - float(seen_row["join_ts"]))


# Lo que dio cada imagen, unos minutos: la misma foto la leen la regla y el perdón, y
# con la segunda lectura enderezada (L68) cada pasada puede costar un par de segundos.
_IMAGENES_LEIDAS: dict[tuple, tuple[float, list, bool]] = {}


def _recordar_lectura(clave: tuple, hits: list, mirada: bool = True) -> None:
    """`mirada=False`: se apunta para no repetir la lectura, pero no se llegó a leer."""
    ahora = time.time()
    if len(_IMAGENES_LEIDAS) > 200:
        for k, (ts, _h, _m) in list(_IMAGENES_LEIDAS.items()):
            if ahora - ts > 300:
                del _IMAGENES_LEIDAS[k]
    _IMAGENES_LEIDAS[clave] = (ahora, list(hits), mirada)


def _imagen_mirada(msg) -> bool:
    """¿Se ha leído de verdad la imagen de este mensaje? Que no saltara nada no lo prueba:
    sin OCR, con la descarga fallida o sin tiempo tampoco salta nada (L73, L79)."""
    ya = _IMAGENES_LEIDAS.get((msg.chat_id, msg.message_id))
    return ya is not None and ya[2]


def _juzgar_texto_de_imagen(db: DB, cfg: Config, msg, texto: str,
                            primero: bool = True, n_mensaje: int = 1) -> list[Hit]:
    """Los detectores de contenido sobre el texto que el OCR sacó de una imagen.

    `primero` = es uno de sus primeros mensajes. De quien vuelve tras meses callado
    (L74) no lo es: su imagen se juzga como se juzgaría ese texto escrito por él.
    `n_mensaje`: cuál de ellos, para que el motivo no diga «primer mensaje» del 2.º (L80).
    """
    # El texto va en un objeto con la misma forma que un mensaje, para que los
    # detectores no tengan que saber de dónde salió.
    leido = SimpleNamespace(text=texto, caption=None, entities=(), caption_entities=(),
                            reply_to_message=None, chat=msg.chat, chat_id=msg.chat_id,
                            message_id=msg.message_id)
    guard = _chat_money_guard(db, msg.chat_id)
    # Dentro de `modo_ocr` las listas suman la capa `config/blacklist/ocr/`, que
    # está vacía por defecto: el vocabulario es EL MISMO que el de un mensaje
    # escrito salvo que alguien añada ahí términos que solo valgan para carteles.
    from .wordlists import modo_ocr
    with modo_ocr():
        hits = [
            _sin_tumbar(lambda: _apply_money_guard(
                comad_det.check(leido, is_first_msg=primero, n_mensaje=n_mensaje), guard), "commercial_ad/ocr"),
            _sin_tumbar(lambda: _apply_money_guard(
                invscam_det.check(leido, is_first_msg=primero, n_mensaje=n_mensaje), guard), "investment_scam/ocr"),
            _sin_tumbar(lambda: url_det.check(leido, cfg.url_blocklist, is_first_msg=primero,
                                                   fichados=destinos.fichados(db)),
                        "url_blocklist/ocr"),
            _sin_tumbar(lambda: offplat_det.check(leido, is_first_msg=primero),
                        "offplatform_contact/ocr"),
        ]
    # Queda dicho de dónde salió el texto y qué ponía (L73): el aviso al admin lo
    # cuenta, y la auditoría guarda lo leído para poder medir después.
    return [dataclasses.replace(h, payload={**(h.payload or {}), "de_imagen": True,
                                            "texto_imagen": texto[:600]}) if h else h
            for h in hits]


# Letras seguras que hacen falta para decir que un sticker está escrito en chino. Medido el
# 23-dic-2026: el anuncio da 19; 98 stickers normales de los grupos, 2 como mucho (L84).
STICKER_MIN_LETRAS = 8


def _sticker_fijo(msg):
    """El sticker del mensaje si es una imagen fija; los animados y de vídeo no se leen."""
    if getattr(msg, "photo", None) or getattr(msg, "document", None):
        return None
    s = getattr(msg, "sticker", None)
    fijo = getattr(s, "is_animated", None) is False and getattr(s, "is_video", None) is False
    return s if fijo else None


def _sticker_en_otro_alfabeto(db: DB, cfg: Config, msg, texto: str, primero: bool,
                              n_mensaje: int) -> Hit | None:
    """Un anuncio en chino dibujado en un sticker vale lo mismo que escrito (L84)."""
    if script_det.script_distribution(texto).get("han", 0) < STICKER_MIN_LETRAS:
        return None
    hit = script_det.check(texto, is_first_msgs=primero,
                           allowed_scripts=_chat_allowed_scripts(db, msg.chat_id, cfg),
                           threshold=cfg.non_latin_ratio_threshold, n_mensaje=n_mensaje)
    if not hit:
        return None
    return dataclasses.replace(hit, payload={**(hit.payload or {}), "de_imagen": True,
                                             "texto_imagen": texto[:600]})


async def _leer_y_juzgar(db: DB, cfg: Config, msg, user, datos: bytes,
                         tope: float | None = None,
                         primero: bool = True, n_mensaje: int = 1) -> tuple[str, list[Hit], bool]:
    """Lee la imagen y pasa el texto por los detectores: `(texto, hits, agotada)`.

    `agotada` = Tesseract no acabó a tiempo y no hay hits: no se sabe qué pone.
    """
    from . import ocr, ocr_prueba
    es_sticker = bool(_sticker_fijo(msg))
    if es_sticker:
        chino, agotada = await ocr.leer_sticker(datos)
        hit = _sticker_en_otro_alfabeto(db, cfg, msg, chino, primero, n_mensaje)
        if hit or agotada:
            return chino, [hit] if hit else [], agotada
        datos = await ocr.aplanar(datos)
    texto, agotada = await ocr.leer_con_estado(datos, tope=tope)
    if texto:
        log.info("OCR: user=%s imagen con texto (%d caracteres)", user.id, len(texto))
    hits = _juzgar_texto_de_imagen(db, cfg, msg, texto, primero, n_mensaje) if texto else []
    # Si la primera no acabó, la segunda tampoco va a acabar: no se gasta otro tope
    # con el grupo esperando, se deja para el reintento.
    puntos = sum(h.score for h in hits if h)
    if puntos < cfg.ban_score and not agotada:
        # La foto de una pantalla, torcida o en modo oscuro (L68): se lee otra vez,
        # enderezada e invertida. También si la primera dio algo pero no llega a ban
        # (L74: la misma foto daba 90 tal cual y 120 enderezada, y entre una y otra
        # está que la cuenta pueda volver). Se queda con la que más suma: así nunca
        # se pierde un hit que ya salía.
        texto2, agotada = await ocr.leer_con_estado(datos, preparar=True, tope=tope)
        if texto2:
            hits2 = _juzgar_texto_de_imagen(db, cfg, msg, texto2, primero, n_mensaje)
            log.info("OCR: user=%s imagen enderezada con texto (%d caracteres)",
                     user.id, len(texto2))
            if sum(h.score for h in hits2 if h) > puntos or not texto:
                texto, hits = texto2, hits2
    agotada = agotada and not any(hits)
    if not es_sticker:
        ocr_prueba.guardar(msg.chat_id, msg.message_id, user.id, datos, texto, hits, agotada)
    return texto, hits, agotada


async def _reintentar_imagen_aparte(context, db: DB, cfg: Config, msg, user,
                                    datos: bytes, primero: bool = True,
                                    vuelta: dict | None = None, n_mensaje: int = 1) -> None:
    """La imagen que no dio tiempo a leer, otra vez y sin prisa (L73).

    Caso real (8-dic-2026, Windows 10): con la máquina saturada Tesseract agotó sus
    8 s dos veces, la lectura dio vacío, el bot lo tomó por «sin texto» y el timo del
    casino estuvo 2 h 30 min en el grupo. No haber podido leer no es haber leído
    nada: se reintenta aquí, fuera de la ruta del update, con un tope largo.

    Solo actúa por su cuenta en el caso más claro (ban o expulsión, sin confianza
    ninguna y sin ajustes que lo cambien); lo demás va al privado con los botones.
    Y si sigue sin poder leerla, lo dice: nunca se queda callado.
    """
    from . import ocr
    cerrojo = context.bot_data.setdefault("_ocr_reintento", asyncio.Lock())
    try:
        async with cerrojo:          # de una en una: la máquina ya va cargada
            texto, hits, agotada = await _leer_y_juzgar(
                db, cfg, msg, user, datos, tope=ocr.TIMEOUT_REINTENTO_S, primero=primero,
                n_mensaje=n_mensaje)
    except Exception as exc:  # noqa: BLE001 — una tarea de fondo no puede tumbar nada
        log.warning("OCR: fallo en el reintento user=%s: %s", user.id, exc, exc_info=True)
        return
    reales = [h for h in hits if h]
    puntos = sum(h.score for h in reales)
    try:
        trust = db.user_trust_score(msg.chat_id, user.id)
    except Exception as exc:  # noqa: BLE001
        log.debug("OCR: sin trust para %s: %s", user.id, exc)
        trust = cfg.mute_score          # sin saberlo, del lado de no actuar
    if agotada:
        log.warning("OCR: user=%s chat=%s msg=%s la imagen sigue SIN LEER tras el reintento",
                    user.id, msg.chat_id, msg.message_id)
        if trust < cfg.mute_score:
            await _avisar_imagen_dudosa(context, db, cfg, msg, user, "", 0,
                                        t("hdl.ocr_duda_no_leida"), sin_leer=True)
        return
    _recordar_lectura((msg.chat_id, msg.message_id), hits if texto else [])
    log.info("OCR: user=%s reintento leído (%d caracteres)%s", user.id, len(texto),
             (": dispara " + ", ".join(f"{h.rule}({h.score})" for h in reales)) if reales else "")
    if puntos < cfg.mute_score:
        return
    # Mientras tanto pudo caer por otra regla, o banearla un admin.
    if db.is_banned(user.id) or db.hubo_accion_en(msg.chat_id, msg.message_id):
        return
    decision = decide(reales, cfg.ban_score, cfg.kick_score, cfg.mute_score,
                      cfg.first_msg_attack_action, is_first_msg_attack=False)
    # El veterano que vuelve tras meses callado, igual que en la ruta (L74).
    if (decision.action == "ban" and vuelta is not None and await _robada_por_imagen(
            context, db, cfg, msg, user, reales, cfg.ban_score, vuelta)):
        return
    if (decision.action in ("ban", "kick") and trust < cfg.mute_score
            and not _modo_suave(db, msg.chat_id, cfg) and not llm_veto.activo(cfg)):
        log.info("OCR: user=%s acción %s tras el reintento (reglas=%s)",
                 user.id, decision.action, [h.rule for h in reales])
        await _apply_action(
            context, db, cfg, chat_id=msg.chat_id, chat_title=msg.chat.title,
            user_id=user.id, username=user.username, message_id=msg.message_id,
            decision=decision, original_text="", first_name=user.first_name,
        )
        return
    await _avisar_imagen_dudosa(context, db, cfg, msg, user, texto, puntos,
                                t("hdl.ocr_duda_tarde", puntos=puntos))


async def _robada_por_imagen(context, db: DB, cfg: Config, msg, user, real: list[Hit],
                             ban_score: int, vuelta: dict) -> bool:
    """El veterano que vuelve tras meses callado con una imagen de ban: cuenta robada (L74).

    Caso real (9-dic-2026, Windows 10): una cuenta con 58 mensajes antiguos y confianza
    90 publicó la foto del timo del casino. Leída, daba para ban, pero la confianza la
    protegía: y la confianza es justo lo que le han robado. Decisión del admin: se
    trata como la cuenta robada que aparece con la bio de spam (ban en todos los
    grupos, aviso en el grupo y privado con «Bien baneada / Desbanear»).

    `vuelta` es lo que había antes de volver (`cuenta_robada.vuelta`): la foto puede
    no ser el primer mensaje de la vuelta, si antes saludó.

    True si la ha tratado. False = sigue la ruta normal (y con confianza, eso es un
    aviso al admin): la imagen sola no llega a ban, no es un veterano, es admin, o no
    se sabe cuánto llevaba callada. Sin saberlo no se banea a un veterano.
    """
    de_imagen = [h for h in real if (h.payload or {}).get("de_imagen")]
    puntos = sum(h.score for h in de_imagen)
    escritos = int(vuelta["escritos"])
    if puntos < ban_score or not cuenta_robada.es_veterano(db, user.id, sin_contar=escritos):
        return False
    if await _is_admin_of_chat(context, msg.chat_id, user.id):
        return False
    reporter_ = context.bot_data.get("reporter")
    client = reporter_.get_client() if reporter_ else None
    try:
        ultimo = await asyncio.wait_for(cuenta_robada.ultimo_antes_de(
            client, db, msg.chat_id, user.id, vuelta["msg_id"], vuelta["previo_ts"]), 15.0)
    except Exception as exc:  # noqa: BLE001 — incluye el TimeoutError del tope
        log.debug("cuenta robada por imagen: sin historial de %s: %s", user.id, exc)
        ultimo = None
    if ultimo is None or time.time() - ultimo < cuenta_robada.SILENCIO_MIN_S:
        log.info("cuenta robada por imagen: user=%s NO se trata como robada (%s)", user.id,
                 "no se sabe cuánto llevaba callada" if ultimo is None else "escribía hace poco")
        return False
    texto = next(((h.payload or {}).get("texto_imagen") for h in de_imagen), "") or ""
    motivo = (rule_explain.explain("+".join(h.rule for h in de_imagen),
                                   {h.rule: h.payload for h in de_imagen})
              or " | ".join(h.reason for h in de_imagen))
    msgs, _warns = db.historial(user.id)
    log.info("cuenta robada por imagen: user=%s chat=%s msg=%s %d puntos, callada desde %s",
             user.id, msg.chat_id, msg.message_id, puntos, fechas.dia(ultimo) if ultimo else "?")
    # La copia al privado va ANTES del ban: su limpieza se lleva el mensaje (L55).
    if cfg.admin_notify_chat_id and not cfg.shadow:
        try:
            await equipo.reenviar(
                context.bot, db, cfg, msg.chat_id, msg.message_id,
                disable_notification=notify_prefs.sin_sonido(db, importante=False),
            )
        except TelegramError as exc:
            log.warning("cuenta robada por imagen: copia al aviso fallo chat=%s msg=%s: %s",
                        msg.chat_id, msg.message_id, exc)
    await cuenta_robada.expulsar(
        context, db, cfg,
        {"chat_id": msg.chat_id, "title": msg.chat.title,
         "username": getattr(msg.chat, "username", None)},
        user, texto, motivo, puntos, max(0, msgs - escritos), ultimo,
        via="imagen", message_id=msg.message_id,
    )
    if not cfg.shadow:
        try:        # por si la limpieza del ban no lo tenía apuntado
            await context.bot.delete_message(chat_id=msg.chat_id, message_id=msg.message_id)
        except TelegramError as exc:
            log.debug("cuenta robada por imagen: el mensaje ya no estaba: %s", exc)
    return True


async def _hits_de_la_imagen(context, db: DB, cfg: Config, msg, user,
                             avisar: bool = True,
                             diferido: list | None = None,
                             primero: bool = True,
                             vuelta: dict | None = None,
                             n_mensaje: int = 1) -> list[Hit]:
    """Pasa el texto que el OCR saca de la imagen por los detectores de contenido.

    Devuelve los hits tal cual, sin inventar ninguna regla propia: si el cartel
    dice lo que dice un anuncio, lo caza `commercial_ad` con sus umbrales de
    siempre. Así el OCR no puede banear por su cuenta ni desviarse del resto.

    Con `diferido`, el aviso de imagen dudosa NO se manda: se deja ahí para que
    quien llama lo suelte cuando sepa la decisión final. Ver `_soltar_aviso_imagen`.
    """
    from . import ocr
    if not ocr.disponible() or not _ocr_activo(db, msg.chat_id):
        return []
    clave = (msg.chat_id, msg.message_id)
    ya = _IMAGENES_LEIDAS.get(clave)
    if ya is not None and time.time() - ya[0] < 300:
        return list(ya[1])
    sticker = _sticker_fijo(msg)
    foto = msg.photo[-1] if msg.photo else (msg.document or sticker)
    if foto is None:
        return []
    # Un `document` puede ser CUALQUIER cosa: un ZIP, un PDF, un instalador. Se
    # mira el tipo declarado antes de bajar nada; Tesseract no va a leer un ZIP.
    if not msg.photo and not sticker and not (getattr(foto, "mime_type", None) or "").startswith("image/"):
        return []
    # Y el tamaño ANTES de descargar, no después. `ocr.leer` descarta lo que pasa
    # de MAX_BYTES, pero para entonces ya se han bajado: la Bot API deja hasta
    # 20 MB por fichero y PTB procesa los updates de UNO EN UNO, así que bajar un
    # adjunto que se va a tirar son segundos sin moderar el grupo.
    tam = getattr(foto, "file_size", None)
    if tam is not None and tam > ocr.MAX_BYTES:
        log.debug("OCR: imagen de %d bytes, por encima del tope; no se descarga", tam)
        return []
    try:
        fichero = await asyncio.wait_for(context.bot.get_file(foto.file_id), 10.0)
        datos = bytes(await asyncio.wait_for(fichero.download_as_bytearray(), 15.0))
    except Exception as exc:  # noqa: BLE001 — incluye el TimeoutError del tope
        log.debug("OCR: no se pudo descargar la imagen: %s", exc)
        return []
    texto, hits, agotada = await _leer_y_juzgar(db, cfg, msg, user, datos, primero=primero,
                                                n_mensaje=n_mensaje)
    if agotada:
        # No se sabe qué pone (L73). No se recuerda como leída, ni se avisa de «imagen
        # sin letras»: se reintenta aparte, y ese reintento decide o avisa.
        log.warning("OCR: user=%s chat=%s msg=%s imagen sin leer, se reintenta aparte",
                    user.id, msg.chat_id, msg.message_id)
        # Apuntada sin hits: el perdón de este mismo mensaje no la vuelve a leer ni
        # lanza un segundo reintento. El reintento escribe encima lo que lea.
        _recordar_lectura(clave, [], mirada=False)
        context.application.create_task(
            _reintentar_imagen_aparte(context, db, cfg, msg, user, datos, primero, vuelta,
                                      n_mensaje=n_mensaje),
            update=None)
        return []
    _recordar_lectura(clave, hits if texto else [])
    if not texto:
        return []
    reales = [h for h in hits if h]
    if reales:
        log.info("OCR: user=%s la imagen dispara %s", user.id,
                 ", ".join(f"{h.rule}({h.score})" for h in reales))
    # Si con esto ya se va a actuar, no hay nada que consultar: el aviso es para
    # lo que el bot NO puede resolver solo.
    puntos = sum(h.score for h in reales)
    # Un sticker con letras es lo normal: por él solo no se avisa.
    if avisar and not sticker and puntos < cfg.mute_score:
        motivo = _duda_de_la_imagen(db, cfg, msg, user, texto, puntos)
        if motivo and diferido is not None:
            diferido.append((texto, puntos, motivo))
        elif motivo:
            await _avisar_imagen_dudosa(context, db, cfg, msg, user, texto, puntos, motivo)
    return hits


async def _soltar_aviso_imagen(context, db: DB, cfg: Config, msg, user,
                               diferido: list) -> None:
    """Manda el aviso de imagen dudosa que quedó en espera, si lo hay.

    Se llama SOLO por los caminos en que el bot no hace nada con el mensaje. Caso
    real (3-oct-2026, Windows 10): «Joka» mandó una captura de un sorteo cripto
    falso; el aviso salió en cuanto el OCR terminó («No he hecho nada: no llega
    para actuar solo») y medio segundo después las señales de forma lo banearon.
    El admin leyó «no he hecho nada» de alguien ya baneado y creyó que se había
    colado. Un aviso que contradice lo que pasó es peor que no mandarlo.
    """
    while diferido:
        texto, puntos, motivo = diferido.pop(0)
        await _avisar_imagen_dudosa(context, db, cfg, msg, user, texto, puntos, motivo)


def _duda_de_la_imagen(db: DB, cfg: Config, msg, user, texto: str, puntos: int) -> str:
    """Por qué esta imagen merece que la mire una persona, o cadena vacía.

    Se exige un motivo CONCRETO y se devuelve escrito: un aviso que no dice qué
    lo ha provocado acaba ignorándose, y en este proyecto eso es peor que no
    tenerlo.
    """
    if puntos >= _OCR_DUDA_MIN:
        return t("hdl.ocr_duda_franja", puntos=puntos)
    # Sin texto que leer no hay contenido que juzgar, así que la duda solo puede
    # venir de QUIÉN la manda. Se usa el trust, que ya pondera mensajes,
    # antigüedad y si el bot presenció la entrada.
    try:
        trust = db.user_trust_score(msg.chat_id, user.id)
    except Exception as exc:  # noqa: BLE001
        log.debug("OCR: sin trust para %s: %s", user.id, exc)
        return ""
    if trust >= cfg.mute_score:
        return ""            # alguien asentado mandando una foto no es noticia
    if not texto:
        return t("hdl.ocr_duda_sin_texto", trust=trust)
    return t("hdl.ocr_duda_poco_texto", trust=trust)


# Reglas que NO miran lo que DICE el mensaje, solo su forma o su circunstancia:
# que sea un reenvío, que lleve una foto, que se escribiera a los pocos segundos
# de entrar. Ninguna es prueba de spam por sí misma: su valor está en sumarse a
# una señal de contenido, que es como han cazado todos los casos reales.
# ⚠️ Los `jfm_*` (escribir a los pocos segundos de entrar) estuvieron aquí y se
# sacaron el mismo día: `jfm_too_fast` ha expulsado a 2 personas como regla única
# y **las 2 eran spam real** (PopcornTV con enlace, 1xbet), o sea 2 aciertos de 2.
# Con ellos dentro, el perdón habría dejado pasar los dos. Antes de meter una regla
# aquí hay que mirar qué ha cazado, no solo si «parece» estructural.
_REGLAS_DE_FORMA = frozenset({
    "forward_first_msg", "first_msg_media",
})

# Un enlace o una mención en el primer mensaje son CONTENIDO, no forma. Segunda red
# por si ningún detector conoce ese dominio: `astrurl.io` no estaba en ninguna lista
# y por eso aquel spam llegó a la decisión con una sola regla de forma disparada.
_ENLACE_O_MENCION = re.compile(r"(?:https?://|www\.|\bt\.me/|@[A-Za-z0-9_]{4,})", re.I)

# Cuánto texto propio hace falta para tomarlo por comunicación de verdad y no por
# el «mira esto 👇» que acompaña a un cartel publicitario.
_TEXTO_PROPIO_MIN_CHARS = 40
_TEXTO_PROPIO_MIN_PALABRAS = 6


def _texto_propio_sustantivo(msg_txt) -> str:
    """El texto que ESCRIBIÓ la persona, si da para juzgarlo. Si no, cadena vacía."""
    txt = ((getattr(msg_txt, "text", None) or getattr(msg_txt, "caption", None)) or "").strip()
    if len(txt) < _TEXTO_PROPIO_MIN_CHARS or len(txt.split()) < _TEXTO_PROPIO_MIN_PALABRAS:
        return ""
    return txt


def _forward_de_fuera(real: list[Hit]) -> bool:
    """¿El reenvío viene de un canal, un chat o un bot?

    Ese sí es el patrón fuerte del detector, y el único que ha acertado en el
    histórico (7 de 7). No se perdona por mucho que el texto esté limpio: el
    caption lo escribe el spammer y le sale gratis.
    """
    return any(
        h.rule == "forward_first_msg"
        and (h.payload or {}).get("origin_type") in ("channel", "chat", "bot")
        for h in real
    )


def _solo_prisa_sin_contenido(msg, real: list[Hit]) -> bool:
    """¿Lo único que hay es haber escrito pronto, y el mensaje no trae NADA más?

    Nada más es: ni enlace ni mención (en el texto o en sus entidades), ni
    reenvío, ni adjunto, ni botones. Los dos aciertos de `jfm_too_fast` como regla
    única llevaban contenido (el de PopcornTV, un enlace a astrurl.io): eso sigue
    cayendo aunque el perfil sea antiguo.
    """
    if not real or any(not h.rule.startswith("jfm_") for h in real):
        return False
    txt = (getattr(msg, "text", None) or getattr(msg, "caption", None) or "")
    if _ENLACE_O_MENCION.search(txt):
        return False
    # tuple() a los dos lados: un `tuple + list` ya tumbó un detector aquí.
    for e in tuple(getattr(msg, "entities", None) or ()) + tuple(getattr(msg, "caption_entities", None) or ()):
        if getattr(e, "type", None) in ("url", "text_link", "mention", "text_mention"):
            return False
    if getattr(msg, "forward_origin", None) or getattr(msg, "reply_markup", None):
        return False
    adjunto = any(getattr(msg, a, None) for a in (
        "photo", "video", "animation", "sticker", "voice", "audio",
        "document", "video_note", "contact", "story"))
    return not adjunto


def _solo_adjunto_de_perfil_normal(msg, msg_txt, real: list[Hit]) -> bool:
    """¿Lo único que hay es un adjunto en el primer mensaje, de un perfil que NO es sospechoso?

    `first_msg_media` nació para «adjunto + cuenta sospechosa» (120-140, ban), pero
    sin la sospecha ya suma 70-90 y eso pasa del umbral de expulsión. Medido el
    13-nov-2026 sobre todo `moderation_log`: como regla única y con el perfil normal
    expulsó 3 veces y **las 3 eran gente legítima** (una foto, un vídeo y un sticker;
    el último, una cuenta de 2013 con foto y @ que llevaba 44 días en el grupo). Con
    el perfil sospechoso, 4 de sus 5 bans siguen en pie. «Sospechoso» aquí es
    `verification.sospecha_para_adjunto`: no tener @ ni foto no cuenta (L67).

    Sigue cayendo como siempre: el adjunto con enlace, mención, botones, reenvío o
    mandado vía bot, y toda combinación con otra regla (la prisa incluida, salvo la
    foto leída y limpia de `_foto_con_prisa`). `is_suspicious` tiene que ser False de
    verdad: un hit sin ese dato no se perdona.
    """
    if len(real) != 1 or real[0].rule != "first_msg_media":
        return False
    if (real[0].payload or {}).get("is_suspicious") is not False:
        return False
    if any(getattr(msg, a, None) for a in ("forward_origin", "reply_markup", "via_bot")):
        return False
    txt = (getattr(msg_txt, "text", None) or getattr(msg_txt, "caption", None) or "")
    if _ENLACE_O_MENCION.search(txt):
        return False
    # tuple() a los dos lados: un `tuple + list` ya tumbó un detector aquí.
    for e in tuple(getattr(msg, "entities", None) or ()) + tuple(getattr(msg, "caption_entities", None) or ()):
        if getattr(e, "type", None) in ("url", "text_link", "mention", "text_mention"):
            return False
    return True


def _foto_con_prisa(real: list[Hit]) -> bool:
    """¿Han saltado justo estas dos: el adjunto y haber escrito entre 5 y 30 s tras entrar?

    Caso real (17-dic-2026, Windows 11): «enchantment» entró, pulsó el botón de
    verificación a los 3 s y a los 9 s mandó la portada de una noticia sobre Windows 11.
    90 + 30 = 120: baneado en los cuatro grupos, con el perfil normal y la imagen leída
    sin nada malo. Medido en todo `moderation_log`: esta pareja con el perfil normal ha
    saltado 3 veces. Las otras dos (el sorteo cripto de Joka y el bono del casino) hoy
    caen por lo que dice la foto, así que la prisa no aporta ningún acierto.

    `jfm_too_fast` (menos de 5 s) y `jfm_cron` no entran: ver `_REGLAS_DE_FORMA`.
    """
    return len(real) == 2 and {h.rule for h in real} == {"first_msg_media", "jfm_fast"}


async def _perdon_por_contenido_limpio(
    context, db: DB, cfg: Config, msg, msg_txt, user, real: list[Hit],
) -> str:
    """Motivo por el que NO castigar, o cadena vacía si el castigo se mantiene.

    Dos señales de pura forma se suman hasta el umbral de ban sin que nadie haya
    mirado lo que dice el mensaje. Caso real que lo destapó (7-sep-2026, Windows
    11): «Kleo» reenvió un mensaje SUYO con una captura y 165 caracteres
    preguntando si la licencia que acababa de comprar era retail; sumó
    `forward_first_msg` (80) + `first_msg_media` (70) = 150 y acabó **baneado en
    los cuatro grupos y reportado a Telegram**, con `is_suspicious: false` en el
    propio payload y sin una sola regla de contenido disparada. Una pregunta sobre
    licencias de Windows, en un grupo de Windows.

    Medido sobre los 15 casos del histórico: **todos** los bans acertados llevaban
    además una señal de contenido (`commercial_ad`, `non_allowed_script`,
    `external_mention_or_link`, `inline_buttons_from_user`) o un perfil marcado
    como sospechoso. El de Kleo es el único sin ninguna de las dos, así que este
    perdón no habría cambiado ni uno de los aciertos.

    Se exige que se cumpla TODO:
      - ninguna regla de contenido ni de perfil entre las disparadas;
      - el reenvío, si lo hay, no viene de canal/chat/bot;
      - la persona escribió texto propio suficiente para juzgarla, sin enlaces ni
        menciones, y no disparó nada;
      - si además hay imagen, lo que el OCR saca de ella tampoco dispara nada. Esto
        último es lo que cierra el hueco de «caption inocente + cartel de spam»: se
        paga la lectura solo aquí, que es donde puede cambiar el veredicto.

    Segunda puerta, sin exigir texto propio: `_solo_adjunto_de_perfil_normal`. Lo de
    la imagen vale igual para las dos.

    Tercera, la foto mandada con prisa (`_foto_con_prisa`, decisión del admin, L79): pasa
    por la segunda y además exige que la imagen se haya leído. Un sticker, un vídeo o una
    foto que no se pudo mirar siguen siendo ban con esa prisa.
    """
    con_prisa = _foto_con_prisa(real)
    if con_prisa:
        real = [h for h in real if h.rule == "first_msg_media"]
    if any(h.rule not in _REGLAS_DE_FORMA for h in real):
        return ""
    if _forward_de_fuera(real):
        return ""
    texto = _texto_propio_sustantivo(msg_txt)
    solo_adjunto = ((con_prisa or not texto)
                    and _solo_adjunto_de_perfil_normal(msg, msg_txt, real))
    if not solo_adjunto and (con_prisa or not texto):
        return ""
    if _ENLACE_O_MENCION.search(texto):
        return ""
    if msg.photo or msg.document or _sticker_fijo(msg):
        try:
            # `avisar=False`: el aviso de este perdón ya se manda abajo, con más
            # contexto. Dos privados por el mismo mensaje son ruido.
            de_la_imagen = await _hits_de_la_imagen(context, db, cfg, msg, user, avisar=False)
        except Exception as exc:  # noqa: BLE001
            # Sin poder mirar dentro de la imagen no se perdona: ante la duda se
            # mantiene lo que decidieron las reglas.
            log.warning("perdón por contenido limpio: no se pudo leer la imagen: %s",
                        exc, exc_info=True)
            return ""
        if any(de_la_imagen):
            return ""
    if con_prisa:
        # Solo la foto: un sticker con esa prisa sigue siendo ban aunque se haya leído (L79, L84).
        return t("reason.foto_con_prisa") if _imagen_mirada(msg) and not _sticker_fijo(msg) else ""
    if solo_adjunto:
        return t("reason.solo_adjunto",
                 cual=orden.cual_mensaje((real[0].payload or {}).get("n_mensaje")))
    return t("reason.solo_forma", reglas=", ".join(h.rule for h in real))


def _sin_confianza_posible(db: DB, chat_id: int, user_id: int, real: list[Hit],
                           es_opaco: bool) -> str:
    """Motivo por el que el trust NO puede ablandar esta decisión, o cadena vacía.

    Decisión del admin (26-sep-2026): si alguien **nunca ha escrito** y su primer
    mensaje es un reenvío de un bot o llega en un formato que no se puede leer, no
    se le concede confianza. Caso que lo motivó: una cuenta dentro desde junio, sin
    un solo mensaje en 3 meses, cuyo primer mensaje fue un reenvío de un bot con
    publicidad porno y un botón a una web, que la cuenta secundaria recibe como
    `MessageMediaUnsupported` (sin texto ni botón). El trust por antigüedad lo
    convirtió en tres preguntas al admin.

    Complementa a `MIN_MSGS_PARA_ANTIGUEDAD`, que ya deja ese trust bajo, pero va
    aparte y explícito: la decisión no debe depender de cómo se calibre la fórmula,
    ni de un `whitelisted` o de reglas futuras que suban el número.

    `msg_count` incluye el mensaje que se está juzgando, así que «nunca ha escrito»
    es ≤1. Sin fila no se puede afirmar nada y no se aplica.
    """
    try:
        fila = db.get_seen(chat_id, user_id)
    except Exception:  # noqa: BLE001
        return ""
    if fila is None or int(fila["msg_count"] or 0) > 1:
        return ""
    if any(h.rule == "forward_first_msg" and (h.payload or {}).get("origin_type") == "bot"
           for h in real):
        return "primer mensaje reenviado de un bot, sin historial"
    if es_opaco:
        return "primer mensaje en un formato ilegible, sin historial"
    return ""


_AVISADO_SIN_PERMISOS: set[int] = set()


def _se_modera(db: DB, cfg: Config, chat_id: int) -> bool:
    """¿Este chat se modera? Hace falta estar en la lista Y poder actuar en él.

    En modo autodescubrimiento (`MODERATED_CHAT_IDS` vacío) `cfg.is_moderated`
    decía que sí a CUALQUIER chat, aunque el propio comentario prometía «donde sea
    admin». Caso real (25/26-sep-2026): alguien metió el bot como miembro normal en
    dos grupos de pesca ajenos. Allí decidía «ban», avisaba al admin de un
    «Baneado (sincronizado en todos los grupos)» que no había podido ejecutar, el
    spammer seguía dentro y volvía a escribir cada ~4 h, y cada vuelta era otro
    aviso idéntico (6 de uno, 5 de otro). Peor aún: esos bans entraban en la
    FEDERACIÓN, así que un grupo ajeno podía acabar baneando gente en los propios.

    Con una lista explícita se respeta tal cual: quien la escribe sabe lo que pone.
    """
    if not cfg.is_moderated(chat_id):
        return False
    if cfg.moderated_chat_ids_set:
        return True
    try:
        ok = db.puede_moderar(chat_id)
    except Exception as exc:  # noqa: BLE001
        log.debug("puede_moderar chat=%s ilegible: %s", chat_id, exc)
        return False
    if not ok and chat_id not in _AVISADO_SIN_PERMISOS:
        _AVISADO_SIN_PERMISOS.add(chat_id)
        log.info("chat=%s sin permisos de admin: se ignora (ni se modera ni se federa)", chat_id)
    return ok


def _porque_confianza(db: DB, chat_id: int, user_id: int) -> str:
    """De dónde sale la confianza: desde cuándo está y cuánto ha participado.

    Lo pidió el admin (1-oct-2026) ante un «🟢 9/10» que no explicaba nada: era una
    cuenta en el grupo desde 2018 con 70 mensajes, casi seguro robada, y sin ver eso
    no se entiende por qué el bot no actuó. Son los mismos datos que usa
    `db.user_trust_score`, enseñados en vez de resumidos en un número.
    Ante cualquier fallo, cadena vacía: el aviso sale igual.
    """
    try:
        fila = db.get_seen(chat_id, user_id)
        if fila is None:
            return ""
        warns = db.count_warns(user_id, chat_id)
        return t("hdl.trust_porque",
                 desde=fechas.dia(fila["first_seen_ts"]) if fila["first_seen_ts"] else "?",
                 n=int(fila["msg_count"] or 0),
                 warns=t("hdl.trust_porque_warns", n=warns) if warns else "")
    except Exception as exc:  # noqa: BLE001
        log.debug("porque_confianza user=%s: %s", user_id, exc)
        return ""


def _can_restrict(member) -> bool:
    if member.status == ChatMemberStatus.OWNER:
        return True
    if member.status == ChatMemberStatus.ADMINISTRATOR:
        return bool(getattr(member, "can_restrict_members", False))
    return False


def _can_delete(member) -> bool:
    if member.status == ChatMemberStatus.OWNER:
        return True
    if member.status == ChatMemberStatus.ADMINISTRATOR:
        return bool(getattr(member, "can_delete_messages", False))
    return False


async def on_my_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Tracking de en qué chats está el bot y con qué permisos."""
    cfg: Config = context.bot_data["cfg"]
    db: DB = context.bot_data["db"]
    cmu: ChatMemberUpdated = update.my_chat_member
    if not cmu:
        return
    chat = cmu.chat
    old = cmu.old_chat_member
    new = cmu.new_chat_member
    # Un privado no es un grupo: «kicked» ahí es que esa persona ha bloqueado al bot,
    # y «member», que lo ha desbloqueado. No se pierde nada que moderar. Caso real
    # (10-dic-2026): alguien escribió por privado, recibió el mensaje de «el bot es de
    # código abierto» y lo bloqueó dos veces; cada bloqueo llegó como «Perdí acceso a
    # un grupo: me han BANEADO de 7536503030», con su id como si fuera el grupo.
    if chat.type == ChatType.PRIVATE:
        log.info("privado: user=%s (%s) %s al bot", chat.id,
                 getattr(cmu.from_user, "username", None) or "?",
                 "bloquea" if new.status == ChatMemberStatus.BANNED else "desbloquea")
        return
    am_admin = new.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    db.upsert_bot_chat(
        chat_id=chat.id,
        title=chat.title,
        chat_type=chat.type,
        am_admin=am_admin,
        can_restrict=_can_restrict(new),
        can_delete=_can_delete(new),
        username=getattr(chat, "username", None),
    )
    log.info(
        "my_chat_member chat=%s (%s) status=%s admin=%s restrict=%s delete=%s por=%s (%s)",
        chat.id, chat.title, new.status, am_admin, _can_restrict(new), _can_delete(new),
        # QUIÉN lo hizo. No se guardaba, y el 25-sep-2026 alguien metió el bot en dos
        # grupos de pesca ajenos sin que quedara forma de saber quién: Telegram solo
        # lo dice en este update, y en ningún otro sitio al que el bot tenga acceso.
        getattr(cmu.from_user, "id", "?"),
        (getattr(cmu.from_user, "username", None) or getattr(cmu.from_user, "first_name", None) or "?"),
    )

    # Aviso si le QUITAN PERMISOS sin echarlo. Es el fallo silencioso: el bot se
    # queda dentro, sale como siempre en `/chats`, sigue detectando el spam... y no
    # puede tocarlo. Sin este aviso no te enteras hasta que se cuela algo.
    await _avisar_si_le_recortan(context, db, cfg, chat, old, new, cmu.from_user)

    # Aviso si EXPULSAN al bot de un grupo (estaba dentro y ahora está fuera).
    # Activo por defecto, configurable con NOTIFY_BOT_REMOVED.
    old_status = old.status if old else None
    was_in = old_status in (
        ChatMemberStatus.MEMBER, ChatMemberStatus.RESTRICTED,
        ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER,
    )
    now_out = new.status in (ChatMemberStatus.LEFT, ChatMemberStatus.BANNED)
    removed_default = cfg.notify_bot_removed and bool(cfg.admin_notify_chat_id)
    if was_in and now_out and notify_prefs.is_enabled(db, "bot_removed", removed_default):
        actor = cmu.from_user
        actor_label = "?"
        if actor:
            actor_label = f"@{actor.username}" if actor.username else (actor.first_name or str(actor.id))
        verbo = t("hdl.bot_removed.verb_banned") if new.status == ChatMemberStatus.BANNED else t("hdl.bot_removed.verb_kicked")
        from telegram import InlineKeyboardMarkup
        try:
            await context.bot.send_message(
                chat_id=cfg.admin_notify_chat_id,
                text=t(
                    "hdl.bot_removed_alert",
                    verb=verbo,
                    chat=_h.escape(chat.title or str(chat.id)),
                    chat_id=chat.id,
                    actor=_h.escape(actor_label),
                    actor_id=(f" (<code>{actor.id}</code>)" if actor else ""),
                ),
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup([[notify_prefs.mute_button("bot_removed")]]),
                disable_notification=notify_prefs.sin_sonido(db, importante=True),
            )
        except TelegramError as exc:
            log.debug("aviso bot expulsado fallo: %s", exc)


async def _ban_join_direct(context, db, cfg, cmu, user, *, score, rule, reason, payload=None):
    """Ban directo en el JOIN (perfil/bio/fotos spam). Centraliza el Decision +
    _apply_action que se repetía en obvious_spam/bio_spam/photos_batch."""
    decision = Decision(
        action="ban", score=score, rule=rule, reason=reason, payload=payload or {},
    )
    await _apply_action(
        context, db, cfg, chat_id=cmu.chat.id, chat_title=cmu.chat.title,
        user_id=user.id, username=user.username, message_id=None,
        decision=decision, original_text=None, first_name=user.first_name,
    )


def _is_admin_ban_or_kick(
    old_status: str | None,
    new_status: str | None,
    actor_id: int | None,
    target_id: int,
    bot_id: int,
) -> bool:
    """True si el cambio de membresía es un ban/kick hecho por OTRO admin (no el bot).

    Distingue lo que el evento ChatMemberUpdated NO separa por sí solo:
      - →BANNED: siempre acción de un admin.
      - →LEFT: puede ser self-leave (el usuario se va solo: actor == afectado) o
        kick por un admin (actor != afectado). Solo el kick cuenta.
    Excluye acciones del propio bot y casos sin actor conocido.
    """
    if actor_id is None or actor_id == bot_id:
        return False
    was_active = old_status in (
        ChatMemberStatus.MEMBER, ChatMemberStatus.RESTRICTED, ChatMemberStatus.ADMINISTRATOR,
    )
    if not was_active:
        return False
    if new_status == ChatMemberStatus.BANNED:
        return True
    if new_status == ChatMemberStatus.LEFT and actor_id != target_id:
        return True
    return False


def _is_join(old_status: str | None, new_status: str | None, new_is_member: bool | None) -> bool:
    """True si el evento representa una ENTRADA al grupo.

    Cubre el join normal (→MEMBER) y el join que aterriza directo en RESTRICTED
    con is_member=True (otro bot/admin lo mutea en el mismo instante del join, o
    grupos que restringen al recién llegado). Sin esto, ese usuario se saltaría
    todo el pipeline de entrada (federación, CAS, lols, verificación).
    Excluye RESTRICTED→MEMBER (unmute, no es entrada) y RESTRICTED con
    is_member=False (restringido y fuera, no está dentro).
    """
    if old_status not in (ChatMemberStatus.LEFT, ChatMemberStatus.BANNED, None):
        return False
    if new_status == ChatMemberStatus.MEMBER:
        return True
    if new_status == ChatMemberStatus.RESTRICTED and bool(new_is_member):
        return True
    return False


async def _check_admin_ban_abuse(context, db, cfg, cmu) -> None:
    """Registra el ban manual de un admin y, si supera el umbral en la ventana,
    avisa (con botón para DESHACER los baneos).

    LÍMITE de Telegram: el bot NO puede quitar permisos ni expulsar a un admin
    nombrado por el creador; solo detecta, avisa, y puede desbanear a los afectados.
    """
    actor = cmu.from_user
    if actor is None:
        return
    chat = cmu.chat
    admin_id = actor.id
    ts = cmu.date.timestamp() if cmu.date else time.time()
    db.record_admin_ban(chat.id, admin_id, cmu.new_chat_member.user.id, ts)

    since = ts - cfg.admin_ban_abuse_window_h * 3600
    bans = db.admin_bans_in_window(chat.id, admin_id, since)
    if len(bans) < cfg.admin_ban_abuse_threshold:
        return
    # Dedup: no re-avisar por el mismo admin/chat dentro de la ventana.
    dedup = context.bot_data.setdefault("_abuse_alerted", {})
    key = (chat.id, admin_id)
    now = time.time()
    if now - dedup.get(key, 0) < cfg.admin_ban_abuse_window_h * 3600:
        return
    dedup[key] = now
    if not cfg.admin_notify_chat_id:
        return

    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    n = len(bans)
    label = f"@{actor.username}" if actor.username else (actor.first_name or str(admin_id))
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(t("hdl.btn.undo_unbans", n=n),
                              callback_data=f"abuse:undo:{chat.id}:{admin_id}:{int(since)}")],
        [InlineKeyboardButton(t("hdl.btn.ignore_legit"),
                              callback_data=f"abuse:ok:{chat.id}:{admin_id}")],
    ])
    text = t(
        "hdl.admin_abuse_alert",
        chat=_h.escape(chat.title or str(chat.id)),
        admin_id=admin_id,
        admin_label=enlaces.al_perfil(admin_id, _h.escape(label), actor.username),
        n=n,
        hours=cfg.admin_ban_abuse_window_h,
    )
    try:
        await context.bot.send_message(
            chat_id=cfg.admin_notify_chat_id, text=text, parse_mode="HTML",
            reply_markup=kb, disable_web_page_preview=True,
            disable_notification=notify_prefs.sin_sonido(db, importante=True),
        )
    except TelegramError as exc:
        log.debug("aviso abuse admin fallo: %s", exc)


async def on_abuse_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Botones del aviso de abuse: deshacer (desbanear) o ignorar."""
    q = update.callback_query
    if not q or not q.data or not q.data.startswith("abuse:"):
        return
    cfg: Config = context.bot_data["cfg"]
    db: DB = context.bot_data["db"]
    if q.from_user.id != cfg.admin_user_id:
        await q.answer(t("hdl.only_admin_decide"), show_alert=True)
        return
    parts = q.data.split(":")
    action = parts[1] if len(parts) > 1 else ""
    if action not in ("ok", "undo") or not await equipo.reclamar(context, q):
        return
    if action == "ok":
        await q.answer(t("hdl.marked_legit_toast"))
        await equipo.firmar(context, q, t("eq.r.abuse_ok"))
        return
    if action == "undo" and len(parts) == 5:
        chat_id, admin_id, since = int(parts[2]), int(parts[3]), float(parts[4])
        bans = db.admin_bans_in_window(chat_id, admin_id, since)
        ok = 0
        for r in bans:
            try:
                await context.bot.unban_chat_member(
                    chat_id=chat_id, user_id=r["target_id"], only_if_banned=True,
                )
                ok += 1
            except TelegramError:
                pass
        await q.answer(t("hdl.unbanned", ok=ok, total=len(bans)))
        await equipo.firmar(context, q, t("eq.r.abuse_undo", ok=ok, total=len(bans)))


async def _bot_añadido(context: ContextTypes.DEFAULT_TYPE, db: DB, cfg: Config, cmu, user) -> None:
    """Un bot entra al grupo: se queda si lo añadió un admin; si no, ban solo aquí + aviso."""
    # Bot añadido al grupo. Regla del admin (5-nov-2026): un bot solo se queda si
    # lo añadió un administrador de ESE grupo; si no, ban (solo aquí: puede ser
    # legítimo en otro grupo donde sí lo metió un admin) + aviso. Si no se puede
    # comprobar si quien lo añadió es admin, `_is_admin_of_chat` dice que sí y el
    # bot se queda: mejor un bot de más que echar el de un admin.
    added_by = cmu.from_user
    bots_invitados.olvidar(cmu.chat.id, user.id)
    if added_by is not None and await _is_admin_of_chat(context, cmu.chat.id, added_by.id):
        log.info("Bot añadido user=%s (@%s) chat=%s por el admin %s → se queda",
                 user.id, user.username, cmu.chat.id, added_by.id)
        return
    log.info("Bot añadido user=%s (@%s) chat=%s por %s (no admin) → ban + aviso",
             user.id, user.username, cmu.chat.id, added_by.id if added_by else "?")
    await _apply_action(
        context, db, cfg, chat_id=cmu.chat.id, chat_title=cmu.chat.title,
        user_id=user.id, username=user.username, message_id=None,
        decision=Decision(
            action="ban", score=100, rule="bot_no_autorizado",
            reason=t("reason.bot_no_autorizado", adder=added_by.id if added_by else "?"),
            payload={"is_bot": True, "solo_aqui": True,
                     "añadido_por": added_by.id if added_by else None},
        ),
        original_text=None, first_name=user.first_name,
    )
    if cfg.admin_notify_chat_id:
        who = (f'@{added_by.username}' if added_by and added_by.username
               else (added_by.first_name if added_by else "?"))
        try:
            await equipo.enviar(
                context.bot, db, cfg, cmu.chat.id,
                text=t(
                    "hdl.bot_added_kicked",
                    chat=_h.escape(str(cmu.chat.title or cmu.chat.id)),
                    bot_username=user.username or "?",
                    bot_id=user.id,
                    adder=_h.escape(who),
                    adder_id=(f" (<code>{added_by.id}</code>)" if added_by else ""),
                ),
                parse_mode="HTML", disable_web_page_preview=True,
                disable_notification=notify_prefs.sin_sonido(db, importante=False),
            )
        except TelegramError:
            pass


# Consultas en marcha: asyncio solo guarda una referencia débil a cada tarea.
_ADELANTADAS: set[asyncio.Task] = set()


def _adelantar(coro) -> asyncio.Task:
    """Lanza ya una consulta cuyo resultado se leerá más abajo (L72). Si falla, da None.

    Nunca lanza: quien entra ya tiene el mute provisional, y una excepción que escapara
    de `on_chat_member` lo dejaría mudo para siempre. Si el join acaba antes (ban por el
    perfil), la consulta termina sola y nadie la lee.
    """
    async def _segura():
        try:
            return await coro
        except Exception as exc:  # noqa: BLE001
            log.warning("consulta adelantada: %s", exc, exc_info=True)
            return None

    tarea = asyncio.create_task(_segura())
    _ADELANTADAS.add(tarea)
    tarea.add_done_callback(_ADELANTADAS.discard)
    return tarea


def _via_de_entrada(cmu: ChatMemberUpdated) -> str:
    """Por dónde ha entrado: `carpeta`, `enlace:<nombre o huella>`, `solicitud`, `añadido` o `directo`.

    Solo se apunta, para medir si el spam llega por un enlace concreto; no decide nada
    (hay test). Del enlace no se guarda la dirección: es una invitación que funciona.
    """
    enlace = getattr(cmu, "invite_link", None)
    if getattr(cmu, "via_chat_folder_invite_link", None) is True:
        return "carpeta"
    if isinstance(enlace, ChatInviteLink):
        return "enlace:" + ((enlace.name or "")[:32]
                            or hashlib.sha256(enlace.invite_link.encode()).hexdigest()[:8])
    if getattr(cmu, "via_join_request", None) is True:
        return "solicitud"
    if cmu.from_user is not None and cmu.from_user.id != cmu.new_chat_member.user.id:
        return "añadido"
    return "directo"


async def on_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Detectar JOINs y BANS de usuarios al grupo."""
    cfg: Config = context.bot_data["cfg"]
    db: DB = context.bot_data["db"]
    cmu: ChatMemberUpdated = update.chat_member
    if not cmu:
        return
    if not _se_modera(db, cfg, cmu.chat.id):
        return
    old_status = cmu.old_chat_member.status if cmu.old_chat_member else None
    new_status = cmu.new_chat_member.status

    # Detección de ban/kick realizado por OTRO admin (no por el bot). Ver
    # _is_admin_ban_or_kick: separa self-leave (se va solo) de kick por admin.
    # READMISIÓN de alguien que TÚ tenías baneado en la federación. Otro admin del
    # grupo puede levantar el ban desde la app de Telegram, y hasta ahora el bot no
    # miraba esa transición: solo vigilaba las que van HACIA ban o expulsión. Caso
    # real: un usuario baneado el 2-ago apareció readmitido y silenciado en uno de
    # los tres grupos, siguió escribiendo día y medio, y nadie se enteró.
    #
    # Se vuelve a aplicar el ban (una lista federada que otro puede deshacer en
    # silencio no sirve de nada) y se AVISA, con un botón para aceptar la decisión
    # del otro admin si te parece bien. Sin el aviso sería una guerra invisible.
    _readmitido = (
        old_status == ChatMemberStatus.BANNED
        and new_status in (ChatMemberStatus.MEMBER, ChatMemberStatus.RESTRICTED)
        and cmu.from_user is not None and cmu.from_user.id != context.bot.id
    )
    if _readmitido and db.is_banned(cmu.new_chat_member.user.id):
        objetivo = cmu.new_chat_member.user
        log.warning("READMITIDO un baneado: user=%s chat=%s por actor=%s → re-ban",
                    objetivo.id, cmu.chat.id, cmu.from_user.id)
        if not cfg.shadow:
            try:
                await context.bot.ban_chat_member(chat_id=cmu.chat.id, user_id=objetivo.id)
            except TelegramError as exc:
                log.warning("no se pudo re-banear al readmitido %s: %s", objetivo.id, exc)
        db.log_action(
            chat_id=cmu.chat.id, user_id=objetivo.id, username=objetivo.username,
            message_id=0, rule="federation_known_ban", action="ban", score=0,
            mode=("shadow" if cfg.shadow else "active"),
            payload={"via": "readmision", "actor": cmu.from_user.id},
        )
        await _avisar_readmision(context, cfg, cmu, objetivo)
        return

    if _is_admin_ban_or_kick(
        old_status, new_status,
        actor_id=cmu.from_user.id if cmu.from_user else None,
        target_id=cmu.new_chat_member.user.id,
        bot_id=context.bot.id,
    ):
        await _notify_manual_ban(context, db, cmu)
        # Un admin baneando desde la propia app de Telegram no pasa por ningún
        # comando del bot, así que este era el único camino de ban que dejaba la
        # bienvenida huérfana en el grupo. Solo en BAN: a un kick puede seguirle
        # una reentrada legítima, y ahí borrar el saludo no aporta nada.
        if new_status == ChatMemberStatus.BANNED:
            try:
                await verification.limpiar_bienvenidas(
                    context, db, cmu.new_chat_member.user.id)
            except Exception as exc:  # noqa: BLE001
                log.debug("limpieza de bienvenida tras ban manual falló: %s", exc)
        # Anti-abuse: solo cuenta los BANEOS (no kicks). Si un admin banea a muchos
        # en poco tiempo, avisa para revisar (con botón para deshacer los baneos).
        if new_status == ChatMemberStatus.BANNED and cfg.admin_ban_abuse_enabled:
            await _check_admin_ban_abuse(context, db, cfg, cmu)

    if not _is_join(
        old_status, new_status,
        getattr(cmu.new_chat_member, "is_member", None),
    ):
        return
    user = cmu.new_chat_member.user
    # join_ts = hora REAL del evento de Telegram (cmu.date), no la de proceso:
    # si el bot procesa el join con retraso, usar time.time() inflaría la rapidez
    # aparente del primer mensaje (falso positivo de jfm_delta, caso Yorscluni).
    join_epoch = cmu.date.timestamp() if cmu.date else None
    via = _via_de_entrada(cmu)
    db.record_join(cmu.chat.id, user.id, user.username, join_ts=join_epoch, via=via)
    db.remember_username(user.username, user.id)

    # ¿Está entrando una avalancha? Todo lo demás en el bot razona persona a
    # persona, y contra una raid eso no vale: el ataque no está en ninguna cuenta,
    # está en el conjunto. Ver `antiraid.py`. NO se cierra el grupo ni se silencia
    # a nadie por entrar; solo se endurecen los umbrales de quien llega ahora.
    if antiraid.registrar_entrada(context, cmu.chat.id, join_epoch):
        log.warning("antiraid: avalancha de entradas en chat=%s (%s)", cmu.chat.id, cmu.chat.title)
        await antiraid.avisar(context, cfg, cmu.chat.id, cmu.chat.title)

    if db.is_banned(user.id):
        log.info("Usuario %s reentra estando baneado en federación → ban local", user.id)
        await _apply_action(
            context, db, cfg, chat_id=cmu.chat.id, chat_title=cmu.chat.title,
            user_id=user.id, username=user.username, message_id=None,
            decision=Decision(action="ban", score=999, rule="federation_known_ban",
                               reason=t("reason.federation_rejoin"), payload={}),
            original_text=None, first_name=user.first_name,
        )
        return

    # Un bot solo se queda si lo añadió un admin (`_bot_añadido`).
    if user.is_bot and user.id != context.bot.id:
        await _bot_añadido(context, db, cfg, cmu, user)
        return

    # lols y CAS se piden ya, mientras se lee el perfil, y se leen abajo en su sitio: el
    # orden de decisión no cambia (L72). En fila, sus esperas se sumaban.
    session: aiohttp.ClientSession = context.bot_data.get("http")
    lols_tarea = cas_tarea = None
    if cfg.lols_enabled and session is not None:
        lols_tarea = _adelantar(lols_det.check(user.id, session))
    if cfg.cas_enabled and session is not None:
        cas_tarea = _adelantar(cas_det.check(user.id, session, db, cfg.cas_cache_ttl_seconds))

    # Trust score precalculado: si el user reentró tras salir, puede tener
    # historial alto. Lo usamos para saltar la verificación y para no
    # autobanear ciegamente por CAS/lols si es claramente veterano.
    rejoin_trust = _trust_score_cached(context, db, cmu.chat.id, user.id)

    # NUEVO: detección de perfil OBVIAMENTE spammer (≥2 campos en script no-latín,
    # o 1 campo con ratio ≥0.7). Ban directo sin esperar a verificación ni primer
    # mensaje. Solo si NO es veterano (trust<70).
    if rejoin_trust < 70:
        # Mute provisional INMEDIATO: cierra la ventana en la que un recién
        # llegado podría escribir mientras corremos el análisis lento de perfil
        # (bio/fotos via Telethon + CAS/lols por red, que tardan segundos). Sin
        # esto, el botón SOY HUMANO no sirve: el user escribe antes de que lo
        # muteemos. Si resulta ban → ya queda fuera; si el perfil es legítimo →
        # verification.on_join lo desmutea al mandar el welcome amistoso.
        # En modo shadow NO muteamos (contrato: shadow no ejecuta acciones reales);
        # además, sin este guard el usuario quedaría muteado para siempre porque
        # verification.on_join retorna temprano en shadow sin desmutear.
        if not cfg.shadow:
            try:
                await context.bot.restrict_chat_member(
                    chat_id=cmu.chat.id, user_id=user.id,
                    permissions=verification.MUTED_PERMISSIONS,
                )
            except TelegramError as exc:
                log.debug("mute provisional fallo user=%s: %s", user.id, exc)
        sig_pre = None
        reporter_pre = context.bot_data.get("reporter")
        client_pre = reporter_pre.get_client() if reporter_pre else None
        if client_pre is not None:
            try:
                sig_pre = await user_signals.fetch(client_pre, user.id, chat_id=cmu.chat.id, first_name=user.first_name)
            except Exception as exc:  # noqa: BLE001
                log.debug("user_signals fetch user=%s exc: %s", user.id, exc)
            # Qué se pudo ver del perfil AL ENTRAR. Sin esta línea no hay forma de
            # saber, después, si alguien pasó porque su perfil estaba limpio o
            # porque Telethon no llegó a leerlo: el join es justo el peor momento
            # para resolver una entidad recién creada (de ahí los reintentos de
            # `_resolve_entity`). Con esto, ante el próximo caso que se cuele se
            # puede distinguir «se lo puso después» de «no lo miramos».
            # Y cuánto había: una cuenta que entra vacía (bio=0 fotos=0 usuario=no)
            # y escribe horas después con todo puesto se armó dentro (L63).
            log.info(
                "join user=%s chat=%s señales=%s canal=%s bio=%s fotos=%s usuario=%s via=%s",
                user.id, cmu.chat.id, "sí" if sig_pre else "NO",
                (sig_pre.personal_channel_title[:40]
                 if sig_pre and sig_pre.personal_channel_title else "-"),
                len(sig_pre.bio or "") if sig_pre else "?",
                sig_pre.photo_count if sig_pre else "?",
                "sí" if user.username else "no", via,
            )
        obvious_spam, obv_reasons = verification._is_obvious_spam_profile(
            sig_pre, user.username, user.first_name, user.last_name,
            allowed_scripts=_chat_allowed_scripts(db, cmu.chat.id, cfg),
        )
        if obvious_spam:
            log.info(
                "OBVIOUS spam profile user=%s reasons=%s → ban directo",
                user.id, obv_reasons,
            )
            await _ban_join_direct(
                context, db, cfg, cmu, user, score=200, rule="obvious_spam_profile",
                reason=t("alert.obvious_spam") + " | ".join(
                    verification.render_reason_list(obv_reasons)[:3]),
                payload={"reasons": obv_reasons},
            )
            return

        # El canal enlazado en el perfil usado como escaparate de spam.
        #
        # Va ANTES de mandar nada a decisión humana a propósito: un nombre en Han
        # que se libra por el salvoconducto de «cuenta antigua con foto» acababa
        # mudo esperando al admin aunque su canal ya cantara. El admin decidía a
        # mano algo que el bot sabía, y un aviso que se acaba ignorando es peor
        # que no tenerlo. Ahora solo llega a su privado lo que de verdad es
        # dudoso.
        # Caso real: cuenta «Matthew», nombre latino, sin foto, sin username y con
        # la bio VACÍA (por eso pasó los filtros anteriores), con un canal chino
        # reclutando mulas de blanqueo. Aprovecha sig_pre: cero llamadas extra.
        # Solo dispara cuando hay varias señales a la vez (ver MIN_SCORE).
        if sig_pre is not None and sig_pre.personal_channel_title:
            try:
                pchan_hit = await _mirar_canal_personal(
                    client_pre, sig_pre, user,
                    allowed_scripts=_chat_allowed_scripts(db, cmu.chat.id, cfg),
                )
            except Exception as exc:  # noqa: BLE001
                # Mismo motivo que sus vecinos: el usuario YA tiene el mute
                # provisional puesto; una excepción aquí escaparía de
                # on_chat_member y lo dejaría muteado para siempre.
                log.debug("personal_channel check user=%s exc: %s", user.id, exc)
                pchan_hit = None
            if pchan_hit:
                log.info(
                    "personal_channel_spam user=%s score=%d canal=%r → ban directo",
                    user.id, pchan_hit.score, sig_pre.personal_channel_title[:60],
                )
                await _ban_join_direct(
                    context, db, cfg, cmu, user, score=pchan_hit.score,
                    rule=pchan_hit.rule, reason=pchan_hit.reason, payload=pchan_hit.payload,
                )
                return

        # Nombre con ideogramas Han que SOLO se libra por el salvoconducto de
        # «cuenta antigua con foto». No se banea (podría ser un chino-hablante
        # real) pero tampoco se le deja pasar por la verificación de botón, que un
        # bot pulsa en tres segundos: se queda MUDO con el mute provisional ya
        # aplicado y decide el admin desde su privado. Caso medido: entró así,
        # se verificó en 3 s y soltó spam dos días después.
        if not cfg.shadow and verification.han_requiere_decision(
                sig_pre, user.username, user.first_name, user.last_name):
            log.info("HAN con salvoconducto user=%s chat=%s → mudo a la espera del admin",
                     user.id, cmu.chat.id)
            db.log_action(
                chat_id=cmu.chat.id, user_id=user.id, username=user.username,
                message_id=0, rule="han_pending_review", action="mute", score=0,
                mode="active", payload={"motivo": "nombre en Han + cuenta antigua con foto"},
            )
            await verification.avisar_han_mudo(context, db, cfg, cmu.chat, user, sig_pre)
            return

        # NUEVO: bio del perfil con señales claras de spam (invite link + emojis
        # sexuales + idioma extranjero + keywords). Caso real: bio alemán con
        # t.me/+ y emojis 🔥🥵. Aprovecha sig_pre ya cargado.
        if sig_pre is not None and sig_pre.bio:
            bio_hit = bio_spam_det.check(sig_pre.bio, db=db, user_id=user.id)
            if bio_hit:
                log.info(
                    "bio_spam user=%s score=%d → ban directo: %s",
                    user.id, bio_hit.score, bio_hit.reason[:200],
                )
                await _ban_join_direct(
                    context, db, cfg, cmu, user, score=bio_hit.score,
                    rule=bio_hit.rule, reason=bio_hit.reason, payload=bio_hit.payload,
                )
                return
            # Un enlace privado que no llega a ban: adónde lleva, en una tarea aparte
            # (ban si se confiesa spam; si no, revisión al privado). Caso Rosario (L58).
            if bio_spam_det.enlaces_privados(sig_pre.bio):
                from . import recien_llegados
                context.application.create_task(
                    recien_llegados.revisar_destino_bio_aparte(context, cmu.chat, user, sig_pre.bio),
                    update=None,
                )

        # El perfil como anuncio: el NOMBRE ofrece un servicio y la bio o el canal lo
        # repiten. Caso real: «BEST IPTV RESELLING PANEL», con la bio «…IPTV service
        # or reseller panel available» y sin un solo enlace (L66). Los posts los
        # mira la tarea de abajo, y CAS, su rama.
        if sig_pre is not None:
            anuncio_hit = perfil_anuncio_det.check(
                perfil_anuncio_det.nombre_de(user.first_name, user.last_name),
                bio=sig_pre.bio, canal=sig_pre.personal_channel_title,
            )
            if anuncio_hit:
                log.info("perfil_anuncio user=%s score=%d → ban directo: %s",
                         user.id, anuncio_hit.score, anuncio_hit.reason[:200])
                await _ban_join_direct(
                    context, db, cfg, cmu, user, score=anuncio_hit.score,
                    rule=anuncio_hit.rule, reason=anuncio_hit.reason, payload=anuncio_hit.payload,
                )
                return

        # NUEVO: fotos de perfil en ráfaga (≤2 min) → cuenta construida con
        # identidad robada. Caso real Javier (5 fotos en 18s). Ban directo.
        if client_pre is not None:
            # Protegido como su vecino user_signals.fetch: el usuario YA tiene el mute
            # provisional puesto arriba; si esto lanzara (foto sin date, respuesta rara
            # de Telethon...), la excepción escaparía de on_chat_member y lo dejaría
            # muteado para siempre y sin fila pendiente.
            try:
                photos_hit = await photos_batch_det.check(
                    client_pre, user.id, username=user.username,
                )
            except Exception as exc:  # noqa: BLE001
                log.debug("photos_batch check user=%s exc: %s", user.id, exc)
                photos_hit = None
            if photos_hit:
                log.info(
                    "photos_batch_upload user=%s span=%.0fs n=%d → ban directo",
                    user.id, photos_hit.payload["span_seconds"], photos_hit.payload["n_photos"],
                )
                await _ban_join_direct(
                    context, db, cfg, cmu, user, score=photos_hit.score,
                    rule=photos_hit.rule, reason=photos_hit.reason, payload=photos_hit.payload,
                )
                return

        # Los «Posts» del perfil (historias fijadas), con OCR de las fotos. En una
        # tarea aparte: son varios segundos y aquí congelarían el bot entero (PTB
        # procesa los updates de uno en uno). El join sigue su camino; si los posts
        # son un catálogo de spam, la tarea banea por su cuenta. Caso ZERO.
        if (sig_pre is not None and getattr(sig_pre, "tiene_posts", False)
                and client_pre is not None):
            from . import recien_llegados
            context.application.create_task(
                recien_llegados.revisar_posts_aparte(
                    context, cmu.chat, user, sig_pre, client_pre),
                update=None,
            )

    # Lookup en lols.bot (complementario a CAS, gratis)
    if lols_tarea is not None:
        lols_hit = await lols_tarea
        if lols_hit:
            # Veterano con trust muy alto + lols match = probable FP de lols.bot.
            # No autobaneamos: log + revisión humana via admin notif.
            if rejoin_trust >= 90:
                log.warning(
                    "lols_match user=%s trust=%d (veterano) → NO autoban, revisión humana",
                    user.id, rejoin_trust,
                )
                db.log_action(
                    chat_id=cmu.chat.id, user_id=user.id, username=user.username,
                    message_id=None, rule="lols_match_trusted_review", action="noop",
                    score=lols_hit.score, mode=cfg.mode,
                    payload={"trust": rejoin_trust, "would_be": "ban", "lols": lols_hit.payload},
                )
                await _revision_humana(context, db, cfg, cmu.chat, user,
                                       [("lista_externa_veterano", {"lista": "lols.bot", "trust": rejoin_trust})],
                                       sig=sig_pre)
            else:
                decision = decide(
                    [lols_hit], cfg.ban_score, cfg.kick_score, cfg.mute_score,
                    cfg.first_msg_attack_action, is_first_msg_attack=False,
                )
                await _apply_action(
                    context, db, cfg, chat_id=cmu.chat.id, chat_title=cmu.chat.title,
                    user_id=user.id, username=user.username, message_id=None,
                    decision=decision, original_text=None, first_name=user.first_name,
                )
                return

    if cas_tarea is not None:
        hit = await cas_tarea
        if hit:
            offenses = (hit.payload or {}).get("offenses", 0)
            if offenses >= cfg.cas_autoban_min and rejoin_trust >= 90:
                log.warning(
                    "cas_match user=%s offenses=%d trust=%d (veterano) → NO autoban, revisión humana",
                    user.id, offenses, rejoin_trust,
                )
                db.log_action(
                    chat_id=cmu.chat.id, user_id=user.id, username=user.username,
                    message_id=None, rule="cas_match_trusted_review", action="noop",
                    score=hit.score, mode=cfg.mode,
                    payload={"trust": rejoin_trust, "offenses": offenses, "would_be": "ban"},
                )
                await _revision_humana(context, db, cfg, cmu.chat, user,
                                       [("lista_externa_veterano", {"lista": "CAS", "trust": rejoin_trust})],
                                       sig=sig_pre)
            elif offenses >= cfg.cas_autoban_min:
                decision = decide(
                    [hit], cfg.ban_score, cfg.kick_score, cfg.mute_score,
                    cfg.first_msg_attack_action, is_first_msg_attack=False,
                )
                await _apply_action(
                    context, db, cfg, chat_id=cmu.chat.id, chat_title=cmu.chat.title,
                    user_id=user.id, username=user.username, message_id=None,
                    decision=decision, original_text=None, first_name=user.first_name,
                )
                return
            else:
                # CAS con una infracción no banea sola, pero SUMA: si además tiene
                # posts en el perfil o anuncia un servicio (nombre, bio o canal), son
                # dos cosas y es ban directo (decisión del admin, 19-nov-2026, L66).
                # Que tiene posts lo dice `GetFullUser`: no hace falta leerlos.
                anuncio_hit = perfil_anuncio_det.check(
                    perfil_anuncio_det.nombre_de(user.first_name, user.last_name),
                    bio=getattr(sig_pre, "bio", None),
                    canal=getattr(sig_pre, "personal_channel_title", None),
                    cas=offenses, tiene_posts=bool(getattr(sig_pre, "tiene_posts", False)),
                ) if rejoin_trust < 70 else None
                if anuncio_hit:
                    log.info("CAS (%d) + perfil user=%s → ban: %s",
                             offenses, user.id, anuncio_hit.reason[:200])
                    await _ban_join_direct(
                        context, db, cfg, cmu, user, score=anuncio_hit.score,
                        rule=anuncio_hit.rule, reason=anuncio_hit.reason, payload=anuncio_hit.payload,
                    )
                    return
                # CAS=1 y nada más → no ban, solo log + notificación al admin
                db.log_action(
                    chat_id=cmu.chat.id, user_id=user.id, username=user.username,
                    message_id=None, rule="cas_low_offense", action="noop",
                    score=hit.score, mode=cfg.mode,
                    payload={"offenses": offenses, "reason": t("reason.cas_low_offense")},
                )
                log.info(
                    "CAS match user=%s offenses=%d < autoban_min=%d → revisión manual",
                    user.id, offenses, cfg.cas_autoban_min,
                )
                await _revision_humana(context, db, cfg, cmu.chat, user,
                                       [("cas_low_offense", {})], sig=sig_pre)

    # Verification AL FINAL: si lols/cas no bannearon, ahora publicamos welcome
    # (con botón o amistoso según trust + perfil legítimo).
    if rejoin_trust < 70:
        # Pasamos sig_pre ya cargado para evitar segundo Telethon fetch
        await verification.on_join(
            update, context, cmu.chat, user, prefetched_sig=sig_pre,
        )
    else:
        log.info(
            "verification SKIP user=%s chat=%s: rejoin con trust=%d (veterano)",
            user.id, cmu.chat.id, rejoin_trust,
        )


async def _perfil_para_aviso(context, target, chat_id: int) -> str:
    """Bloque «cómo era su perfil» para el aviso de un ban manual.

    Se lee en el momento del ban porque después ya no se puede ver: tras el ban la
    mención por id deja de abrir el perfil y la persona puede cambiar la bio. Caso
    real (28-oct-2026): Charlotte, baneada a mano sin escribir nada, llevaba en la
    bio un espejo de casino que solo se vio leyéndolo después con Telethon.
    """
    reporter = context.bot_data.get("reporter")
    client = reporter.get_client() if reporter else None
    if client is None:
        return ""
    try:
        sig = await user_signals.fetch(client, target.id, chat_id=chat_id,
                                       first_name=target.first_name)
    except Exception as exc:  # noqa: BLE001 — el aviso sale igual sin perfil
        log.debug("manual_ban perfil user=%s: %s", target.id, exc)
        sig = None
    if sig is None:
        return t("hdl.manual_ban_sin_perfil")
    partes = [user_signals.render_markup(sig)]
    if sig.personal_channel_title:
        partes.append(t("hdl.manual_ban_canal", canal=_h.escape(sig.personal_channel_title)))
    hit = bio_spam_det.check(sig.bio, db=context.bot_data.get("db"), user_id=target.id)
    if hit and hit.score:
        partes.append(t("hdl.manual_ban_bio_spam", motivo=_h.escape(hit.reason)))
    return "\n".join(p for p in partes if p) + "\n"


async def _foto_de_perfil(context, db: DB, target, reply_to: int) -> None:
    """Manda la foto de perfil actual como respuesta al aviso, si la hay."""
    cfg: Config = context.bot_data["cfg"]
    try:
        fotos = await context.bot.get_user_profile_photos(target.id, limit=1)
        if not fotos.total_count or not fotos.photos:
            return
        await context.bot.send_photo(
            chat_id=cfg.admin_notify_chat_id, photo=fotos.photos[0][-1].file_id,
            caption=t("hdl.manual_ban_foto", name=_h.escape(target.first_name or str(target.id))),
            parse_mode="HTML", reply_to_message_id=reply_to,
            disable_notification=notify_prefs.sin_sonido(db, importante=False),
        )
    except TelegramError as exc:
        log.debug("manual_ban foto user=%s: %s", target.id, exc)


def _botones_ban_manual(chat_id: int, user_id: int) -> list:
    """«Banear en todos» / «Solo aquí» del aviso de ban manual."""
    from telegram import InlineKeyboardButton
    return [
        InlineKeyboardButton(t("hdl.mban_btn_todos"), callback_data=f"mban:all:{chat_id}:{user_id}"),
        InlineKeyboardButton(t("hdl.mban_btn_aqui"), callback_data=f"mban:here:{chat_id}:{user_id}"),
    ]


async def on_manual_ban_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Botones del aviso de ban manual: extenderlo a todos los grupos o dejarlo."""
    q = update.callback_query
    if q is None:
        return
    cfg: Config = context.bot_data["cfg"]
    db: DB = context.bot_data["db"]
    if q.from_user.id != cfg.admin_user_id:
        await q.answer(t("hdl.only_admin_review"))
        return
    try:
        _, accion, chat_s, uid_s = q.data.split(":", 3)
        chat_id, user_id = int(chat_s), int(uid_s)
    except Exception as exc:  # noqa: BLE001
        await q.answer(t("hdl.callback_invalid", error=exc))
        return
    from telegram import InlineKeyboardMarkup
    sin_botones = InlineKeyboardMarkup([[notify_prefs.mute_button("manual_ban")]])
    if not await equipo.reclamar(context, q):
        return
    if accion != "all":
        await q.answer(t("hdl.mban_aqui"))
        resultado = t("eq.r.mban_aqui")
    elif db.is_banned(user_id):
        await q.answer(t("hdl.mban_ya"))
        resultado = t("eq.r.mban_ya")
    else:
        res = await federate_ban(
            context.bot, db, user_id, reason=t("reason.manual_ban_federado"),
            rule="manual_admin_ban", triggered_in_chat=chat_id, shadow=cfg.shadow)
        ok = sum(1 for v in res.values() if v in ("ok", "shadow"))
        db.log_action(chat_id=chat_id, user_id=user_id, username=None, message_id=None,
                      rule="manual_admin_ban", action="ban", score=0,
                      mode="shadow" if cfg.shadow else "active",
                      payload={"via": "aviso_ban_manual", "resultados": res})
        log.info("ban manual extendido a todos: user=%s chats_ok=%d/%d", user_id, ok, len(res))
        await q.answer(t("hdl.mban_hecho", n=ok, total=len(res)))
        resultado = t("eq.r.mban_todos", n=ok, total=len(res))
    await equipo.firmar(context, q, resultado, queda=sin_botones)


async def on_equipo_extender_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """«Banear en todos» tras el ban de un apuntado en su grupo (L78). Solo el dueño.

    No reclama: amplía una decisión ya tomada y firmada. Firma debajo con quién la amplió.
    """
    q = update.callback_query
    if q is None:
        return
    cfg: Config = context.bot_data["cfg"]
    db: DB = context.bot_data["db"]
    if q.from_user.id != cfg.admin_user_id:
        await q.answer(t("hdl.only_admin_review"))
        return
    try:
        _, chat_s, uid_s = q.data.split(":", 2)
        chat_id, user_id = int(chat_s), int(uid_s)
    except Exception as exc:  # noqa: BLE001
        await q.answer(t("hdl.callback_invalid", error=exc))
        return
    if db.is_banned(user_id):
        await q.answer(t("hdl.mban_ya"))
        await equipo.firmar(context, q, t("eq.r.mban_ya"))
        return
    res = await federate_ban(
        context.bot, db, user_id, reason=t("reason.manual_ban_federado"),
        rule="manual_admin_ban", triggered_in_chat=chat_id, shadow=cfg.shadow)
    ok = sum(1 for v in res.values() if v in ("ok", "shadow"))
    db.log_action(chat_id=chat_id, user_id=user_id, username=None, message_id=None,
                  rule="manual_admin_ban", action="ban", score=0,
                  mode="shadow" if cfg.shadow else "active",
                  payload={"via": "extender_ban_equipo", "resultados": res,
                           "por": q.from_user.id})
    log.info("ban de un apuntado extendido a todos: user=%s chats_ok=%d/%d", user_id, ok, len(res))
    await q.answer(t("hdl.mban_hecho", n=ok, total=len(res)))
    await equipo.firmar(context, q, t("eq.r.mban_todos", n=ok, total=len(res)))


async def _notify_manual_ban(
    context: ContextTypes.DEFAULT_TYPE,
    db: DB,
    cmu: ChatMemberUpdated,
) -> None:
    """Avisa al admin del bot cuando OTRO admin (no el bot) banea/expulsa a alguien.

    El aviso PRIMARIO va al DM directo del admin del bot (mismo sitio que el resto
    de alertas: revisiones, flood, borrados). Antes solo iba por el bot de notificaciones externo, así que
    no se veía si ese bot no estaba o el admin miraba el DM del propio bot.
    """
    cfg: Config = context.bot_data["cfg"]
    actor = cmu.from_user  # quien hizo el ban
    target = cmu.new_chat_member.user
    chat = cmu.chat

    actor_label = f"@{actor.username}" if actor.username else (actor.first_name or str(actor.id))
    target_label = f"@{target.username}" if target.username else (target.first_name or str(target.id))

    # Último mensaje conocido del baneado
    seen = db.get_seen(chat.id, target.id)
    last_msg_text = (seen["last_msg_text"] if seen else None) or t("hdl.no_messages_logged")
    last_msg_ts = seen["last_msg_ts"] if seen else None

    last_msg_when = ""
    if last_msg_ts:
        last_msg_when = " (" + fechas.cuando(last_msg_ts, "%Y-%m-%d %H:%M") + ")"

    new_status_label = t(
        "hdl.manual_ban_status_ban"
        if cmu.new_chat_member.status == ChatMemberStatus.BANNED
        else "hdl.manual_ban_status_kick"
    )

    text = t(
        "hdl.manual_ban_alert",
        chat=_h.escape(chat.title or str(chat.id)),
        action=new_status_label,
        actor_id=actor.id,
        actor_label=enlaces.al_perfil(actor.id, _h.escape(actor_label), actor.username),
        target_id=target.id,
        target_label=enlaces.al_perfil(target.id, _h.escape(target_label), target.username),
        when=last_msg_when,
        last_msg=_h.escape(last_msg_text[:500]),
        perfil=await _perfil_para_aviso(context, target, chat.id),
    )

    # 1) PRIMARIO: DM directo al admin del bot (donde recibe todo lo demás).
    # Silenciable en runtime (botón / /alertas); default activado.
    if cfg.admin_notify_chat_id and notify_prefs.is_enabled(db, "manual_ban", True):
        from telegram import InlineKeyboardMarkup
        filas = [[notify_prefs.mute_button("manual_ban")]]
        # Un ban de otro admin vale solo en su grupo. Si fue spam, que el dueño lo
        # extienda a todos con un toque (Charlotte, 28-oct: se hizo a mano).
        if (cmu.new_chat_member.status == ChatMemberStatus.BANNED
                and not db.is_banned(target.id)):
            filas.insert(0, _botones_ban_manual(chat.id, target.id))
        try:
            aviso = await context.bot.send_message(
                chat_id=cfg.admin_notify_chat_id, text=text, parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(filas),
                disable_web_page_preview=True,
                disable_notification=notify_prefs.sin_sonido(db, importante=False),
            )
            await _foto_de_perfil(context, db, target, aviso.message_id)
        except TelegramError as exc:
            log.debug("manual_ban DM admin fallo: %s", exc)

    # 2) SECUNDARIO opcional: bot de notificaciones externo si está configurado.
    notifier = context.bot_data.get("notifier")
    session = context.bot_data.get("http")
    if notifier is not None and notifier.is_configured() and session is not None:
        try:
            await notifier.send_action_alert(
                session=session, action_id=0,
                chat_title=chat.title, chat_id=chat.id,
                user_id=target.id, username=target.username,
                action="manual_ban_external",
                rule=f"manual_ban_by_admin_{actor.id}",
                reason=t("reason.manual_ban_by_admin", admin=actor_label),
                score=0, original_text=last_msg_text, mode="active",
                federation_results=None,
                disable_notification=notify_prefs.sin_sonido(db, importante=False),
            )
        except Exception:  # noqa: BLE001 — la notificación externa es secundaria, no debe romper
            pass
    log.info(
        "manual ban detected: actor=%s target=%s chat=%s",
        actor.id, target.id, chat.id,
    )
    # Si el bot no lo había visto, que proponga qué aprender. Solo PROPONE: un ban
    # manual no siempre es spam, y confirmar es cosa del admin (ver autoaprendizaje).
    if not db.el_bot_actuo_sobre(target.id, time.time() - 2 * 3600):
        await autoaprendizaje.proponer_reglas(
            context, db, cfg, target.id, chat.id,
            motivo=t("auto.motivo_ban_manual", admin=actor_label))


async def _ensure_chat_registered(context: ContextTypes.DEFAULT_TYPE, db: DB, chat) -> None:
    """Si vemos actividad en un chat no registrado todavía, verificamos los permisos del bot y lo registramos.

    Esto cubre el caso de updates 'descartados' al primer arranque o de chats
    donde el bot ya era admin antes de que el bot se levantara.
    """
    if chat.id in context.bot_data.setdefault("_chat_cache", set()):
        return
    if getattr(chat, "type", None) == ChatType.PRIVATE:      # un privado no es un chat que moderar
        return
    try:
        me = await context.bot.get_chat_member(chat_id=chat.id, user_id=context.bot.id)
        am_admin = _can_restrict(me) or _can_delete(me) or getattr(me, "status", None) in ("administrator", "creator", "owner")
        db.upsert_bot_chat(
            chat_id=chat.id,
            title=getattr(chat, "title", None),
            chat_type=getattr(chat, "type", None),
            am_admin=am_admin,
            can_restrict=_can_restrict(me),
            can_delete=_can_delete(me),
            username=getattr(chat, "username", None),
        )
        context.bot_data["_chat_cache"].add(chat.id)
        log.info(
            "auto-registrado chat=%s (%s) admin=%s restrict=%s delete=%s",
            chat.id, getattr(chat, "title", None), am_admin, _can_restrict(me), _can_delete(me),
        )
    except TelegramError as exc:
        log.warning("auto-registro chat=%s falló: %s", chat.id, exc)


async def on_edited_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Re-escanea mensajes editados (edit-attack: spammer edita a spam tras pasar filtros)."""
    cfg: Config = context.bot_data["cfg"]
    # Antes que el re-escaneo y aunque esté apagado: si la edición corrige un @
    # mal escrito, la sugerencia del bot sobra (ver `errata_mencion`).
    if update.edited_message and update.edited_message.chat:
        try:
            await errata_mencion.al_editar(context, context.bot_data["db"], update.edited_message)
        except Exception as exc:  # noqa: BLE001
            log.warning("errata: fallo al editar: %s", exc)
    if not cfg.rescan_edited_messages:
        return
    # PTB v21: update.edited_message está disponible; reaprovechamos on_message.
    if update.edited_message:
        # Forzar que el flujo de on_message lo trate como mensaje nuevo
        # (Pasamos directamente; los detectores no diferencian)
        await on_message(update, context)


async def on_service_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Borra mensajes de servicio (X se unió, X salió, X cambió foto, etc.) si cleanservice=on."""
    msg = update.effective_message
    if not msg or not msg.chat:
        return
    cfg: Config = context.bot_data["cfg"]
    db: DB = context.bot_data["db"]
    if cfg.shadow:
        return
    db.ensure_chat_settings(msg.chat_id)
    settings = db.get_chat_settings(msg.chat_id)
    if not settings or not settings["cleanservice"]:
        return
    try:
        await context.bot.delete_message(chat_id=msg.chat_id, message_id=msg.message_id)
        log.debug("cleanservice delete chat=%s msg=%s", msg.chat_id, msg.message_id)
    except TelegramError as exc:
        log.debug("cleanservice fallo: %s", exc)


def _con_contenido_extra(msg):
    """`contenido_extra.completar`, sin poder tumbar la moderación del resto del mensaje."""
    try:
        return contenido_extra.completar(msg)
    except Exception as exc:  # noqa: BLE001
        log.warning("contenido extra: no se pudo leer msg=%s: %s",
                    getattr(msg, "message_id", "?"), exc, exc_info=True)
        return msg, False


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cfg: Config = context.bot_data["cfg"]
    db: DB = context.bot_data["db"]
    msg = update.effective_message
    if msg is None:
        return
    if msg.from_user is None or getattr(msg, "sender_chat", None) is not None:
        # Mensaje "en nombre de un canal" (sender_chat): dentro se ignoran el post
        # auto-reenviado que encabeza los comentarios y los admins anónimos; un
        # canal externo comentando spam se banea con banChatSenderChat.
        # OJO: en un grupo la Bot API NO deja `from` vacío en estos mensajes: pone un
        # remitente falso (@GroupAnonymousBot, @Channel_Bot) que es un bot y no es
        # miembro. Mirando solo `from_user is None` caían en la ruta de bots, y con la
        # regla de bots ajenos (5-nov-2026) se habría baneado al de los admins anónimos.
        await _moderate_channel_message(context, db, cfg, msg)
        return
    chat_id = msg.chat_id
    if msg.chat.type in ("group", "supergroup"):
        await _ensure_chat_registered(context, db, msg.chat)
    if not _se_modera(db, cfg, chat_id):
        return
    user = msg.from_user
    # Nuestro propio bot nunca se modera
    if user.id == context.bot.id:
        return
    # Bots EXTERNOS: ya NO se saltan. Un bot miembro del grupo que postea
    # botones inline (visibles vía Bot API porque el sender es bot) suele ser
    # spam (porno, promo). Se evalúa con inline_buttons/url/commercial_ad y se
    # banea si dispara. Los bots legítimos sin spam no disparan nada.
    if user.is_bot:
        await _moderate_bot_message(context, db, cfg, msg, user)
        return
    # Mensaje posteado por un usuario VÍA un inline bot (msg.via_bot): el
    # spammer usa @bot inline para postear botones. El sender es el user pero
    # el contenido es del bot. Si tiene botones spam → borrar + avisar admin.
    if getattr(msg, "via_bot", None) is not None:
        if await _moderate_via_bot_message(context, db, cfg, msg, user):
            return

    db.remember_username(user.username, user.id)

    _msg_ts = msg.date.timestamp() if msg.date else None
    if db.is_whitelisted(chat_id, user.id):
        db.record_message(chat_id, user.id, user.username, msg_ts=_msg_ts)
        return

    if user.id == cfg.admin_user_id:
        db.record_message(chat_id, user.id, user.username, msg_ts=_msg_ts)
        return

    # BANEADO QUE SIGUE ESCRIBIENDO. Hasta ahora el bot solo comprobaba la lista de
    # baneados al ENTRAR, así que si un ban federado fallaba en un chat (Telegram
    # devolvió error, el bot no era admin todavía, o alguien lo readmitió a mano),
    # esa persona seguía escribiendo indefinidamente y nadie se enteraba: en la BD
    # constaba como baneada y en el grupo estaba tan tranquila.
    #
    # Caso real: un usuario baneado el 2-ago seguía escribiendo el 3-ago con 156
    # mensajes acumulados. El ban se aplicó en dos de los tres grupos y en el
    # tercero no, y como /ban ni contestaba ni dejaba registro, no hubo forma de
    # notarlo. Ahora cada mensaje suyo re-aplica el ban: la lista federada deja de
    # ser una intención y pasa a cumplirse.
    if db.is_banned(user.id):
        log.warning("baneado ESCRIBIENDO user=%s chat=%s → re-ban", user.id, chat_id)
        decision = Decision(
            action="ban", score=999, rule="federation_known_ban",
            reason=t("reason.federation_rejoin"), payload={"via": "mensaje"},
        )
        await _apply_action(
            context, db, cfg, chat_id=chat_id, chat_title=msg.chat.title,
            user_id=user.id, username=user.username, message_id=msg.message_id,
            decision=decision, original_text=(msg.text or msg.caption),
            first_name=user.first_name,
        )
        return

    # NUEVO: capturar el last_msg_ts PREVIO antes de actualizarlo, para detectar
    # cuentas dormidas que reaparecen mencionando un bot (cuenta hackeada).
    prev_seen = db.get_seen(chat_id, user.id)
    prev_last_ts = (prev_seen["last_msg_ts"] if prev_seen else None)
    # ¿Vuelve tras meses sin escribir? (L74). Con la fila de ANTES de apuntar este
    # mensaje, y le dura un día. Una edición no es volver.
    _vuelta = None if update.edited_message is not None else cuenta_robada.vuelta(
        context.bot_data.setdefault("_vueltas", {}), chat_id, user.id, prev_seen, msg.message_id,
        msg.date.timestamp() if getattr(msg, "date", None) else time.time())
    vuelve_callado = _vuelta is not None
    dormant_hit = dormant_bot_det.check(msg, last_msg_ts=prev_last_ts)
    if dormant_hit:
        log.info("dormant_bot_mention user=%s chat=%s → ban: %s",
                 user.id, chat_id, dormant_hit.reason[:120])
        decision = Decision(
            action="ban", score=dormant_hit.score, rule=dormant_hit.rule,
            reason=dormant_hit.reason, payload=dormant_hit.payload,
        )
        await _apply_action(
            context, db, cfg, chat_id=chat_id, chat_title=msg.chat.title,
            user_id=user.id, username=user.username, message_id=msg.message_id,
            decision=decision, original_text=(msg.text or msg.caption),
            first_name=user.first_name,
        )
        return

    text_or_caption = msg.text or msg.caption
    # HISTORIA (story): la Bot API la entrega vacía (solo chat+id), así que el
    # mensaje llegaría aquí sin nada que analizar y el spam pasaría limpio. Se pide
    # el texto real por MTProto y se sigue el flujo NORMAL con él: mismos
    # detectores, mismos umbrales. La evidencia es el texto de verdad, así que esto
    # no sube el riesgo de falso positivo. Si no se puede leer, todo queda como antes.
    texto_ajeno = False   # ¿el texto lo redactó un canal ajeno, no este usuario?
    if text_or_caption is None and getattr(msg, "story", None) is not None:
        _leido = await story_reader.leer_caption(context, msg.story)
        if _leido is not None:
            _cap, _ents = _leido
            msg = story_reader.MensajeConTextoDeHistoria(msg, _cap, _ents)
            text_or_caption = _cap
            texto_ajeno = True
    # ENCUESTA, LISTA DE TAREAS, LUGAR y la dirección de la VISTA PREVIA: van fuera de
    # `text` y `caption`, y nadie los miraba (L71). Mismos detectores y umbrales.
    # `text_or_caption` no cambia a propósito: una encuesta no cuenta como mensaje
    # escrito (top semanal, último mensaje, aprendizaje).
    msg_escrito = msg
    msg, _de_formulario = _con_contenido_extra(msg)
    if _de_formulario:
        texto_ajeno = True
    # Una EDICIÓN re-escaneada (via on_edited_message) NO es un mensaje nuevo: no
    # debe contar para msg_count, antiflood ni topweekly (si no, editar varias veces
    # inflaría trust o dispararía un flood falso). Solo corremos los detectores sobre
    # el contenido editado para pillar edit-attacks.
    is_edit = update.edited_message is not None
    if is_edit:
        seen_row = db.get_seen(chat_id, user.id)
        msg_count = int(seen_row["msg_count"]) if seen_row and seen_row["msg_count"] else 1
        db.update_last_message(chat_id, user.id, msg.message_id,
                               None if texto_ajeno else text_or_caption)
    else:
        msg_count = db.record_message(chat_id, user.id, user.username, msg_ts=_msg_ts)
        # Guardar el último mensaje + first_name para revisar tras bans manuales.
        # El caption de una HISTORIA lo redactó un canal ajeno, no este usuario: si se
        # guardara ahí, un "✅ Legítimo" en la revisión lo metería como muestra HAM y
        # envenenaría el clasificador con vocabulario de spam, además de falsear el
        # panel de alfabetos y la vista previa de términos.
        db.update_last_message(chat_id, user.id, msg.message_id,
                               None if texto_ajeno else text_or_caption)
        db.update_seen_first_name(chat_id, user.id, user.first_name)
        # Recolección topweekly:
        # - Media (foto/video/sticker/audio/voice/document/animation) SIEMPRE cuenta.
        # - Solo texto: cuenta si ≥10 chars y no es saludo.
        has_media = bool(
            msg.photo or msg.video or msg.animation or msg.sticker
            or msg.voice or msg.audio or msg.document or msg.video_note
        )
        if has_media:
            db.record_topweekly_msg(chat_id, user.id, len(text_or_caption or ""))
        elif text_or_caption and len(text_or_caption) >= 10 and not greetings.is_greeting(text_or_caption):
            db.record_topweekly_msg(chat_id, user.id, len(text_or_caption))
    is_first = msg_count <= cfg.first_msg_window

    # Antiflood per-user: N mensajes en 60s → mute 6h + revisión del admin. Solo
    # mensajes NUEVOS (una edición no es un mensaje nuevo). Umbral graduado:
    # humano confirmado por admin = 12, veterano = 10, resto = 6.
    if not is_edit and _antiflood_check(context, db, chat_id, user.id):
        log.info("antiflood user=%s chat=%s msg=%s → mute 6h", user.id, chat_id, msg.message_id)
        await _antiflood_apply(context, chat_id, user.id, user, msg.message_id, temas.hilo(msg))
        return

    # Reacción amigable a saludos de usuarios marcados como greeters
    greeter_reactions = db.get_friendly_greeter(user.id)
    if greeter_reactions is not None and greetings.is_greeting(msg.text or msg.caption):
        await greetings.react_friendly_delayed(
            context, chat_id, msg.message_id, greeter_reactions, delay=5,
        )

    # @admin mention: si el usuario está reportando algo, gestionarlo y NO seguir
    # el pipeline antispam (no es spam, es un reporte de buena fe).
    # OJO: el caption de una historia lo escribe el spammer en SU canal, así que
    # podría poner "@admins" ahí para saltarse todos los detectores de golpe. La vía
    # de aviso a admins es para humanos pidiendo ayuda, no para texto importado.
    # Y solo si es un aviso LIMPIO (auditoría del 7-nov-2026, L57): antes cualquier
    # «@admin» saltaba todos los detectores, así que «@admin 🔥 packs t.me/+XXXX» de una
    # cuenta nueva no se juzgaba. Con enlaces, otras menciones, reenvío, botones, otro
    # alfabeto o un texto largo, pasa por el pipeline entero como cualquier mensaje.
    # Una encuesta con «@admin» tampoco: se juzga como cualquier otra.
    if (getattr(msg, "story", None) is None and not _de_formulario
            and admin_report.contains_admin_mention(msg)
            and _aviso_admin_limpio(db, cfg, msg)):
        await admin_report.handle_admin_mention(context, db, msg)
        return

    text = msg.text or msg.caption or ""
    # Normalización universal: strip zero-width chars + NFKC + casefold para
    # neutralizar homoglyphs (а cirílica vs a latina), ZW evasion, etc.
    normalized_text = learning.normalize(text) if text else ""

    # Señales de perfil por MTProto. Se piden como mucho UNA vez por mensaje y
    # solo si algo las necesita: hasta tres sitios distintos las querían y cada
    # uno hacía su propia llamada (dos `fetch` seguidos en un primer mensaje con
    # foto de un usuario premium), con un tope de 12 s cada una en una ruta donde
    # PTB procesa los updates de uno en uno.
    _perfil: dict = {}

    async def _senales():
        """(sig, client). Best-effort: sin Telethon devuelve (None, None)."""
        if "sig" not in _perfil:
            reporter_ = context.bot_data.get("reporter")
            cli = reporter_.get_client() if reporter_ else None
            valor = None
            if cli is not None:
                try:
                    valor = await user_signals.fetch(
                        cli, user.id, chat_id=chat_id, first_name=user.first_name)
                except Exception as exc:  # noqa: BLE001
                    log.debug("user_signals en on_message user=%s: %s", user.id, exc)
            _perfil["sig"], _perfil["client"] = valor, cli
        return _perfil["sig"], _perfil["client"]

    hits: list[Hit] = []

    # 1) Unicode script (sobre texto normalizado)
    hits.append(_sin_tumbar(lambda: script_det.check(
        normalized_text or text, is_first_msgs=is_first, n_mensaje=msg_count,
        allowed_scripts=_chat_allowed_scripts(db, chat_id, cfg),
        threshold=cfg.non_latin_ratio_threshold,
    ), "script"))
    # 2) External mentions / t.me links (con username del propio chat para
    # distinguir enlaces internos al propio grupo)
    own_username = db.chat_username(chat_id)
    # Un @ a un desconocido a una tecla del de un miembro es una errata, no un
    # externo: no puntúa y el bot pregunta «¿quizás te referías a…?» si no actúa.
    # El texto de una historia lo escribió un canal ajeno: ahí no se sugiere nada.
    _erratas: list = []
    if not texto_ajeno:
        try:
            _erratas = errata_mencion.buscar(db, cfg, msg, user, is_first)
        except Exception as exc:  # noqa: BLE001 — una ayuda nunca tumba la moderación
            log.warning("errata: fallo buscando en chat=%s: %s", chat_id, exc, exc_info=True)
    hits.append(_sin_tumbar(lambda: ext_det.check(
        msg, chat_id=chat_id, is_first_msg=is_first, n_mensaje=msg_count,
        detect_user_mentions=cfg.detect_external_mentions,
        detect_tg_links=cfg.detect_external_tg_links,
        is_user_in_chat=db.known_user_in_chat,
        resolve_username=db.resolve_username,
        own_chat_username=own_username,
        erratas=_erratas,
    ), "ext"))
    # 3) URL blocklist
    hits.append(_sin_tumbar(lambda: url_det.check(
        msg, cfg.url_blocklist, is_first_msg=is_first, fichados=destinos.fichados(db)), "url"))
    # 3b) tg:// deeplinks phishing
    hits.append(_sin_tumbar(lambda: tgdeep_det.check(msg, is_first_msg=is_first), "tgdeep"))
    # 3c) Premium + nueva cuenta + link en primer msg (señales via Telethon)
    if is_first and user.is_premium:
        sig, _ = await _senales()
        if sig is not None:
            hits.append(_sin_tumbar(lambda: premium_det.check(
                msg, is_first_msg=is_first, user_is_premium=True, n_mensaje=msg_count,
                user_signals_age_days=sig.account_age_days,
                user_signals_photo_count=sig.photo_count,
            ), "premium_new_link"))
    # 3d) Prisa: lo que tardó ESTE mensaje desde la entrada (L69). Antes se medía
    # siempre el primero, y el 3.er mensaje llegaba con la prisa de aquel: una foto
    # 46 días después de entrar contaba como «escribió a los 21 s».
    if is_first:
        seen_row = db.get_seen(chat_id, user.id)
        delta = _retraso_desde_la_entrada(seen_row, msg)
        if delta is not None:
            hits.append(_sin_tumbar(lambda: jfm_det.check(
                is_first_msg=True, delta_seconds=delta, cron=msg_count <= 1), "jfm"))
    # 3d-pre) Mensaje con botones inline → users normales no pueden enviarlos.
    # Casi siempre es forward desde canal/bot promocional.
    hits.append(_sin_tumbar(lambda: buttons_det.check(msg), "buttons"))
    # 3d-ter) Contacto compartido cuyo nombre/vCard es el reclamo de spam (el texto
    # va en msg.contact, no en msg.text, así que el resto de detectores no lo ven).
    hits.append(_sin_tumbar(lambda: contact_det.check(
        msg, _chat_allowed_scripts(db, chat_id, cfg), cfg.non_latin_ratio_threshold, is_first_msg=is_first,
    ), "contact"))
    # 3d-ter2) Promoción de canal externo mediante cita a otro chat (external_reply):
    # el reclamo va en la cita y el texto visible es un CTA mínimo ("Please Join").
    hits.append(_sin_tumbar(lambda: extreply_det.check(msg, is_first_msg=is_first, n_mensaje=msg_count,
                                                   is_moderated_chat=lambda c: _se_modera(db, cfg, c)), "extreply"))
    # 3d-quat) Detectores de dinero/trabajo (anuncio comercial + testimonio de
    # estafa de inversión). Su agresividad la modula el ajuste money_guard del chat:
    # 'normal' (defecto), 'soft' (solo casos muy claros) u 'off'. Es lo que pediste
    # para poder relajar los bans por mensajes de trabajo/dinero en el primer mensaje.
    # Antes de mirar el contenido, se le quita el disfraz: una sola letra cambiada
    # por su gemela cirílica dejaba `commercial_ad` en 0 sin que saltara nada más
    # (medido: 75 → 0 cambiando la «o» de «euros»), y el espaciado letra a letra
    # tampoco casaba con ningún patrón. Solo lo ven los detectores de texto plano:
    # los de enlaces y menciones siguen con el mensaje original, cuyas entidades no
    # se pueden descuadrar. Ver `desofuscar.py`.
    msg_txt, _trucos = desofuscar.para_detectores(msg)
    # Traza de MENSAJES OPACOS: ni texto, ni pie, ni media que conozcamos. Caso real
    # (26-sep-2026): un reenvío de un bot con publicidad porno y un botón a una web
    # llegó vacío (MTProto lo da como `MessageMediaUnsupported`) y no quedó
    # registrado qué vio la Bot API, así que no se pudo saber si el botón estaba
    # ahí. PTB guarda en `api_kwargs` los campos que aún no entiende: es justo
    # donde aparecería un tipo de contenido nuevo.
    _es_opaco = not (msg.text or msg.caption or msg.photo or msg.video or msg.animation
                     or msg.document or msg.sticker or msg.voice or msg.audio or msg.video_note
                     or getattr(msg, "story", None) or msg.poll or msg.contact or msg.location)
    if _es_opaco:
        try:
            _claves = sorted(k for k, v in msg.to_dict().items() if v not in (None, [], {}, ""))
        except Exception:  # noqa: BLE001 — una traza jamás tumba nada
            _claves = ["?"]
        log.info("mensaje opaco user=%s chat=%s msg=%s claves=%s api_kwargs=%s botones=%s",
                 user.id, chat_id, msg.message_id, _claves,
                 sorted((getattr(msg, "api_kwargs", None) or {}).keys()),
                 bool(getattr(msg, "reply_markup", None)))
    if _trucos:
        log.info("texto disfrazado (%s) user=%s chat=%s → se evalúa el texto limpio",
                 "+".join(_trucos), user.id, chat_id)
    _money_guard = (_chat_money_guard(db, chat_id))
    hits.append(_sin_tumbar(lambda: _apply_money_guard(comad_det.check(msg_txt, is_first_msg=is_first, n_mensaje=msg_count), _money_guard), "comad"))
    # Testimonio "di X, me devolvieron Y mayor" con elogio y llamada a contactar.
    # Sin este detector se colaba cuando no ponían @usuario final (lo único que lo
    # cazaba era external_mention).
    hits.append(_sin_tumbar(lambda: _apply_money_guard(invscam_det.check(msg_txt, is_first_msg=is_first, n_mensaje=msg_count), _money_guard), "invscam"))
    # 3d-quint) Primer mensaje dominado por emojis sin texto real (captación
    # de atención típica de spam, ej. "🍭🍄🌟").
    # Sobre lo que escribió la persona: en una encuesta, las opciones «👍 / 👎» son normales.
    hits.append(_sin_tumbar(lambda: emoji_only_det.check(msg_escrito, is_first_msg=is_first, n_mensaje=msg_count), "emoji_only"))
    # 3d-cinq) El MISMO texto, a la vez, en varios de nuestros grupos. Aprovecha la
    # federación: quien modera un solo grupo no puede ver esto. No mira el
    # contenido, así que caza campañas cuyo vocabulario las listas todavía no
    # conocen. El texto ya viene normalizado, así que cambiar mayúsculas o meter
    # caracteres invisibles no sirve para esquivarlo.
    if not texto_ajeno:
        hits.append(_sin_tumbar(lambda: crosspost_det.check(db, chat_id, user.id, normalized_text or text), "crosspost"))
        # El mismo texto de VARIAS cuentas nuevas en la misma hora: una red (L47).
        hits.append(_sin_tumbar(lambda: oleada_det.check(db, user.id, text, is_first), "oleada"))
    # Mensajes vacíos para pasar la ventana de primeros mensajes y luego una
    # invitación privada a otro grupo que ya ha puntuado. Un @ o un grupo público
    # no cuentan: lo comparte gente normal (L47).
    _hay_inv = any(h and h.rule == "external_mention_or_link"
                   and calentamiento_det.es_invitacion((h.payload or {}).get("external_tg_links"))
                   for h in hits)
    hits.append(_sin_tumbar(lambda: calentamiento_det.check(
        db, chat_id, user.id, msg.message_id, msg_count, is_first, _hay_inv), "calentamiento"))

    # 3d-sext) "Este es mi número de <otra app>, escríbeme ahí". Sin enlace, sin
    # mención y en español correcto, así que ningún otro detector lo veía: hubo que
    # borrarlo a mano tras hora y cuarto en el grupo.
    hits.append(_sin_tumbar(lambda: offplat_det.check(msg_txt, is_first_msg=is_first), "offplat"))
    # 3d-sept) Anuncio porno con enlace a una web. Regla dura: es lo que publica una
    # cuenta veterana robada, y la confianza no puede dejarlo en el grupo. Ver
    # `link_target.check_anuncio` (caso Elxufas, 20-oct-2026).
    hits.append(_sin_tumbar(lambda: link_target_det.check_anuncio(
        msg, msg_txt.text or msg_txt.caption or ""), "adult_link"))
    # 3d-oct) Una web de una familia que solo se anuncia en el spam (casino, «nudify»,
    # inversión falsa…): ban y reporte en los primeros mensajes; después suma (L89).
    hits.append(_sin_tumbar(lambda: web_spam_det.check(
        msg, is_first_msg=is_first, n_mensaje=msg_count), "web_spam"))
    # 3d-bis) Forward desde canal/bot en primer mensaje o primeros 3 min → ban directo
    seen_row_fwd = db.get_seen(chat_id, user.id)
    secs_since_first = None
    if seen_row_fwd and seen_row_fwd["first_seen_ts"] is not None:
        # Hora de EVENTO en ambos lados (msg.date y first_seen_ts) para que el
        # delta sea consistente, igual que jfm_delta. Usar time.time() (proceso)
        # aquí solo desviaría el delta tras un backlog (hacia falso negativo).
        now_evt = msg.date.timestamp() if msg.date else time.time()
        secs_since_first = max(0.0, now_evt - float(seen_row_fwd["first_seen_ts"]))
    hits.append(_sin_tumbar(lambda: fwd_det.check(
        msg, is_first_msg=is_first, seconds_since_first_seen=secs_since_first, n_mensaje=msg_count,
    ), "fwd"))
    # 3d bis) HISTORIA compartida recién entrado. Va aquí, y NO dentro del bloque de
    # `is_first`, porque también cubre al que ya habló una vez. Solo Bot API: es la
    # única defensa de quien instale el bot sin Telethon, que no puede leer el
    # contenido. Si Telethon sí está y pudo leerlo, los detectores de contenido ya
    # habrán aportado su score y ambos se suman.
    if getattr(msg, "story", None) is not None:
        _seen_st = db.get_seen(chat_id, user.id)
        _join_ts = _seen_st["join_ts"] if _seen_st is not None else None
        hits.append(_sin_tumbar(lambda: story_det.check(
            msg,
            user_id=user.id,
            is_first_msg=is_first,
            bot_saw_join=_join_ts is not None,
            seconds_since_join=(time.time() - _join_ts) if _join_ts else None,
            # Cuántos mensajes ha escrito AQUÍ: distingue al que participa de
            # verdad del que lleva meses callado y de repente planta una historia.
            msg_count=(_seen_st["msg_count"] if _seen_st is not None else None),
        ), "story"))

    # 3d ter) LISTAS EXTERNAS en los primeros mensajes, no solo al entrar.
    #
    # Caso real: un spammer entró el 1-ago, lols.bot todavía no lo tenía fichado, y
    # se coló. Escribió el día 3, y para entonces lols YA lo tenía (lo marcó a las
    # 08:16 UTC; nosotros baneamos a las 08:27, once minutos tarde y por el idioma
    # del mensaje, no por la lista). Consultando también aquí, ese caso cae por
    # lols con cualquier texto, incluso si escribe en español perfecto.
    #
    # Solo en los primeros mensajes: quien ya participa no se re-consulta, así el
    # coste en llamadas queda acotado a los recién llegados. CAS ya cachea; para
    # lols se cachea en memoria, que basta para no repetir dentro de la ráfaga.
    if is_first and not db.is_whitelisted(chat_id, user.id):
        _sess = context.bot_data.get("http")
        if _sess is not None:
            _cache = context.bot_data.setdefault("_lols_cache", {})
            _ahora = time.time()
            # Poda. Esta caché solo crecía: se escribía una entrada por cada usuario
            # nuevo que escribiera y no se borraba ninguna nunca. En un proceso que
            # lleva meses levantado eso es una fuga lenta, y `_trust_cache` (justo
            # abajo) ya se protegía de lo mismo. Se tira lo caducado, que además es
            # gratis: pasada la hora, la entrada no vale para nada.
            if len(_cache) >= _LOLS_CACHE_MAX:
                for _k in [k for k, v in _cache.items() if _ahora - v[0] > _LOLS_CACHE_TTL]:
                    _cache.pop(_k, None)
                if len(_cache) >= _LOLS_CACHE_MAX:      # todas frescas: fuera la mitad más vieja
                    for _k, _ in sorted(_cache.items(), key=lambda kv: kv[1][0])[: len(_cache) // 2]:
                        _cache.pop(_k, None)

            async def _mirar_lols():
                _cached = _cache.get(user.id)
                if _cached is not None and _ahora - _cached[0] <= 3600:
                    return _cached[2]
                try:
                    _hit = await lols_det.check(user.id, _sess)
                except Exception as exc:  # noqa: BLE001
                    log.debug("lols en primer mensaje falló user=%s: %s", user.id, exc)
                    return None
                # Sin respuesta no se recuerda nada: quedaba una hora como «limpio» (L72).
                if _hit or lols_det.corte.sano:
                    _cache[user.id] = (_ahora, bool(_hit), _hit)
                return _hit

            async def _mirar_cas():
                try:
                    return await cas_det.check(user.id, _sess, db, cfg.cas_cache_ttl_seconds)
                except Exception as exc:  # noqa: BLE001
                    log.debug("CAS en primer mensaje falló user=%s: %s", user.id, exc)
                    return None

            async def _nada():
                return None

            # A la vez, y el perfil que se mira justo debajo también (`_senales` lo
            # recuerda): se espera a la más lenta, no a la suma de las tres (L72).
            _fila = db.get_seen(chat_id, user.id)
            _lols, _cas, _ = await asyncio.gather(
                _mirar_lols() if cfg.lols_enabled else _nada(),
                _mirar_cas() if cfg.cas_enabled else _nada(),
                _senales() if _fila is not None and _fila["join_ts"] is not None else _nada())
            if _lols:
                log.info("lols_match en primer mensaje user=%s chat=%s", user.id, chat_id)
                hits.append(_lols)
            if _cas:
                log.info("cas_match en primer mensaje user=%s chat=%s", user.id, chat_id)
                hits.append(_cas)

    # 3d bis) EL PERFIL en el primer mensaje, no solo el texto.
    #
    # El bot miraba el perfil al entrar y (desde 2026-08-09) en el repaso de
    # recién llegados, pero al hablar juzgaba SOLO el texto. El hueco lo aprovecha
    # quien entra con el perfil limpio y lo cambia justo antes de escribir: entre
    # la última pasada del repaso y el mensaje puede haber minutos, y contra eso
    # ninguna cadencia de repaso sirve.
    #
    # Caso medido (9-ago-2026, Domótica): «李大哥», nombre 100% Han y con el canal
    # `财天下飞机进群结演员结算频道` en el perfil. Entró a las 00:39 pasando los
    # filtros, se verificó en 4 segundos y escribió 15 horas después. Lo cazó
    # `non_allowed_script` porque escribió en chino, o sea por el idioma del texto:
    # con un «hola buenas» habría pasado entero, igual que habría pasado
    # «Vickycat46», que tenía nombre latino.
    #
    # Se aplican EXACTAMENTE los mismos criterios del join, sin umbrales propios:
    # si con ese perfil no habría entrado, tampoco habla.
    #
    # GUARDA (misma que `first_msg_media`): solo si el bot presenció el join. Con
    # `join_ts` a NULL el usuario ya estaba en el grupo antes que el bot y esto no
    # es su primer mensaje: podría llevar años participando.
    if is_first:
        _seen_perfil = db.get_seen(chat_id, user.id)
        if _seen_perfil is not None and _seen_perfil["join_ts"] is not None:
            sig_perfil, client_perfil = await _senales()
            _obvio, _razones = verification._is_obvious_spam_profile(
                sig_perfil, user.username, user.first_name, user.last_name,
                allowed_scripts=_chat_allowed_scripts(db, chat_id, cfg),
            )
            if _obvio:
                log.info("perfil de spam en el primer mensaje user=%s razones=%s",
                         user.id, _razones)
                hits.append(Hit(
                    rule="obvious_spam_profile", score=200,
                    reason=t("alert.obvious_spam") + " | ".join(
                        verification.render_reason_list(_razones)[:3]),
                    payload={"reasons": _razones, "via": "primer_mensaje"},
                ))
            if sig_perfil is not None:
                hits.append(_sin_tumbar(lambda: perfil_anuncio_det.check(
                    perfil_anuncio_det.nombre_de(user.first_name, user.last_name),
                    bio=sig_perfil.bio, canal=sig_perfil.personal_channel_title,
                    cas=_cas_conocido(db, cfg, user.id),
                    tiene_posts=bool(getattr(sig_perfil, "tiene_posts", False)),
                ), "perfil_anuncio"))
            if sig_perfil is not None and sig_perfil.personal_channel_title:
                try:
                    hits.append(await _mirar_canal_personal(
                        client_perfil, sig_perfil, user,
                        allowed_scripts=_chat_allowed_scripts(db, chat_id, cfg),
                    ))
                except Exception as exc:  # noqa: BLE001
                    log.debug("canal personal en primer mensaje user=%s: %s", user.id, exc)
            # Los posts del perfil, igual que en el join: en una tarea aparte, porque
            # con OCR son segundos. Si el join fue hace menos de una hora, la lectura
            # sale de la caché de `posts_reader` y no cuesta nada.
            if (sig_perfil is not None and getattr(sig_perfil, "tiene_posts", False)
                    and client_perfil is not None):
                from . import recien_llegados
                context.application.create_task(
                    recien_llegados.revisar_posts_aparte(
                        context, msg.chat, user, sig_perfil, client_perfil,
                        via="primer_mensaje"),
                    update=None,
                )

    # 3d ter) EL TEXTO QUE VA DENTRO DE LA IMAGEN.
    #
    # Un cartel publicitario es, para el bot, un mensaje vacío: sin texto no hay
    # nada que juzgar. Caso real (6-sep-2026, Windows 11): imagen ofreciendo
    # «INSTALACIÓN Y ACTIVACIÓN DE SOFTWARE — Windows, Office, Photoshop, AutoCAD
    # (todas las versiones) — ESCRÍBEME POR INTERNO», sin una sola letra escrita.
    #
    # El OCR **no decide nada**: solo aporta el texto, y lo juzgan los MISMOS
    # detectores con sus mismos umbrales. Una foto de un ordenador sin letras
    # devuelve vacío y puntúa 0, igual que antes. Ese es justo el criterio que
    # pidió el admin: cazar el cartel evidente sin tocar a quien comparte una foto.
    #
    # Solo en primeros mensajes con imagen y sin texto propio: es donde llega este
    # spam, y así el coste queda en unos 2 casos al día (~1 s de CPU).
    #
    # Y la de quien vuelve tras meses callado (L74): es la cuenta robada de un
    # veterano. Medido el 9-dic-2026: de 18 personas con historial que escribieron en
    # 5 días, 5 volvían de un silencio así. No es «cada foto del grupo».
    _aviso_imagen: list = []
    if (is_first or vuelve_callado) and not (msg.text or msg.caption) and (
            msg.photo or msg.document or _sticker_fijo(msg)):
        try:
            hits += await _hits_de_la_imagen(context, db, cfg, msg, user,
                                             diferido=_aviso_imagen, primero=is_first,
                                             vuelta=_vuelta, n_mensaje=msg_count)
        except Exception as exc:  # noqa: BLE001 — una mejora opcional nunca tumba nada
            log.warning("OCR: fallo leyendo la imagen: %s", exc, exc_info=True)

    # 3e) Primer mensaje es media + cuenta sospechosa (patrón spam 2025).
    # GUARD anti-falso-positivo: solo aplicar si el bot presenció el JOIN del user.
    # Si join_ts IS NULL, el user ya estaba en el grupo antes que el bot → NO sabemos
    # si es realmente "primer mensaje", podría llevar años. Saltar la regla.
    if is_first:
        seen_row_fm = db.get_seen(chat_id, user.id)
        bot_saw_join = seen_row_fm is not None and seen_row_fm["join_ts"] is not None
        # MISMA lista que topweekly y que /scan. Estaban desalineadas: sin voice ni
        # audio, `/scan` decía «tiene media» ante una nota de voz y el detector no
        # podía saltar nunca, o sea el comando que explica qué pasaría mentía.
        has_media = bool(
            msg.photo or msg.video or msg.animation or msg.sticker
            or msg.voice or msg.audio or msg.document or msg.video_note
        )
        if has_media and bot_saw_join:
            # La sospecha del perfil, sin lo que tiene la gente discreta (sin @, sin
            # foto): con solo eso, 2 de 5 bans fueron gente normal (L67).
            sig_local, _ = await _senales()
            # Si Telethon no pudo dar señales, NO marcar suspicious por defecto
            # (provocaba falsos positivos cuando el reporter estaba desconectado)
            if sig_local is None:
                suspicious, susp_reasons = False, []
            else:
                suspicious, susp_reasons = verification.sospecha_para_adjunto(
                    sig_local, user.username, user.first_name, user.last_name,
                )
            hits.append(_sin_tumbar(lambda: media_det.check(
                msg, is_first_msg=True, is_suspicious=suspicious, n_mensaje=msg_count,
                # el detector solo los muestra: se le pasan ya traducidos
                suspicious_reasons=verification.render_reason_list(susp_reasons),
            ), "media"))
        elif has_media and not bot_saw_join:
            log.info(
                "first_msg_media SKIP user=%s chat=%s: join no presenciado (user pre-existente)",
                user.id, chat_id,
            )
    # 4) Similarity contra samples aprendidos (cosine char-ngrams)
    spam_samples = db.recent_sample_texts(label="spam", limit=200, since_days=90)
    ham_samples = db.recent_sample_texts(label="ham", limit=200, since_days=90)
    if spam_samples or ham_samples:
        learned_score, sample_match = learning.check_against_samples(text, spam_samples, ham_samples)
        if learned_score != 0:
            hits.append(Hit(
                rule="learned_similarity" if learned_score > 0 else "learned_negative",
                score=learned_score,
                reason=(t("reason.learned_spam_match", sample=(sample_match or "")[:60])
                        if learned_score > 0 else t("reason.learned_ham_match")),
                payload={"sample_match": sample_match} if sample_match else None,
            ))

    real = [h for h in hits if h]
    if not real:
        # Nada que castigar: si quien escribe está asentado, su mensaje enseña al
        # clasificador cómo se habla en este grupo. Ver `autoaprendizaje`.
        # El texto de una historia o de una encuesta no: no es cómo se habla aquí.
        if not texto_ajeno:
            autoaprendizaje.guardar_ham_si_procede(
                db, chat_id, user.id, text, _trust_score_cached(context, db, chat_id, user.id),
                reenviado=bool(getattr(msg, "forward_origin", None)))
        await _soltar_aviso_imagen(context, db, cfg, msg, user, _aviso_imagen)
        await errata_mencion.sugerir(context, db, cfg, msg, _erratas)
        if is_edit:
            await _aviso_resuelto_al_editar(context, db, msg, user)
        return

    # Filtrar reglas suprimidas (admin marcó "no era spam").
    real = [h for h in real if not db.is_suppressed(user.id, h.rule)]
    if not real:
        log.info("Hits suprimidos para user %s", user.id)
        await _soltar_aviso_imagen(context, db, cfg, msg, user, _aviso_imagen)
        await errata_mencion.sugerir(context, db, cfg, msg, _erratas)
        return

    # 5) ¿A DÓNDE lleva el enlace? Un t.me a un chat externo es una señal ciega: no
    # sabe distinguir un canal de domótica de uno de packs, y con esa duda solo se
    # puede ser blando. El destino, en cambio, se presenta solo. Se mira únicamente
    # cuando ya hay un hit de enlace, así que son unas pocas consultas al día.
    enlaces_tg = _enlaces_tg_de(real)
    if enlaces_tg:
        # `_se_modera`, no `cfg.is_moderated`: sin lista explícita, este dice que sí a
        # CUALQUIER chat y todo destino se daba por grupo propio (auditoría, L57).
        destino = await link_reader.leer(context, enlaces_tg, es_moderado=lambda c: _se_modera(db, cfg, c))
        destino_hit = link_target_det.check(destino)
        # Traza de lo que se vio del destino. El 1-oct-2026 no quedó ninguna, y para
        # saber por qué no saltó hubo que volver a pedir la ficha a mano.
        log.info("destino de enlace user=%s chat=%s titulo=%r url=%s → %s",
                 user.id, chat_id, (getattr(destino, "titulo", None) or "")[:60],
                 getattr(destino, "url", None) if destino else None,
                 "SPAM" if destino_hit else ("sin ficha" if destino is None else "limpio"))
        if destino_hit:
            log.info(
                "link_target_spam user=%s chat=%s destino=%r → el enlace deja de ser borderline",
                user.id, chat_id, (destino.titulo or "")[:60],
            )
            real.append(destino_hit)

    # Sin historial + reenvío de un bot o formato ilegible: el trust no ablanda nada.
    _motivo_sin_confianza = _sin_confianza_posible(db, chat_id, user.id, real, _es_opaco)
    if _motivo_sin_confianza:
        log.info("user=%s chat=%s sin confianza posible: %s (reglas=%s)",
                 user.id, chat_id, _motivo_sin_confianza, [h.rule for h in real])

    # Trust graduation: si solo dispararon reglas "borderline" (mención/link)
    # Y el user tiene >10 msgs + >10 días en el grupo → aviso suave en vez de ban
    BORDERLINE = {"external_mention_or_link", "url_blocklist", "tg_deeplink"}
    only_borderline = all(h.rule in BORDERLINE for h in real)
    if (only_borderline and not _motivo_sin_confianza
            and gentle_warning.is_trusted(db, chat_id, user.id)):
        reason = " | ".join(h.reason for h in real)
        if is_edit and db.hay_aviso_admin(chat_id, msg.message_id):
            # Editó y sigue igual: ya se le avisó por ESTE mensaje, y repetirlo
            # dejaría dos avisos en el grupo y otro privado idéntico.
            log.info("user=%s editó msg=%s sin corregirlo: el aviso suave ya está", user.id, msg.message_id)
            return
        log.info("user=%s trusted en chat=%s → gentle_warning en lugar de acción", user.id, chat_id)
        _publico = await gentle_warning.send(context, db, msg, reason_hint=reason[:200])
        # Logamos en moderation_log para auditoría
        db.log_action(
            chat_id=chat_id, user_id=user.id, username=user.username,
            message_id=msg.message_id,
            rule="+".join(h.rule for h in real), action="gentle_warn",
            score=sum(h.score for h in real),
            mode=("shadow" if cfg.shadow else "active"),
            payload={"reason": reason, "trust": "granted"},
        )
        # Y se le cuenta al admin. El aviso suave se autoborra a los 5 min y el
        # mensaje del veterano se queda: si nadie mira, el bot ha visto spam, ha
        # decidido no tocarlo y no se ha enterado nadie. Pasó de verdad (24/07/2026:
        # un enlace a un canal de packs sobrevivió porque su autor llevaba dos años
        # en el grupo, y quien avisó fue otro miembro). Mismo aviso y mismos botones
        # que el atajo por trust alto: nada / avisar / banear.
        _aviso = await _send_trust_notice(
            context, db, cfg, msg, user,
            rules=[h.rule for h in real], reason=reason,
            proposed_action="gentle_warn",
            trust=_trust_score_cached(context, db, chat_id, user.id),
        )
        # Para darlo por resuelto si lo corrige editando (`_aviso_resuelto_al_editar`).
        if _aviso:
            db.guardar_aviso_admin(chat_id, msg.message_id, cfg.admin_notify_chat_id, _aviso,
                                   _publico, (msg.text or msg.caption or "")[:600])
        return

    is_first_attack = is_first and any(
        h.rule in ("non_allowed_script", "external_mention_or_link") for h in real
    )
    # Umbrales: los de siempre, salvo que esta persona haya llegado con una
    # avalancha de entradas, y entonces un peldaño más abajo. No es una acción
    # nueva ni una regla nueva: es la misma escala, con la duda resolviéndose al
    # revés durante unos minutos. A quien ya estaba en el grupo no le afecta.
    _ban_s, _kick_s, _mute_s = antiraid.umbrales(
        context, cfg, chat_id, (prev_seen["join_ts"] if prev_seen is not None else None))
    decision = decide(
        real, _ban_s, _kick_s, _mute_s,
        cfg.first_msg_attack_action, is_first_msg_attack=is_first_attack,
    )
    # Si no se va a hacer nada, el aviso de imagen dudosa tiene sentido; si se
    # actúa, o se avisa por otra vía (perdón, trust), sobra y además mentiría.
    if decision.action == "noop":
        await _soltar_aviso_imagen(context, db, cfg, msg, user, _aviso_imagen)
        await errata_mencion.sugerir(context, db, cfg, msg, _erratas)

    # El veterano callado que vuelve con una imagen de ban no pasa por la confianza:
    # es una cuenta robada (L74). Si no se puede saber, sigue la ruta de siempre.
    if (decision.action == "ban" and vuelve_callado
            and await _robada_por_imagen(context, db, cfg, msg, user, real, _ban_s, _vuelta)):
        return

    # ESCRIBIR PRONTO no castiga a quien el bot ya da por legítimo. Caso real
    # (6-oct-2026, Windows 11): «Saizor», cuenta de 2.885 días con 20 fotos (al
    # entrar se le saltó la verificación por eso mismo), escribió «BUENAS» a los
    # 3 s y se le expulsó por `jfm_too_fast`; volvió, escribió «HOLA» a los 3 s y
    # otra expulsión. Hay gente que entra con el mensaje ya pensado. Solo se
    # perdona si NO hay nada más que la prisa: con un enlace, una mención, un
    # reenvío o un adjunto se castiga igual que siempre.
    if (decision.action in ("ban", "kick", "mute", "delete")
            and _solo_prisa_sin_contenido(msg, real)):
        _sig_p, _ = await _senales()
        _legit_p, _por_p = verification._is_very_legit_profile(
            _sig_p, user.username, user.first_name, getattr(user, "last_name", None))
        if _legit_p:
            log.info("acción %s ANULADA sobre user=%s: solo escribió pronto y el perfil es "
                     "legítimo (%s) (reglas=%s)", decision.action, user.id,
                     ", ".join(_por_p), [h.rule for h in real])
            db.log_action(
                chat_id=chat_id, user_id=user.id, username=user.username,
                message_id=msg.message_id, rule="+".join(h.rule for h in real),
                action="noop_prisa_legitimo", score=decision.score,
                mode=("shadow" if cfg.shadow else "active"),
                payload={"would_be": decision.action, "perfil": _por_p},
            )
            return

    # Señales de pura FORMA (reenvío, foto, prisa) sin una sola de contenido: si
    # además la persona escribió algo que no dispara nada, no hay motivo para
    # castigar. Va antes del veto del modelo porque es determinista y no depende
    # de tener clave de API. Ver `_perdon_por_contenido_limpio`.
    if decision.action in ("ban", "kick", "mute") and not any(
            h.rule in HARD_RULES_BAN for h in real):
        # Se perdona por el texto que ESCRIBIÓ la persona; el de una encuesta no avala.
        _motivo_perdon = await _perdon_por_contenido_limpio(
            context, db, cfg, msg, (msg_escrito if _de_formulario else msg_txt), user, real)
        if _motivo_perdon:
            log.info("acción %s ANULADA sobre user=%s: %s (reglas=%s)",
                     decision.action, user.id, _motivo_perdon, [h.rule for h in real])
            db.log_action(
                chat_id=chat_id, user_id=user.id, username=user.username,
                message_id=msg.message_id, rule="+".join(h.rule for h in real),
                action="noop_solo_forma", score=decision.score,
                mode=("shadow" if cfg.shadow else "active"),
                payload={"would_be": decision.action, "motivo": _motivo_perdon},
            )
            # Se le cuenta al admin con los botones de siempre: el bot ha visto algo
            # y ha decidido no tocarlo, y eso no puede quedar sin que nadie se entere.
            await _send_trust_notice(
                context, db, cfg, msg, user, rules=[h.rule for h in real],
                reason=decision.reason + " | " + _motivo_perdon,
                proposed_action=decision.action,
                trust=_trust_score_cached(context, db, chat_id, user.id),
                # Aquí no se perdona por historial sino por falta de evidencia:
                # quien dispara esto suele ser alguien recién llegado.
                avala_historial=False,
            )
            return

    # Segunda opinión de un modelo, y SOLO para TUMBAR la acción. Nunca para
    # crearla: en el peor de los casos deja pasar un spam (el error barato), nunca
    # castiga a alguien legítimo (el error caro). Apagado por defecto, solo en la
    # zona gris, y cualquier fallo mantiene lo que decían las reglas. Ver `llm_veto.py`.
    if llm_veto.activo(cfg) and llm_veto.procede_preguntar(
            decision.action, decision.score, [h.rule for h in real], HARD_RULES_BAN):
        vetar, motivo = await llm_veto.veta(
            cfg, (msg_txt.text or msg_txt.caption or ""),
            [h.rule for h in real], getattr(msg.chat, "title", None))
        if vetar:
            log.info("llm_veto: acción %s ANULADA sobre user=%s (%s) reglas=%s",
                     decision.action, user.id, motivo, [h.rule for h in real])
            db.log_action(
                chat_id=chat_id, user_id=user.id, username=user.username,
                message_id=msg.message_id, rule="+".join(h.rule for h in real),
                action="noop_llm_veto", score=decision.score,
                mode=("shadow" if cfg.shadow else "active"),
                payload={"would_be": decision.action, "motivo": motivo},
            )
            await _send_trust_notice(
                context, db, cfg, msg, user, rules=[h.rule for h in real],
                reason=decision.reason + " | veto: " + motivo,
                proposed_action=decision.action,
                trust=_trust_score_cached(context, db, chat_id, user.id),
                avala_historial=False,   # lo tumbó el modelo, no el historial
            )
            return

    # Modo suave del chat: silenciar para siempre en vez de expulsar. Un falso
    # positivo con mute se deshace sin que la persona se entere; uno con ban la
    # obliga a pedir entrar otra vez, y mucha gente no vuelve.
    #
    # NO se aplica a las reglas duras (CAS, lols, ban federado, reaction farming):
    # ahí no hay duda que proteger, son spammers confirmados, y dejarlos dentro
    # mudos es dejarlos dentro. El modo suave existe para la zona gris, no para
    # ablandar lo que ya está probado.
    if decision.action == "ban" and _modo_suave(db, chat_id, cfg) and not any(
            h.rule in HARD_RULES_BAN for h in real):
        log.info("modo suave en chat=%s: user=%s se silencia en vez de expulsarse (reglas=%s)",
                 chat_id, user.id, [h.rule for h in real])
        decision = Decision(
            action="mute", score=decision.score, rule=decision.rule,
            reason=decision.reason + " | " + t("reason.soft_ban"),
            payload={**(decision.payload or {}), "soft_ban": True},
        )

    # Trust score genérico (0-100): degradar acción para users de confianza.
    # Excepciones: reglas de severidad máxima nunca se degradan.
    HARD_RULES = HARD_RULES_BAN
    has_hard_rule = any(h.rule in HARD_RULES for h in real)
    if not has_hard_rule and not _motivo_sin_confianza and decision.action != "noop":
        trust = _trust_score_cached(context, db, chat_id, user.id)
        # Trust medio (40-69) Y acción severa (ban/kick) → REVIEW por admin
        # en lugar de actuar directamente. El bot pregunta y aprende de la respuesta.
        if 40 <= trust < 70 and decision.action in ("ban", "kick"):
            log.info(
                "user=%s trust=%d → REVIEW admin (acción sería %s, reglas=%s)",
                user.id, trust, decision.action, [h.rule for h in real],
            )
            await _send_review_request(
                context, db, msg, user,
                rules=[h.rule for h in real],
                reason=" | ".join(h.reason for h in real)[:300],
                proposed_action=decision.action,
                trust=trust,
            )
            db.log_action(
                chat_id=chat_id, user_id=user.id, username=user.username,
                message_id=msg.message_id,
                rule="+".join(h.rule for h in real), action="pending_review",
                score=decision.score, mode=("shadow" if cfg.shadow else "active"),
                payload={"trust": trust, "would_be": decision.action},
            )
            return
        if trust >= 70:
            log.info(
                "user=%s trust=%d en chat=%s → SKIP (acción %s anulada por trust alto, reglas=%s)",
                user.id, trust, chat_id, decision.action, [h.rule for h in real],
            )
            # El bot no actúa, pero calla del todo tampoco: alguien de confianza
            # puede tener la cuenta robada, o estar compartiendo algo sin mirar.
            # Aviso SOLO por privado (nunca en el grupo: señalar en público a un
            # veterano por algo que el bot ha decidido no castigar sería peor que
            # el spam) y con la decisión en tus manos.
            if decision.action in ("ban", "kick"):
                await _send_trust_notice(
                    context, db, cfg, msg, user,
                    rules=[h.rule for h in real],
                    reason=" | ".join(h.reason for h in real)[:300],
                    proposed_action=decision.action,
                    trust=trust,
                )
            db.log_action(
                chat_id=chat_id, user_id=user.id, username=user.username,
                message_id=msg.message_id,
                rule="+".join(h.rule for h in real), action="noop_trust",
                score=decision.score, mode=("shadow" if cfg.shadow else "active"),
                payload={"trust": trust, "would_be": decision.action},
            )
            return
        if trust >= 40:
            downgrade = {"ban": "mute", "kick": "mute", "mute": "noop", "delete": "noop"}
            new_action = downgrade.get(decision.action, decision.action)
            if new_action != decision.action:
                log.info(
                    "user=%s trust=%d → degradado %s → %s (reglas=%s)",
                    user.id, trust, decision.action, new_action, [h.rule for h in real],
                )
                decision = Decision(
                    action=new_action, score=decision.score, rule=decision.rule,
                    reason=decision.reason,
                    payload={**(decision.payload or {}), "trust_degraded_from": decision.action, "trust": trust},
                )
                if new_action == "noop":
                    db.log_action(
                        chat_id=chat_id, user_id=user.id, username=user.username,
                        message_id=msg.message_id,
                        rule="+".join(h.rule for h in real), action="noop_trust",
                        score=decision.score, mode=("shadow" if cfg.shadow else "active"),
                        payload={"trust": trust, "would_be": "mute/delete"},
                    )
                    return

    await _apply_action(
        context, db, cfg,
        chat_id=chat_id, chat_title=msg.chat.title,
        user_id=user.id, username=user.username,
        message_id=msg.message_id, decision=decision,
        original_text=text, first_name=user.first_name,
    )


async def on_message_reaction(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cfg: Config = context.bot_data["cfg"]
    if not cfg.reaction_farming_enabled:
        return
    db: DB = context.bot_data["db"]
    mru = update.message_reaction
    if not mru or not mru.user:
        return
    user = mru.user
    if user.is_bot or user.id == cfg.admin_user_id:
        return
    await _ensure_chat_registered(context, db, mru.chat)
    if not _se_modera(db, cfg, mru.chat.id):
        return
    # Guard whitelist: users marcados como inmunes no disparan reaction-farming
    if db.is_whitelisted(mru.chat.id, user.id):
        return
    # Incluye tanto emojis estándar como custom_emoji_id (Telegram premium)
    new_emojis: list[str] = []
    for r in (mru.new_reaction or []):
        if hasattr(r, "emoji") and r.emoji:
            new_emojis.append(r.emoji)
        elif hasattr(r, "custom_emoji_id") and r.custom_emoji_id:
            new_emojis.append(f"custom:{r.custom_emoji_id}")
    db.record_reaction(mru.chat.id, user.id, mru.message_id, new_emojis)

    # Si user nunca ha escrito mensajes y ha reaccionado mucho en ventana → ban
    total_msgs = db.total_msgs_user(user.id)
    if total_msgs > 0:
        return
    since = react_det.window_start_ts(cfg.reaction_threshold_seconds)
    count = db.reactions_in_window(user.id, since)
    hit = react_det.check(
        user_id=user.id, total_msgs_user=total_msgs,
        reactions_in_window=count,
        threshold_count=cfg.reaction_threshold_count,
        threshold_seconds=cfg.reaction_threshold_seconds,
    )
    if not hit:
        return
    if db.is_suppressed(user.id, hit.rule):
        return
    decision = decide(
        [hit], cfg.ban_score, cfg.kick_score, cfg.mute_score,
        cfg.first_msg_attack_action, is_first_msg_attack=False,
    )
    await _apply_action(
        context, db, cfg,
        chat_id=mru.chat.id, chat_title=mru.chat.title,
        user_id=user.id, username=user.username,
        # None: mru.message_id es el mensaje AL QUE se reaccionó, de otra persona; se
        # copiaba al aviso como si fuera suyo y se borraba del grupo (auditoría, L57).
        message_id=None, decision=decision,
        original_text=t("hdl.reaction_farming_text", count=count,
                        seconds=cfg.reaction_threshold_seconds),
        first_name=user.first_name,
    )
    # Solo si el ban se aplicó de verdad (ni modo sombra ni admin del grupo).
    if not cfg.shadow and db.is_banned(user.id):
        await retirar_reacciones(context.bot, db, user.id)


# ---------------- Aplicar acción ----------------


_ADMIN_CACHE_MAX = 5000
_TRUST_CACHE_MAX = 10000
_TRUST_CACHE_TTL = 60  # segundos


def _trust_score_cached(context: ContextTypes.DEFAULT_TYPE, db: DB,
                        chat_id: int, user_id: int) -> int:
    """Trust score con cache TTL 60s. Evita N queries SQL por cada mensaje."""
    cache = context.bot_data.setdefault("_trust_cache", {})
    key = (chat_id, user_id)
    now = time.time()
    entry = cache.get(key)
    if entry and entry[1] > now:
        return entry[0]
    score = db.user_trust_score(chat_id, user_id)
    # Bound del cache
    if len(cache) >= _TRUST_CACHE_MAX:
        expired = [k for k, (_, exp) in cache.items() if exp <= now]
        for k in expired:
            cache.pop(k, None)
        if len(cache) >= _TRUST_CACHE_MAX:
            oldest_half = sorted(cache.items(), key=lambda kv: kv[1][1])[: len(cache) // 2]
            for k, _ in oldest_half:
                cache.pop(k, None)
    cache[key] = (score, now + _TRUST_CACHE_TTL)
    return score


def invalidate_trust_cache(context: ContextTypes.DEFAULT_TYPE, chat_id: int, user_id: int) -> None:
    """Invalida el cache de trust para un user (llamar tras añadir/quitar warns)."""
    cache = context.bot_data.get("_trust_cache")
    if cache:
        cache.pop((chat_id, user_id), None)


_NO_ES_MIEMBRO = ("member not found", "user not found", "user_not_participant",
                  "participant_id_invalid")


def _no_es_miembro(exc: Exception) -> bool:
    """¿Telegram ha dicho expresamente que esa persona no está en el chat?"""
    texto = (getattr(exc, "message", None) or str(exc)).lower()
    return any(m in texto for m in _NO_ES_MIEMBRO)


async def _is_admin_of_chat(context: ContextTypes.DEFAULT_TYPE, chat_id: int, user_id: int) -> bool:
    """Comprueba si el user es admin/owner del chat. Resultado se cachea por (chat,user) durante 5 min.

    Purga entries expiradas si el cache supera _ADMIN_CACHE_MAX, evitando crecimiento
    indefinido en grupos muy activos con miles de users distintos.
    """
    cache = context.bot_data.setdefault("_admin_cache", {})
    key = (chat_id, user_id)
    now = time.time()
    if key in cache and cache[key][1] > now:
        return cache[key][0]
    try:
        member = await context.bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        is_admin = member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except TelegramError as exc:
        # «No es miembro» NO es una duda: es una respuesta, y la contraria a la que
        # se asumía. Quien no está en el grupo no puede ser admin de él. Caso real
        # (25/30-sep-2026): un spammer fichado en lols.bot que ya se había ido de
        # Windows 10 lo encontraba el repaso cada 6 h, el ban se paraba aquí por
        # «se asume admin», y así 27 veces en una semana sin quedar nunca baneado,
        # libre para volver. Solo esta respuesta concreta se toma como «no admin»;
        # cualquier otro fallo sigue cayendo del lado seguro de abajo.
        if _no_es_miembro(exc):
            cache[key] = (False, now + 300)
            return False
        log.warning("is_admin_of_chat: no se pudo comprobar chat=%s user=%s (%s); "
                    "se asume admin y NO se actúa", chat_id, user_id, exc)
        return True
    except Exception as exc:  # noqa: BLE001
        # FALLA DEL LADO SEGURO: si no se puede comprobar, se asume que SÍ es admin
        # y no se actúa. Antes devolvía False y un fallo transitorio de red bastaba
        # para que la guarda dejara de proteger y se baneara a un admin. La regla
        # del proyecto es que un falso positivo es peor que un falso negativo: el
        # spammer se cazará en su siguiente mensaje, pero un admin baneado no se
        # arregla solo. NO se cachea el resultado, para reintentar la próxima vez.
        log.warning("is_admin_of_chat: no se pudo comprobar chat=%s user=%s (%s); "
                    "se asume admin y NO se actúa", chat_id, user_id, exc)
        return True
    # Bound: si el cache supera el máximo, purga expiradas y, si sigue lleno, descarta la mitad más vieja
    if len(cache) >= _ADMIN_CACHE_MAX:
        expired = [k for k, (_, exp) in cache.items() if exp <= now]
        for k in expired:
            cache.pop(k, None)
        if len(cache) >= _ADMIN_CACHE_MAX:
            oldest_half = sorted(cache.items(), key=lambda kv: kv[1][1])[: len(cache) // 2]
            for k, _ in oldest_half:
                cache.pop(k, None)
    cache[key] = (is_admin, now + 300)
    return is_admin


# Reglas de ALTA confianza que pueden generar reporte a Telegram via Telethon.
# Las demás reglas pueden tener FP (url_blocklist, mention solo, script solo) y
# reportarlas baja el "trust" de la cuenta Telethon como reporter.
_REPORTABLE_RULES = frozenset({
    "cas_match",                  # 100% match con lista CAS
    "lols_match",                 # 100% match con lols.bot
    "federation_known_ban",       # ya baneado en federación previa
    "reaction_farming",           # patrón claro de bot lurker
    "forward_first_msg",          # forward desde canal/bot en primer msg
    "first_msg_media",            # foto/video en primer msg (típico spam)
    "learned_similarity",         # similitud con sample previo confirmado
    "obvious_spam_profile",       # perfil con múltiples señales de spammer al entrar
    "bio_spam",                   # bio con invite link + emojis sexuales / commerce
    "inline_buttons_from_user",   # users normales no pueden enviar reply_markup
    "photos_batch_upload",        # fotos de perfil subidas en ráfaga = identidad robada
    "commercial_ad",              # anuncio comercial estructurado (multi-señal)
    "adult_link",                 # anuncio porno con enlace (2+ señales explícitas)
    "web_spam",                   # casino, nudify, inversión falsa… (pedido del admin, 30-dic-2026)
})

# Score mínimo combinado para que un ban genere reporte oficial. Evita
# reportar bans que apenas superan el umbral por una sola regla borderline.
_REPORT_MIN_SCORE = 150


def _is_reportable(decision) -> bool:
    """Decide si un ban debe enviarse a Telegram via channels.reportSpam.

    Requisitos:
      - Al menos una regla disparada está en `_REPORTABLE_RULES`.
      - decision.score >= _REPORT_MIN_SCORE (excepto las reglas single-shot de
        confianza máxima: cas_match, lols_match, federation_known_ban, que
        bypasean el threshold porque ya son 100% certeza por sí solas).

    Nota: `decision.rule` puede ser "regla1+regla2" cuando varias dispararon.
    """
    rules = set((decision.rule or "").split("+"))
    if not (rules & _REPORTABLE_RULES):
        return False
    single_shot = {"cas_match", "lols_match", "federation_known_ban"}
    if rules & single_shot:
        return True
    # Un reporte oficial quema la reputación de la cuenta secundaria, que es
    # justo lo que `_REPORT_MIN_SCORE` quiere proteger. Dos señales de pura forma
    # llegan a 150 sin que nadie haya mirado el contenido: al caso de Kleo
    # (7-sep-2026) se le reportó dos veces siendo una pregunta legítima. Se exige
    # al menos una regla que sí haya mirado lo que el mensaje dice o quién lo manda.
    if not (rules - _REGLAS_DE_FORMA):
        return False
    return decision.score >= _REPORT_MIN_SCORE


async def _send_trust_notice(
    context: ContextTypes.DEFAULT_TYPE,
    db: DB,
    cfg: Config,
    msg,
    user,
    rules: list[str],
    reason: str,
    proposed_action: str,
    trust: int,
    avala_historial: bool = True,
) -> int | None:
    """Aviso al admin cuando se ha decidido NO castigar algo que había saltado.

    Devuelve el id del privado enviado (None si no se manda).

    `avala_historial` elige la cabecera y el pie, y **no es cosmético**: de los
    cuatro sitios que mandan este aviso, dos lo hacen con el trust por los suelos
    (el perdón por señales de forma y el veto del modelo), y allí «algo raro de
    alguien de confianza» y «su historial le avala» son sencillamente falsos. Caso
    real (19-sep-2026): a un usuario con **confianza 1/10** preguntando por qué su
    PC no se veía a sí misma en la red le salió ese encabezado. Quien manda el
    aviso sabe por qué lo manda, así que lo dice él.

    Antes esto era un silencio total: el bot decidía no tocar a un veterano y no lo
    contaba. Pero una cuenta de confianza puede estar robada, o su dueño puede haber
    compartido algo sin mirar. El admin decide: nada / avisar / banear.

    Solo por privado. Un aviso público sobre un veterano al que el bot ha decidido
    NO castigar haría más daño que el propio mensaje.
    """
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    if not notify_prefs.effective(db, "trust_skip", cfg):
        return
    admin_dm = cfg.admin_notify_chat_id
    if not admin_dm:
        return
    # Un aviso por persona, regla y chat cada media hora. Sin esto, quien escribe
    # varios mensajes seguidos que rozan la misma regla llena el privado de avisos
    # idénticos: medido el 1-sep-2026, **cuatro en 66 segundos** por escribir
    # «@spam» cuatro veces (cada `@algo` que no resuelve a nadie del grupo cuenta
    # como mención externa). El primero informa; los tres siguientes son ruido, y
    # un aviso que se acaba ignorando es peor que no tenerlo.
    #
    # No se pierde nada: los gentle_warn se siguen registrando TODOS en
    # `moderation_log`, que es donde se consultan.
    cache = context.bot_data.setdefault(_CLAVE_AVISO_TRUST, {})
    clave = (msg.chat_id, user.id, tuple(sorted(rules)))
    ahora = time.time()
    if ahora - cache.get(clave, 0.0) < _AVISO_TRUST_CADA_S:
        log.info("trust_notice: repetido para user=%s (%s), no se reenvía",
                 user.id, ",".join(sorted(rules)))
        return
    cache[clave] = ahora
    for k, visto in list(cache.items()):
        if ahora - visto > _AVISO_TRUST_CADA_S * 4:
            del cache[k]
    reenviado = await _reenviar_si_no_se_cita(context, db, cfg, msg)
    texto = msg.text or msg.caption or t("hdl.no_text_arriba" if reenviado else "hdl.no_text")
    # El enlace va al MENSAJE, no al perfil, y esto es un privado al admin: la
    # regla de «sin enlaces clicables» es para lo que se publica en el grupo.
    url = _enlace_al_mensaje(msg)
    info = t(
        "hdl.trust_notice_dm",
        cabecera=t("hdl.tn.head_trusted" if avala_historial else "hdl.tn.head_no_evidence"),
        pie=t("hdl.tn.foot_trusted" if avala_historial else "hdl.tn.foot_no_evidence"),
        # Sin permalink (grupo básico) la línea entera desaparece: nunca un
        # `<a href="None">` ni un `{link}` a medio rellenar.
        enlace=t("hdl.enlace_al_msg", url=url) if url else "",
        uid=user.id,
        # Todo lo que viene de fuera se escapa: el TÍTULO del canal de origen entra
        # en `reason` y lo elige quien monta el canal de spam. Un canal llamado
        # «<b>Signals» dejaba el HTML sin cerrar, Telegram rechazaba el mensaje
        # entero y el aviso se perdía en silencio: el spammer decidía si te enterabas.
        name=enlaces.al_perfil(user.id, _h.escape((user.first_name or "user")[:40]), user.username),
        trust=_trust.render_trust(trust) + _porque_confianza(db, msg.chat_id, user.id),
        chat=_h.escape(str(msg.chat.title or msg.chat_id)),
        rules=_h.escape(", ".join(rules)),
        action=_h.escape(proposed_action),
        reason=_h.escape(reason),
        text=_h.escape(texto[:600]),
    )
    # callback_data: tnote:<nada|warn|ban>:CHAT:USER:MSG (dentro de los 64 bytes)
    base = f"{msg.chat_id}:{user.id}:{msg.message_id}"
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton(t("hdl.btn.tn_nothing"), callback_data=f"tnote:nada:{base}"),
        InlineKeyboardButton(t("hdl.btn.tn_warn"), callback_data=f"tnote:warn:{base}"),
        InlineKeyboardButton(t("hdl.btn.tn_ban"), callback_data=f"tnote:ban:{base}"),
    ], [notify_prefs.mute_button("trust_skip")]])
    try:
        enviado = await equipo.enviar(
            context.bot, db, cfg, msg.chat_id, text=info, parse_mode="HTML", reply_markup=kb,
            disable_web_page_preview=True,
            # Suena si un veterano habría caído baneado o expulsado (¿cuenta robada?);
            # el aviso suave y los perdones por falta de evidencia llegan callados.
            disable_notification=notify_prefs.sin_sonido(
                db, importante=proposed_action in ("ban", "kick") and avala_historial),
        )
    except TelegramError as exc:
        log.warning("trust notice DM fallo: %s", exc)
        return None
    await mensaje_borrado.apuntar(context.bot, db, enviado, msg.chat_id, msg.message_id, url, info, kb)
    return getattr(enviado, "message_id", None)


async def _aviso_resuelto_al_editar(context, db: DB, msg, user) -> None:
    """El autor corrigió editando lo que provocó un aviso suave: se da por resuelto.

    El privado se EDITA (no avisa) en vez de borrarse: si ya lo leíste no desaparece
    sin explicación, y se queda lo que decía antes, por si era una cuenta robada
    borrando el rastro. Sin botones, porque ya no hay nada que decidir. El aviso del
    grupo sí se borra: hablaba de algo que ya no está.

    Solo llega aquí lo del aviso suave (mención o enlace de alguien de confianza),
    que es lo único que se registra en `avisos_admin`: lo que el bot habría baneado
    no se da por bueno porque se edite.
    """
    row = db.pop_aviso_admin(msg.chat_id, msg.message_id)
    if row is None:
        return
    url = _enlace_al_mensaje(msg)
    texto = t(
        "hdl.tn_corregido",
        name=_h.escape((user.first_name or "user")[:40]), uid=user.id,
        chat=_h.escape(str(msg.chat.title or msg.chat_id)),
        enlace=t("hdl.enlace_al_msg", url=url) if url else "",
        antes=_h.escape((row["texto"] or "")[:300]),
    )
    # El del dueño y las copias de su equipo (L76).
    if not await equipo.editar_todos(context.bot, db, row["admin_chat_id"], row["aviso_msg_id"], texto):
        log.info("aviso corregido: no se pudo editar el privado %s", row["aviso_msg_id"])
    if row["publico_msg_id"]:
        try:
            await context.bot.delete_message(chat_id=msg.chat_id, message_id=row["publico_msg_id"])
        except TelegramError:
            pass   # el aviso suave se borra solo a los 5 min: puede que ya no esté
        db.olvidar_gentle_warning(msg.chat_id, msg.message_id, row["publico_msg_id"])
    log.info("aviso suave resuelto: user=%s corrigió msg=%s editando en chat=%s",
             user.id, msg.message_id, msg.chat_id)


async def on_trust_notice_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Botones nada / avisar / banear del aviso de trust alto."""
    q = update.callback_query
    if q is None:
        return
    cfg: Config = context.bot_data["cfg"]
    db: DB = context.bot_data["db"]
    try:
        _, verdicto, chat_s, user_s, msg_s = q.data.split(":", 4)
        chat_id, user_id, msg_id = int(chat_s), int(user_s), int(msg_s)
    except Exception as exc:  # noqa: BLE001
        await q.answer(t("hdl.callback_invalid", error=exc))
        return
    # Decide el dueño o alguien de su equipo (L76); la primera decisión gana.
    if not await equipo.puede_decidir(context, q, chat_id) or not await equipo.reclamar(context, q):
        return
    por = q.from_user.id
    # Ya has decidido: una corrección posterior no reescribe ese aviso.
    db.pop_aviso_admin(chat_id, msg_id)

    if verdicto == "nada":
        db.log_action(
            chat_id=chat_id, user_id=user_id, username=None, message_id=msg_id,
            rule="admin_trust_notice", action="noop", score=0,
            mode=("shadow" if cfg.shadow else "active"), payload={"via": "trust_notice", "por": por},
        )
        await q.answer(t("hdl.tn_ack_nothing"))
        await equipo.firmar(context, q, t("eq.r.tn_nada"))
        return

    if verdicto == "warn":
        # Misma vía que /warn: publica en el grupo, borra el mensaje y ejecuta la
        # acción configurada si se llega al límite. Antes solo apuntaba el warn en
        # la BD: el usuario no se enteraba y su tercer aviso de tres no sancionaba.
        from . import warns_mod
        objetivo = None
        try:
            miembro = await context.bot.get_chat_member(chat_id=chat_id, user_id=user_id)
            objetivo = miembro.user
        except TelegramError as exc:
            log.debug("trust notice warn: no se pudo leer el miembro %s: %s", user_id, exc)
        n = await warns_mod.aplicar_warn(
            context, chat_id=chat_id, target_id=user_id, target_user=objetivo,
            by_admin=por, reason=t("hdl.tn_warn_reason"),
            target_msg_id=msg_id,
        )
        db.log_action(
            chat_id=chat_id, user_id=user_id, username=None, message_id=msg_id,
            rule="admin_trust_notice", action="warn", score=0,
            mode=("shadow" if cfg.shadow else "active"),
            payload={"via": "trust_notice", "n": n, "por": por},
        )
        await q.answer(t("hdl.tn_ack_warn", n=n))
        await equipo.firmar(context, q, t("eq.r.tn_warn", n=n))
        return

    # banear: se borra el mensaje y se federa, igual que cualquier otro ban.
    # El borrado va DETRÁS de la guarda de shadow: en modo prueba el bot no toca
    # nada del grupo, y aquí se estaba saltando esa regla.
    if not cfg.shadow:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=msg_id)
        except TelegramError:
            pass
    if equipo.solo_su_grupo(context, q):
        # Se apuntó solo a los avisos: su ban vale en este grupo (L78), y al dueño le
        # queda el botón para extenderlo.
        await ban_en_un_grupo(context.bot, db, user_id, chat_id, rule="admin_trust_notice",
                              shadow=cfg.shadow, message_id=msg_id,
                              payload={"via": "trust_notice", "por": por})
        await q.answer(t("hdl.tn_ack_ban"))
        await equipo.firmar(context, q, t("eq.r.ban_su_grupo"),
                            queda=equipo.boton_extender(chat_id, user_id))
        return
    await federate_ban(
        context.bot, db, user_id=user_id, reason=t("hdl.tn_ban_reason"),
        rule="admin_trust_notice", triggered_in_chat=chat_id, shadow=cfg.shadow,
    )
    # Auditoría obligatoria: sin esto el ban no salía en /recent ni en /stats, y el
    # único rastro era el `noop_trust` de cuando se envió el aviso, que dice
    # exactamente lo contrario de lo que acabó pasando.
    db.log_action(
        chat_id=chat_id, user_id=user_id, username=None, message_id=msg_id,
        rule="admin_trust_notice", action="ban", score=0,
        mode=("shadow" if cfg.shadow else "active"), payload={"via": "trust_notice", "por": por},
    )
    await q.answer(t("hdl.tn_ack_ban"))
    await equipo.firmar(context, q, t("eq.r.tn_ban"))


async def _send_review_request(
    context: ContextTypes.DEFAULT_TYPE,
    db: DB,
    msg,
    user,
    rules: list[str],
    reason: str,
    proposed_action: str,
    trust: int,
) -> None:
    """Publica aviso público breve y DM al admin con botones legítimo/spam.

    Si el admin pulsa "Legítimo": añade msg a samples ham, borra aviso, suprime regla.
    Si pulsa "Spam": añade a samples spam, ejecuta ban + delete + cleanup.
    """
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    cfg: Config = context.bot_data["cfg"]
    chat_id = msg.chat_id
    msg_id = msg.message_id
    user_id = user.id

    # 1) Aviso público breve (autoborrado 6h)
    aviso_txt = t("hdl.review_public_notice")
    try:
        public = await context.bot.send_message(
            chat_id=chat_id, text=aviso_txt, parse_mode="HTML",
            reply_to_message_id=msg_id, disable_notification=True,
        )
        if public is not None:
            borrado_diferido.programar(
                context, chat_id, public.message_id, 6 * 3600,
                nombre=f"del_review_aviso_{chat_id}_{public.message_id}")
    except TelegramError as exc:
        log.warning("review aviso send fallo: %s", exc)
        public = None

    # 2) DM al admin con copia del msg + botones
    admin_dm = cfg.admin_notify_chat_id
    if not admin_dm:
        return
    public_msg_id = public.message_id if public else 0
    # Se registra como los avisos suaves: «este aviso del bot va con ese mensaje».
    # Así, si el mensaje se borra SIN pasar por los botones (a mano, o por la
    # limpieza de un ban), la cascada de borrados se lleva también el aviso, en vez
    # de dejar «un administrador lo revisará» respondiendo a un «mensaje eliminado».
    if public is not None:
        try:
            db.add_gentle_warning(chat_id, msg_id, public.message_id, user_id)
        except Exception as exc:  # noqa: BLE001
            log.debug("no se pudo registrar el aviso de revisión: %s", exc)
    reenviado = await _reenviar_si_no_se_cita(context, db, cfg, msg)
    text = msg.text or msg.caption or t("hdl.no_text_arriba" if reenviado else "hdl.no_text")
    name = (user.first_name or "user")[:40]
    _url_rev = _enlace_al_mensaje(msg)
    info = t(
        "hdl.review_dm",
        enlace=t("hdl.enlace_al_msg", url=_url_rev) if _url_rev else "",
        uid=user_id,
        # Mismo motivo que en _send_trust_notice: `reason` y el nombre los controla
        # quien manda el mensaje. Sin escapar, un `<b>` suelto tumba el aviso entero.
        name=_h.escape(name),
        trust=_trust.render_trust(trust) + _porque_confianza(db, chat_id, user_id),
        chat=_h.escape(str(msg.chat.title or chat_id)),
        rules=_h.escape(", ".join(rules)),
        action=_h.escape(proposed_action),
        reason=_h.escape(reason),
        text=_h.escape(text[:600]),
    )
    # callback_data: prev:legit:CHAT:USER:MSG:PUBLIC  /  prev:spam:CHAT:USER:MSG:PUBLIC
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton(t("hdl.btn.legit"), callback_data=f"prev:legit:{chat_id}:{user_id}:{msg_id}:{public_msg_id}"),
        InlineKeyboardButton(t("hdl.btn.spam"), callback_data=f"prev:spam:{chat_id}:{user_id}:{msg_id}:{public_msg_id}"),
    ]])
    try:
        enviado = await equipo.enviar(
            context.bot, db, cfg, chat_id, text=info, parse_mode="HTML",
            reply_markup=kb,
            disable_web_page_preview=True,
            disable_notification=notify_prefs.sin_sonido(db, importante=True),
        )
    except TelegramError as exc:
        log.warning("review DM admin fallo: %s", exc)
        return
    await mensaje_borrado.apuntar(context.bot, db, enviado, chat_id, msg_id, _url_rev, info, kb)


def _ensenar(db: DB, cfg: Config, chat_id: int, user_id: int, text: str, label: str) -> None:
    """Guarda un mensaje que el dueño ha juzgado como muestra del clasificador."""
    if not text or len(text) < 5:
        return
    norm = learning.normalize(text)
    db.add_sample(
        text_norm=norm, text_hash=learning.text_hash(norm), label=label,
        added_by=cfg.admin_user_id, chat_id=chat_id, source_user=user_id,
    )


async def on_pending_review_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Maneja botones Legítimo/Spam del DM admin sobre msgs en review."""
    q = update.callback_query
    if q is None:
        return
    cfg: Config = context.bot_data["cfg"]
    db: DB = context.bot_data["db"]
    try:
        _, verdict, chat_s, user_s, msg_s, public_s = q.data.split(":", 5)
        chat_id = int(chat_s)
        user_id = int(user_s)
        msg_id = int(msg_s)
        public_id = int(public_s)
    except Exception as exc:  # noqa: BLE001
        await q.answer(t("hdl.callback_invalid", error=exc))
        return
    if not await equipo.puede_decidir(context, q, chat_id) or not await equipo.reclamar(context, q):
        return
    # Enseñar al clasificador es del dueño (L76): lo de su equipo actúa, pero no aprende.
    aprende = q.from_user.id == cfg.admin_user_id

    # El texto del mensaje REVISADO, no el último de la persona (auditoría, L57):
    # `last_msg_text` era el último que escribió, y en 4 de 5 revisiones ya era otro;
    # «Legítimo» podía guardar como bueno el spam que vino después. Si no se tiene
    # el revisado (o es de otra persona), no se aprende nada.
    seen = db.get_seen(chat_id, user_id)
    guardado = db.mensaje_reciente(chat_id, msg_id)
    text = guardado[1] if guardado and guardado[0] == user_id else ""

    if verdict == "legit":
        # Añadir a samples ham + borrar aviso público (no suprime reglas: eso lo da la confianza)
        if aprende:
            _ensenar(db, cfg, chat_id, user_id, text, "ham")
        # Borrar el aviso público
        if public_id:
            try:
                await context.bot.delete_message(chat_id=chat_id, message_id=public_id)
            except TelegramError:
                pass
        db.delete_gentle_warning(chat_id, msg_id)
        await equipo.firmar(context, q, t("hdl.review_legit_suffix"))
        await q.answer(t("hdl.review_legit_toast"))
        db.log_action(
            chat_id=chat_id, user_id=user_id, username=None,
            message_id=msg_id, rule="review_resolved", action="noop_legit",
            score=0, mode=("shadow" if cfg.shadow else "active"),
            payload={"verdict": "legit", "por": q.from_user.id},
        )
        return

    # verdict == "spam": ejecutar ban federado + delete + samples spam
    if aprende:
        _ensenar(db, cfg, chat_id, user_id, text, "spam")
    # Borrar msg original + ban federado (o solo aquí, si decide un apuntado: L78)
    solo = equipo.solo_su_grupo(context, q)
    decision = Decision(
        action="ban", score=200, rule="manual_admin_ban",
        reason=t("reason.review_confirmed_spam"),
        payload={"via": "pending_review", "por": q.from_user.id, **({"solo_aqui": True} if solo else {})},
    )
    await _apply_action(
        context, db, cfg, chat_id=chat_id, chat_title=None,
        user_id=user_id, username=None, message_id=msg_id,
        decision=decision, original_text=text,
        first_name=(seen["first_name"] if seen else None),
    )
    if not cfg.shadow and not solo:
        # Lo confirmas tú: sus enlaces quedan fichados (`destinos`). Un ban de un grupo
        # solo no ficha para todos.
        destinos.aprender_de_ban(db, user_id, text, "manual_review_ban")
    # TODOS sus avisos de «un admin lo revisará», no solo el de este mensaje.
    # Caso real (26-sep-2026): una cuenta mandó cuatro reenvíos de spam, se abrieron
    # tres revisiones y al pulsar «Spam» en una se borró solo su aviso; los otros dos
    # quedaron respondiendo a un «mensaje eliminado».
    avisos = set(db.pop_avisos_de_usuario(chat_id, user_id))
    if public_id:
        avisos.add(public_id)
    for aviso in avisos:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=aviso)
        except TelegramError:
            pass
    if solo:
        await equipo.firmar(context, q, t("eq.r.spam_su_grupo"),
                            queda=equipo.boton_extender(chat_id, user_id))
    else:
        await equipo.firmar(context, q, t("hdl.review_spam_suffix"))
    await q.answer(t("hdl.review_spam_toast"))


async def _moderate_bot_message(context, db, cfg, msg, user) -> None:
    """Modera un mensaje de un BOT externo miembro del grupo. Si tiene botones
    inline (spam típico) o URL en blocklist → ban federado del bot + delete.
    Silencioso (auto-ban). Los bots legítimos sin spam no disparan nada."""
    # Un bot solo escribe aquí si lo metió un admin (regla del admin, 5-nov-2026).
    # El que no es miembro es un bot INVITADO (contesta porque alguien lo mencionó):
    # fuera, lo llame quien lo llame. Se deja traza siempre, porque no está
    # comprobado que la Bot API los entregue: la primera línea de este log lo dirá.
    if user.id in bots_invitados.REMITENTES_DE_TELEGRAM:
        return
    llamado_por = bots_invitados.llamante(msg)
    if llamado_por is not None or not await bots_invitados.es_miembro(
            context.bot, msg.chat_id, user.id):
        log.info("bot invitado @%s (id=%s) llamado por user=%s chat=%s msg=%s (Bot API)",
                 user.username, user.id, llamado_por, msg.chat_id, msg.message_id)
        if bots_invitados.marcar(msg.chat_id, msg.message_id):
            await _banear_bot_invitado(
                context, db, cfg, chat_id=msg.chat_id, chat_title=msg.chat.title,
                message_id=msg.message_id, bot_user=user, llamado_por=llamado_por,
                texto=msg.text or msg.caption, via="bot_api",
            )
        return
    hits = []
    # OJO: NO se usa buttons_det aquí. Los botones inline son señal de spam cuando
    # los manda un HUMANO (no puede crearlos: implica forward de canal promocional),
    # pero en un BOT son su forma normal de trabajar. Aplicarlo a bots baneaba a
    # bots de moderación legítimos: caso real, @MissRose_bot expulsada de 4 grupos
    # por publicar su aviso de warn, que lleva un botón, tras 685 mensajes buenos.
    # Para un bot solo cuentan señales de spam REAL:
    hits.append(url_det.check(msg, cfg.url_blocklist, is_first_msg=True, fichados=destinos.fichados(db),
                              menciones=False))
    hits.append(comad_det.check(msg, is_first_msg=True))
    real = [h for h in hits if h]
    if not real:
        return
    rule = "+".join(h.rule for h in real)
    score = sum(h.score for h in real)
    log.info("BOT spam user=%s (@%s) chat=%s reglas=%s → ban directo",
             user.id, user.username, msg.chat_id, rule)
    decision = Decision(
        action="ban", score=score, rule=real[0].rule,
        reason=t("reason.external_bot_spam", rules=rule),
        payload={"is_bot": True, "rules": [h.rule for h in real]},
    )
    await _apply_action(
        context, db, cfg, chat_id=msg.chat_id, chat_title=msg.chat.title,
        user_id=user.id, username=user.username, message_id=msg.message_id,
        decision=decision, original_text=(msg.text or msg.caption),
        first_name=user.first_name,
    )


async def _moderate_channel_message(context, db, cfg, msg) -> None:
    """Modera un mensaje publicado EN NOMBRE DE UN CANAL (sender_chat) en un grupo
    de discusión/comentarios. Solo actúa ante reglas FUERTES (botones inline, URL en
    blocklist, anuncio comercial): banea al canal con banChatSenderChat + borra.

    Se descartan antes (no son spam):
      - el post auto-reenviado que encabeza el hilo de comentarios (is_automatic_forward),
      - los admins anónimos, que postean "como el propio grupo" (sender_chat == chat).
    Falsos positivos > negativos: un canal legítimo que comente sin disparar reglas
    fuertes no se toca.
    """
    sc = getattr(msg, "sender_chat", None)
    if sc is None:
        return
    if getattr(msg, "is_automatic_forward", False):
        return  # post del canal vinculado que abre el hilo: legítimo
    if sc.id == msg.chat_id:
        return  # admin anónimo del grupo posteando "como el grupo"
    if msg.chat.type in ("group", "supergroup"):
        await _ensure_chat_registered(context, db, msg.chat)
    if not _se_modera(db, cfg, msg.chat_id):
        return
    msg, _ = _con_contenido_extra(msg)
    hits = [
        buttons_det.check(msg),
        url_det.check(msg, cfg.url_blocklist, is_first_msg=True, fichados=destinos.fichados(db)),
        comad_det.check(msg, is_first_msg=True),
        contact_det.check(msg, _chat_allowed_scripts(db, msg.chat_id, cfg),
                              cfg.non_latin_ratio_threshold),
    ]
    real = [h for h in hits if h]
    if not real:
        return
    rule = "channel_sender+" + "+".join(h.rule for h in real)
    score = sum(h.score for h in real)
    sc_name = sc.title or (f"@{sc.username}" if sc.username else str(sc.id))
    mode = "shadow" if cfg.shadow else "active"
    log.info("CHANNEL spam sender_chat=%s (%s) chat=%s reglas=%s → ban canal (%s)",
             sc.id, sc_name, msg.chat_id, rule, mode)
    # Auditado ANTES de borrar (antispam-conventions; auditoría, L57).
    db.log_action(
        chat_id=msg.chat_id, user_id=sc.id, username=(sc.username or None),
        message_id=msg.message_id, rule=rule, action="ban", score=score, mode=mode,
        payload={"sender_chat": True, "title": sc.title, "rules": [h.rule for h in real],
                 "texto": (msg.text or msg.caption or "")[:1000]},
    )
    if not cfg.shadow:
        try:
            await context.bot.ban_chat_sender_chat(chat_id=msg.chat_id, sender_chat_id=sc.id)
        except TelegramError as exc:
            log.warning("ban_chat_sender_chat fallo chat=%s sc=%s: %s", msg.chat_id, sc.id, exc)
        try:
            await context.bot.delete_message(chat_id=msg.chat_id, message_id=msg.message_id)
        except TelegramError as exc:
            log.debug("delete channel-sender msg fallo: %s", exc)
    if cfg.admin_notify_chat_id:
        prefix = t("hdl.shadow_prefix") if cfg.shadow else ""
        try:
            await equipo.enviar(
                context.bot, db, cfg, msg.chat_id,
                text=t(
                    "hdl.channel_banned",
                    prefix=prefix,
                    chat=_h.escape(msg.chat.title or str(msg.chat_id)),
                    channel=_h.escape(sc_name),
                    channel_id=sc.id,
                    rule=_h.escape(rule),
                ),
                parse_mode="HTML", disable_web_page_preview=True,
                disable_notification=notify_prefs.sin_sonido(db, importante=False),
            )
        except TelegramError:
            pass


# Un anuncio con el enlace de referido de quien lo publica es ban directo, sin
# pasar por la confianza: el caso que lo originó era un miembro de 2025.
SCORE_REFERIDO_VIA_BOT = 100


def _botones_para_aviso(msg, tope: int = 5) -> str:
    """Los botones del mensaje, uno por línea, para el aviso privado al admin."""
    lineas = []
    for row in getattr(getattr(msg, "reply_markup", None), "inline_keyboard", None) or []:
        for btn in row:
            linea = f"• «{_h.escape(getattr(btn, 'text', '') or '?')}»"
            url = getattr(btn, "url", None)
            if url:
                linea += f" → <code>{_h.escape(url)}</code>"
            lineas.append(linea + "\n")
    return "".join(lineas[:tope])


async def _moderate_via_bot_message(context, db, cfg, msg, user) -> bool:
    """Mensaje posteado por un user VÍA inline bot. Con su enlace de referido en un
    botón → ban (ver `inline_buttons.enlaces_de_referido`). Con otros botones, solo
    borra y avisa al admin: puede ser una encuesta o un juego. Devuelve True si actuó."""
    bhit = buttons_det.check(msg)
    if not bhit:
        return False
    # El dueño del bot y la lista blanca siguen el camino normal, que los deja pasar.
    # Los admins del chat los protege la guarda de `_apply_action`.
    if user.id == cfg.admin_user_id or db.is_whitelisted(msg.chat_id, user.id):
        return False
    via = getattr(msg, "via_bot", None)
    via_uname = getattr(via, "username", None) if via else None
    referidos = buttons_det.enlaces_de_referido(msg, user.id)
    if referidos:
        log.info("via_bot referido user=%s (@%s) chat=%s bot=@%s → ban",
                 user.id, user.username, msg.chat_id, via_uname)
        # `_apply_action` copia el mensaje al privado ANTES de borrarlo: así el admin
        # ve qué se publicó (el aviso de solo borrar no lo enseñaba).
        await _apply_action(
            context, db, cfg, chat_id=msg.chat_id, chat_title=msg.chat.title,
            user_id=user.id, username=user.username, message_id=msg.message_id,
            decision=Decision(
                action="ban", score=SCORE_REFERIDO_VIA_BOT, rule="via_bot_referral",
                reason=t("reason.via_bot_referral", bot=via_uname or "?"),
                payload={"via_bot": via_uname, "urls": referidos[:3]},
            ),
            original_text=(msg.text or msg.caption), first_name=user.first_name,
        )
        return True
    # Copia al privado antes de borrar: sin ella el admin recibía «mensaje borrado»
    # sin poder ver qué era.
    if cfg.admin_notify_chat_id:
        try:
            await equipo.reenviar(context.bot, db, cfg, msg.chat_id, msg.message_id,
                                  disable_notification=notify_prefs.sin_sonido(db, importante=False))
        except TelegramError as exc:
            log.debug("via_bot copia al admin fallo: %s", exc)
    # Borrar el mensaje
    try:
        await context.bot.delete_message(chat_id=msg.chat_id, message_id=msg.message_id)
    except TelegramError as exc:
        log.debug("via_bot delete fallo: %s", exc)
    db.log_action(
        chat_id=msg.chat_id, user_id=user.id, username=user.username,
        message_id=msg.message_id, rule="via_bot_spam", action="delete",
        score=bhit.score, mode=("shadow" if cfg.shadow else "active"),
        payload={"via_bot": via_uname},
    )
    # Avisar al admin (DM) con perfil clicable, para que decida sobre el user
    if cfg.admin_notify_chat_id:
        display = _h.escape(user.first_name or str(user.id))
        try:
            await equipo.enviar(
                context.bot, db, cfg, msg.chat_id,
                text=t(
                    "hdl.via_bot_deleted",
                    chat=_h.escape(str(msg.chat.title or msg.chat_id)),
                    uid=user.id,
                    name=enlaces.al_perfil(user.id, display, user.username),
                    via_bot=via_uname or "?",
                    n_buttons=bhit.payload.get("n_buttons", "?"),
                    botones=_botones_para_aviso(msg),
                ),
                parse_mode="HTML", disable_web_page_preview=True,
                disable_notification=notify_prefs.sin_sonido(db, importante=False),
            )
        except TelegramError:
            pass
    return True


def _antiflood_threshold(
    context: ContextTypes.DEFAULT_TYPE, db: DB, chat_id: int, user_id: int,
) -> int:
    """Mensajes en la ventana que cuentan como flood. Base configurable; veteranos
    y humanos confirmados por el admin tienen más margen (base+4 y base+6)."""
    cfg: Config = context.bot_data["cfg"]
    base = cfg.flood_max_msgs
    if db.flood_is_human_confirmed(chat_id, user_id):
        return base + 6  # el admin ya dijo "no es bot" → más libertad
    trust = _trust_score_cached(context, db, chat_id, user_id)
    return base + 4 if trust >= 70 else base


def _antiflood_check(
    context: ContextTypes.DEFAULT_TYPE, db: DB, chat_id: int, user_id: int,
) -> bool:
    """True si el user supera su umbral de mensajes en la ventana configurada."""
    cfg: Config = context.bot_data["cfg"]
    window_s = float(cfg.flood_window_s)
    threshold = _antiflood_threshold(context, db, chat_id, user_id)
    log_store = context.bot_data.setdefault("_flood_log", {})
    key = (chat_id, user_id)
    now = time.time()
    if len(log_store) > 5000:
        stale = [k for k, h in log_store.items() if not h or h[-1] < now - window_s]
        for k in stale:
            log_store.pop(k, None)
    history = log_store.get(key)
    if history is None:
        history = deque(maxlen=50)
        log_store[key] = history
    while history and history[0] < now - window_s:
        history.popleft()
    history.append(now)
    if len(history) < threshold:
        return False
    # Anti-doble-disparo: si ya se actuó hace <60s (mismo burst), no repetir
    last_action = context.bot_data.setdefault("_flood_last_action", {})
    if len(last_action) > 5000:
        for k in [k for k, t in last_action.items() if t < now - 600]:
            last_action.pop(k, None)
    if last_action.get(key, 0) > now - 60:
        return False
    last_action[key] = now
    return True


async def _antiflood_apply(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int, user_id: int, user, msg_id: int, thread_id: int | None = None,
) -> None:
    """Mute 6h por flood + aviso público con motivo + (1ª vez) botón es/no-bot al admin."""
    db: DB = context.bot_data["db"]
    cfg: Config = context.bot_data["cfg"]
    # GUARD: nunca antiflood a admin del chat
    if await _is_admin_of_chat(context, chat_id, user_id):
        return
    from telegram import ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup
    mute_hours = cfg.flood_mute_hours
    now = time.time()
    until = int(now) + mute_hours * 3600
    if not cfg.shadow:
        # Un mute sobre alguien EXPULSADO lo DEVUELVE al grupo como restringido.
        # En una ráfaga de flood es fácil que otra regla ya lo haya baneado antes
        # de que llegue este mute, y entonces el mute deshace el ban en silencio.
        if not await verification.restringir_seguro(
                context.bot, db, chat_id, user_id,
                ChatPermissions(can_send_messages=False), "antiflood",
                until_date=until):
            return
    mute_count, review_sent, human_confirmed = db.flood_record_mute(chat_id, user_id, now)
    db.log_action(
        chat_id=chat_id, user_id=user_id, username=getattr(user, "username", None),
        message_id=msg_id, rule="antiflood", action="mute",
        score=50, mode=("shadow" if cfg.shadow else "active"),
        payload={"window_s": cfg.flood_window_s, "mute_hours": mute_hours, "mute_count": mute_count},
    )
    name = _h.escape((getattr(user, "first_name", None) or str(user_id))[:40])
    # Aviso público con motivo (autoborra 1h)
    try:
        sent = await context.bot.send_message(
            chat_id=chat_id,
            text=t("hdl.flood_muted_public", name=name, hours=mute_hours),
            message_thread_id=thread_id,
            parse_mode="HTML", disable_notification=True,
        )
        if sent is not None:
            borrado_diferido.programar(
                context, chat_id, sent.message_id, 3600,
                nombre=f"del_antiflood_{chat_id}_{sent.message_id}")
    except TelegramError:
        pass
    # Botón al admin SOLO la 1ª vez (reincidencia → re-mute sin preguntar).
    if review_sent or human_confirmed:
        return
    admin_dm = cfg.admin_notify_chat_id
    if not admin_dm:
        return
    user_link = enlaces.al_perfil(user_id, name, getattr(user, "username", None))
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton(t("hdl.btn.not_bot"), callback_data=f"flood:human:{chat_id}:{user_id}"),
        InlineKeyboardButton(t("hdl.btn.is_bot"), callback_data=f"flood:bot:{chat_id}:{user_id}"),
    ]])
    try:
        await equipo.enviar(
            context.bot, db, cfg, chat_id,
            text=t(
                "hdl.flood_detected_dm",
                user_link=user_link, uid=user_id, chat_id=chat_id, hours=mute_hours,
            ),
            parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True,
            disable_notification=notify_prefs.sin_sonido(context.bot_data.get("db"), importante=False),
        )
        db.flood_mark_review_sent(chat_id, user_id)
    except TelegramError as exc:
        log.debug("antiflood admin prompt fallo: %s", exc)


async def on_flood_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Botones del aviso de flood: «No es bot» (margen + unmute) / «Es bot» (ban)."""
    query = update.callback_query
    if not query or not query.data or not query.data.startswith("flood:"):
        return
    cfg: Config = context.bot_data["cfg"]
    db: DB = context.bot_data["db"]
    if not query.from_user:
        return
    parts = query.data.split(":")
    if len(parts) != 4:
        await query.answer()
        return
    _, verdict, chat_id_s, user_id_s = parts
    chat_id, user_id = int(chat_id_s), int(user_id_s)
    if verdict not in ("human", "bot"):
        await query.answer()
        return
    if (not await equipo.puede_decidir(context, query, chat_id)
            or not await equipo.reclamar(context, query)):
        return
    if verdict == "human":
        db.flood_confirm_human(chat_id, user_id)
        try:
            await context.bot.restrict_chat_member(
                chat_id=chat_id, user_id=user_id,
                permissions=verification.VERIFIED_PERMISSIONS,
            )
        except TelegramError as exc:
            log.debug("flood unmute fallo user=%s: %s", user_id, exc)
        invalidate_trust_cache(context, chat_id, user_id)
        await query.answer(t("hdl.flood_human_toast"))
        await equipo.firmar(context, query, t("hdl.flood_human_suffix"))
    else:
        solo = equipo.solo_su_grupo(context, query)   # un apuntado banea aquí (L78)
        await _apply_action(
            context, db, cfg, chat_id=chat_id, chat_title=None,
            user_id=user_id, username=None, message_id=None,
            decision=Decision(action="ban", score=200, rule="flood_confirmed_bot",
                              reason=t("reason.flood_confirmed_bot"),
                              payload={"por": query.from_user.id,
                                       **({"solo_aqui": True} if solo else {})}),
            original_text=None, first_name=None,
        )
        await query.answer(t("hdl.flood_banned_toast"))
        if solo:
            await equipo.firmar(context, query, t("eq.r.ban_su_grupo"),
                                queda=equipo.boton_extender(chat_id, user_id))
        else:
            await equipo.firmar(context, query, t("hdl.flood_banned_suffix"))


async def _banear_bot_invitado(
    context: ContextTypes.DEFAULT_TYPE, db: DB, cfg: Config, *, chat_id: int,
    chat_title: str | None, message_id: int, bot_user, llamado_por: int,
    texto: str | None, via: str,
) -> None:
    """Ban del bot que escribe sin ser miembro, solo en este grupo y sin frase pública.

    `llamado_por` puede ser None: la sonda tardía y un bot que no trae el campo.
    """
    await _apply_action(
        context, db, cfg, chat_id=chat_id, chat_title=chat_title,
        user_id=bot_user.id, username=getattr(bot_user, "username", None),
        message_id=message_id,
        decision=Decision(
            action="ban", score=100, rule="bot_invitado",
            reason=t("reason.bot_invitado", caller=llamado_por or "?"),
            payload={"is_bot": True, "llamado_por": llamado_por, "via": via,
                     "solo_aqui": True},
        ),
        original_text=texto, first_name=getattr(bot_user, "first_name", None),
    )
    bots_invitados.olvidar(chat_id, bot_user.id)
    username = getattr(bot_user, "username", None)
    llamados = (bots_invitados.anotar_llamada(chat_id, llamado_por, bot_user.id, username)
                if llamado_por else [(bot_user.id, username)])
    señales = _señales_bot_de_spam(
        db, cfg, chat_id, username=username, nombre=getattr(bot_user, "first_name", None),
        texto=texto, llamante=llamado_por, n_llamados=len(llamados))
    if señales:
        try:
            await _bot_de_spam(context, db, cfg, chat_id=chat_id, bots=llamados,
                               llamante=llamado_por, señales=señales)
        except Exception as exc:  # noqa: BLE001 — el ban del bot ya está hecho
            log.warning("bot de spam: fallo al extender el ban chat=%s bot=%s: %s",
                        chat_id, bot_user.id, exc, exc_info=True)


# Quien llama a un bot de spam se banea si su confianza no llega a esto: la misma
# frontera que en `on_message` separa «se actúa» de «revisión humana».
LLAMANTE_TRUST_MAX = 40


def _señales_bot_de_spam(db: DB, cfg: Config, chat_id: int, *, username: str | None,
                         nombre: str | None, texto: str | None, llamante: int | None,
                         n_llamados: int) -> list[str]:
    """Por qué un bot invitado es de spam; vacío si no hay nada más que haber escrito.

    Ninguna mira el tema del mensaje: son las del caso real (7-nov-2026, tres bots con
    el nombre en chino que una cuenta nueva llamó a la vez).
    """
    señales: list[str] = []
    k = destinos.clave_bot(username)
    if k and k in destinos.fichados(db):
        señales.append("fichado")
    if n_llamados >= 2:
        señales.append(f"llamado junto a otros {n_llamados - 1}")
    try:
        permitidos = verification.allowed_scripts_de(db, chat_id, cfg)
        if any(verification._texto_en_otro_alfabeto(x, permitidos) for x in (nombre, texto)):
            señales.append("otro alfabeto")
    except Exception as exc:  # noqa: BLE001
        log.debug("bot de spam: alfabetos ilegibles chat=%s: %s", chat_id, exc)
    if llamante and db.is_banned(llamante):
        señales.append("quien lo llamó está baneado")
    return señales


async def _bot_de_spam(context: ContextTypes.DEFAULT_TYPE, db: DB, cfg: Config, *,
                       chat_id: int, bots: list[tuple[int, str | None]],
                       llamante: int | None, señales: list[str]) -> None:
    """Un bot invitado de spam: ficharlo, banearlo en los demás grupos y a quien lo llamó.

    Pedido del admin (7-nov-2026): adelantarse a que escriba en otro grupo. Se ficha
    como `t.me/<bot>` (mencionarlo en adelante es `bot_fichado`) y se banea en cada grupo
    moderado donde no es miembro; donde lo metió un admin, se queda.
    """
    for bot_id, username in bots:
        destinos.fichar_bot(db, username, bot_id, "bot_invitado")
        if bots_invitados.marcar("preventivo", bot_id):
            await _banear_bot_en_los_demas(context, db, cfg, origen=chat_id, bot_id=bot_id,
                                           username=username, señales=señales)
    if llamante and bots_invitados.marcar("llamante", chat_id, llamante):
        await _banear_llamante(context, db, cfg, chat_id=chat_id, llamante=llamante,
                               bots=bots, señales=señales)


async def _banear_bot_en_los_demas(context: ContextTypes.DEFAULT_TYPE, db: DB, cfg: Config, *,
                                   origen: int, bot_id: int, username: str | None,
                                   señales: list[str]) -> int:
    """Banea un bot de spam en los grupos donde aún no ha escrito. Devuelve cuántos."""
    n = 0
    for cid in db.admin_chats():
        if cid == origen or not _se_modera(db, cfg, cid):
            continue
        if await bots_invitados.es_miembro(context.bot, cid, bot_id):
            continue                      # lo metió un admin (o no se pudo saber): se queda
        modo = "shadow" if cfg.shadow else "active"
        if not cfg.shadow:
            try:
                await context.bot.ban_chat_member(chat_id=cid, user_id=bot_id)
            except TelegramError as exc:
                log.warning("bot de spam: no se pudo banear @%s en chat=%s: %s", username, cid, exc)
                continue
        db.log_action(chat_id=cid, user_id=bot_id, username=username, message_id=None,
                      rule="bot_de_spam_preventivo", action="ban", score=100, mode=modo,
                      payload={"origen": origen, "señales": señales, "is_bot": True})
        n += 1
    log.info("bot de spam @%s (id=%s): baneado de antemano en %d grupos más (%s)%s",
             username, bot_id, n, ", ".join(señales), " [shadow]" if cfg.shadow else "")
    return n


async def _banear_llamante(context: ContextTypes.DEFAULT_TYPE, db: DB, cfg: Config, *,
                           chat_id: int, llamante: int, bots: list[tuple[int, str | None]],
                           señales: list[str]) -> bool:
    """Ban de quien llamó a un bot de spam, si no tiene confianza. True si se actuó."""
    if db.is_banned(llamante):
        return False                      # ya lo cazó su propio mensaje (caso del 7-nov)
    confianza = _trust_score_cached(context, db, chat_id, llamante)
    if confianza >= LLAMANTE_TRUST_MAX:
        log.info("llamó a un bot de spam user=%s chat=%s, pero su confianza es %d: no se banea",
                 llamante, chat_id, confianza)
        return False
    msg_id = db.ultimo_mensaje_de(chat_id, llamante)
    guardado = db.mensaje_reciente(chat_id, msg_id) if msg_id else None
    seen = db.get_seen(chat_id, llamante)
    nombres = ", ".join("@" + u if u else str(b) for b, u in bots)
    await _apply_action(
        context, db, cfg, chat_id=chat_id, chat_title=None, user_id=llamante,
        username=seen["username"] if seen is not None else None, message_id=msg_id,
        decision=Decision(
            action="ban", score=100, rule="llama_bot_de_spam",
            reason=t("reason.llama_bot_de_spam", bots=nombres),
            payload={"bots": [b for b, _u in bots], "señales": señales, "confianza": confianza},
        ),
        original_text=guardado[1] if guardado else None,
        first_name=seen["first_name"] if seen is not None else None,
    )
    return True


async def revisar_bot_desde_mtproto(
    context, *, chat_id: int, message_id: int, bot_id: int, username: str | None,
    first_name: str | None, llamado_por: int | None, texto: str | None,
) -> bool:
    """La cuenta secundaria vio escribir a un bot: misma regla que la ruta de bots.

    Por si la Bot API no entrega los mensajes de un bot invitado (`telethon_bridge`).
    Devuelve True si actuó. Un bot miembro no se toca aquí: ese caso lo ve la Bot API.
    """
    db: DB = context.bot_data["db"]
    cfg: Config = context.bot_data["cfg"]
    if (bot_id == context.bot.id or bot_id in bots_invitados.REMITENTES_DE_TELEGRAM
            or not _se_modera(db, cfg, chat_id)):
        return False
    if llamado_por is None and await bots_invitados.es_miembro(context.bot, chat_id, bot_id):
        return False
    if not bots_invitados.marcar(chat_id, message_id):
        return False
    log.info("bot invitado @%s (id=%s) llamado por user=%s chat=%s msg=%s (cuenta secundaria)",
             username, bot_id, llamado_por, chat_id, message_id)
    await _banear_bot_invitado(
        context, db, cfg, chat_id=chat_id, chat_title=None, message_id=message_id,
        bot_user=SimpleNamespace(id=bot_id, username=username, first_name=first_name),
        llamado_por=llamado_por, texto=texto, via="mtproto",
    )
    return True


async def _safe_cleanup_consecutive(
    context: ContextTypes.DEFAULT_TYPE, chat_id: int, banned_user_id: int,
    banned_msg_id: int | None, banned_msg_ts: float | None = None,
    banned_text: str | None = None,
) -> None:
    """Wrapper que captura excepciones del cleanup en background.

    Sin esto, una excepción dentro del task lanzado con `create_task` se traga
    silenciosamente (no hay await) y queda como Future con exception unhandled.

    Si el mensaje baneado mencionaba bots, la sonda vuelve a pasar más tarde por si
    contestan como bots invitados (`bots_invitados`, caso del 5-nov-2026).
    """
    try:
        await _cleanup_consecutive_after_ban(
            context, chat_id=chat_id, banned_user_id=banned_user_id,
            banned_msg_id=banned_msg_id, banned_msg_ts=banned_msg_ts,
        )
    except Exception as exc:  # noqa: BLE001
        log.warning(
            "cleanup_consecutive task falló user=%s chat=%s: %s",
            banned_user_id, chat_id, exc,
        )
    bots = bots_invitados.mencionados(banned_text)
    if not bots or banned_msg_id is None:
        return
    db: DB = context.bot_data["db"]
    cfg: Config = context.bot_data["cfg"]

    async def _actuar(msg_id: int, autor, texto: str) -> None:
        await _banear_bot_invitado(
            context, db, cfg, chat_id=chat_id, chat_title=None, message_id=msg_id,
            bot_user=autor, llamado_por=banned_user_id, texto=texto, via="sonda",
        )

    try:
        await bots_invitados.barrer(
            context.bot, chat_id, cfg.admin_notify_chat_id, banned_msg_id, bots,
            _actuar, propio_id=context.bot.id,
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("bots_invitados: pasada tardía falló user=%s chat=%s: %s",
                    banned_user_id, chat_id, exc)


async def _cleanup_consecutive_after_ban(
    context: ContextTypes.DEFAULT_TYPE, chat_id: int, banned_user_id: int,
    banned_msg_id: int | None, banned_msg_ts: float | None = None,
    max_probe: int = 8, delay_s: float = 2.5,
) -> int:
    """Tras un ban, sondea msg_ids consecutivos al baneado usando SOLO Bot API.

    Usa `forwardMessage` al admin DM como sonda. La response incluye `forward_origin`
    con el sender del msg en el chat fuente. Si coincide con el baneado, borra del chat.
    Siempre limpia el sondeo del admin DM (no spammea).

    LIMITACIÓN conocida: si el msg consecutivo es un forward desde canal/bot,
    Telegram preserva en la cadena solo el ORIGEN ÚLTIMO (canal), no el intermediario
    (baneado). En esos casos no se puede confirmar sender y NO se actúa (conservador).
    Para esos forwards, el detector `forward_first_msg` actúa en el primer mensaje, así
    que rara vez llegan a esta situación.
    """
    if banned_msg_id is None:
        return 0
    cfg = context.bot_data["cfg"]
    admin_dm = cfg.admin_notify_chat_id
    # Guard: evitar loops (sondear al propio bot o a chat <=0 sería absurdo)
    if not admin_dm or admin_dm <= 0 or admin_dm == context.bot.id:
        log.debug("cleanup_consecutive skip: admin_dm inválido (%s)", admin_dm)
        return 0
    # Cap por hora para no provocar FloodWait al admin_dm (8 probes × N bans/hora puede ser mucho)
    cleanup_log = context.bot_data.setdefault("_cleanup_consecutive_log", deque(maxlen=200))
    now = time.time()
    while cleanup_log and cleanup_log[0] < now - 3600:
        cleanup_log.popleft()
    if len(cleanup_log) >= 50:  # max 50 cleanups/hora (= 400 forwards/hora máx)
        log.warning("cleanup_consecutive rate-limit hora alcanzado, skip user=%s", banned_user_id)
        return 0
    cleanup_log.append(now)
    await asyncio.sleep(delay_s)
    deleted = 0
    consecutive_misses = 0
    for i in range(1, max_probe + 1):
        if i > 1:
            await asyncio.sleep(0.3)  # suavizar ráfaga, evita FloodWait
        probe_id = banned_msg_id + i
        try:
            sent = await context.bot.forward_message(
                chat_id=admin_dm, from_chat_id=chat_id,
                message_id=probe_id, disable_notification=True,
            )
        except TelegramError as exc:
            if "not found" in str(exc).lower():
                consecutive_misses += 1
                if consecutive_misses >= 3:
                    break
                continue
            log.debug("cleanup_consecutive probe %s exc: %s", probe_id, exc)
            continue
        consecutive_misses = 0
        # Identificar sender en el chat fuente vía forward_origin
        sender_id: int | None = None
        origin = getattr(sent, "forward_origin", None)
        if origin is not None:
            su = getattr(origin, "sender_user", None)
            sc = getattr(origin, "sender_chat", None)
            if su is not None:
                sender_id = su.id
            elif sc is not None:
                sender_id = sc.id
        if sender_id is None:
            fwd_from = getattr(sent, "forward_from", None)
            if fwd_from is not None:
                sender_id = fwd_from.id
        should_delete = False
        delete_reason = ""
        text = getattr(sent, "text", None) or getattr(sent, "caption", None) or ""

        # Caso 1: sender confirmado == baneado
        if sender_id == banned_user_id:
            should_delete = True
            delete_reason = "sender confirmado"
        # Para los siguientes casos, nunca borrar si es del propio bot
        elif sender_id == context.bot.id:
            pass
        else:
            # Caso 2: tiene botones inline (reply_markup). Usuarios normales no
            # pueden enviar reply_markup, solo canales/bots. Forward de spam casi seguro.
            rm = getattr(sent, "reply_markup", None)
            has_buttons = bool(rm and getattr(rm, "inline_keyboard", None))
            if has_buttons:
                should_delete = True
                delete_reason = "msg con botones inline (forward de canal/bot)"
            # Caso 3: forward en ventana temporal corta del ban. Cubre canal,
            # chat o user-bot. Para "user" requerimos que sea bot (no humano random).
            elif banned_msg_ts is not None and origin is not None:
                origin_type = getattr(origin, "type", None)
                fwd_date = getattr(sent, "forward_date", None)
                if fwd_date is not None and origin_type in ("channel", "chat", "user"):
                    fwd_ts = fwd_date.timestamp() if hasattr(fwd_date, "timestamp") else float(fwd_date)
                    if abs(fwd_ts - banned_msg_ts) <= 30:
                        if origin_type in ("channel", "chat"):
                            should_delete = True
                            delete_reason = f"forward de canal en ventana ataque ({abs(fwd_ts - banned_msg_ts):.1f}s)"
                        else:
                            # origin_type == "user": solo si es bot (cuenta automatizada)
                            su = getattr(origin, "sender_user", None)
                            if su and getattr(su, "is_bot", False):
                                should_delete = True
                                delete_reason = f"forward de bot en ventana ataque ({abs(fwd_ts - banned_msg_ts):.1f}s)"
            # Caso 4: contenido en script no-latín dominante (>=50%). Cubre
            # msgs en chino/cirílico/etc. sin forward, en ventana temporal.
            if not should_delete and text and banned_msg_ts is not None:
                fwd_date = getattr(sent, "forward_date", None)
                ts_to_check = (
                    (fwd_date.timestamp() if hasattr(fwd_date, "timestamp") else float(fwd_date))
                    if fwd_date is not None else None
                )
                in_window = ts_to_check is not None and abs(ts_to_check - banned_msg_ts) <= 60
                # Si no hay fwd_date (msg directo), aceptamos siempre que estemos
                # en el rango consecutive_id (max_probe=8 garantiza temporal corto).
                if in_window or fwd_date is None:
                    letters = [c for c in text if c.isalpha()]
                    if len(letters) >= 5:
                        non_latin = sum(1 for c in letters if not c.isascii())
                        ratio = non_latin / len(letters)
                        if ratio >= 0.5:
                            should_delete = True
                            delete_reason = f"contenido script no-latín ({ratio:.0%})"
        if should_delete:
            try:
                await context.bot.delete_message(chat_id=chat_id, message_id=probe_id)
                deleted += 1
                log.info(
                    "cleanup_consecutive borró msg=%s user=%s chat=%s (%s)",
                    probe_id, banned_user_id, chat_id, delete_reason,
                )
            except TelegramError as exc:
                log.debug("cleanup_consecutive delete fail msg=%s: %s", probe_id, exc)
        # Siempre limpiar el sondeo del admin DM (incluso si era de otro user, lo borramos)
        try:
            await context.bot.delete_message(chat_id=admin_dm, message_id=sent.message_id)
        except TelegramError:
            pass
    return deleted


AVISO_ADMIN_MAX_CAR = 400


def _aviso_admin_limpio(db: DB, cfg: Config, msg) -> bool:
    """¿Es un «@admin» que solo pide ayuda? Si no, se juzga como cualquier mensaje.

    Fuera: enlaces, menciones a alguien que no sea @admin, reenvíos, botones, vía bot,
    un texto largo o escrito en un alfabeto que el chat no permite (L57).
    """
    texto = msg.text or msg.caption or ""
    if len(texto) > AVISO_ADMIN_MAX_CAR:
        return False
    if (getattr(msg, "forward_origin", None) or getattr(msg, "reply_markup", None)
            or getattr(msg, "via_bot", None)):
        return False
    for ent in list(getattr(msg, "entities", None) or []) + list(getattr(msg, "caption_entities", None) or []):
        tipo = getattr(ent, "type", None)
        if tipo in (MessageEntity.URL, MessageEntity.TEXT_LINK, MessageEntity.TEXT_MENTION):
            return False
        if tipo == MessageEntity.MENTION:
            trozo = trozo_entidad(texto, ent.offset, ent.length)
            if not admin_report._ADMIN_RE.fullmatch(trozo or ""):
                return False
    if "t.me/" in texto.lower() or "http" in texto.lower():
        return False
    try:
        # Sin el propio «@admin»: sus letras latinas rebajaban la proporción y un texto
        # entero en chino detrás de «@admins» pasaba por limpio.
        resto = admin_report._ADMIN_RE.sub(" ", texto)
        if verification._texto_en_otro_alfabeto(resto, verification.allowed_scripts_de(db, msg.chat_id, cfg)):
            return False
    except Exception as exc:  # noqa: BLE001 — sin saber el alfabeto, se juzga entero
        log.debug("aviso @admin: alfabetos ilegibles: %s", exc)
        return False
    return True


def _cas_conocido(db: DB, cfg: Config, user_id: int) -> int:
    """Infracciones en CAS que ya constan en la caché (sin llamar a nadie); 0 si no se sabe."""
    if not getattr(cfg, "cas_enabled", False):
        return 0
    try:
        return int(db.cas_lookup(user_id, CAS_SUMA_S) or 0)
    except Exception:  # noqa: BLE001 — sin el dato, CAS no suma
        return 0


async def _revision_humana(context, db: DB, cfg: Config, chat, user, motivos, sig=None,
                           detalle: str = "") -> None:
    """Revisión humana de una lista externa (CAS con 1 infracción, o lols/CAS sobre un
    veterano): al privado con los botones de sospechosos. Antes solo quedaba una fila
    `noop` y nadie la veía: 49 así, y 6 acabaron baneados después (decisión del admin
    tras la auditoría del 7-nov-2026, L57). Nunca lanza."""
    try:
        await verification._send_suspicious_review(context, db, cfg, chat, user, motivos, sig,
                                                   detalle=detalle)
    except Exception as exc:  # noqa: BLE001
        log.warning("revisión humana: no se pudo avisar de user=%s: %s", getattr(user, "id", "?"), exc)


def _se_federa(cfg, decision: Decision) -> bool:
    """¿Este ban va a todos los grupos? El aviso tiene que decir lo que se hizo."""
    return bool(getattr(cfg, "federation_enabled", False)) and not (decision.payload or {}).get("solo_aqui")


def _chat_del_aviso(db: DB, chat_id: int, chat_title: str | None) -> str:
    """El grupo del aviso, por su nombre y enlazado; el id solo si no se sabe el nombre.

    Lo que llega por la cuenta secundaria no trae título (7-nov-2026: el aviso de
    tres bots invitados decía «Chat: -1001190184646»).
    """
    try:
        titulo = chat_title or db.titulo_chat(chat_id)
        if not titulo:
            return f"<code>{chat_id}</code>"
        return enlaces.al_grupo(chat_id, _h.escape(titulo), db.chat_username(chat_id))
    except Exception:  # noqa: BLE001 — el aviso sale aunque la BD no conteste
        return _h.escape(str(chat_title or chat_id))


def _linea_llamante(db: DB, chat_id: int, payload: dict | None) -> str:
    """«Lo llamó: …» en el aviso de un bot invitado; vacío si no aplica.

    Lo pidió el admin (7-nov-2026): el aviso decía que alguien había mencionado
    al bot, pero no quién, aunque el dato estaba en el payload.
    """
    uid = (payload or {}).get("llamado_por")
    if not uid:
        return ""
    nombre, usuario = str(uid), None
    try:
        seen = db.get_seen(chat_id, int(uid))
        if seen is not None:
            nombre = seen["first_name"] or seen["username"] or nombre
            usuario = seen["username"]
    except Exception:  # noqa: BLE001
        pass
    return t("hdl.llamante_line", quien=enlaces.al_perfil(uid, _h.escape(nombre), usuario), uid=uid)


def _persona_enlazada(user_id: int, first_name: str | None, username: str | None) -> str:
    """La persona de un aviso por privado: nombre con enlace y, si lo tiene, su @."""
    enlace = enlaces.al_perfil(user_id, _h.escape(first_name or username or str(user_id)), username)
    return enlace + (f" (@{username})" if username else "")


async def _perfil_si_se_oculta(context, chat_id: int, user_id: int, first_name: str | None,
                               username: str | None, reenviado) -> str:
    """Si su privacidad impide enlazarla, el aviso lo dice y trae cómo es su perfil (L79)."""
    if username or not equipo.oculta_su_cuenta(reenviado, first_name):
        return ""
    try:
        perfil = await asyncio.wait_for(_perfil_para_aviso(
            context, SimpleNamespace(id=user_id, first_name=first_name), chat_id), 8.0)
    except Exception as exc:  # noqa: BLE001 — incluye el tope; el aviso sale igual
        log.debug("perfil para el aviso user=%s: %s", user_id, exc)
        perfil = ""
    return t("hdl.cuenta_oculta") + perfil


def _boton_no_era_spam(action_id: int):
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    return InlineKeyboardMarkup([[InlineKeyboardButton(
        t("hdl.btn.no_era_spam"), callback_data=f"nospam:{action_id}")]])


async def on_no_era_spam_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """«No era spam» del aviso de un ban: lo deshace en todos los grupos (L79).

    Lo pulsa el dueño o alguien elegido por él. Quien se apuntó solo no: su palabra vale
    en su grupo (L78), y un ban federado no se levanta a medias.
    """
    q = update.callback_query
    if q is None:
        return
    cfg: Config = context.bot_data["cfg"]
    db: DB = context.bot_data["db"]
    try:
        accion = db.get_action(int(q.data.split(":", 1)[1]))
    except ValueError as exc:
        await q.answer(t("hdl.callback_invalid", error=exc))
        return
    if not accion or not accion["user_id"]:
        await q.answer(t("hdl.nospam_sin_fila"), show_alert=True)
        return
    if not await equipo.puede_decidir(context, q, accion["chat_id"]):
        return
    if equipo.solo_su_grupo(context, q):
        await q.answer(t("hdl.nospam_solo_elegidos"), show_alert=True)
        return
    if not await equipo.reclamar(context, q):
        return
    por = q.from_user.id
    res = await no_era_spam(context.bot, db, accion, por=por, shadow=cfg.shadow)
    n = sum(1 for v in res.values() if v in ("ok", "shadow"))
    if por == cfg.admin_user_id:      # enseñar al clasificador es del dueño (L76)
        guardado = db.mensaje_reciente(accion["chat_id"], accion["message_id"])
        if guardado and guardado[0] == accion["user_id"]:
            _ensenar(db, cfg, accion["chat_id"], accion["user_id"], guardado[1], "ham")
    log.info("no era spam: accion=%s user=%s reglas=%s desbaneado en %d/%d chats (por %s)",
             accion["id"], accion["user_id"], accion["rule"], n, len(res), por)
    await q.answer(t("hdl.nospam_hecho"))
    await equipo.firmar(context, q, t("eq.r.no_era_spam", n=n, total=len(res)))


async def _apply_action(
    context: ContextTypes.DEFAULT_TYPE,
    db: DB,
    cfg: Config,
    chat_id: int,
    chat_title: str | None,
    user_id: int,
    username: str | None,
    message_id: int | None,
    decision: Decision,
    original_text: str | None,
    first_name: str | None = None,
) -> None:
    mode = "shadow" if cfg.shadow else "active"

    # GUARD: nunca banear/kickear/mutear admins del propio chat
    if user_id and decision.action in ("ban", "kick", "mute") and not cfg.shadow:
        if await _is_admin_of_chat(context, chat_id, user_id):
            log.warning(
                "GUARD: %s sobre admin user=%s chat=%s rule=%s → noop",
                decision.action, user_id, chat_id, decision.rule,
            )
            decision = Decision(action="noop", score=decision.score,
                                rule=decision.rule,
                                reason=t("reason.admin_immune_prefix") + " " + decision.reason,
                                payload=decision.payload)

    action_id = db.log_action(
        chat_id=chat_id, user_id=user_id, username=username, message_id=message_id,
        rule=decision.rule, action=decision.action, score=decision.score,
        mode=mode, payload={"reason": decision.reason, **(decision.payload or {})},
    )

    # Bienvenida del baneado. La guarda es IMPRESCINDIBLE y se perdió en un refactor:
    # `_apply_action` corre con CUALQUIER decisión, también `noop`, y esta limpieza
    # borra la fila `pending_verifications` del usuario en TODOS los chats. Sin la
    # guarda, un recién llegado que saluda a los 10 s (jfm_fast = 30 puntos = noop,
    # o sea el bot NO sanciona) perdía su verificación pendiente en OTRO grupo: al
    # pulsar SOY HUMANO allí, el bot no encontraba la fila, no le quitaba el mute y
    # se quedaba mudo para siempre, invisible para el recordatorio y para el kick.
    if user_id and decision.action in ("ban", "kick") and not cfg.shadow:
        await verification.limpiar_bienvenidas(context, db, user_id)

    fed_results: dict[int, str] | None = None
    if decision.action != "noop":
        try:
            if cfg.shadow:
                log.info(
                    "[SHADOW] would %s user=%s chat=%s rule=%s score=%d reason=%s",
                    decision.action, user_id, chat_id, decision.rule, decision.score, decision.reason,
                )
                # En shadow NO actuamos, pero SÍ avisamos al canal para poder
                # EVALUAR lo que haría (marcado [SHADOW]). Es lo más útil al probar:
                # ver los "habría baneado" en Telegram en vez de en docker logs.
                if cfg.admin_notify_chat_id:
                    # Copia y aviso por separado, como en el modo real (L55).
                    if message_id:
                        try:
                            await equipo.reenviar(
                                context.bot, db, cfg, chat_id, message_id,
                                disable_notification=notify_prefs.sin_sonido(db, importante=False),
                            )
                        except TelegramError as exc:
                            log.warning("shadow: copia del mensaje al aviso fallo chat=%s msg=%s: %s",
                                        chat_id, message_id, exc)
                    try:
                        name_link = _persona_enlazada(user_id, first_name, username)
                        habria = {
                            "ban": t("hdl.would.ban") if _se_federa(cfg, decision) else t("hdl.would.ban_aqui"),
                            "kick": t("hdl.would.kick"),
                            "mute": t("hdl.would.mute"),
                            "delete": t("hdl.would.delete"),
                        }.get(decision.action, t("hdl.would.other", action=decision.action))
                        motivo = (
                            rule_explain.explain(decision.rule, decision.payload)
                            or (decision.reason or "").strip()
                            or t("hdl.reason_generic")
                        )
                        await equipo.enviar(
                            context.bot, db, cfg, chat_id,
                            text=t(
                                "hdl.shadow_notice",
                                chat=_chat_del_aviso(db, chat_id, chat_title),
                                user_link=name_link,
                                uid=user_id,
                                would=habria,
                                reason=_h.escape(motivo),
                                rule=decision.rule,
                                score=decision.score,
                            ),
                            parse_mode="HTML", disable_web_page_preview=True,
                            disable_notification=notify_prefs.sin_sonido(db, importante=False),
                        )
                    except TelegramError as exc:
                        log.warning("shadow: aviso al admin fallo chat=%s: %s", chat_id, exc)
            else:
                # Reportar oficialmente a Telegram ANTES del ban — SOLO si:
                #   - decision.action == "ban" (kick es recuperable, no merece reporte permanente)
                #   - alguna regla disparada está en whitelist de alta confianza
                #   - decision.score >= REPORT_MIN_SCORE (combinación clara, no borderline)
                # Esto evita penalizar el "trust" de la cuenta Telethon como reporter en Native Antispam.
                if decision.action == "ban" and _is_reportable(decision):
                    reporter = context.bot_data.get("reporter")
                    if reporter is not None and reporter.reporting_ready():
                        reason_kind = "fake" if decision.rule == "cas_match" else "spam"
                        reporter.enqueue(
                            chat_id=chat_id, user_id=user_id,
                            message_id=message_id, reason=reason_kind,
                            detail=f"[{decision.rule}] {decision.reason}",
                        )
                # Delete primero (si hay message_id y permiso)
                # ORDEN OPTIMIZADO para minimizar ventana de race del spammer:
                # 1) BAN primero (corta upstream a Telegram lo antes posible — sin
                #    esto, msgs "en vuelo" del spammer se cuelan antes de propagarse).
                # 2) Copy a admin DM + delete del msg en chat público.
                # 3) Cleanup retrospectivo de la ráfaga.
                banned_msg_ts = time.time()
                if decision.action == "ban":
                    # `solo_aqui`: los bots ajenos (bots_invitados) se banean solo en
                    # el grupo donde escribieron. Federado, un bot legítimo que un
                    # miembro llamó como invitado quedaría fuera también del grupo
                    # donde lo metió un admin, y lo rebanearía cada entrada.
                    if _se_federa(cfg, decision):
                        # El mensaje se queda para copiarlo al aviso; se borra abajo.
                        fed_results = await federate_ban(
                            context.bot, db, user_id=user_id,
                            reason=decision.reason, rule=decision.rule,
                            triggered_in_chat=chat_id, shadow=False,
                            conservar=(chat_id, message_id) if message_id else None,
                        )
                    else:
                        await context.bot.ban_chat_member(chat_id=chat_id, user_id=user_id)
                    autoaprendizaje.aprender_spam_de_ban(
                        db, chat_id, user_id, original_text, decision.rule, decision.score)
                    destinos.aprender_de_ban(
                        db, user_id, original_text or (decision.payload or {}).get("bio_preview"),
                        decision.rule)
                    destinos.aprender_bots_de_ban(db, user_id, original_text, decision.rule)
                elif decision.action == "kick":
                    await context.bot.ban_chat_member(chat_id=chat_id, user_id=user_id)
                    await asyncio.sleep(0.5)
                    await context.bot.unban_chat_member(chat_id=chat_id, user_id=user_id, only_if_banned=True)

                # Copy a admin DM + delete del msg (después del ban)
                if message_id and decision.action in ("ban", "kick", "mute", "delete"):
                    action_label = "ban" if decision.action in ("ban", "kick") else "delete"
                    db.mark_admin_report_action(chat_id, message_id, action_label)
                    reenviado = None
                    if cfg.admin_notify_chat_id:
                        # La copia y el aviso, cada uno por su lado: con los dos en el
                        # mismo `try`, una copia fallida se llevaba el aviso entero.
                        try:
                            reenviado = await equipo.reenviar(
                                context.bot, db, cfg, chat_id, message_id,
                                disable_notification=notify_prefs.sin_sonido(db, importante=False),
                            )
                        except TelegramError as exc:
                            log.warning("copia del mensaje al aviso fallo chat=%s msg=%s: %s",
                                        chat_id, message_id, exc)
                    # Ya está auditado y en el privado: fuera del grupo cuanto antes. El
                    # aviso puede tardar unos segundos si tiene que leer el perfil.
                    try:
                        await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
                    except TelegramError as exc:
                        log.warning("delete_message fallo: %s", exc)
                    if cfg.admin_notify_chat_id:
                        try:
                            name_link = _persona_enlazada(user_id, first_name, username)
                            accion = {
                                "ban": t("hdl.act.ban") if _se_federa(cfg, decision) else t("hdl.act.ban_aqui"),
                                "kick": t("hdl.act.kick"),
                                "mute": t("hdl.act.mute"),
                                "delete": t("hdl.act.delete"),
                            }.get(decision.action, t("hdl.act.other", action=decision.action))
                            # Motivo comprensible SIEMPRE: explicación mapeada →
                            # si la regla no está en el mapa, la razón del propio
                            # detector → y si tampoco, un genérico. Nunca vacío.
                            motivo = (
                                rule_explain.explain(decision.rule, decision.payload)
                                or (decision.reason or "").strip()
                                or t("hdl.reason_generic")
                            )
                            motivo_line = (t("hdl.reason_line", reason=_h.escape(motivo))
                                           + _linea_llamante(db, chat_id, decision.payload))
                            await equipo.enviar(
                                context.bot, db, cfg, chat_id,
                                text=t(
                                    "hdl.action_notice",
                                    chat=_chat_del_aviso(db, chat_id, chat_title),
                                    user_link=name_link,
                                    uid=user_id,
                                    perfil=await _perfil_si_se_oculta(
                                        context, chat_id, user_id, first_name, username, reenviado),
                                    action=accion,
                                    reason_line=motivo_line,
                                    rule=decision.rule,
                                    score=decision.score,
                                ),
                                parse_mode="HTML",
                                disable_web_page_preview=True,
                                reply_markup=(_boton_no_era_spam(action_id)
                                              if decision.action == "ban" else None),
                                disable_notification=notify_prefs.sin_sonido(db, importante=False),
                            )
                        except TelegramError as exc:
                            log.warning("aviso de acción al admin fallo chat=%s msg=%s: %s",
                                        chat_id, message_id, exc)

                # Cleanup retrospectivo solo para ban/kick (no para mute/delete simples)
                if decision.action in ("ban", "kick"):
                    context.application.create_task(
                        _safe_cleanup_consecutive(
                            context, chat_id=chat_id, banned_user_id=user_id,
                            banned_msg_id=message_id, banned_msg_ts=banned_msg_ts,
                            banned_text=original_text,
                        ),
                        update=None,
                    )

                if decision.action == "mute":
                    from telegram import ChatPermissions
                    # Mismo motivo que en el antiflood: si el usuario ya está
                    # baneado, este mute lo devolvería al grupo.
                    await verification.restringir_seguro(
                        context.bot, db, chat_id, user_id,
                        ChatPermissions(can_send_messages=False), "acción mute",
                        until_date=int(time.time()) + 24 * 3600,
                    )
                # delete ya hecho arriba
        except TelegramError as exc:
            log.error("Acción %s falló: %s", decision.action, exc)

    # En modo shadow, simular resultados federados para que la notificación
    # muestre cuántos chats SE habrían afectado.
    if (cfg.shadow and decision.action == "ban" and cfg.federation_enabled
            and not (decision.payload or {}).get("solo_aqui")):
        fed_results = await federate_ban(
            context.bot, db, user_id=user_id, reason=decision.reason,
            rule=decision.rule, triggered_in_chat=chat_id, shadow=True,
        )

    # Quip público al banear/kick. HÍBRIDO: por defecto los bans AUTOMÁTICOS
    # (detectores) son silenciosos; el quip solo se publica en bans manuales
    # del admin (cmd_ban/cmd_spam, que no pasan por aquí). Toggle con
    # QUIP_ON_AUTO_BAN=true si se quiere también quip en auto-bans.
    if (
        quips.quips_on(db, chat_id, cfg)
        and cfg.quip_on_auto_ban
        and not cfg.shadow
        and decision.action in ("ban", "kick")
    ):
        quip = quips.pick(
            rule=decision.rule, username=username, user_id=user_id,
            payload=decision.payload or {}, first_name=first_name,
        )
        if quip:
            from . import ban_announce
            await ban_announce.announce_ban(
                context, chat_id=chat_id, quip_text=quip,
                delete_after=cfg.public_quip_delete_after_s,
            )

    notifier: Notifier = context.bot_data["notifier"]
    if notifier.is_configured():
        session = context.bot_data.get("http")
        if session is None:
            log.debug("notifier: http session no inicializada, saltando alerta")
            return
        # Enriquece con señales del perfil (fotos, edad cuenta, bio) via Telethon
        signals_markup = ""
        reporter = context.bot_data.get("reporter")
        client = reporter.get_client() if reporter else None
        if client is not None and user_id:
            try:
                sig = await user_signals.fetch(client, user_id, chat_id=chat_id)
                signals_markup = user_signals.render_markup(sig)
            except Exception as exc:
                log.debug("user_signals fallo user=%s: %s", user_id, exc)
        await notifier.send_action_alert(
            session=session, action_id=action_id,
            chat_title=chat_title, chat_id=chat_id,
            user_id=user_id, username=username,
            action=decision.action, rule=decision.rule,
            reason=decision.reason, score=decision.score,
            original_text=original_text, mode=mode,
            federation_results=fed_results,
            user_signals_markup=signals_markup,
            disable_notification=notify_prefs.sin_sonido(db, importante=False),
        )




async def _avisar_readmision(context, cfg, cmu, objetivo) -> None:
    """Avisa de que otro admin readmitió a alguien que estaba baneado.

    Con botón para aceptar su decisión: si el otro admin tenía razón, levantar el
    ban de verdad (quitarlo de la lista federada) en vez de dejar al bot y a la
    persona peleándose cada vez que escriba.
    """
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    destino = cfg.admin_notify_chat_id or cfg.admin_user_id
    if not destino:
        return
    actor = cmu.from_user
    texto = t(
        "hdl.readmitido",
        name=_h.escape((objetivo.first_name or str(objetivo.id))[:40]),
        uid=objetivo.id,
        chat=_h.escape(str(cmu.chat.title or cmu.chat.id)),
        actor=_h.escape("@" + actor.username if actor.username else (actor.first_name or str(actor.id))),
    )
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton(t("hdl.btn.readm_keep"),
                             callback_data=f"readm:keep:{objetivo.id}"),
        InlineKeyboardButton(t("hdl.btn.readm_lift"),
                             callback_data=f"readm:lift:{objetivo.id}"),
    ]])
    try:
        await context.bot.send_message(chat_id=destino, text=texto, parse_mode="HTML",
                                       reply_markup=kb, disable_web_page_preview=True,
                                       disable_notification=notify_prefs.sin_sonido(
                                           context.bot_data.get("db"), importante=True))
    except TelegramError as exc:
        log.warning("aviso de readmisión falló: %s", exc)


async def on_readmision_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Botones del aviso de readmisión: mantener el ban o levantarlo de verdad."""
    q = update.callback_query
    if q is None:
        return
    cfg: Config = context.bot_data["cfg"]
    db: DB = context.bot_data["db"]
    if q.from_user.id != cfg.admin_user_id:
        await q.answer(t("hdl.only_admin_review"))
        return
    try:
        _, accion, uid_s = q.data.split(":", 2)
        user_id = int(uid_s)
    except Exception as exc:  # noqa: BLE001
        await q.answer(t("hdl.callback_invalid", error=exc))
        return
    if not await equipo.reclamar(context, q):
        return

    if accion == "lift":
        # Aceptar la decisión del otro admin: fuera de la lista federada y
        # desbaneado en todos los grupos, para que deje de rebotar.
        # Por `unfederate_ban`, que además olvida lo aprendido de esa cuenta (muestras
        # y destinos fichados); a mano no se olvidaba (auditoría, L57).
        await unfederate_ban(context.bot, db, user_id=user_id, revoked_by=cfg.admin_user_id,
                             shadow=cfg.shadow)
        await q.answer(t("hdl.readm_lifted"))
        await equipo.firmar(context, q, t("eq.r.readm_lifted"))
    else:
        await q.answer(t("hdl.readm_kept"))
        await equipo.firmar(context, q, t("eq.r.readm_kept"))
