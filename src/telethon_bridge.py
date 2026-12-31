"""Listener Telethon para eventos que Bot API no entrega.

Específicamente: cuando un usuario borra su propio mensaje, Telegram NO manda
update al bot. Telethon (cliente MTProto) sí recibe `UpdateDeleteMessages` /
`UpdateDeleteChannelMessages`. Este módulo escucha esos events y borra en
cascada los avisos del bot que respondieron a esos mensajes.
"""
from __future__ import annotations

import asyncio
import html as _h
import logging
import os
import time as _t
from typing import Any

from telegram import Bot
from telegram.error import TelegramError

from . import enlaces, mensaje_borrado
from .db import DB
from .i18n import t

log = logging.getLogger(__name__)


def _marked_chat_id(telethon_chat_id: int) -> int:
    """Normaliza el chat_id de un evento Telethon al formato Bot API (-100…).

    Al handler MessageDeleted solo llega chat_id de CANALES/SUPERGRUPOS: los
    borrados en grupos básicos y PM vienen como UpdateDeleteMessages sin peer
    (chat_id None) y se filtran antes de llegar aquí. Por eso el destino es
    siempre un canal, cuyo formato Bot API es -100<id>.

    Robusto ante cualquier versión de Telethon:
      - Telethon moderno (>=1.20, aquí 1.43) ya devuelve el id MARCADO y negativo
        (-100…): se usa tal cual.
      - Telethon antiguo lo devuelve CRUDO y positivo: se le antepone -100.
    Idempotente: un id ya marcado (negativo) nunca se vuelve a marcar.
    """
    if telethon_chat_id < 0:
        return telethon_chat_id
    return int(f"-100{telethon_chat_id}")


def attach(client, bot: Bot, db: DB, context=None) -> None:
    """Registra los handlers de Telethon: MessageDeleted y cambios de nombre.

    `context` es opcional para no romper a quien llame con la firma antigua; sin
    él simplemente no se engancha el aviso de cambio de nombre.
    """
    try:
        from telethon import events
    except ImportError:
        log.warning("telethon no disponible para attach()")
        return

    if context is not None:
        _attach_cambio_de_nombre(client, events, context)
        _attach_bots_ajenos(client, events, context)
        _attach_cuenta_en_grupo(client, events, context)

    @client.on(events.MessageDeleted)
    async def _on_deleted(event: Any) -> None:
        try:
            chat_id = event.chat_id
            if not chat_id:
                # Borrado en grupo básico/PM: Telethon no sabe de qué chat es.
                # No podemos actuar sin chat → salimos (no es un canal moderable).
                return
            full_chat_id = _marked_chat_id(chat_id)
            from . import admin_report as ar_mod
            # Los avisos por privado que enlazan a esos mensajes (L86). Va lo primero: lo
            # de abajo puede esperar 15 s al registro de administración.
            try:
                await mensaje_borrado.al_borrar(bot, db, full_chat_id, list(event.deleted_ids))
            except Exception as exc:  # noqa: BLE001
                log.warning("mensaje_borrado exc chat=%s: %s", full_chat_id, exc)
            for msg_id in event.deleted_ids:
                # 1) Cascade gentle_warnings (bot avisó a user, user borra → borrar aviso)
                bot_msg = db.pop_gentle_warning_by_user_msg(full_chat_id, msg_id)
                if bot_msg:
                    try:
                        await bot.delete_message(chat_id=full_chat_id, message_id=bot_msg)
                        log.info(
                            "gentle_warning cascada: borrado bot_msg=%s tras delete user_msg=%s en chat=%s",
                            bot_msg, msg_id, full_chat_id,
                        )
                    except TelegramError as exc:
                        log.debug("delete bot_msg fallo: %s", exc)
                # 2) Cascade admin_reports (admin borra msg reportado → borrar @admin + thanks)
                try:
                    await ar_mod.on_reported_message_deleted(bot, db, full_chat_id, msg_id)
                except Exception as exc:
                    log.warning("admin_report cascade exc: %s", exc)
            # 3) Notif manual delete: UN solo aviso por lote. Telegram entrega
            # los borrados de una tacada en un mismo update, y mandar un mensaje
            # por cada uno era confuso: el admin veía «se borró 1» cuando había
            # borrado ocho.
            try:
                await _notificar_borrados(client, bot, db, full_chat_id,
                                          list(event.deleted_ids))
            except Exception as exc:  # noqa: BLE001
                log.warning("notificar_borrados exc chat=%s: %s", full_chat_id, exc)
        except Exception as exc:
            log.warning("on_deleted exc: %s", exc)


def _bots_a_ignorar(bot: Bot) -> set:
    """Bots cuyos borrados NO son moderación y no merecen aviso (ruido):
    el propio bot, y los de automatización listados en `SKIP_DELETE_NOTIF_BOTS`
    (CSV de user_ids en `.env`). Ejemplo: un bot que reemplaza enlaces de Amazon
    por referidos borra y repone el mensaje; es su función normal.
    """
    own_id = getattr(bot, "id", None)
    extra = {
        int(x) for x in os.getenv("SKIP_DELETE_NOTIF_BOTS", "").replace(" ", "").split(",")
        if x.strip().lstrip("-").isdigit()
    }
    return ({own_id} if own_id else set()) | extra


def _borrados_por_el_bot(db: DB, chat_id: int, msg_ids: list[int]) -> set:
    """Los que el propio bot acaba de borrar moderando: de esos no se avisa."""
    if not msg_ids:
        return set()
    marcas = ",".join("?" * len(msg_ids))
    with db._cur() as c:
        filas = c.execute(
            f"SELECT DISTINCT message_id FROM moderation_log "
            f"WHERE chat_id=? AND message_id IN ({marcas}) AND ts > ? "
            f"AND action IN ('ban','kick','mute','delete')",
            (chat_id, *msg_ids, _t.time() - 60),
        ).fetchall()
    return {r["message_id"] for r in filas}


_TOPE_REGISTRO_S = 15.0


async def _quien_borro(client, chat_id: int, msg_ids: set):
    """`_leer_quien_borro` con tope: sin él, una llamada que no vuelve dejaba la tarea viva (L61)."""
    try:
        return await asyncio.wait_for(_leer_quien_borro(client, chat_id, msg_ids), _TOPE_REGISTRO_S)
    except asyncio.TimeoutError:
        log.debug("manual_delete: el registro de administración tardó demasiado chat=%s", chat_id)
        return t("tb.actor_desconocido"), None


async def _leer_quien_borro(client, chat_id: int, msg_ids: set):
    """(actor_info, actor_id) según el registro de administración del chat.

    Una SOLA pasada para todo el lote. Antes se recorría el admin_log una vez por
    mensaje: al borrar diez de golpe eran diez recorridos idénticos. Los borrados
    de una tacada son una misma acción, así que el actor es el mismo para todos.
    """
    try:
        entity = await client.get_entity(chat_id)
        async for entry in client.iter_admin_log(entity, limit=50, delete=True):
            action = getattr(entry, "action", None)
            borrado = getattr(action, "message", None) if action else None
            if borrado is None or getattr(borrado, "id", None) not in msg_ids:
                continue
            actor = getattr(entry, "user", None)
            if actor is None and getattr(entry, "user_id", None):
                actor = await client.get_entity(entry.user_id)
            if actor is not None:
                nombre = getattr(actor, "first_name", None) or "?"
                uname = getattr(actor, "username", None)
                aid = getattr(actor, "id", "?")
                tag = f"@{uname}" if uname else nombre
                return t("tb.actor_info", uid=aid,
                         tag=enlaces.al_perfil(aid, _h.escape(tag), uname)), aid
            break
    except Exception as exc:  # noqa: BLE001
        log.debug("manual_delete admin_log lookup fallo chat=%s: %s", chat_id, exc)
    # El registro solo apunta lo que borra un admin: lo demás lo borró su autor.
    return t("tb.actor_desconocido"), None


def _contenido_de(db: DB, chat_id: int, msg_id: int):
    """(autor_id, autor_nombre, texto, autor_username) de un mensaje borrado, o None.

    OJO: `seen_users` guarda solo el ÚLTIMO mensaje de cada persona, así que de un
    lote de diez borrados normalmente solo uno tiene texto recuperable. Los demás
    NO se descartan: se listan por su id, que es justo lo que faltaba y confundía
    al admin («borré ocho y el bot me avisó de uno»).
    """
    # 1) El historial corto, que guarda los últimos de cada persona. Es lo que
    # permite que un borrado en tanda salga completo.
    reciente = db.mensaje_reciente(chat_id, msg_id)
    if reciente:
        user_id, texto = reciente
        nombre, uname = _nombre_de(db, chat_id, user_id)
        return user_id, nombre, texto, uname
    # 2) Respaldo: el último mensaje en `seen_users`. Cubre lo escrito ANTES de que
    # existiera el historial corto, que si no se perdería al actualizar.
    with db._cur() as c:
        fila = c.execute(
            "SELECT user_id, first_name, username, last_msg_text FROM seen_users "
            "WHERE chat_id=? AND last_msg_id=?",
            (chat_id, msg_id),
        ).fetchone()
    if not fila or not fila["last_msg_text"]:
        return None
    return (fila["user_id"], (fila["first_name"] or "?"), fila["last_msg_text"],
            fila["username"])


def _nombre_de(db: DB, chat_id: int, user_id: int) -> tuple[str, str | None]:
    """(nombre visible, @usuario o None)."""
    with db._cur() as c:
        fila = c.execute(
            "SELECT first_name, username FROM seen_users WHERE chat_id=? AND user_id=?",
            (chat_id, user_id),
        ).fetchone()
    if not fila:
        return str(user_id), None
    return (fila["first_name"] or fila["username"] or str(user_id)), fila["username"]


async def _notificar_borrados(client, bot: Bot, db: DB, chat_id: int,
                              msg_ids: list[int]) -> None:
    """UN aviso por lote de borrados, con TODOS los mensajes mencionados.

    Antes se mandaba un aviso por mensaje y solo salían los que tenían texto
    guardado, o sea casi siempre uno: el admin borraba ocho y recibía un aviso de
    uno, sin manera de saber que faltaban siete.

    Se sigue callando cuando no hay NADA que enseñar (ningún texto recuperable):
    una lista de ids pelados no informa de nada y sería ruido puro.
    """
    ids = [m for m in msg_ids if m]
    if not ids:
        return
    ya_nuestros = _borrados_por_el_bot(db, chat_id, ids)
    ids = [m for m in ids if m not in ya_nuestros]
    if not ids:
        log.debug("manual_delete: el lote de chat=%s lo borró el propio bot", chat_id)
        return

    actor_info, actor_id = await _quien_borro(client, chat_id, set(ids))
    if actor_id in _bots_a_ignorar(bot):
        log.debug("manual_delete skip: borrado por bot conocido %s", actor_id)
        return

    # Actor desconocido = casi siempre el propio autor borrando lo suyo
    # (el admin_log solo registra borrados de admins). Para algunos es ruido.
    from . import notify_prefs
    if actor_id is None:
        env_default = os.getenv("NOTIFY_SELF_DELETES", "false").strip().lower() in (
            "1", "true", "yes", "on")
        if not notify_prefs.is_enabled(db, "self_delete", env_default):
            log.debug("manual_delete skip: self-delete y avisos silenciados")
            return

    admin_id_env = os.getenv("ADMIN_USER_ID", "0")
    try:
        admin_id = int(admin_id_env)
    except ValueError:
        admin_id = 0
    if admin_id <= 0:
        return

    chat_title, chat_user = str(chat_id), None
    with db._cur() as c:
        fila = c.execute("SELECT title, username FROM bot_chats WHERE chat_id=?",
                         (chat_id,)).fetchone()
        if fila:
            chat_title = fila["title"] or chat_title
            chat_user = fila["username"]
    # El grupo y las personas van enlazados: es el privado del admin (enlaces.py).
    chat = enlaces.al_grupo(chat_id, _h.escape(chat_title), chat_user, min(ids))

    con_texto, sin_texto = [], []
    for m in sorted(ids):
        datos = _contenido_de(db, chat_id, m)
        (con_texto if datos else sin_texto).append((m, datos))
    if not con_texto:
        # Nada que enseñar: una lista de ids pelados no informa de nada.
        log.debug("manual_delete: %d borrados en chat=%s sin contenido guardado",
                  len(ids), chat_id)
        return

    def _estado_de(author_id):
        if not author_id:
            return ""
        try:
            with db._cur() as c:
                row = c.execute(
                    "SELECT 1 FROM banned_users WHERE user_id=? AND revoked_at IS NULL",
                    (author_id,),
                ).fetchone()
            return t("tb.del_state_banned") if row else t("tb.del_state_in_group")
        except Exception:  # noqa: BLE001
            return ""

    if len(ids) == 1:
        # Uno solo: el aviso de siempre, que ya estaba bien.
        msg_id, datos = con_texto[0]
        author_id, author_name, texto, author_user = datos
        enlace = enlaces.al_perfil(author_id, _h.escape(author_name), author_user)
        notif = t("tb.manual_delete", chat=chat, actor=actor_info,
                  author_link=enlace, author_id=author_id or "?",
                  state=_estado_de(author_id), msg_id=msg_id,
                  content=_h.escape(texto[:600]))
    else:
        partes = [t("tb.manual_delete_multi", chat=chat,
                    actor=actor_info, n=len(ids))]
        # Se reparte el espacio: Telegram corta en 4096 caracteres y perder el
        # final del aviso sería volver al problema de origen.
        # Se corta por bloques enteros, nunca a mitad: un `<a>` o un `<pre>` sin
        # cerrar hace que Telegram rechace el aviso completo.
        por_msg = max(120, 2800 // max(1, len(con_texto)))
        cola = []
        if sin_texto:
            cola.append(t("tb.manual_delete_sin_texto",
                          n=len(sin_texto),
                          ids=", ".join(str(m) for m, _ in sin_texto[:30])))
        largo = sum(len(p) + 1 for p in partes + cola)
        for i, (msg_id, datos) in enumerate(con_texto):
            author_id, author_name, texto, author_user = datos
            enlace = enlaces.al_perfil(author_id, _h.escape(author_name), author_user)
            bloque = t("tb.manual_delete_item", msg_id=msg_id, author_link=enlace,
                       author_id=author_id or "?", state=_estado_de(author_id),
                       content=_h.escape(texto[:por_msg]))
            if largo + len(bloque) + 1 > 3900:
                partes.append(t("tb.manual_delete_recortado", n=len(con_texto) - i))
                break
            partes.append(bloque)
            largo += len(bloque) + 1
        notif = "\n".join(partes + cola)

    kb = None
    if actor_id is None:
        from telegram import InlineKeyboardMarkup
        kb = InlineKeyboardMarkup([[notify_prefs.mute_button("self_delete")]])
    try:
        await bot.send_message(chat_id=admin_id, text=notif, parse_mode="HTML",
                               reply_markup=kb, disable_web_page_preview=True,
                               disable_notification=notify_prefs.sin_sonido(db, importante=False))
    except TelegramError as exc:
        log.debug("manual_delete notif send fallo: %s", exc)


def _attach_bots_ajenos(client, events, context) -> None:
    """La cuenta secundaria vigila lo que escriben los bots en los grupos moderados.

    Decisión del admin (5-nov-2026): un bot que no metió un admin no escribe en el
    grupo, y si el bot no lo ve, que lo vea la cuenta secundaria. Caso: los bots
    invitados (`bots_invitados`), que contestan en un grupo sin ser miembros; no está
    comprobado que la Bot API le entregue esos mensajes a nuestro bot.

    Es el único sitio donde la cuenta secundaria lee mensajes en directo. Barato a
    propósito: un mensaje de una persona se descarta sin ninguna llamada (el autor
    viene en el propio update) y solo uno de un bot, o con `guestchat_via_from`,
    pasa a `handlers.revisar_bot_desde_mtproto`, que decide con la misma regla que
    la ruta de bots. Nunca decide nada sobre personas.
    """
    @client.on(events.NewMessage(incoming=True, func=lambda e: e.is_group))
    async def _on_mensaje(event: Any) -> None:  # noqa: ANN401
        try:
            m = event.message
            guest = getattr(m, "guestchat_via_from", None)
            autor = event.sender  # del propio update: sin llamada a la red
            if guest is None and not getattr(autor, "bot", False):
                return
            bot_id = getattr(autor, "id", None) or getattr(m, "sender_id", None)
            if not bot_id or not event.chat_id:
                return
            from . import handlers, mensaje_rico
            await handlers.revisar_bot_desde_mtproto(
                context, chat_id=_marked_chat_id(event.chat_id), message_id=m.id,
                bot_id=bot_id, username=getattr(autor, "username", None),
                first_name=getattr(autor, "first_name", None),
                llamado_por=getattr(guest, "user_id", None), texto=mensaje_rico.texto_mtproto(m),
            )
        except Exception as exc:  # noqa: BLE001 — un handler suelto jamás tumba el bot
            log.warning("bots ajenos (cuenta secundaria) exc: %s", exc)

    log.info("Telethon: vigilando los mensajes de bots en los grupos (bots_invitados)")


def _attach_cuenta_en_grupo(client, events, context) -> None:
    """Si alguien mete a la cuenta secundaria en un grupo, se mira en ese momento (L59).

    No está garantizado que llegue (Telegram no siempre le manda el aviso de servicio
    al recién añadido a un supergrupo): por eso `cuenta_secundaria.vigilar_job` corre
    además cada 24 h. Barato: solo las altas, y se descarta lo que no es ella.
    """
    @client.on(events.ChatAction(func=lambda e: e.user_added))
    async def _on_alta(event: Any) -> None:  # noqa: ANN401
        try:
            yo = await client.get_me(input_peer=True)  # en caché: sin red
            if getattr(yo, "user_id", None) not in (event.user_ids or []):
                return
            from . import cuenta_secundaria
            log.info("cuenta secundaria: la han metido en %s; se revisa ya", event.chat_id)
            await cuenta_secundaria.vigilar_job(context)
        except Exception as exc:  # noqa: BLE001 — un handler suelto jamás tumba el bot
            log.warning("alta de la cuenta secundaria exc: %s", exc)


def _attach_cambio_de_nombre(client, events, context) -> None:
    """Escucha `updateUserName`: alguien se ha cambiado el nombre AHORA.

    Por qué esto existe: el truco de esta red es entrar con un nombre que pasa
    los filtros y ponerse el de verdad justo antes de escribir. El repaso
    periódico lo caza, pero con hasta 15 minutos de retraso; este update lo caza
    en segundos.

    **La Bot API no entrega nada de esto.** Sus `chat_member` son cambios de
    ESTADO (entrar, salir, ban, promote); un cambio de perfil no genera ninguno.
    Solo MTProto tiene `updateUserName`.

    Y aquí va la parte honesta: la documentación oficial **no dice para qué
    usuarios se entrega** ese update, así que esto es a la vez defensa y
    experimento. Si Telegram lo manda para miembros de un supergrupo, cerramos
    el hueco de raíz; si no lo manda, este handler no se dispara jamás y el
    barrido periódico sigue siendo la defensa. No se pierde nada por tenerlo, y
    el log lo dirá.

    El update **no decide nada**: solo invalida las cachés y lanza la revisión
    normal, para que no haya dos varas de medir.
    """
    try:
        from telethon.tl.types import UpdateUserName
    except ImportError:
        log.warning("telethon sin UpdateUserName: no se vigilan cambios de nombre")
        return

    from . import recien_llegados

    @client.on(events.Raw(UpdateUserName))
    async def _on_user_name(update: Any) -> None:  # noqa: ANN401
        try:
            user_id = getattr(update, "user_id", None)
            if not user_id:
                return
            nombre = " ".join(
                p for p in (getattr(update, "first_name", None),
                            getattr(update, "last_name", None)) if p
            )
            log.info("updateUserName: user=%s se ha puesto %r", user_id, nombre[:60])
            await recien_llegados.revisar_ahora(context, user_id, motivo="cambio de nombre")
        except Exception as exc:  # noqa: BLE001 — un handler suelto jamás tumba el bot
            log.warning("updateUserName handler exc: %s", exc)

    log.info("Telethon: vigilando también los cambios de nombre (updateUserName)")
