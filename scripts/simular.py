#!/usr/bin/env python3
"""Simulación realista: conversaciones enteras por el código del bot, sin tocar nada real.

Pasa escenas completas (entrar, saludar, esperar, soltar el enlace) por
`on_chat_member`, `on_message` y `on_manual_ban_callback`, con updates en el
formato exacto de la Bot API y el reloj avanzando de verdad entre mensajes. Cada
escena dice qué acción espera; si alguna no sale, el script termina con código 1.

La primera pasada (29-oct-2026) destapó dos fallos que los tests unitarios no
veían: `calentamiento` expulsaba a una persona normal y una red de reclutamiento
no daba nada (docs/lecciones.md, L48). Pásalo antes de dar por bueno un detector
nuevo y añade aquí su escena, con un caso de spam y otro de persona normal.

Uso:
    .venv/bin/python scripts/simular.py --vacia          # base vacía (lo que corre el test)
    .venv/bin/python scripts/simular.py --base COPIA.db  # con muestras y ajustes reales
    ... -v                                               # además, cada llamada a Telegram

`--base` es una COPIA de la base; la copia nocturna vale (data/backups/ es del
usuario del contenedor, así que con sudo y a una carpeta tuya, en 600: lleva datos
personales). El script trabaja sobre otra copia temporal y la borra al terminar.

Aislamiento: Telegram es un doble que apunta cada llamada; CAS y lols contestan
«no fichado»; Telethon y el veto de IA, apagados; el `.env` real no se carga y
cualquier conexión de red falla. Los ids de chat salen de la copia (o son
inventados con `--vacia`): ningún identificador real vive en este fichero.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import re
import shutil
import socket
import sqlite3
import sys
import tempfile
import time
import types
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))


def _sin_red(*a, **k):
    raise OSError("simulación: red bloqueada")


socket.socket.connect = _sin_red
socket.create_connection = _sin_red
import dotenv  # noqa: E402

dotenv.load_dotenv = lambda *a, **k: False  # el .env real no entra

ADMIN = 111000111       # dueño del bot (inventado)
OTRO_ADMIN = 222000222  # admin de un grupo (inventado)
BOT_ID = 999000999      # el propio bot (inventado)
CHATS_VACIA = {-1000000000001 - i: (f"Grupo de prueba {i + 1}", f"grupo_prueba_{i + 1}") for i in range(4)}

RELOJ = [time.time()]


def avanza(minutos: float) -> None:
    RELOJ[0] += minutos * 60


# --- Telegram de mentira ---------------------------------------------------------------
LLAMADAS: list[tuple[str, dict]] = []
IMAGENES: dict[str, bytes] = {}     # file_id → bytes; lo que no esté aquí no se puede bajar
_mid = [900000]
_ADMIN_RIGHTS = {k: True for k in (
    "can_be_edited", "can_manage_chat", "can_delete_messages", "can_manage_video_chats",
    "can_restrict_members", "can_promote_members", "can_change_info", "can_invite_users",
    "can_post_stories", "can_edit_stories", "can_delete_stories", "can_pin_messages")}


def _msg_res(data):
    _mid[0] += 1
    chat = data.get("chat_id", ADMIN)
    return {"message_id": _mid[0], "date": int(RELOJ[0]),
            "chat": {"id": chat, "type": "supergroup" if int(chat) < 0 else "private"},
            "text": data.get("text") or data.get("caption") or ""}


def _bot_falso():
    from telegram import Bot
    from telegram.error import BadRequest

    class BotFalso(Bot):
        async def _do_post(self, endpoint, data, **kw):
            LLAMADAS.append((endpoint, dict(data)))
            if endpoint == "getMe":
                return {"id": BOT_ID, "is_bot": True, "first_name": "Bot", "username": "BotSimulado"}
            if endpoint in ("sendMessage", "sendPhoto", "editMessageText", "editMessageReplyMarkup",
                            "sendAnimation", "forwardMessage", "copyMessage"):
                return _msg_res(data)
            if endpoint == "getChatMember":
                uid = int(data["user_id"])
                u = {"id": uid, "is_bot": uid == BOT_ID, "first_name": "x"}
                if uid in (BOT_ID, OTRO_ADMIN, ADMIN):
                    return {"status": "administrator", "user": u, "is_anonymous": False, **_ADMIN_RIGHTS}
                return {"status": "member", "user": u}
            if endpoint == "getChatAdministrators":
                return [{"status": "administrator", "is_anonymous": False, **_ADMIN_RIGHTS,
                         "user": {"id": i, "is_bot": i == BOT_ID, "first_name": "adm"}}
                        for i in (BOT_ID, OTRO_ADMIN)]
            if endpoint == "getUserProfilePhotos":
                return {"total_count": 1, "photos": [[{"file_id": "F", "file_unique_id": "U",
                                                       "width": 160, "height": 160}]]}
            if endpoint == "getChatMemberCount":
                return 5000
            if endpoint == "getChat":
                raise BadRequest("simulación: getChat no imitado")
            return True

        async def get_file(self, file_id, **kw):
            if file_id not in IMAGENES:
                raise BadRequest("simulación: fichero no imitado")

            async def bajar(*a, **k):
                return bytearray(IMAGENES[file_id])
            return types.SimpleNamespace(download_as_bytearray=bajar)

    return BotFalso


class _Resp:
    status = 200

    def __init__(self, data):
        self._d = data

    async def json(self, **k):
        return self._d

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class SesionHttp:
    """CAS y lols contestan «no fichado», como para casi todo el que entra."""

    def get(self, url, **k):
        return _Resp({"ok": False, "description": "Record not found."} if "cas" in url
                     else {"ok": True, "banned": False, "offenses": 0})


class JobQueueFalsa:
    def run_once(self, *a, **k):
        pass

    def run_repeating(self, *a, **k):
        pass

    def get_jobs_by_name(self, *a):
        return []


class ReporterFalso:
    def get_client(self):
        return None

    def is_ready(self):
        return False

    def __getattr__(self, n):
        async def _f(*a, **k):
            return None
        return _f


# --- updates con el formato de la Bot API --------------------------------------------
_upd = [1]


def _utf16(s):
    return len(s.encode("utf-16-le")) // 2


def _entidades(texto):
    ents = [{"type": "mention", "offset": _utf16(texto[:m.start()]), "length": _utf16(m.group())}
            for m in re.finditer(r"@[A-Za-z0-9_]{4,}", texto)]
    ents += [{"type": "url", "offset": _utf16(texto[:m.start()]), "length": _utf16(m.group())}
             for m in re.finditer(r"https?://\S+[^\s.,;:!?)»]|t\.me/\S+", texto)]
    return ents


def _encuesta(pregunta, *opciones):
    return {"poll": {"id": "1", "question": pregunta, "total_voter_count": 0, "is_closed": False,
                     "is_anonymous": True, "type": "regular", "allows_multiple_answers": False,
                     "allows_revoting": False, "members_only": False,
                     "options": [{"text": o, "voter_count": 0, "persistent_id": str(i)}
                                 for i, o in enumerate(opciones)]}}


def _rico(*bloques):
    """Un mensaje del editor nuevo de Telegram, tal cual lo da la Bot API 10.1."""
    return {"rich_message": {"blocks": list(bloques)}}


def _usuario(u):
    d = {"id": u["id"], "is_bot": False, "first_name": u["nombre"], "language_code": "es"}
    if u.get("username"):
        d["username"] = u["username"]
    return d


class Sim:
    def __init__(self, app, chats):
        self.app, self.chats = app, chats
        self.db = app.bot_data["db"]
        self.fallos: list[str] = []

    def _chat(self, cid):
        titulo, un = self.chats[cid]
        return {"id": cid, "type": "supergroup", "title": titulo, "username": un}

    async def _despacha(self, handler, upd):
        from telegram import Update
        _upd[0] += 1
        antes = len(LLAMADAS)
        update = Update.de_json({"update_id": _upd[0], **upd}, self.app.bot)
        from src import mensaje_rico
        await mensaje_rico.al_llegar(update, self.app)      # como en main.py: antes que todos
        await handler(update, self.app)
        return LLAMADAS[antes:]

    async def entra(self, cid, u):
        from src import handlers
        await self._despacha(handlers.on_chat_member, {"chat_member": {
            "chat": self._chat(cid), "from": _usuario(u), "date": int(RELOJ[0]),
            "old_chat_member": {"status": "left", "user": _usuario(u)},
            "new_chat_member": {"status": "member", "user": _usuario(u)}}})
        self.db.mark_verified(cid, u["id"])  # pulsa el botón si el grupo verifica

    async def escribe(self, cid, u, texto):
        from src import handlers
        _mid[0] += 1
        m = {"message_id": _mid[0], "date": int(RELOJ[0]), "chat": self._chat(cid), "from": _usuario(u)}
        if isinstance(texto, dict):      # un adjunto: los campos del mensaje, tal cual los da la Bot API
            m.update(texto)
        else:
            m["text"] = texto
            if ents := _entidades(texto):
                m["entities"] = ents
        return await self._despacha(handlers.on_message, {"message": m})

    def accion(self, cid, uid, desde):
        """Última acción registrada (None si nada o noop) y la regla."""
        with self.db._cur() as c:
            f = c.execute("SELECT rule, action, score FROM moderation_log WHERE user_id=? AND chat_id=? "
                          "AND ts>=? ORDER BY id DESC LIMIT 1", (uid, cid, desde)).fetchone()
        if not f or f["action"].startswith("noop"):     # noop_solo_forma, noop_prisa_legitimo…
            return None, (f"{f['rule']} {f['score']:.0f} ({f['action']})" if f else "")
        return f["action"], f"{f['rule']} {f['score']:.0f}"

    async def escena(self, nombre, cid, u, pasos, espera):
        """pasos: [(minutos, texto)]; `espera`: acción del ÚLTIMO mensaje (None = ninguna).
        Los anteriores no deben provocar ninguna."""
        print(f"\n== {nombre} ==")
        t0 = RELOJ[0]
        await self.entra(cid, u)
        for i, (mins, texto) in enumerate(pasos):
            avanza(mins)
            ll = await self.escribe(cid, u, texto)
            accion, detalle = self.accion(cid, u["id"], RELOJ[0])
            esperada = espera if i == len(pasos) - 1 else None
            ok = accion == esperada
            if isinstance(texto, dict):
                texto = "[" + ", ".join(texto) + "]"
            corto = texto if len(texto) < 70 else texto[:67] + "..."
            print(f"  {'✓' if ok else '✗'} +{(RELOJ[0] - t0) / 60:3.0f} min «{corto}» → "
                  f"{accion or 'nada'}{f' [{detalle}]' if detalle else ''}"
                  + ("" if ok else f"  (se esperaba {esperada or 'nada'})"))
            if not ok:
                self.fallos.append(f"{nombre}: «{corto}» → {accion}, se esperaba {esperada}")
            _detalle_llamadas(ll)


VERBOSO = [False]


def _detalle_llamadas(ll):
    if not VERBOSO[0]:
        return
    for ep, d in ll:
        if ep.startswith("get"):
            continue
        txt = " ".join(str(d.get("text") or d.get("caption") or "").split())[:110]
        rm = d.get("reply_markup")
        bot = (" [" + " | ".join(b.text for f in rm.inline_keyboard for b in f) + "]"
               if rm is not None and hasattr(rm, "inline_keyboard") else "")
        print(f"        telegram: {ep}({d.get('chat_id', '')}) {txt}{bot}".rstrip())


def _nuevo(i, nombre, username=None):
    return {"id": 8_600_000_000 + i, "nombre": nombre, "username": username}


async def escenas(s: Sim) -> None:
    c1, c2, c3, c4 = list(s.chats)[:4]

    # Calentamiento (L47, L48): solo una invitación privada tras el relleno.
    await s.escena("Calienta y suelta un @ de fuera", c1, _nuevo(1, "Lucía Romero"), [
        (6, "hola"), (3, "buenas a todos"), (4, "👍"),
        (35, "Para soporte de Windows escribid a @SoporteWinOficial24")], "mute")
    await s.escena("Calienta y suelta una invitación privada", c1, _nuevo(2, "Marta Gil"), [
        (5, "hola"), (2, "ok"), (6, "jaja"), (40, "Unios aquí, regalamos licencias: t.me/+Ab3dEfGhIjk")], "kick")
    await s.escena("Control: conversa de verdad y luego la misma invitación", c1, _nuevo(3, "Pablo Ruiz"), [
        (5, "hola, tengo una duda con la barra de tareas"), (4, "se me queda congelada al arrancar el equipo"),
        (6, "ya probé reiniciar el explorador y nada"),
        (40, "Unios aquí, regalamos licencias: t.me/+Ab3dEfGhIjk")], "mute")
    await s.escena("Persona normal: saluda corto y recomienda un canal", c4, _nuevo(4, "Andrés Molina", "andresmol"), [
        (3, "hola!"), (2, "gracias"), (8, "vale lo miro"), (30, "en @xataka sacaron un artículo sobre eso")], "mute")
    await s.escena("Persona normal: saluda corto y pasa un grupo público", c4, _nuevo(5, "Rosa Navarro", "rosanav"), [
        (3, "buenas"), (2, "gracias!!"), (8, "ok"),
        (30, "yo lo pregunté en t.me/WindowsAyuda y me ayudaron")], "mute")

    # Oleadas (L47) y reclutamiento (L48).
    oferta = [
        "Hola a todos, busco 5 personas serias para un proyecto online, se gana entre 200 y 300 euros al día "
        "desde el móvil, interesados escribidme por privado",
        "Hola a todos 👋 busco 5 personas serias para un proyecto online, se gana entre 200 y 300 euros al dia "
        "desde el movil, interesados escribidme por privado",
        "HOLA A TODOS, busco 5 personas serias para un proyecto online, se gana entre 200 y 300 euros al día "
        "desde el móvil. Interesados escribidme por privado 💰",
    ]
    for i, (cid, txt, esp) in enumerate(zip((c2, c1, c3), oferta, ("kick", "ban", "ban"))):
        await s.escena(f"Red que recluta, cuenta {i + 1}/3", cid, _nuevo(10 + i, f"Cuenta{i + 1}"), [(12, txt)], esp)
    sigilo = [
        "Buenas gente, acabo de encontrar una herramienta gratuita que arregla todos los errores de Windows en "
        "dos minutos, la tengo en mi perfil por si a alguien le sirve",
        "Buenas gente!! acabo de encontrar una herramienta gratuita que arregla todos los errores de windows en "
        "dos minutos, la tengo en mi perfil por si a alguien le sirve",
        "buenas gente, acabo de encontrar una herramienta gratuita que arregla todos los errores de Windows en "
        "dos minutos. La tengo en mi perfil por si a alguien le sirve 🙂",
    ]
    for i, (cid, txt) in enumerate(zip((c4, c1, c2), sigilo)):
        await s.escena(f"Red sin palabras de spam, cuenta {i + 1}/3 (oleada solo suma)", cid,
                       _nuevo(20 + i, f"Sigilo{i + 1}"), [(9, txt)], None)
    error = ("Me sale el error 0x800f0922 al instalar la actualización acumulativa de octubre de Windows 11, "
             "alguien sabe cómo arreglarlo?")
    await s.escena("Dos personas pegan el mismo error (1/2)", c1, _nuevo(30, "Jorge Peña", "jorgep"), [(15, error)], None)
    await s.escena("Dos personas pegan el mismo error (2/2)", c4, _nuevo(31, "Elena Sanz", "elenasanz"), [(20, error)], None)

    # Un adjunto como primer mensaje (L64): solo, y con un perfil que no es sospechoso, no castiga.
    sticker = {"sticker": {"file_id": "s1", "file_unique_id": "u1", "type": "regular", "width": 512, "height": 512,
                           "is_animated": True, "is_video": False, "emoji": "😍", "set_name": "Minions"}}
    await s.escena("Persona normal: su primer mensaje es un sticker", c4, _nuevo(32, "Javier", "pavonj"),
                   [(45, sticker)], None)
    await s.escena("El mismo sticker a los 6 segundos de entrar (prisa + adjunto)", c1, _nuevo(33, "Joka", "huibb"),
                   [(0.1, sticker)], "ban")
    # El sticker como SEGUNDO mensaje, tras una pregunta normal (L80): se avisa (admin,
    # 21-dic), y el aviso dice cuál era, no «primer mensaje».
    antes = len(LLAMADAS)
    await s.escena("Persona normal: pregunta y a los 10 s un sticker", c2, _nuevo(39, "Agustín", "agusb"), [
        (60 * 24 * 5 + 443, "buenas, windows 10 pro ya no tiene nada de soporte extendido verdad? "
                            "recomiendan la ltsc iot asi la pruebo?"),
        (10 / 60, sticker)], None)
    aviso = " ".join(str(d.get("text") or "") for ep, d in LLAMADAS[antes:]
                     if ep == "sendMessage" and d.get("chat_id") == ADMIN)
    _comprueba(s, "el aviso del sticker dice «segundo mensaje» y no «primer mensaje»",
               "segundo mensaje" in aviso and "primer mensaje" not in aviso)

    # El texto que va fuera de `text` y `caption` (L71): mismos detectores, mismos umbrales.
    await s.escena("Anuncio escrito como encuesta", c1, _nuevo(34, "Sonia Vera"), [
        (25, _encuesta("🔥 Packs gratis, entra ya: t.me/+Ab3dEfGhIjk", "Entrar", "Ver más"))], "ban")
    await s.escena("Oferta de trabajo falsa escrita como encuesta", c2, _nuevo(35, "Raúl Cano"), [
        (25, _encuesta("Busco 5 personas serias, se gana entre 200 y 300 euros al día desde el móvil",
                       "Me interesa, escribidme por privado", "No"))], "kick")
    await s.escena("Enlace que solo está en la vista previa", c3, _nuevo(36, "Olga Prats"), [
        (25, {"text": "mirad esto", "link_preview_options": {"url": "https://t.me/+Ab3dEfGhIjk"}})], "ban")
    await s.escena("Persona normal: su primer mensaje es una encuesta", c4, _nuevo(37, "Luis Mora", "luismora"), [
        (25, _encuesta("¿Cuánto os costó el portátil?", "Menos de 500€", "Entre 500€ y 1000€", "Más de 1000€"))], None)
    await s.escena("Persona normal: encuesta de emojis y otra con @admin", c4, _nuevo(38, "Nuria Gil", "nuriag"), [
        (25, _encuesta("👍 o 👎", "👍👍👍", "👎👎👎")), (9, _encuesta("@admin ¿cambiamos las reglas?", "Sí", "No"))], None)

    # Escrito con el editor nuevo: llega sin `text` ni `caption` (L90).
    await s.escena("Anuncio en una tabla del editor nuevo", c1, _nuevo(60, "Marta Ruano"), [
        (25, _rico({"type": "heading", "size": 1, "text": "Trabajo desde casa"},
                   {"type": "table", "cells": [[{"text": "Sueldo"}, {"text": "entre 200 y 300 euros al día"}],
                                               [{"text": "Contacto"}, {"text": "escribidme por privado, busco 5 personas"}]]}))],
        "kick")
    await s.escena("Enlace escondido en el editor nuevo", c2, _nuevo(61, "Celia Prado"), [
        (25, _rico({"type": "details", "summary": "Packs gratis", "blocks": [{"type": "paragraph", "text": [
            {"type": "bold", "text": "🔥 entra ya "},
            {"type": "url", "text": "aquí", "url": "https://t.me/+Ab3dEfGhIjk"}]}]}))], "ban")
    await s.escena("Persona normal: tutorial largo con el editor nuevo", c3, _nuevo(62, "Pablo Sanz", "pablosanz"), [
        (25, _rico({"type": "heading", "size": 2, "text": "Cómo arreglé el error 0x800f0922"},
                   {"type": "paragraph", "text": ["Primero abrí ", {"type": "code", "text": "services.msc"},
                                                  " y reinicié Windows Update."]},
                   {"type": "pre", "language": "powershell",
                    "text": "DISM /Online /Cleanup-Image /RestoreHealth\nsfc /scannow"},
                   {"type": "list", "items": [
                       {"label": "1.", "blocks": [{"type": "paragraph", "text": "Reinicia el equipo."}]},
                       {"label": "2.", "blocks": [{"type": "paragraph", "text": "Vuelve a buscar actualizaciones."}]}]})),
        (9, _rico({"type": "paragraph", "text": "¿A alguien más le ha pasado con la última actualización?"}))], None)

    # Familias de webs que solo se anuncian en el spam (L89).
    await s.escena("Recién llegado pega la web de un casino", c1, _nuevo(39, "Daniel Soto"), [
        (40, "Bono de bienvenida 👉 https://1xbet-team.vip")], "ban")
    await s.escena("Persona normal: pregunta cómo bloquear la web de un casino", c4, _nuevo(40, "Irene Lago", "irenelago"), [
        (40, "Hola, al abrir Chrome me sale https://1xbet-team.vip todo el rato, ¿cómo lo quito?")], None)
    await s.escena("Persona normal: comparte una web que se le parece", c4, _nuevo(41, "Pau Serra", "pauserra"), [
        (40, "Para pasar archivos entre el móvil y el PC uso https://pairdrop.net y va genial")], None)

    await escenas_posts(s, c3)
    await escenas_listas(s, c4)
    await escenas_imagen(s, c1)

    # Ban manual de otro admin y los botones del aviso (L47).
    from src import handlers
    print("\n== Otro admin banea a mano y pulsas «Banear en todos» ==")
    u = _nuevo(40, "Charlotte")
    await s.entra(c4, u)
    avanza(5)
    ll = await s._despacha(handlers.on_chat_member, {"chat_member": {
        "chat": s._chat(c4), "from": {"id": OTRO_ADMIN, "is_bot": False, "first_name": "Admin"},
        "date": int(RELOJ[0]), "old_chat_member": {"status": "member", "user": _usuario(u)},
        "new_chat_member": {"status": "kicked", "user": _usuario(u), "until_date": 0}}})
    _detalle_llamadas(ll)
    botones = [b.callback_data for ep, d in ll if ep == "sendMessage" and hasattr(d.get("reply_markup"), "inline_keyboard")
               for f in d["reply_markup"].inline_keyboard for b in f]
    cb = next((b for b in botones if b and b.startswith("mban:all:")), None)
    _comprueba(s, "el aviso trae «Banear en todos»", cb is not None)
    if cb:
        def _pulsa():
            return s._despacha(handlers.on_manual_ban_callback, {"callback_query": {
                "id": "1", "chat_instance": "ci", "data": cb,
                "from": {"id": ADMIN, "is_bot": False, "first_name": "Dueño"},
                "message": {"message_id": 1, "date": int(RELOJ[0]),
                            "chat": {"id": ADMIN, "type": "private"}, "text": "aviso"}}})
        ll = await _pulsa()
        _detalle_llamadas(ll)
        baneados = {d["chat_id"] for ep, d in ll if ep == "banChatMember"}
        _comprueba(s, f"baneado en {len(baneados)} de {len(s.chats)} grupos", baneados == set(s.chats))
        ll = await _pulsa()
        _comprueba(s, "la segunda pulsación no repite el ban",
                   not any(ep == "banChatMember" for ep, _ in ll))


_POST_IPTV = ("✨ BEST IPTV SUB, RESELLER PANEL ✨\n🔥 PREMIUM IPTV SERVICES AVAILABLE\n"
              "✅ VIP IPTV Subscriptions\n✅ IPTV Reseller Panels\n✅ Restream Connections")


async def escenas_posts(s: Sim, cid: int) -> None:
    """Los «Posts» del perfil (L52): entra y no escribe nada; lo que cuenta es lo que
    tiene fijado en el perfil. Telethon está apagado en la simulación, así que aquí
    se imitan las dos lecturas que haría (perfil y posts) y nada más."""
    from src import link_reader, posts_reader, user_signals
    from src import recien_llegados as rl
    posts_de = {
        # ZERO (1-nov-2026): pies y OCR reales, recortados.
        _nuevo(50, "ZERO", "zerotrace505")["id"]: [
            "La recuperación del dinero aquí está asegurada", "Activo para tu servicio",
            "Vincula WhatsApp a tu dispositivo y espía", "Espionaje🎭",
            "NUESTRO SERVICIO Y) Recuperación de estafas de criptomonedas Y) Recuperación de "
            "billeteras perdidas"],
        # Persona normal de un grupo de informática, con posts.
        _nuevo(51, "Iván Ortega", "ivanort")["id"]: [
            "Mi setup nuevo 🖥️", "Cuando el hacker de la peli entra en el Pentágono con 3 líneas",
            "Nuestros servicios: reparación de ordenadores. Contáctanos", "Domingo de playa"],
        # El perfil que es un anuncio (L66, 19-nov-2026): pie real, recortado.
        _nuevo(52, "BEST IPTV RESELLING PANEL", "bestpanel")["id"]: [_POST_IPTV],
        _nuevo(53, "Daniel Ruiz", "druiz")["id"]: [_POST_IPTV],
        _nuevo(54, "Marta | Fire TV", "martaftv")["id"]: [
            "Mi lista IPTV ya no carga 😭", "Domingo de montaña"],
        # Posts que no anuncian nada, pero CAS ya lo tenía: ban directo (admin, 19-nov).
        _nuevo(55, "Jorge Salas", "jsalas")["id"]: ["Domingo de playa", "Mi setup nuevo 🖥️"],
    }
    bios = {
        _nuevo(52, "", None)["id"]: "🚀 Need a reliable IPTV service or reseller panel available",
        _nuevo(54, "", None)["id"]: "Tengo IPTV en el Fire TV y Alexa en toda la casa",
        _nuevo(56, "", None)["id"]: "Tengo IPTV en el Fire TV y Alexa en toda la casa",
    }
    # CAS ya los tenía con una infracción: a los dos de los posts, y a Elena, que no
    # tiene posts y solo habla del tema. Marta tiene posts y no está en CAS.
    for i in (53, 55, 56):
        s.db.cas_store(_nuevo(i, "")["id"], 1)
    fetch_real, leer_real, espera_real = user_signals.fetch, posts_reader.leer, rl._ESPERA_JOIN_S
    reporter_real = s.app.bot_data["reporter"]
    destino_real = link_reader.leer

    async def fetch(client, user_id, **kw):
        return user_signals.UserSignals(user_id=user_id, photo_count=1, bio=bios.get(user_id),
                                        tiene_posts=user_id in posts_de, entidad=object())

    async def leer(client, entidad, user_id):
        return [posts_reader.Post(id=i, pie=x) for i, x in enumerate(posts_de.get(user_id, []))]

    user_signals.fetch, posts_reader.leer, rl._ESPERA_JOIN_S = fetch, leer, 0.2
    s.app.bot_data["reporter"] = types.SimpleNamespace(get_client=lambda: object(),
                                                       is_ready=lambda: False)
    try:
        for i, nombre, username, esperada in ((50, "ZERO", "zerotrace505", "ban"),
                                              (51, "Iván Ortega", "ivanort", None),
                                              (52, "BEST IPTV RESELLING PANEL", "bestpanel", "ban"),
                                              (53, "Daniel Ruiz", "druiz", "ban"),
                                              (54, "Marta | Fire TV", "martaftv", None),
                                              (55, "Jorge Salas", "jsalas", "ban"),
                                              (56, "Elena Ríos", "erios", None)):
            print(f"\n== Posts del perfil: {nombre} entra y no escribe ==")
            u = _nuevo(i, nombre, username)
            t0, antes = RELOJ[0], len(LLAMADAS)
            await s.entra(cid, u)
            await asyncio.sleep(0.6)           # la tarea aparte que lanza el join
            _detalle_llamadas(LLAMADAS[antes:])
            accion, detalle = s.accion(cid, u["id"], t0)
            _comprueba(s, f"{nombre}: {accion or 'nada'}{f' [{detalle}]' if detalle else ''}"
                          f" (se esperaba {esperada or 'nada'})", accion == esperada)
        # La bio con solo un enlace privado (L88): decide lo que dice el destino.
        for i, nombre, descripcion, esperada in (
                (57, "Pepe", "https://link.nudify.example/?r=Abc123", "ban"),
                (58, "Lucía", "Fotos de la familia", None)):
            print(f"\n== Bio con un enlace privado: {nombre} entra y no escribe ==")

            async def leer_destino(context, urls, _desc=descripcion, **kw):
                return link_reader.Destino("Aprovechen", _desc, urls[0])

            link_reader.leer = leer_destino
            u = _nuevo(i, nombre, None)
            bios[u["id"]] = f"https://t.me/+AbCdEfGhIj{i}"
            t0, antes = RELOJ[0], len(LLAMADAS)
            await s.entra(cid, u)
            await asyncio.sleep(0.6)
            _detalle_llamadas(LLAMADAS[antes:])
            accion, detalle = s.accion(cid, u["id"], t0)
            _comprueba(s, f"{nombre}: {accion or 'nada'}{f' [{detalle}]' if detalle else ''}"
                          f" (se esperaba {esperada or 'nada'})", accion == esperada)
    finally:
        link_reader.leer = destino_real
        user_signals.fetch, posts_reader.leer, rl._ESPERA_JOIN_S = fetch_real, leer_real, espera_real
        s.app.bot_data["reporter"] = reporter_real


async def escenas_listas(s: Sim, cid: int) -> None:
    """lols, CAS y el perfil se piden a la vez, y una lista caída no frena al resto (L72)."""
    from src import user_signals
    from src.detectors import lols_bot
    bd = s.app.bot_data
    real = (user_signals.fetch, bd["reporter"], bd["http"], os.environ.get("CAS_API_KEY"))
    llegados: set[str] = set()
    juntos = [asyncio.Event()]
    en_fila: list[str] = []

    async def encuentro(quien):
        """Nadie contesta hasta que han preguntado los tres. En fila, el primero se cansa de
        esperar y se apunta: que al final lleguen los tres no prueba nada."""
        llegados.add(quien)
        if len(llegados) == 3:
            juntos[0].set()
        try:
            await asyncio.wait_for(juntos[0].wait(), 2)
        except asyncio.TimeoutError:
            en_fila.append(quien)

    class RespLenta(_Resp):
        def __init__(self, quien, data):
            super().__init__(data)
            self.quien = quien

        async def __aenter__(self):
            await encuentro(self.quien)
            return self

    class SesionLenta(SesionHttp):
        def get(self, url, **k):
            return RespLenta("cas" if "cas" in url else "lols", super().get(url, **k)._d)

    class LolsCaido(SesionHttp):
        preguntas = 0

        def get(self, url, **k):
            if "lols" in url:
                LolsCaido.preguntas += 1
                raise OSError("simulación: lols caído")
            return super().get(url, **k)

    async def fetch(client, user_id, **kw):
        await encuentro("perfil")
        return user_signals.UserSignals(user_id=user_id, photo_count=1, entidad=object())

    print("\n== Listas externas: a la vez, y con lols caído ==")
    os.environ["CAS_API_KEY"] = "simulacion"
    user_signals.fetch, bd["http"] = fetch, SesionLenta()
    bd["reporter"] = types.SimpleNamespace(get_client=lambda: object(), is_ready=lambda: False)
    try:
        u = _nuevo(60, "Teresa Lago", "teresalago")
        await s.entra(cid, u)
        _comprueba(s, "al entrar, lols, CAS y el perfil se piden a la vez", juntos[0].is_set() and not en_fila)
        with s.db._cur() as c:
            c.execute("DELETE FROM cas_cache WHERE user_id=?", (u["id"],))
        llegados.clear()
        en_fila.clear()
        juntos[0] = asyncio.Event()
        avanza(20)
        await s.escribe(cid, u, "hola, ¿alguien usa Windows 11 en un portátil viejo?")
        _comprueba(s, "y en el primer mensaje también", juntos[0].is_set() and not en_fila)
        bd["reporter"], bd["http"] = real[1], LolsCaido()
        for i in range(61, 67):
            await s.entra(cid, _nuevo(i, f"Vecina {i}", f"vecina{i}"))
        _comprueba(s, f"con lols caído entran 6 y se le pregunta {LolsCaido.preguntas} veces (se esperaban 3)",
                   LolsCaido.preguntas == 3)
    finally:
        user_signals.fetch, bd["reporter"], bd["http"] = real[:3]
        if real[3] is None:
            os.environ.pop("CAS_API_KEY", None)
        else:
            os.environ["CAS_API_KEY"] = real[3]
        lols_bot.corte.reiniciar()


# Lo que el OCR leyó de la foto del 9-dic-2026, enderezada (recortado).
_CASINO = (
    "Joined April 2014 > 2,255 Following Z337MFoliowers 6 Subscriptions Posts Replies Subs "
    "Highlights Media A Pinned - 47 minutes ago O. lam pleased to announce the launch of my own "
    "cryptocurrency casino. To celebrate, | am giving away $3,200 to everyone who registers, and "
    "you can withdraw the bonus immediately. How to claim your reward: 1. Go to buovex.com "
    "2. Enter the special promo code: FORTUNE 3. Receive your $3,200 bonus - play or withdraw. "
    "This post will be deleted one hour after publication, so only the fastest will get the bonus.")
_NOTICIA = ("Computer Hoy Es oficial, a partir de 2027 ya no podrás usar Rufus para saltarte los requisitos "
            "de instalación de Windows 11")
_PERFIL = (
    "Joined May 2009 1,024 Following 2.1M Followers Posts Replies Highlights Media Pinned New "
    "video is out now, this post will be deleted tomorrow. Don't miss your chance to watch it")


def _foto(fid: str) -> dict:
    IMAGENES[fid] = b"imagen"
    return {"photo": [{"file_id": fid, "file_unique_id": fid, "width": 900, "height": 1200,
                       "file_size": 90000}]}


def _sticker(fid: str) -> dict:
    IMAGENES[fid] = b"imagen"
    return {"sticker": {"file_id": fid, "file_unique_id": fid, "width": 512, "height": 504, "type": "regular",
                        "is_animated": False, "is_video": False, "file_size": 40230, "set_name": "paquete"}}


async def escenas_imagen(s: Sim, cid: int) -> None:
    """El timo del casino en una foto, la que no dio tiempo a leer (L73) y la que
    publica la cuenta robada de un veterano (L74).

    Quien la manda ya estaba en el grupo cuando llegó el bot (no se le vio entrar),
    como en los dos casos reales: así no cuenta ni la prisa ni el adjunto, solo lo
    que dice la imagen.
    """
    from src import handlers, ocr
    real = (ocr.leer_con_estado, ocr._disponible, s.app.application.create_task)
    real_sticker = ocr.leer_sticker
    lee: dict[str, str] = {}        # file_id → lo que da la lectura enderezada
    cargada = [False]               # con la máquina cargada, en la ruta no da tiempo
    sin_leer: set[str] = set()      # y estas, ni después
    topes: list = []
    tareas: list = []
    ultima = [""]

    async def leer(datos, *, preparar=False, tope=None):
        topes.append(tope)
        fid = ultima[0]
        if fid in sin_leer or (cargada[0] and tope is None):
            return "", True
        return (lee.get(fid, "") if preparar else ""), False

    def crear(c, *a, **k):
        tareas.append(asyncio.ensure_future(c))
        return tareas[-1]

    async def manda(i, nombre, fid, texto):
        u = _nuevo(i, nombre)
        lee[fid] = texto
        ultima[0] = fid
        t0 = RELOJ[0]
        ll = await s.escribe(cid, u, _foto(fid))
        if tareas:
            await asyncio.gather(*tareas)
            tareas.clear()
        return u, s.accion(cid, u["id"], t0), ll

    def al_admin(desde: int) -> str:
        return " ".join(str(d.get("text") or "") for ep, d in LLAMADAS[desde:]
                        if ep == "sendMessage" and d.get("chat_id") == ADMIN)

    print("\n== El casino en una foto (L73) ==")
    ocr.leer_con_estado, ocr._disponible = leer, True
    s.app.application.create_task = crear
    handlers._IMAGENES_LEIDAS.clear()
    try:
        antes = len(LLAMADAS)
        _u, (accion, detalle), _ = await manda(70, "Promo", "casino", _CASINO)
        # 130 = el bono (60) + la prisa (30) + la captura de perfil (30) + primer mensaje.
        # Con una sola de las dos ya es ban: sin mirar los puntos, quitar una no se nota.
        _comprueba(s, f"la foto del casino → {accion or 'nada'} [{detalle}] (se esperaba ban con 130)",
                   accion == "ban" and detalle == "investment_scam 130")
        aviso = al_admin(antes)
        _comprueba(s, "el aviso habla del bono con código y dice que estaba en la imagen",
                   "código promocional" in aviso and "dentro de la imagen" in aviso
                   and "testimonio" not in aviso)

        _u, (accion, detalle), _ = await manda(71, "Curioso", "perfil", _PERFIL)
        _comprueba(s, f"la captura de un perfil cualquiera, sin bono → {accion or 'nada'}",
                   accion is None)

        cargada[0] = True
        topes.clear()
        _u, (accion, detalle), _ = await manda(72, "Promo 2", "casino2", _CASINO)
        _comprueba(s, f"con la máquina cargada no da tiempo, se reintenta aparte → "
                      f"{accion or 'nada'} [{detalle}]", accion == "ban")
        _comprueba(s, "en la ruta, una sola lectura; el reintento, con el tope largo",
                   topes == [None, ocr.TIMEOUT_REINTENTO_S, ocr.TIMEOUT_REINTENTO_S])

        sin_leer.add("ilegible")
        antes = len(LLAMADAS)
        _u, (accion, detalle), _ = await manda(73, "Callado", "ilegible", "")
        _comprueba(s, "y si tampoco se puede leer después, no actúa y lo dice por privado",
                   accion is None and "no he podido leer" in al_admin(antes).lower())

        print("\n== Un sticker como primer mensaje (L84) ==")
        cargada[0] = False
        for i, nombre, chino, espera in ((184, "Madison", "足球红单百家乐稳台进群免费领", "ban"), (185, "Marta", "击", None)):
            async def leer_sticker(datos, chino=chino):
                return chino, False
            ocr.leer_sticker = leer_sticker
            u, t0 = _nuevo(i, nombre), RELOJ[0]
            ultima[0] = f"sticker{i}"
            await s.escribe(cid, u, _sticker(f"sticker{i}"))
            accion, detalle = s.accion(cid, u["id"], t0)
            _comprueba(s, f"{'con un anuncio en chino' if espera else 'un dibujo cualquiera'} → "
                          f"{accion or 'nada'} [{detalle}]", accion == espera)

        # La foto mandada a los 9 s de entrar (L79): decide lo que dice, no la prisa.
        print("\n== Entra y a los 9 segundos manda una foto (L79) ==")
        cargada[0] = False

        async def recien(i, nombre, fid, texto):
            u = _nuevo(i, nombre)
            await s.entra(cid, u)
            avanza(0.15)
            lee[fid] = texto
            ultima[0] = fid
            t0, antes = RELOJ[0], len(LLAMADAS)
            await s.escribe(cid, u, _foto(fid))
            if tareas:
                await asyncio.gather(*tareas)
                tareas.clear()
            return s.accion(cid, u["id"], t0), al_admin(antes)

        (accion, detalle), aviso = await recien(78, "enchantment", "noticia", _NOTICIA)
        _comprueba(s, f"la portada de una noticia → {accion or 'nada'} (se esperaba nada, y aviso)",
                   accion is None and "no hay nada malo" in aviso)
        (accion, detalle), aviso = await recien(79, "Rosa Gil", "pantalla", "")
        _comprueba(s, f"una foto sin letras → {accion or 'nada'} (se esperaba nada, y aviso)",
                   accion is None and "no hay nada malo" in aviso)
        (accion, detalle), aviso = await recien(80, "Promo 3", "casino6", _CASINO)
        _comprueba(s, f"el casino, con la misma prisa → {accion or 'nada'} [{detalle}] (se esperaba ban)",
                   accion == "ban" and "investment_scam" in detalle)
        cargada[0] = True
        (accion, detalle), aviso = await recien(81, "Luis Rey", "noticia2", _NOTICIA)
        _comprueba(s, f"si no da tiempo a leerla, sigue siendo ban → {accion or 'nada'} [{detalle}]",
                   accion == "ban" and detalle == "jfm_fast+first_msg_media 120")

        # La cuenta robada de un veterano (L74): la misma foto, pero de quien llevaba
        # años en el grupo y vuelve tras meses callado. La confianza no la protege.
        print("\n== El veterano callado que vuelve con el timo en una foto (L74) ==")
        cargada[0] = False

        async def veterano(i, nombre, callado_dias, fid, texto, saluda=False):
            u = _nuevo(i, nombre, nombre.split()[0].lower())
            await s.entra(cid, u)
            for frase in ("Buenas, ¿alguien ha probado la última actualización acumulativa?",
                          "A mí me tardó veinte minutos en un portátil viejo",
                          "Pues sí, con el disco mecánico es lo que hay",
                          "Al final le puse un SSD y otra vida",
                          "Gracias por la ayuda del otro día con los controladores",
                          "El lunes pruebo lo de la BIOS y os cuento"):
                avanza(60 * 24)
                await s.escribe(cid, u, frase)
            avanza(callado_dias * 24 * 60)
            lee[fid] = texto
            ultima[0] = fid
            topes.clear()
            if saluda:                       # primero un saludo, y la foto una hora después
                await s.escribe(cid, u, "Hola a todos, cuánto tiempo sin pasar por aquí")
                avanza(60)
            t0, antes = RELOJ[0], len(LLAMADAS)
            await s.escribe(cid, u, _foto(fid))
            return s.accion(cid, u["id"], t0), [ep for ep, _ in LLAMADAS[antes:]], al_admin(antes)

        (accion, detalle), pasos, aviso = await veterano(74, "Marta Ruiz", 120, "casino3", _CASINO)
        # 120 = el bono (60) + la prisa (30) + la captura (30), sin el +10 de primer mensaje.
        _comprueba(s, f"callada 4 meses y vuelve con la foto del casino → {accion or 'nada'} "
                      f"[{detalle}] (se esperaba ban por cuenta robada, 120)",
                   accion == "ban" and detalle == "cuenta_robada 120")
        _comprueba(s, "la foto se reenvía al privado antes de banear, y el aviso trae lo que decía",
                   "forwardMessage" in pasos and "banChatMember" in pasos
                   and pasos.index("forwardMessage") < pasos.index("banChatMember")
                   and "Ha vuelto con una imagen" in aviso and "código promocional" in aviso)

        (accion, detalle), _p, _a = await veterano(77, "Sergio Mena", 120, "casino5", _CASINO,
                                                   saluda=True)
        _comprueba(s, f"vuelve, saluda y una hora después manda la foto → {accion or 'nada'} [{detalle}]",
                   accion == "ban" and detalle == "cuenta_robada 120")

        (accion, detalle), _p, _a = await veterano(75, "Pablo Soler", 120, "perfil2", _PERFIL)
        _comprueba(s, f"callado 4 meses y vuelve con una captura cualquiera → {accion or 'nada'}",
                   accion is None and topes != [])

        (accion, detalle), _p, _a = await veterano(76, "Irene Vidal", 0.01, "casino4", _CASINO)
        _comprueba(s, "quien escribe a diario manda una foto: ni se lee (el coste no crece)",
                   accion is None and topes == [])
    finally:
        ocr.leer_con_estado, ocr._disponible, s.app.application.create_task = real
        ocr.leer_sticker = real_sticker
        IMAGENES.clear()


def _comprueba(s: Sim, que: str, ok: bool) -> None:
    print(f"  {'✓' if ok else '✗'} {que}")
    if not ok:
        s.fallos.append(que)


def _chats_de(base: str) -> dict[int, tuple[str, str]]:
    c = sqlite3.connect(f"file:{base}?mode=ro", uri=True)
    filas = c.execute("SELECT chat_id, title, username FROM bot_chats WHERE type='supergroup' "
                      "AND am_admin=1 AND can_restrict=1 ORDER BY chat_id LIMIT 4").fetchall()
    c.close()
    return {cid: (t or "grupo", un or "") for cid, t, un in filas}


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--base", help="copia de antispam.db (no la viva)")
    g.add_argument("--vacia", action="store_true", help="base nueva, sin datos reales")
    ap.add_argument("-v", action="store_true", help="enseña cada llamada a Telegram")
    a = ap.parse_args()
    VERBOSO[0] = a.v

    with tempfile.TemporaryDirectory(prefix="simulacion-") as tmp:
        db_path = os.path.join(tmp, "sim.db")
        if a.base:
            if Path(a.base).resolve() == (_ROOT / "data" / "antispam.db").resolve():
                sys.exit("--base tiene que ser una COPIA, no la base viva")
            shutil.copy(a.base, db_path)
            chats = _chats_de(db_path)
            if len(chats) < 4:
                sys.exit(f"la copia tiene {len(chats)} grupos donde el bot puede moderar; hacen falta 4")
        else:
            chats = CHATS_VACIA
        os.environ.update({
            "TELEGRAM_BOT_TOKEN": "123:SIMULACION", "ADMIN_USER_ID": str(ADMIN), "MODE": "active",
            "MODERATED_CHAT_IDS": ",".join(str(c) for c in chats), "TELETHON_ENABLED": "false",
            "TG_API_ID": "", "TG_API_HASH": "", "ANTHROPIC_API_KEY": "", "LLM_VETO": "false",
            "EXTERNAL_NOTIFY_ENV_PATH": "", "DB_PATH": db_path,
        })
        time.time = lambda: RELOJ[0]

        from src.config import load_config
        from src.db import DB
        cfg = load_config()
        db = DB(cfg.db_path)
        bot = _bot_falso()(cfg.telegram_bot_token)
        await bot.initialize()
        app = types.SimpleNamespace(
            bot=bot, args=[], user_data={}, job=None, error=None,
            bot_data={"cfg": cfg, "db": db, "http": SesionHttp(), "reporter": ReporterFalso(),
                      "notifier": types.SimpleNamespace(is_configured=lambda: False)})
        app.application = types.SimpleNamespace(
            job_queue=JobQueueFalsa(), bot_data=app.bot_data,
            create_task=lambda c, *x, **k: asyncio.ensure_future(c))
        s = Sim(app, chats)
        await escenas(s)

    if s.fallos:
        print(f"\n✗ {len(s.fallos)} escena(s) no dieron lo esperado:")
        for f in s.fallos:
            print(f"  - {f}")
        return 1
    print("\n✓ Todas las escenas dieron lo esperado.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
