"""Federación cross-group: replica bans a todos los chats donde el bot es admin."""
from __future__ import annotations

import asyncio
import time
import logging

from telegram import Bot
from telegram.error import TelegramError

from .db import DB

log = logging.getLogger(__name__)


async def federate_ban(
    bot: Bot,
    db: DB,
    user_id: int,
    reason: str,
    rule: str,
    triggered_in_chat: int,
    shadow: bool,
    conservar: tuple[int, int] | None = None,
) -> dict[int, str]:
    """Bania al usuario en todos los chats donde el bot es admin.

    Devuelve {chat_id: "ok" | "shadow" | "error: ..."}.

    `conservar` = (chat_id, message_id) del mensaje que quien llama aún tiene que
    copiar al aviso del admin y borrar él mismo: la limpieza no lo toca. Sin esto,
    `_apply_action` iba a copiar un mensaje ya borrado, la copia fallaba y el aviso
    entero se perdía (del 26-sep al 7-nov-2026, todo ban decidido sobre un mensaje).

    Nota: la persistencia en `banned_users` se hace al FINAL del loop, solo si
    al menos un chat se baneó correctamente. Evita registros huérfanos cuando
    todos los bans fallan (p.ej. el user ya no existe, bot perdió permisos).
    """
    results: dict[int, str] = {}
    chats = db.admin_chats()
    if not chats:
        chats = [triggered_in_chat]

    async def _ban_one(chat_id: int) -> tuple[int, str]:
        if shadow:
            return chat_id, "shadow"
        try:
            await bot.ban_chat_member(chat_id=chat_id, user_id=user_id)
            return chat_id, "ok"
        except TelegramError as exc:
            return chat_id, f"error: {exc.message}"

    coros = [_ban_one(cid) for cid in chats]
    for coro in asyncio.as_completed(coros):
        cid, status = await coro
        results[cid] = status
        if status.startswith("error"):
            log.warning("Federación ban fallo en chat %s: %s", cid, status)

    # Y se retiran sus mensajes. Banear en un supergrupo NO los borra: caso real
    # (26-sep-2026, Windows 11), una cuenta mandó cuatro reenvíos de publicidad
    # porno, el admin pulsó «Spam» a las 08:57 y a las 11:00 seguían tres en el
    # grupo, porque solo se borraba el mensaje revisado. La función que debía
    # hacerlo (`aggressive_post_ban_cleanup`, ya retirada) no la llamaba nadie y
    # además solo miraba `moderation_log`, donde el cuarto ni aparecía.
    # Solo Bot API y solo en los chats donde el ban se aplicó de verdad.
    if not shadow:
        await _retirar_mensajes(bot, db, user_id,
                                [cid for cid, v in results.items() if v == "ok"],
                                conservar=conservar)

    # Registrar el ban solo si al menos un chat lo aplicó (o si es shadow)
    any_applied = any(v in ("ok", "shadow") for v in results.values())
    if any_applied:
        # Lo que se aprendió de esta persona como «legítimo» ya no vale.
        from . import autoaprendizaje
        autoaprendizaje.olvidar_ham_automatico(db, user_id)
        db.add_ban(
            user_id=user_id, reason=reason, rule=rule,
            banned_in_chat=triggered_in_chat, federated=True,
        )
    else:
        log.warning(
            "federate_ban: ningún chat aplicó ban user=%s (todos fallaron); NO se registra",
            user_id,
        )
    # Un aviso de revisión que seguía abierto en el privado ya no pide nada (L62).
    if not shadow and any(v == "ok" for v in results.values()):
        from . import revisiones
        await revisiones.cerrar_por_ban(bot, db, user_id, rule)
    return results


# Ventana de mensajes a retirar tras un ban. `mensajes_recientes` guarda 7 días.
LIMPIEZA_VENTANA_S = 7 * 86400


async def ban_en_un_grupo(bot: Bot, db: DB, user_id: int, chat_id: int, *, rule: str,
                          shadow: bool, message_id: int | None = None,
                          payload: dict | None = None) -> str:
    """Ban solo en `chat_id`, auditado antes, con sus mensajes de allí retirados.

    Lo usa la decisión de un admin que se apuntó solo a los avisos (L78): su ban vale en
    el grupo del aviso. Devuelve "ok", "shadow" o "error: …".
    """
    db.log_action(chat_id=chat_id, user_id=user_id, username=None, message_id=message_id,
                  rule=rule, action="ban", score=0, mode="shadow" if shadow else "active",
                  payload={**(payload or {}), "solo_aqui": True})
    if shadow:
        return "shadow"
    try:
        await bot.ban_chat_member(chat_id=chat_id, user_id=user_id)
    except TelegramError as exc:
        log.warning("ban en un grupo fallo chat=%s user=%s: %s", chat_id, user_id, exc)
        return f"error: {exc.message}"
    await _retirar_mensajes(bot, db, user_id, [chat_id])
    return "ok"


async def _retirar_mensajes(bot: Bot, db: DB, user_id: int, chats: list[int],
                            conservar: tuple[int, int] | None = None) -> int:
    """Borra lo que el baneado escribió en esos chats, salvo `conservar`. Nunca lanza."""
    try:
        por_chat = db.mensajes_para_limpiar(user_id, time.time() - LIMPIEZA_VENTANA_S)
    except Exception as exc:  # noqa: BLE001
        log.warning("limpieza post-ban: sin lista de mensajes user=%s: %s", user_id, exc)
        return 0
    total = 0
    for cid in chats:
        ids = [i for i in (por_chat.get(cid) or []) if conservar != (cid, i)]
        # Y los avisos del bot ligados a esa persona («un admin lo revisará»,
        # avisos suaves): con sus mensajes fuera quedarían respondiendo a nada.
        try:
            ids += db.pop_avisos_de_usuario(cid, user_id)
        except Exception as exc:  # noqa: BLE001
            log.debug("limpieza post-ban: avisos ilegibles chat=%s: %s", cid, exc)
        for i in range(0, len(ids), 100):          # deleteMessages admite 100 por llamada
            trozo = ids[i:i + 100]
            try:
                await bot.delete_messages(chat_id=cid, message_ids=trozo)
                total += len(trozo)
            except TelegramError as exc:
                # Ya borrados o demasiado viejos: no es un fallo que importe.
                log.debug("limpieza post-ban chat=%s: %s", cid, exc.message)
            except Exception as exc:  # noqa: BLE001 — la limpieza jamás tumba un ban
                log.warning("limpieza post-ban chat=%s: %s", cid, exc, exc_info=True)
    if total:
        log.info("limpieza post-ban user=%s: %d mensajes retirados en %d chats",
                 user_id, total, len([c for c in chats if por_chat.get(c)]))
    return total


async def retirar_reacciones(bot: Bot, db: DB, user_id: int) -> int:
    """Quita las reacciones del que cayó por reaccionar en ráfaga (L90). Nunca lanza.

    Banear no las borra, y su perfil seguía a la vista bajo cada mensaje: era justo lo que
    buscaba. Solo se llama tras un ban por `reaction_farming`.
    """
    hechos = 0
    try:
        for cid in db.chats_con_reacciones(user_id):
            try:
                await bot.delete_all_message_reactions(chat_id=cid, user_id=user_id)
                hechos += 1
            except TelegramError as exc:       # sin permiso de borrar mensajes, o ya no hay ninguna
                log.warning("reacciones del baneado user=%s chat=%s: %s", user_id, cid, exc.message)
    except Exception as exc:  # noqa: BLE001 — la limpieza jamás tumba un ban
        log.warning("reacciones del baneado user=%s: %s", user_id, exc, exc_info=True)
    if hechos:
        log.info("reacciones del baneado user=%s retiradas en %d grupos", user_id, hechos)
    return hechos


# Lo que se marca como «no era spam» no vuelve a castigar a esa persona durante este tiempo.
NO_ERA_SPAM_S = 7 * 24 * 3600


async def no_era_spam(bot: Bot, db: DB, accion, por: int, shadow: bool) -> dict[int, str]:
    """Deshace una acción de `moderation_log`: la usan `/notspam` y el botón del aviso (L79).

    Desbanea en todos los grupos, lo audita y calla esas reglas para esa persona. Una por
    una: guardadas como «a+b» no callaban ninguna, porque se consultan sueltas.
    """
    res = await unfederate_ban(bot, db, user_id=accion["user_id"], revoked_by=por, shadow=shadow)
    for regla in (accion["rule"] or "").split("+"):
        if regla.strip():
            db.suppress(accion["user_id"], regla.strip(), seconds=NO_ERA_SPAM_S)
    db.log_action(
        chat_id=accion["chat_id"], user_id=accion["user_id"], username=None,
        message_id=accion["message_id"], rule="manual_admin_unban", action="noop", score=0,
        mode=("shadow" if shadow else "active"),
        payload={"via": "no_era_spam", "accion": accion["id"], "reglas": accion["rule"], "por": por,
                 "chats_ok": sum(v in ("ok", "shadow") for v in res.values()), "chats": len(res)},
    )
    return res


async def unfederate_ban(
    bot: Bot,
    db: DB,
    user_id: int,
    revoked_by: int,
    shadow: bool,
) -> dict[int, str]:
    db.revoke_ban(user_id, revoked_by)
    # Desbanear es decir «me equivoqué»: lo que el bot aprendió solo de él, fuera.
    from . import autoaprendizaje
    autoaprendizaje.olvidar_spam_automatico(db, user_id)
    from . import destinos
    destinos.olvidar(db, user_id)
    results: dict[int, str] = {}
    for chat_id in db.admin_chats():
        if shadow:
            results[chat_id] = "shadow"
            continue
        try:
            await bot.unban_chat_member(chat_id=chat_id, user_id=user_id, only_if_banned=True)
            results[chat_id] = "ok"
        except TelegramError as exc:
            results[chat_id] = f"error: {exc.message}"
            log.warning("Unban fallo en chat %s: %s", chat_id, exc.message)
    return results
