"""El aviso dice si el mensaje ya no está, y enseña lo que no se puede citar (L86).

El caso (23-dic-2026, Domótica): «Algo que he dejado pasar» por un sticker con un anuncio en
chino. El aviso decía «(sin texto)» y no se veía qué era, y al borrar el mensaje el enlace
seguía ahí, sin llevar a ninguna parte.
"""
from __future__ import annotations

import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest

from src import admin, equipo, handlers, mensaje_borrado, telethon_bridge
from src.i18n import t

DUEÑO, ANA = 1, 501
GRUPO, MSG = -1001156069668, 451744
URL = "https://t.me/domotica/451744"
CFG = NS(admin_user_id=DUEÑO, admin_notify_chat_id=DUEÑO, shadow=False, mode="active",
         notify_trust_skip=True)
TEXTO = f"🤔 <b>Algo</b>\n<b>Grupo:</b> Domótica{t('hdl.enlace_al_msg', url=URL)}\n\nMensaje"
BORRADO = "Mensaje ya borrado"


class _Bot:
    """La Bot API justa, y como la de verdad: editar sin `reply_markup` quita los botones."""

    id = 99

    def __init__(self, sin_reenvio=False):
        self.sin_reenvio = sin_reenvio
        self.pasos: list[tuple[str, dict]] = []
        self.chats: dict[tuple[int, int], dict] = {}

    def _nuevo(self, metodo, chat_id, **kw):
        ids = (chat_id, 100 + len(self.pasos))
        self.pasos.append((metodo, {"chat_id": chat_id, **kw}))
        self.chats[ids] = {"text": kw.get("text"), "kb": kw.get("reply_markup")}
        return NS(chat_id=ids[0], message_id=ids[1], forward_origin=None)

    async def send_message(self, chat_id, **kw):
        return self._nuevo("send_message", chat_id, **kw)

    async def forward_message(self, chat_id, **kw):
        if self.sin_reenvio:
            raise BadRequest("Message to forward not found")
        return self._nuevo("forward_message", chat_id, **kw)

    async def copy_message(self, chat_id, **kw):
        if self.sin_reenvio:
            raise BadRequest("Message to copy not found")
        return self._nuevo("copy_message", chat_id, **kw)

    async def edit_message_text(self, chat_id, message_id, text, reply_markup=None, **kw):
        self.chats[(chat_id, message_id)] = {"text": text, "kb": reply_markup}

    async def delete_message(self, **kw):
        return True

    async def get_chat_member(self, chat_id, user_id):
        return NS(status="administrator" if user_id == ANA else "member")


@pytest.fixture(autouse=True)
def _limpio():
    mensaje_borrado._recientes.clear()
    equipo._es_admin_cache.clear()
    yield
    mensaje_borrado._recientes.clear()
    equipo._es_admin_cache.clear()


def _kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Banear", callback_data=f"tnote:ban:{GRUPO}:8:{MSG}")],
        [InlineKeyboardButton("🔕", callback_data="npref:off:trust_skip")]])


def _datos(kb):
    return [b.callback_data for fila in kb.inline_keyboard for b in fila] if kb else []


async def _aviso(bot, db):
    enviado = await equipo.enviar(bot, db, CFG, GRUPO, text=TEXTO, parse_mode="HTML",
                                  reply_markup=_kb(), disable_notification=True)
    await mensaje_borrado.apuntar(bot, db, enviado, GRUPO, MSG, URL, TEXTO, _kb())
    return enviado.chat_id, enviado.message_id


def _q(bot, ids, data="x", quien=DUEÑO):
    async def answer(*a, **k):
        return None

    async def edit_message_reply_markup(reply_markup=None):
        bot.chats[ids]["kb"] = reply_markup
    return NS(data=data, from_user=NS(id=quien, first_name="Yona", last_name=None),
              message=NS(chat_id=ids[0], message_id=ids[1], text_html=bot.chats[ids]["text"],
                         caption=None, photo=None, reply_markup=bot.chats[ids]["kb"]),
              answer=answer, edit_message_reply_markup=edit_message_reply_markup)


def _ctx(bot, db):
    return NS(bot=bot, bot_data={"cfg": CFG, "db": db})


# ---------- el enlace ----------

def test_al_borrarse_el_mensaje_el_aviso_lo_dice_y_conserva_los_botones(tmp_db):
    bot = _Bot()

    async def caso():
        ids = await _aviso(bot, tmp_db)
        assert await mensaje_borrado.al_borrar(bot, tmp_db, GRUPO, [1, MSG]) == 1
        assert await mensaje_borrado.al_borrar(bot, tmp_db, GRUPO, [MSG]) == 0, "una sola vez"
        return bot.chats[ids]
    aviso = asyncio.run(caso())
    assert BORRADO in aviso["text"] and URL not in aviso["text"]
    assert aviso["text"].startswith("🤔 <b>Algo</b>\n<b>Grupo:</b> Domótica\n🗑️")
    assert aviso["text"].endswith("\n\nMensaje")
    assert _datos(aviso["kb"]) == _datos(_kb())


def test_el_borrado_de_otro_mensaje_o_de_otro_grupo_no_lo_toca(tmp_db):
    bot = _Bot()

    async def caso():
        ids = await _aviso(bot, tmp_db)
        await mensaje_borrado.al_borrar(bot, tmp_db, GRUPO, [MSG + 1])
        await mensaje_borrado.al_borrar(bot, tmp_db, GRUPO - 1, [MSG])
        return bot.chats[ids]
    assert asyncio.run(caso())["text"] == TEXTO


def test_si_otro_bot_lo_borro_antes_de_salir_el_aviso_tambien_lo_dice(tmp_db):
    bot = _Bot()

    async def caso():
        await mensaje_borrado.al_borrar(bot, tmp_db, GRUPO, [MSG])
        return bot.chats[await _aviso(bot, tmp_db)]
    assert BORRADO in asyncio.run(caso())["text"]


def test_las_copias_del_equipo_cambian_y_siguen_sin_los_botones_del_dueño(tmp_db):
    equipo.poner(tmp_db, ANA, True)
    bot = _Bot()

    async def caso():
        await _aviso(bot, tmp_db)
        await mensaje_borrado.al_borrar(bot, tmp_db, GRUPO, [MSG])
    asyncio.run(caso())
    assert len(bot.chats) == 2 and all(BORRADO in a["text"] for a in bot.chats.values())
    copia = next(a for (chat, _), a in bot.chats.items() if chat == ANA)
    assert _datos(copia["kb"]) == [f"tnote:ban:{GRUPO}:8:{MSG}"]


def test_el_borrado_mientras_se_decide_lo_pone_la_firma(tmp_db):
    """«Banear» borra el mensaje antes de firmar: ese borrado no puede devolver los botones."""
    bot = _Bot()

    async def caso():
        ids = await _aviso(bot, tmp_db)
        q = _q(bot, ids)
        assert await equipo.reclamar(_ctx(bot, tmp_db), q)
        await mensaje_borrado.al_borrar(bot, tmp_db, GRUPO, [MSG])
        assert bot.chats[ids]["text"] == TEXTO, "a medias no se toca"
        await equipo.firmar(_ctx(bot, tmp_db), q, "\n\n🚫 Baneado")
        return bot.chats[ids]
    aviso = asyncio.run(caso())
    assert BORRADO in aviso["text"] and "Baneado" in aviso["text"] and "Yona" in aviso["text"]
    assert aviso["kb"] is None


def test_borrado_despues_de_decidir_la_firma_sigue_y_los_botones_no_vuelven(tmp_db):
    bot = _Bot()

    async def caso():
        ids = await _aviso(bot, tmp_db)
        q = _q(bot, ids)
        await equipo.reclamar(_ctx(bot, tmp_db), q)
        await equipo.firmar(_ctx(bot, tmp_db), q, "\n\n🚫 Baneado", queda=equipo.boton_extender(GRUPO, 8))
        await mensaje_borrado.al_borrar(bot, tmp_db, GRUPO, [MSG])
        return bot.chats[ids]
    aviso = asyncio.run(caso())
    assert BORRADO in aviso["text"] and "Baneado" in aviso["text"]
    assert _datos(aviso["kb"]) == [f"eqext:{GRUPO}:8"]


def test_corregido_por_su_autor_y_luego_borrado_no_vuelve_al_texto_de_antes(tmp_db):
    bot = _Bot()
    corregido = "✅ Corregido" + t("hdl.enlace_al_msg", url=URL) + "\nAntes decía: x"

    async def caso():
        ids = await _aviso(bot, tmp_db)
        await equipo.editar_todos(bot, tmp_db, *ids, corregido)
        await mensaje_borrado.al_borrar(bot, tmp_db, GRUPO, [MSG])
        return bot.chats[ids]
    aviso = asyncio.run(caso())
    assert aviso["text"].startswith("✅ Corregido\n🗑️") and aviso["kb"] is None


def test_silenciar_ese_tipo_de_aviso_deja_decidir_y_su_boton_no_vuelve(tmp_db):
    bot = _Bot()

    async def caso():
        ids = await _aviso(bot, tmp_db)
        q = _q(bot, ids, data="npref:off:trust_skip")
        await admin.on_notifpref_callback(NS(callback_query=q), _ctx(bot, tmp_db))
        antes = _datos(bot.chats[ids]["kb"])
        await mensaje_borrado.al_borrar(bot, tmp_db, GRUPO, [MSG])
        return antes, _datos(bot.chats[ids]["kb"])
    antes, despues = asyncio.run(caso())
    assert antes == despues == [f"tnote:ban:{GRUPO}:8:{MSG}"]


def test_un_fallo_al_apuntar_no_tumba_el_aviso(tmp_db):
    asyncio.run(mensaje_borrado.apuntar(_Bot(), None, NS(chat_id=1, message_id=2), GRUPO, MSG, URL, "x"))


def test_la_cuenta_secundaria_avisa_de_cada_borrado(tmp_db, monkeypatch):
    """El manejador de Telethon de verdad, con el id en crudo como lo daba el antiguo."""
    pytest.importorskip("telethon")
    monkeypatch.setenv("ADMIN_USER_ID", "0")
    puestos = []
    cliente = NS(on=lambda evento: lambda f: puestos.append(f) or f)
    bot = _Bot()

    async def caso():
        telethon_bridge.attach(cliente, bot, tmp_db)
        ids = await _aviso(bot, tmp_db)
        await puestos[0](NS(chat_id=1156069668, deleted_ids=[MSG]))
        return bot.chats[ids]
    assert BORRADO in asyncio.run(caso())["text"]


# ---------- lo que no se puede citar ----------

def _msg(**kw):
    base = dict(message_id=MSG, chat_id=GRUPO, text=None, caption=None, effective_attachment=None,
                chat=NS(id=GRUPO, username="domotica", title="Domótica"))
    return NS(**{**base, **kw})


USUARIO = NS(id=8, first_name="Madison", last_name=None, username=None)
STICKER = dict(effective_attachment=NS(set_name="x"))


async def _confianza(ctx, db, msg):
    await handlers._send_trust_notice(ctx, db, CFG, msg, USUARIO, rules=["first_msg_media"],
                                      reason="r", proposed_action="kick", trust=1, avala_historial=False)


async def _imagen(ctx, db, msg):
    await handlers._avisar_imagen_dudosa(ctx, db, CFG, msg, USUARIO, "", 0, "motivo")


async def _revision(ctx, db, msg):
    await handlers._send_review_request(ctx, db, msg, USUARIO, rules=["x"], reason="r",
                                        proposed_action="ban", trust=50)


def _al_privado(bot):
    return [(m, kw) for m, kw in bot.pasos if kw["chat_id"] == DUEÑO]


@pytest.mark.parametrize("avisar", [_confianza, _imagen, _revision])
def test_un_sticker_se_reenvia_encima_y_el_aviso_queda_enlazado(tmp_db, monkeypatch, avisar):
    monkeypatch.setattr(handlers.borrado_diferido, "programar", lambda *a, **k: None)
    monkeypatch.setattr(handlers.notify_prefs, "effective", lambda *a: True)
    bot = _Bot()

    async def caso():
        await avisar(_ctx(bot, tmp_db), tmp_db, _msg(**STICKER))
        await mensaje_borrado.al_borrar(bot, tmp_db, GRUPO, [MSG])
    asyncio.run(caso())
    pasos = _al_privado(bot)
    assert [m for m, _ in pasos] == ["forward_message", "send_message"]
    assert (pasos[0][1]["from_chat_id"], pasos[0][1]["message_id"]) == (GRUPO, MSG)
    if avisar is not _imagen:   # el de la imagen cita lo que ha leído en ella
        assert t("hdl.no_text_arriba") in pasos[1][1]["text"]
    assert any(BORRADO in (a["text"] or "") for a in bot.chats.values())


@pytest.mark.parametrize("campos, reenvia", [
    (dict(text="hola a todos"), False),
    (dict(caption="mira esto", effective_attachment=(NS(file_id="f"),)), True),   # foto con pie
])
def test_el_texto_se_cita_y_una_foto_con_pie_se_ensena(tmp_db, monkeypatch, campos, reenvia):
    monkeypatch.setattr(handlers.notify_prefs, "effective", lambda *a: True)
    bot = _Bot()
    asyncio.run(_confianza(_ctx(bot, tmp_db), tmp_db, _msg(**campos)))
    metodos = [m for m, _ in _al_privado(bot)]
    assert metodos == (["forward_message"] if reenvia else []) + ["send_message"]
    assert (campos.get("text") or campos["caption"]) in _al_privado(bot)[-1][1]["text"]


def test_si_no_se_puede_reenviar_el_aviso_sale_igual(tmp_db, monkeypatch):
    monkeypatch.setattr(handlers.notify_prefs, "effective", lambda *a: True)
    bot = _Bot(sin_reenvio=True)
    asyncio.run(_confianza(_ctx(bot, tmp_db), tmp_db, _msg(**STICKER)))
    (metodo, kw), = _al_privado(bot)
    assert metodo == "send_message" and t("hdl.no_text") in kw["text"]


# ---------- que no se quede ninguno fuera ----------

def test_todo_aviso_con_enlace_al_mensaje_se_apunta():
    """Quien pone «Ir al mensaje» en un aviso lo apunta, o reescribe uno ya apuntado."""
    vistos, malos = 0, []
    for f in sorted(Path("src").rglob("*.py")):
        for fn in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) or f.name == "mensaje_borrado.py":
                continue
            llamadas = [n for n in ast.walk(fn) if isinstance(n, ast.Call)]
            if not any(c.args and isinstance(c.args[0], ast.Constant)
                       and c.args[0].value == "hdl.enlace_al_msg" for c in llamadas):
                continue
            vistos += 1
            nombres = {ast.unparse(c.func) for c in llamadas}
            if not nombres & {"mensaje_borrado.apuntar", "equipo.editar_todos"}:
                malos.append(f"{f}:{fn.lineno} {fn.name}")
    assert vistos >= 5 and not malos, malos
