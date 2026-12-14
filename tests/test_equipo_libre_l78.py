"""Cada admin configura sus avisos y, si el dueño lo permite, se apunta solo (L78).

El admin, 14-dic-2026: «respecto a lo de avisos implementa todo, en mi caso seguiré
como estoy pero cada uno lo configure como quiera». Lo que faltaba de L76 era la tercera
opción, «Cualquier admin que lo pida». Su ban vale solo en el grupo del aviso (decisión
del admin: «Solo en su grupo»), y al dueño le queda un botón para extenderlo.
"""
from __future__ import annotations

import ast
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src import admin, equipo, handlers, notify_prefs, permissions
from tests.test_equipo_l76 import ANA, CFG, DUEÑO, GRUPO, LUIS, OTRO_GRUPO, PEPE, _Bot, _ctx, _datos, _Q


@pytest.fixture(autouse=True)
def _sin_cache():
    equipo._es_admin_cache.clear()
    yield
    equipo._es_admin_cache.clear()


def _bot_que_banea():
    bot = _Bot()
    bot.baneos = []

    async def ban_chat_member(chat_id, user_id, **kw):
        bot.baneos.append(chat_id)

    async def borrar(**kw):
        return True

    bot.ban_chat_member, bot.delete_message, bot.delete_messages = ban_chat_member, borrar, borrar
    return bot


def _enviar(db, bot, importante=True):
    """Un aviso como los de verdad: el sonido, decidido en la misma llamada."""
    return asyncio.run(equipo.enviar(bot, db, CFG, GRUPO, text="🤔 aviso",
                                     disable_notification=notify_prefs.sin_sonido(db, importante=importante)))


# ── Quién recibe ─────────────────────────────────────────────────────────────

def test_por_defecto_nadie_se_apunta_solo_y_para_ti_nada_cambia(tmp_db):
    assert equipo.modo(tmp_db) == "dueño"
    assert equipo.cambiar_lo_mio(tmp_db, ANA) is None
    bot = _Bot()
    _enviar(tmp_db, bot)
    assert [e["chat_id"] for e in bot.enviados] == [DUEÑO]


def test_con_el_modo_libre_un_admin_se_apunta_y_le_llegan_los_de_su_grupo(tmp_db):
    equipo.poner_modo(tmp_db, "libre")
    assert equipo.cambiar_lo_mio(tmp_db, ANA) is True
    assert equipo.cambiar_lo_mio(tmp_db, PEPE) is True     # no es admin de GRUPO
    bot = _Bot()
    _enviar(tmp_db, bot)
    assert [e["chat_id"] for e in bot.enviados] == [DUEÑO, ANA]
    # Si el dueño vuelve a «solo los que yo elija», los apuntados dejan de recibir.
    equipo.poner_modo(tmp_db, "dueño")
    bot = _Bot()
    _enviar(tmp_db, bot)
    assert [e["chat_id"] for e in bot.enviados] == [DUEÑO]


def test_un_elegido_puede_parar_sus_avisos_y_volver(tmp_db):
    equipo.poner(tmp_db, ANA, True)
    assert equipo.cambiar_lo_mio(tmp_db, ANA) is False
    assert ANA in equipo.elegidos(tmp_db) and not equipo.recibe(tmp_db, ANA)
    bot = _Bot()
    _enviar(tmp_db, bot)
    assert [e["chat_id"] for e in bot.enviados] == [DUEÑO]
    assert equipo.cambiar_lo_mio(tmp_db, ANA) is True and equipo.recibe(tmp_db, ANA)


def test_elegir_a_un_apuntado_lo_asciende(tmp_db):
    equipo.poner_modo(tmp_db, "libre")
    equipo.cambiar_lo_mio(tmp_db, ANA)
    equipo.poner(tmp_db, ANA, True)
    assert ANA in equipo.elegidos(tmp_db) and ANA not in equipo.apuntados(tmp_db)
    equipo.poner(tmp_db, ANA, False)
    assert not equipo.del_equipo(tmp_db, ANA)


@pytest.mark.parametrize("valor", [None, "", "abierto", "LIBRE"])
def test_un_modo_ilegible_es_el_cerrado(tmp_db, valor):
    if valor is not None:
        tmp_db.set_text_pref(equipo.PREF_MODO, valor)
    assert equipo.modo(tmp_db) == "dueño"


# ── El sonido de cada uno ────────────────────────────────────────────────────

@pytest.mark.parametrize("suyo,importante,callado", [
    ("importante", True, False), ("importante", False, True),
    ("todo", False, False), ("nada", True, True),
])
def test_cada_copia_suena_segun_quien_la_recibe(tmp_db, suyo, importante, callado):
    equipo.poner(tmp_db, ANA, True)
    tmp_db.set_text_pref(notify_prefs.SONIDO_PREF, "todo")     # el dueño lo quiere todo
    while equipo.sonido_de(tmp_db, ANA) != suyo:
        equipo.cambiar_sonido(tmp_db, ANA)
    bot = _Bot()
    _enviar(tmp_db, bot, importante=importante)
    dueño, ana = bot.enviados
    assert dueño["disable_notification"] is False
    assert ana["disable_notification"] is callado


def test_cada_envio_del_equipo_decide_su_sonido_en_la_misma_llamada():
    """El sonido de las copias sale del `sin_sonido(...)` de los argumentos de
    `equipo.enviar` (ContextVar). Uno calculado antes, en una variable, podría ser el de
    otro aviso."""
    malos = []
    for f in sorted(Path("src").rglob("*.py")):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and ast.unparse(n.func) == "equipo.enviar":
                dn = next((k.value for k in n.keywords if k.arg == "disable_notification"), None)
                if not (isinstance(dn, ast.Call) and ast.unparse(dn.func).endswith("sin_sonido")):
                    malos.append(f"{f.name}:{n.lineno}")
    assert not malos, malos


# ── Decidir y banear ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("modo,puede", [("libre", True), ("dueño", False)])
def test_un_apuntado_decide_solo_con_el_modo_libre(tmp_db, modo, puede):
    equipo.poner_modo(tmp_db, "libre")
    equipo.cambiar_lo_mio(tmp_db, ANA)
    equipo.poner_modo(tmp_db, modo)
    q = _Q("x", ANA, ANA, 5)
    assert asyncio.run(equipo.puede_decidir(_ctx(tmp_db, _Bot()), q, GRUPO)) is puede


@pytest.mark.parametrize("quien,donde,solo", [
    (DUEÑO, DUEÑO, False),
    (ANA, ANA, True),        # apuntada, en su privado
    (LUIS, LUIS, False),     # elegido por el dueño: como él
    (ANA, -1009, False),     # en un grupo de moderación: lo montó el dueño
])
def test_quien_banea_solo_en_su_grupo(tmp_db, quien, donde, solo):
    equipo.poner_modo(tmp_db, "libre")
    equipo.cambiar_lo_mio(tmp_db, ANA)
    equipo.poner(tmp_db, LUIS, True)
    assert equipo.solo_su_grupo(_ctx(tmp_db, _Bot()), _Q("x", quien, donde, 5)) is solo


def _aviso_libre(tmp_db, bot):
    for cid in (GRUPO, OTRO_GRUPO):
        tmp_db.upsert_bot_chat(cid, f"G{cid}", "supergroup", True, True, True)
    equipo.poner_modo(tmp_db, "libre")
    equipo.cambiar_lo_mio(tmp_db, ANA)
    equipo.poner(tmp_db, LUIS, True)
    _enviar(tmp_db, bot)
    return {e["chat_id"]: e["message_id"] for e in bot.enviados}


def test_el_ban_de_un_apuntado_vale_solo_en_su_grupo_y_al_dueño_le_queda_extenderlo(tmp_db):
    bot = _bot_que_banea()
    ids = _aviso_libre(tmp_db, bot)
    q = _Q(f"tnote:ban:{GRUPO}:8:5", ANA, ANA, ids[ANA], texto="🤔 aviso")
    asyncio.run(handlers.on_trust_notice_callback(SimpleNamespace(callback_query=q),
                                                  _ctx(tmp_db, bot)))
    assert bot.baneos == [GRUPO] and not tmp_db.is_banned(8)
    fila = tmp_db.recent_actions(1)[0]
    assert fila["action"] == "ban" and fila["chat_id"] == GRUPO
    assert json.loads(fila["payload_json"])["solo_aqui"] is True
    editados = bot.editados
    assert all("solo en este grupo" in v["text"] and "Lo decidió Ana" in v["text"]
               for v in editados.values())
    # El botón para extenderlo, solo en el del dueño.
    assert _datos(editados[(DUEÑO, ids[DUEÑO])]["reply_markup"]) == [[f"eqext:{GRUPO}:8"]]
    assert editados[(ANA, ids[ANA])]["reply_markup"] is None
    assert editados[(LUIS, ids[LUIS])]["reply_markup"] is None

    # El dueño lo extiende: ban en todos, firmado debajo con su nombre.
    q2 = _Q(f"eqext:{GRUPO}:8", DUEÑO, DUEÑO, ids[DUEÑO], nombre="Jonatan",
            texto=editados[(DUEÑO, ids[DUEÑO])]["text"])
    asyncio.run(handlers.on_equipo_extender_callback(SimpleNamespace(callback_query=q2),
                                                     _ctx(tmp_db, bot)))
    assert sorted(bot.baneos) == sorted([GRUPO, GRUPO, OTRO_GRUPO]) and tmp_db.is_banned(8)
    assert "Lo decidió Jonatan" in bot.editados[(DUEÑO, ids[DUEÑO])]["text"]


def test_extender_es_solo_del_dueño(tmp_db):
    bot = _bot_que_banea()
    q = _Q(f"eqext:{GRUPO}:8", ANA, ANA, 5)
    asyncio.run(handlers.on_equipo_extender_callback(SimpleNamespace(callback_query=q),
                                                     _ctx(tmp_db, bot)))
    assert bot.baneos == [] and q.respuestas


def test_el_ban_de_un_elegido_sigue_siendo_en_todos(tmp_db):
    bot = _bot_que_banea()
    ids = _aviso_libre(tmp_db, bot)
    q = _Q(f"tnote:ban:{GRUPO}:8:5", LUIS, LUIS, ids[LUIS], texto="🤔 aviso", nombre="Luis")
    asyncio.run(handlers.on_trust_notice_callback(SimpleNamespace(callback_query=q),
                                                  _ctx(tmp_db, bot)))
    assert sorted(bot.baneos) == sorted([GRUPO, OTRO_GRUPO]) and tmp_db.is_banned(8)


def test_un_spam_de_un_apuntado_no_ficha_destinos_para_todos(tmp_db, monkeypatch):
    bot = _bot_que_banea()
    ids = _aviso_libre(tmp_db, bot)
    monkeypatch.setattr(tmp_db, "mensaje_reciente", lambda c, m: (8, "gana dinero en t.me/estafa"))
    fichados = []
    monkeypatch.setattr(handlers.destinos, "aprender_de_ban", lambda *a, **k: fichados.append(a))
    decisiones = []

    async def apply_action(*a, **kw):
        decisiones.append(kw["decision"])

    monkeypatch.setattr(handlers, "_apply_action", apply_action)
    q = _Q(f"prev:spam:{GRUPO}:8:5:0", ANA, ANA, ids[ANA], texto="🤔 aviso")
    asyncio.run(handlers.on_pending_review_callback(SimpleNamespace(callback_query=q),
                                                    _ctx(tmp_db, bot)))
    assert decisiones[0].payload.get("solo_aqui") is True
    assert fichados == []


# ── El /alertas de cada admin ────────────────────────────────────────────────

def _upd(uid, chat_type="private"):
    msg = SimpleNamespace(respuestas=[])

    async def reply_text(texto, **kw):
        msg.respuestas.append((texto, kw))

    msg.reply_text = reply_text
    return SimpleNamespace(effective_user=SimpleNamespace(id=uid, first_name="Ana", last_name=None),
                           effective_chat=SimpleNamespace(type=chat_type, id=uid),
                           effective_message=msg)


@pytest.fixture
def es_admin(monkeypatch):
    async def si(context, uid):
        return uid in (ANA, LUIS)
    monkeypatch.setattr(permissions, "is_chat_admin_any", si)


def test_un_admin_abre_su_alertas_y_se_apunta(tmp_db, es_admin):
    tmp_db.upsert_bot_chat(GRUPO, "Windows 10", "supergroup", True, True, True)
    bot = _Bot()
    ctx = SimpleNamespace(bot=bot, bot_data={"cfg": CFG, "db": tmp_db})
    upd = _upd(ANA)
    asyncio.run(admin.cmd_alertas(upd, ctx))
    texto, kw = upd.effective_message.respuestas[0]
    assert "dueño del bot" in texto and kw["reply_markup"] is None   # modo cerrado

    equipo.poner_modo(tmp_db, "libre")
    upd = _upd(ANA)
    asyncio.run(admin.cmd_alertas(upd, ctx))
    texto, kw = upd.effective_message.respuestas[0]
    assert "Windows 10" in texto and _datos(kw["reply_markup"]) == [["eqme:rx"]]

    q = _Q("eqme:rx", ANA, ANA, 9)
    q.edit_message_text = _editar_nada
    asyncio.run(admin.on_equipo_mio_callback(SimpleNamespace(callback_query=q), ctx))
    assert equipo.recibe(tmp_db, ANA)
    # Al dueño se le cuenta, sin sonido.
    aviso = bot.enviados[-1]
    assert aviso["chat_id"] == DUEÑO and "se ha apuntado" in aviso["text"]
    assert aviso["disable_notification"] is True

    q = _Q("eqme:son", ANA, ANA, 9)
    q.edit_message_text = _editar_nada
    asyncio.run(admin.on_equipo_mio_callback(SimpleNamespace(callback_query=q), ctx))
    assert equipo.sonido_de(tmp_db, ANA) == "todo"


async def _editar_nada(*a, **k):
    return None


def test_los_botones_de_otro_no_valen(tmp_db, es_admin):
    equipo.poner_modo(tmp_db, "libre")
    ctx = SimpleNamespace(bot=_Bot(), bot_data={"cfg": CFG, "db": tmp_db})
    q = _Q("eqme:rx", ANA, LUIS, 9)          # pulsado fuera de su privado
    asyncio.run(admin.on_equipo_mio_callback(SimpleNamespace(callback_query=q), ctx))
    assert not equipo.recibe(tmp_db, ANA)


def test_el_dueño_cambia_el_modo_desde_su_panel(tmp_db):
    ctx = SimpleNamespace(bot=_Bot(), bot_data={"cfg": CFG, "db": tmp_db})
    q = _Q("npref:eqm:", DUEÑO, DUEÑO, 9)
    q.edit_message_text = _editar_nada
    asyncio.run(admin.on_notifpref_callback(SimpleNamespace(callback_query=q), ctx))
    assert equipo.libre(tmp_db)
    q = _Q("npref:eqm:", ANA, ANA, 9)        # nadie más
    asyncio.run(admin.on_notifpref_callback(SimpleNamespace(callback_query=q), ctx))
    assert equipo.libre(tmp_db)


def test_las_marcas_del_panel_del_dueño(tmp_db):
    equipo.poner_modo(tmp_db, "libre")
    equipo.cambiar_lo_mio(tmp_db, ANA)
    equipo.poner(tmp_db, LUIS, True)
    equipo.cambiar_lo_mio(tmp_db, LUIS)      # Luis, elegido, los para
    filas = equipo.teclado(tmp_db, [(ANA, "Ana", 1), (LUIS, "Luis", 2), (PEPE, "Pepe", 0)]).inline_keyboard
    marcas = ["🙋", "⏸️", "▫️"]
    assert [f[0].text.startswith(m) for f, m in zip(filas[1:4], marcas)] == [True] * 3
