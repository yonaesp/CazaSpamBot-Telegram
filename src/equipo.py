"""Avisos para un equipo de admins: varios reciben y deciden, y se ve quién decidió (L76).

Lo pidió el admin el 13-dic-2026. Pulsó «Nada» en un aviso y el mensaje se quedó tal
cual, solo sin botones: no decía qué se había decidido, ni quién, ni cuándo. Y los
avisos solo le llegaban a él, aunque sus grupos tienen más admins.

Hay tres maneras de repartir los avisos, y valen a la vez (el dueño de cada
instalación elige las suyas; L78, 14-dic: «cada uno lo configure como quiera»):

- **Admins elegidos por el dueño** (en /alertas, que también se abre desde /config).
  Cada uno recibe por privado una copia de los avisos de moderación de los grupos donde
  es admin (revisiones, «algo que he dejado pasar», @admin, bans del bot, cuentas
  robadas…). Nunca los técnicos: errores, versiones, la cuenta secundaria. Tiene que
  haber abierto el bot una vez: Telegram no deja que un bot escriba primero.
- **Un grupo de moderación** (`ADMIN_NOTIFY_CHAT_ID`): los avisos van allí, como
  siempre, y ahora deciden también los admins de ese grupo.
- **Cualquier admin que lo pida** (modo «libre», apagado por defecto): cada admin de un
  grupo moderado se apunta él solo en su /alertas. Su ban vale solo en el grupo del
  aviso (decisión del admin: «Solo en su grupo»), y al dueño le queda un botón para
  extenderlo a todos.

Cada admin que recibe copias elige en su /alertas si las quiere y cómo suenan.

Con los botones, un admin elegido puede lo mismo que el dueño (decisión del admin:
«En todos, como tú»): su ban es federado. Siguen siendo solo del dueño lo que cambia el
bot para todos: enseñar al clasificador, añadir palabras y los ajustes.

Cada decisión se firma: el aviso se edita con lo decidido y «Lo decidió X el D a las H»,
y lo mismo en las copias de los demás, que pierden sus botones. La primera decisión
gana: quien pulsa después en su copia recibe «ya lo decidió X» y no se hace nada dos
veces.

Las copias nunca tumban el aviso principal: el envío al destino de siempre se comporta
igual que antes (devuelve el mensaje y propaga el error) y lo de los demás se traga sus
fallos.
"""
from __future__ import annotations

import html
import logging
import time

from telegram import InlineKeyboardMarkup
from telegram.error import BadRequest, Forbidden, TelegramError

from . import fechas, mensaje_borrado
from .i18n import t

log = logging.getLogger(__name__)

PREF_ELEGIDOS = "equipo_elegidos"       # CSV de user_id elegidos por el dueño
PREF_SIN_ABRIR = "equipo_sin_abrir"     # CSV de los que aún no han abierto el bot
PREF_MODO = "equipo_modo"               # "dueño" (defecto) | "libre"
PREF_APUNTADOS = "equipo_apuntados"     # CSV de los que se apuntaron solos (modo libre)
PREF_PAUSADOS = "equipo_pausados"       # CSV de elegidos que han parado sus copias
PREF_SONIDO = "equipo_sonido_{uid}"     # sonido de cada admin: importante | todo | nada
MODOS = ("dueño", "libre")

# Botones que en las copias no van: cambian el bot para todos y son del dueño.
SOLO_DUEÑO = ("npref:", "susrev:gear:", "eqext:")

_ADMIN_TTL_S = 600
_es_admin_cache: dict[tuple[int, int], tuple[float, bool]] = {}


# ------------------------------------------------------------ quiénes

def _csv(db, clave: str) -> list[int]:
    crudo = db.get_text_pref(clave) or ""
    salida: list[int] = []
    for trozo in crudo.split(","):
        trozo = trozo.strip()
        if trozo.lstrip("-").isdigit() and int(trozo) not in salida:
            salida.append(int(trozo))
    return salida


def _guardar(db, clave: str, ids) -> None:
    db.set_text_pref(clave, ",".join(str(i) for i in ids))


def elegidos(db) -> list[int]:
    """Los admins que el dueño ha elegido para recibir los avisos."""
    return _csv(db, PREF_ELEGIDOS)


def poner(db, user_id: int, activo: bool) -> None:
    """El dueño elige (o quita) a un admin. Elegir a un apuntado lo asciende."""
    ids = [i for i in elegidos(db) if i != user_id]
    if activo:
        ids.append(user_id)
    _guardar(db, PREF_ELEGIDOS, ids)
    _guardar(db, PREF_APUNTADOS, [i for i in apuntados(db) if i != user_id])
    if not activo:
        _guardar(db, PREF_PAUSADOS, sorted(pausados(db) - {user_id}))
        marcar_alcanzable(db, user_id, True)   # sale de la lista de pendientes


def modo(db) -> str:
    """'dueño' (solo los que él elige, el defecto) o 'libre' (cualquier admin se apunta)."""
    try:
        m = (db.get_text_pref(PREF_MODO) or "").strip()
    except Exception:  # noqa: BLE001 — sin poder leerlo, el defecto, el más cerrado
        return "dueño"
    return m if m in MODOS else "dueño"


def libre(db) -> bool:
    return modo(db) == "libre"


def poner_modo(db, nuevo: str) -> None:
    db.set_text_pref(PREF_MODO, nuevo if nuevo in MODOS else "dueño")


def apuntados(db) -> list[int]:
    """Los que se apuntaron solos. Solo reciben en modo libre."""
    return _csv(db, PREF_APUNTADOS)


def pausados(db) -> set[int]:
    """Elegidos que han parado sus copias desde su /alertas."""
    return set(_csv(db, PREF_PAUSADOS))


def del_equipo(db, user_id: int) -> bool:
    """¿Puede recibir copias y decidir? Elegido, o apuntado con el modo libre."""
    return user_id in elegidos(db) or (libre(db) and user_id in apuntados(db))


def reciben(db) -> list[int]:
    """A quién van las copias: el equipo, sin los que las han parado."""
    fuera = pausados(db)
    salida: list[int] = []
    for uid in [*elegidos(db), *(apuntados(db) if libre(db) else [])]:
        if uid not in fuera and uid not in salida:
            salida.append(uid)
    return salida


def recibe(db, user_id: int) -> bool:
    return user_id in reciben(db)


def cambiar_lo_mio(db, user_id: int) -> bool | None:
    """Un admin activa o para sus propias copias. Devuelve si ahora recibe, o None si no
    puede (no lo eligió el dueño y el modo libre está apagado)."""
    if user_id in elegidos(db):
        quietos = pausados(db)
        quietos ^= {user_id}
        _guardar(db, PREF_PAUSADOS, sorted(quietos))
        return user_id not in quietos
    if not libre(db):
        return None
    ids = apuntados(db)
    if user_id in ids:
        _guardar(db, PREF_APUNTADOS, [i for i in ids if i != user_id])
        return False
    _guardar(db, PREF_APUNTADOS, [*ids, user_id])
    return True


def sonido_de(db, user_id: int) -> str:
    from .notify_prefs import SONIDO_MODOS
    try:
        m = (db.get_text_pref(PREF_SONIDO.format(uid=int(user_id))) or "").strip()
    except Exception:  # noqa: BLE001
        return "importante"
    return m if m in SONIDO_MODOS else "importante"


def cambiar_sonido(db, user_id: int) -> str:
    """Siguiente modo de sonido de ese admin (importante → todo → nada)."""
    from .notify_prefs import SONIDO_MODOS
    nuevo = SONIDO_MODOS[(SONIDO_MODOS.index(sonido_de(db, user_id)) + 1) % len(SONIDO_MODOS)]
    db.set_text_pref(PREF_SONIDO.format(uid=int(user_id)), nuevo)
    return nuevo


def sin_abrir(db) -> set[int]:
    """Elegidos a los que Telegram no deja escribir: no han abierto el bot."""
    return set(_csv(db, PREF_SIN_ABRIR))


def marcar_alcanzable(db, user_id: int, ok: bool) -> None:
    pendientes = sin_abrir(db)
    if ok and user_id in pendientes:
        pendientes.discard(user_id)
    elif not ok and user_id not in pendientes:
        pendientes.add(user_id)
    else:
        return
    _guardar(db, PREF_SIN_ABRIR, sorted(pendientes))


async def es_admin_de(bot, chat_id: int, user_id: int, *, fresco: bool = False) -> bool:
    """¿Es admin de ese grupo? Cacheado 10 min; `fresco` pregunta siempre (decisiones)."""
    clave = (int(chat_id), int(user_id))
    ahora = time.time()
    visto = _es_admin_cache.get(clave)
    if not fresco and visto and ahora - visto[0] < _ADMIN_TTL_S:
        return visto[1]
    try:
        m = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        es = getattr(m, "status", None) in ("administrator", "creator")
    except TelegramError as exc:
        log.debug("equipo: no se pudo comprobar si %s es admin de %s: %s", user_id, chat_id, exc)
        es = False
    _es_admin_cache[clave] = (ahora, es)
    if len(_es_admin_cache) > 2000:
        for k, (ts, _) in list(_es_admin_cache.items()):
            if ahora - ts > _ADMIN_TTL_S:
                del _es_admin_cache[k]
    return es


async def destinatarios(bot, db, cfg, origen: int | None) -> list[int]:
    """Elegidos que reciben los avisos del grupo `origen`: los que son admins de él."""
    if origen is None or int(origen) >= 0:
        return []
    fuera = {cfg.admin_user_id, cfg.admin_notify_chat_id}
    salida = []
    for uid in reciben(db):
        if uid in fuera:
            continue
        if await es_admin_de(bot, origen, uid):
            salida.append(uid)
    return salida


# ------------------------------------------------------------ envío

def sin_botones_del_dueño(markup):
    """El teclado de una copia: sin silenciar ni ajustes, que son del dueño."""
    if not isinstance(markup, InlineKeyboardMarkup):
        return markup
    filas = []
    for fila in markup.inline_keyboard:
        quedan = [b for b in fila
                  if not (getattr(b, "callback_data", None) or "").startswith(SOLO_DUEÑO)]
        if quedan:
            filas.append(quedan)
    return InlineKeyboardMarkup(filas) if filas else None


async def _copias(bot, db, metodo: str, destinos: list[int], kw: dict,
                  importante: bool) -> list[tuple[int, int]]:
    from .notify_prefs import sin_sonido_con_modo
    kw = dict(kw)
    if "reply_markup" in kw:
        kw["reply_markup"] = sin_botones_del_dueño(kw["reply_markup"])
    hechas = []
    for uid in destinos:
        # Cada uno, con su sonido (L78): el del dueño es suyo.
        kw["disable_notification"] = sin_sonido_con_modo(sonido_de(db, uid), importante)
        try:
            m = await getattr(bot, metodo)(chat_id=uid, **kw)
        except Forbidden as exc:
            marcar_alcanzable(db, uid, False)
            log.info("equipo: %s no ha abierto el bot, sin copia del aviso: %s", uid, exc)
            continue
        except TelegramError as exc:
            log.info("equipo: copia del aviso a %s fallo: %s", uid, exc)
            continue
        except Exception as exc:  # noqa: BLE001 — una copia nunca tumba el aviso
            log.warning("equipo: copia del aviso a %s fallo: %s", uid, exc)
            continue
        marcar_alcanzable(db, uid, True)
        mid = getattr(m, "message_id", None)
        if mid is not None:
            hechas.append((uid, int(mid)))
    return hechas


async def enviar(bot, db, cfg, origen: int | None, metodo: str = "send_message", *,
                 extra=(), **kw):
    """Manda un aviso de moderación del grupo `origen` al destino de siempre y a su equipo.

    El envío a `cfg.admin_notify_chat_id` es el de antes: devuelve su mensaje y propaga
    el error. Después va una copia a cada admin elegido de ese grupo (y a `extra`, los
    que pida quien llama), y las copias quedan apuntadas para firmarlas juntas. Cada
    copia suena según el gusto de quien la recibe.
    """
    from .notify_prefs import ultimo_importante
    importante = ultimo_importante()   # del `sin_sonido(...)` de esta misma llamada
    if importante is None:
        importante = not kw.get("disable_notification", False)
    destino = cfg.admin_notify_chat_id
    principal = await getattr(bot, metodo)(chat_id=destino, **kw) if destino else None
    otros: list[int] = []
    try:
        for uid in [*await destinatarios(bot, db, cfg, origen), *extra]:
            if uid and uid != destino and uid not in otros:
                otros.append(uid)
    except Exception as exc:  # noqa: BLE001
        log.warning("equipo: no se pudo saber a quién copiar el aviso de %s: %s", origen, exc)
    if not otros:
        return principal
    hechas = await _copias(bot, db, metodo, otros, kw, importante)
    if metodo in ("copy_message", "forward_message"):
        return principal   # la copia del mensaje no lleva botones: nada que firmar
    pid = getattr(principal, "message_id", None)
    if hechas and principal is not None and pid is not None:
        try:
            db.apuntar_copias(int(destino), int(pid), hechas)
        except Exception as exc:  # noqa: BLE001
            log.warning("equipo: no se pudieron apuntar las copias de %s: %s", pid, exc)
    return principal


async def reenviar(bot, db, cfg, origen: int, message_id: int, **kw):
    """El mensaje de alguien, tal cual, encima de su aviso (pedido del admin, L79).

    Reenviado y no copiado: dice de quién es, a qué hora lo mandó y, si a su vez era un
    reenvío, de dónde venía. Si Telegram no deja reenviarlo, se copia como antes. Lanza
    `TelegramError` si tampoco se puede copiar: quien llama lo protege aparte (L55).
    """
    try:
        return await enviar(bot, db, cfg, origen, "forward_message",
                            from_chat_id=origen, message_id=message_id, **kw)
    except BadRequest as exc:
        log.debug("equipo: el mensaje %s de %s no se puede reenviar, se copia: %s",
                  message_id, origen, exc)
        return await enviar(bot, db, cfg, origen, "copy_message",
                            from_chat_id=origen, message_id=message_id, **kw)


def oculta_su_cuenta(reenviado, nombre: str | None) -> bool:
    """¿La persona no deja que se enlace su cuenta? Lo dice su mensaje ya reenviado.

    Es el mismo ajuste de privacidad que hace que Telegram quite, sin avisar, el enlace
    `tg://user?id=` de un aviso (medido el 17-dic-2026 con el bot de verdad). Se compara
    el nombre porque un mensaje que ya era un reenvío trae el origen de otra persona.
    """
    origen = getattr(reenviado, "forward_origin", None)
    if getattr(origen, "type", None) != "hidden_user" or not nombre:
        return False
    visto = getattr(origen, "sender_user_name", None)
    return isinstance(visto, str) and visto.strip().startswith(nombre.strip())


# ------------------------------------------------------------ decidir

async def puede_decidir(context, q, origen: int | None) -> bool:
    """El dueño; un admin del grupo de avisos, si el aviso está ahí; o alguien del equipo
    que es admin del grupo del aviso, en su privado. Si no, se le dice y devuelve False."""
    cfg = context.bot_data["cfg"]
    db = context.bot_data["db"]
    uid = q.from_user.id
    if uid == cfg.admin_user_id:
        return True
    ids = _ids(getattr(q, "message", None))
    donde = ids[0] if ids else None
    puede = False
    if donde is not None and donde == cfg.admin_notify_chat_id and donde < 0:
        puede = await es_admin_de(context.bot, donde, uid, fresco=True)
    elif donde == uid and origen is not None and del_equipo(db, uid):
        puede = await es_admin_de(context.bot, origen, uid, fresco=True)
    if not puede:
        await q.answer(t("eq.no_puedes"), show_alert=True)
    return puede


def solo_su_grupo(context, q) -> bool:
    """¿Su ban vale solo en el grupo del aviso? Sí, si decide en su privado alguien que se
    apuntó solo y no eligió el dueño (decisión del admin, 14-dic: «Solo en su grupo»)."""
    cfg = context.bot_data["cfg"]
    uid = q.from_user.id
    ids = _ids(getattr(q, "message", None))
    return (uid != cfg.admin_user_id and ids is not None and ids[0] == uid
            and uid not in elegidos(context.bot_data["db"]))


def boton_extender(chat_id: int, user_id: int):
    """El botón que le queda al dueño tras un ban «solo en su grupo»."""
    from telegram import InlineKeyboardButton
    return InlineKeyboardMarkup([[InlineKeyboardButton(
        t("eq.b.extender"), callback_data=f"eqext:{int(chat_id)}:{int(user_id)}")]])


def _quien(user) -> str:
    nombre = " ".join(p for p in (getattr(user, "first_name", None),
                                  getattr(user, "last_name", None)) if isinstance(p, str) and p)
    return html.escape((nombre or str(user.id))[:60])


def _firma(user, ts: float) -> str:
    return t("eq.firma", quien=_quien(user), dia=fechas.dia(ts), hora=fechas.cuando(ts, "%H:%M"))


def _ids(msg) -> tuple[int, int] | None:
    """(chat, mensaje) del aviso pulsado, o None si no se sabe (mensaje inaccesible)."""
    if msg is None:
        return None
    chat_id = getattr(msg, "chat_id", None)
    if not isinstance(chat_id, int):
        chat_id = getattr(getattr(msg, "chat", None), "id", None)
    message_id = getattr(msg, "message_id", None)
    if isinstance(chat_id, int) and isinstance(message_id, int):
        return chat_id, message_id
    return None


def _principal(db, ids: tuple[int, int]) -> tuple[int, int]:
    p = db.principal_de_aviso(*ids)
    return p if p else ids


async def reclamar(context, q) -> bool:
    """Apunta que este aviso se decide ahora. Si ya lo decidió alguien, se lo dice,
    deja esta copia como las demás y devuelve False: no se hace nada dos veces."""
    db = context.bot_data["db"]
    msg = getattr(q, "message", None)
    ids = _ids(msg)
    if ids is None or not isinstance(q.from_user.id, int):
        return True
    pchat, pmsg = _principal(db, ids)
    previa = db.reclamar_aviso(pchat, pmsg, q.from_user.id, _quien(q.from_user), time.time())
    if previa is None:
        return True
    await q.answer(t("eq.ya_decidido", quien=previa["nombre"] or previa["por"]), show_alert=True)
    if previa["texto"]:
        base = mensaje_borrado.al_dia(db, (pchat, pmsg), _base(msg))
        await _editar(context.bot, *ids, base + previa["texto"], _es_foto(msg))
    else:
        await _quitar_botones(context.bot, *ids)
    return False


def _es_foto(msg) -> bool:
    return bool(getattr(msg, "photo", None)) or getattr(msg, "caption", None) is not None


def _base(msg) -> str:
    if _es_foto(msg):
        return getattr(msg, "caption_html", None) or ""
    return getattr(msg, "text_html", None) or getattr(msg, "text", None) or ""


async def _quitar_botones(bot, chat_id: int, message_id: int) -> None:
    try:
        await bot.edit_message_reply_markup(chat_id=chat_id, message_id=message_id,
                                            reply_markup=None)
    except TelegramError:
        pass   # doble toque o ya sin botones


async def _editar(bot, chat_id: int, message_id: int, texto: str, foto: bool,
                  queda=None) -> bool:
    """Pone el texto nuevo con los botones `queda` (ninguno por defecto). False si
    Telegram no lo deja (largo, viejo…)."""
    try:
        if foto:
            await bot.edit_message_caption(chat_id=chat_id, message_id=message_id,
                                           caption=texto, parse_mode="HTML", reply_markup=queda)
        else:
            await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=texto,
                                        parse_mode="HTML", reply_markup=queda,
                                        disable_web_page_preview=True)
        return True
    except BadRequest as exc:
        if "not modified" in str(exc).lower():
            return True
        log.info("equipo: no se pudo firmar el aviso %s/%s: %s", chat_id, message_id, exc)
    except TelegramError as exc:
        log.info("equipo: no se pudo firmar el aviso %s/%s: %s", chat_id, message_id, exc)
    return False


async def firmar(context, q, resultado: str = "", *, queda=None) -> None:
    """Edita el aviso y todas sus copias: lo que decía, `resultado` y quién lo decidió y
    cuándo, sin botones (o con `queda`, p. ej. el de silenciar en el del dueño). Si no
    cabe, quita los botones y lo dice en una respuesta."""
    db = context.bot_data["db"]
    bot = context.bot
    msg = getattr(q, "message", None)
    ids = _ids(msg)
    if ids is None:
        # Sin el mensaje (inaccesible), al menos fuera los botones.
        try:
            await q.edit_message_reply_markup(reply_markup=queda)
        except TelegramError:
            pass
        return
    ahora = time.time()
    cola = resultado + "\n" + _firma(q.from_user, ahora)
    foto = _es_foto(msg)
    pchat, pmsg = _principal(db, ids)
    try:
        db.firmar_aviso(pchat, pmsg, cola)
    except Exception as exc:  # noqa: BLE001 — firmar nunca deshace una decisión ya hecha
        log.debug("equipo: no se pudo guardar la firma de %s: %s", pmsg, exc)
    todos = db.copias_de_aviso(pchat, pmsg) or [ids]
    base = mensaje_borrado.al_dia(db, (pchat, pmsg), _base(msg))
    nuevo = base + cola
    limite = 1024 if foto else 4096
    # Sin esperas desde la firma: si el mensaje se borra ahora, se edita ya con ella (L86).
    cabe = len(nuevo) <= limite
    mensaje_borrado.cambiado(db, (pchat, pmsg), nuevo if cabe else base, queda if cabe else None)
    for chat_id, message_id in todos:
        try:
            db.olvidar_revision(chat_id, message_id)   # decidido: un ban posterior no lo reabre
        except Exception:  # noqa: BLE001
            pass
        botones = queda if chat_id == pchat else sin_botones_del_dueño(queda)
        if cabe and await _editar(bot, chat_id, message_id, nuevo, foto, botones):
            continue
        await _quitar_botones(bot, chat_id, message_id)
        try:
            await bot.send_message(chat_id=chat_id, text=cola.strip(), parse_mode="HTML",
                                   reply_to_message_id=message_id, disable_notification=True)
        except TelegramError as exc:
            log.info("equipo: tampoco se pudo responder al aviso %s: %s", message_id, exc)


async def editar_todos(bot, db, chat_id: int, message_id: int, texto: str, *,
                       foto: bool = False) -> int:
    """Edita un aviso y sus copias con el mismo texto y sin botones (correcciones, cierres)."""
    pchat, pmsg = db.principal_de_aviso(chat_id, message_id) or (chat_id, message_id)
    todos = db.copias_de_aviso(pchat, pmsg) or [(chat_id, message_id)]
    texto = mensaje_borrado.al_dia(db, (pchat, pmsg), texto)
    mensaje_borrado.cambiado(db, (pchat, pmsg), texto)
    hechos = 0
    for c, m in todos:
        if await _editar(bot, c, m, texto, foto):
            hechos += 1
    return hechos


# ------------------------------------------------------------ el privado del elegido

async def al_abrir(context, user_id: int) -> bool:
    """Un elegido que no había abierto el bot lo abre: ya se le puede escribir."""
    db = context.bot_data.get("db")
    if db is None or user_id not in sin_abrir(db) or not recibe(db, user_id):
        return False
    marcar_alcanzable(db, user_id, True)
    log.info("equipo: %s ha abierto el bot; ya recibe los avisos de sus grupos", user_id)
    return True


# ------------------------------------------------------------ el panel (en /alertas)

async def candidatos(bot, db, cfg) -> list[tuple[int, str, int]]:
    """(user_id, nombre, n.º de grupos donde es admin) de los admins humanos de los
    grupos del bot, sin el dueño; y los elegidos que ya no lo son, con 0."""
    vistos: dict[int, list] = {}
    for fila in db.all_chats():
        chat_id = fila["chat_id"]
        try:
            admins = await bot.get_chat_administrators(chat_id)
        except TelegramError as exc:
            log.debug("equipo: sin lista de admins de %s: %s", chat_id, exc)
            continue
        for a in admins:
            u = a.user
            if u.is_bot or getattr(a, "is_anonymous", False) or u.id == cfg.admin_user_id:
                continue
            nombre = " ".join(p for p in (u.first_name, u.last_name) if p) or str(u.id)
            vistos.setdefault(u.id, [nombre, 0])[1] += 1
            _es_admin_cache[(int(chat_id), int(u.id))] = (time.time(), True)
    for uid in [*elegidos(db), *apuntados(db)]:
        vistos.setdefault(uid, [str(uid), 0])
    return sorted(((uid, n, g) for uid, (n, g) in vistos.items()),
                  key=lambda x: (-x[2], x[1].lower()))


def teclado(db, gente: list[tuple[int, str, int]]):
    from telegram import InlineKeyboardButton
    activos, pendientes, quietos = set(elegidos(db)), sin_abrir(db), pausados(db)
    solos = set(apuntados(db)) if libre(db) else set()
    filas = [[InlineKeyboardButton(t("eq.b.modo_libre" if libre(db) else "eq.b.modo_dueño"),
                                   callback_data="npref:eqm:")]]
    for uid, nombre, grupos in gente[:40]:
        if uid in activos:
            marca = "⏸️" if uid in quietos else "✅"
        else:
            marca = "🙋" if uid in solos else "▫️"
        aviso = " ⚠️" if uid in reciben(db) and uid in pendientes else ""
        filas.append([InlineKeyboardButton(
            f"{marca} {nombre[:28]} · {t('eq.un_grupo') if grupos == 1 else t('eq.n_grupos', n=grupos)}{aviso}",
            callback_data=f"npref:eqt:{uid}")])
    filas.append([InlineKeyboardButton(t("cfg.b.back"), callback_data="npref:eqv:")])
    return InlineKeyboardMarkup(filas)


def texto_panel(db, cfg) -> str:
    grupo = cfg.admin_notify_chat_id and cfg.admin_notify_chat_id != cfg.admin_user_id
    return (t("eq.panel") + t("eq.panel_libre" if libre(db) else "eq.panel_dueño")
            + t("eq.panel_marcas")
            + (t("eq.panel_grupo") if grupo else t("eq.panel_sin_grupo"))
            + (t("eq.panel_pendientes") if set(reciben(db)) & sin_abrir(db) else ""))


# ------------------------------------------------------------ el /alertas de cada admin

async def mis_grupos(bot, db, user_id: int) -> list[str]:
    """Títulos de los grupos moderados donde es admin."""
    salida = []
    for fila in db.all_chats():
        if await es_admin_de(bot, fila["chat_id"], user_id):
            salida.append(fila["title"] or str(fila["chat_id"]))
    return salida


def texto_mio(db, user_id: int, grupos: list[str]) -> str:
    lista = html.escape(", ".join(grupos)) if grupos else "?"
    if recibe(db, user_id):
        alcance = t("eq.mio.alcance_todos" if user_id in elegidos(db) else "eq.mio.alcance_su_grupo")
        return t("eq.mio.recibe", grupos=lista) + alcance
    if user_id in elegidos(db) or libre(db):
        return t("eq.mio.puede", grupos=lista)
    return t("eq.mio.no_puede")


def teclado_mio(db, user_id: int):
    from telegram import InlineKeyboardButton
    if not (user_id in elegidos(db) or libre(db)):
        return None
    filas = [[InlineKeyboardButton(t("eq.b.mio_si" if recibe(db, user_id) else "eq.b.mio_no"),
                                   callback_data="eqme:rx")]]
    if recibe(db, user_id):
        filas.append([InlineKeyboardButton(t(f"alerts.sonido.{sonido_de(db, user_id)}"),
                                           callback_data="eqme:son")])
    return InlineKeyboardMarkup(filas)


async def cambiar(bot, db, cfg, user_id: int, dueño) -> str:
    """Activa o quita a un admin y se lo dice por privado. Devuelve el texto del toque."""
    activo = user_id not in elegidos(db)
    poner(db, user_id, activo)
    quien = _quien(dueño)
    try:
        await bot.send_message(chat_id=user_id,
                               text=t("eq.hola" if activo else "eq.adios", dueño=quien),
                               parse_mode="HTML", disable_notification=not activo)
    except Forbidden:
        if activo:
            marcar_alcanzable(db, user_id, False)
            log.info("equipo: %s elegido, pero aún no ha abierto el bot", user_id)
            return t("eq.toast_sin_abrir")
    except TelegramError as exc:
        log.info("equipo: no se pudo avisar a %s del cambio: %s", user_id, exc)
    else:
        marcar_alcanzable(db, user_id, True)
    log.info("equipo: %s %s por el dueño", user_id, "elegido" if activo else "quitado")
    return t("eq.toast_on") if activo else t("eq.toast_off")
