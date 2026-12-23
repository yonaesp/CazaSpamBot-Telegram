"""Avisos para un equipo de admins y la firma de cada decisión (L76).

El caso (13-dic-2026): el admin pulsó «Nada» en «Algo que he dejado pasar» y el aviso se
quedó igual, solo sin botones. Pidió que dijera quién lo decidió, qué día y a qué hora, y
que pudieran recibir los avisos y decidir más admins.
"""
from __future__ import annotations

import ast
import asyncio
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest, Forbidden

from src import equipo, handlers, revisiones

DUEÑO = 1
GRUPO = -1001
OTRO_GRUPO = -1002
ANA, LUIS, PEPE = 501, 502, 503          # Ana y Luis, admins de GRUPO; Pepe, de nadie
CFG = SimpleNamespace(admin_user_id=DUEÑO, admin_notify_chat_id=DUEÑO, shadow=False,
                      mode="active")


@pytest.fixture(autouse=True)
def _sin_cache():
    equipo._es_admin_cache.clear()
    yield
    equipo._es_admin_cache.clear()


class _Bot:
    """La Bot API justa: envíos, ediciones y quién es admin de qué."""

    def __init__(self, admins=None, cerrados=(), mod_admins=()):
        self.admins = admins if admins is not None else {GRUPO: {ANA, LUIS}, OTRO_GRUPO: {LUIS}}
        self.cerrados = set(cerrados)        # no han abierto el bot
        self.mod_admins = set(mod_admins)
        self.enviados: list[dict] = []
        self.editados: dict[tuple[int, int], dict] = {}
        self.sin_botones: list[tuple[int, int]] = []
        self._n = 100
        self.fallar_edicion = False

    async def send_message(self, chat_id, text, **kw):
        if chat_id in self.cerrados:
            raise Forbidden("Forbidden: bot can't initiate conversation with a user")
        self._n += 1
        self.enviados.append({"chat_id": chat_id, "text": text, "message_id": self._n, **kw})
        return SimpleNamespace(chat_id=chat_id, message_id=self._n)

    async def forward_message(self, chat_id, from_chat_id, message_id, **kw):
        self._n += 1
        self.enviados.append({"chat_id": chat_id, "reenvio_de": message_id, "message_id": self._n})
        return SimpleNamespace(message_id=self._n, forward_origin=None)

    async def copy_message(self, chat_id, from_chat_id, message_id, **kw):
        self._n += 1
        self.enviados.append({"chat_id": chat_id, "copia_de": message_id, "message_id": self._n})
        return SimpleNamespace(message_id=self._n)

    async def edit_message_text(self, chat_id, message_id, text, reply_markup=None, **kw):
        if self.fallar_edicion:
            raise BadRequest("Message is too long")
        self.editados[(chat_id, message_id)] = {"text": text, "reply_markup": reply_markup}

    async def edit_message_reply_markup(self, chat_id, message_id, reply_markup=None):
        self.sin_botones.append((chat_id, message_id))

    async def get_chat_member(self, chat_id, user_id):
        es = user_id in self.admins.get(chat_id, set()) or (
            chat_id == MOD and user_id in self.mod_admins)
        return SimpleNamespace(status="administrator" if es else "member")

    async def get_chat_administrators(self, chat_id):
        gente = [SimpleNamespace(user=SimpleNamespace(id=u, is_bot=False, first_name=f"U{u}",
                                                      last_name=None), is_anonymous=False)
                 for u in sorted(self.admins.get(chat_id, set()) | {DUEÑO})]
        gente.append(SimpleNamespace(user=SimpleNamespace(id=7, is_bot=True, first_name="Rose",
                                                          last_name=None), is_anonymous=False))
        return gente


MOD = -1009


class _Q:
    def __init__(self, data, quien, chat_id, message_id, texto="🤔 <b>Algo que he dejado pasar</b>",
                 nombre="Ana"):
        self.data = data
        self.from_user = SimpleNamespace(id=quien, first_name=nombre, last_name=None)
        self.message = SimpleNamespace(chat_id=chat_id, message_id=message_id, text_html=texto,
                                       caption=None, photo=None)
        self.respuestas: list = []

    async def answer(self, texto=None, show_alert=False):
        self.respuestas.append(texto)


def _ctx(db, bot, cfg=CFG):
    return SimpleNamespace(bot=bot, bot_data={"cfg": cfg, "db": db})


def _teclado():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Nada", callback_data=f"tnote:nada:{GRUPO}:8:5"),
         InlineKeyboardButton("Banear", callback_data=f"tnote:ban:{GRUPO}:8:5")],
        [InlineKeyboardButton("⚙️", callback_data=f"susrev:gear:{GRUPO}:8")],
        [InlineKeyboardButton("🔕", callback_data="npref:off:trust_skip")],
    ])


def _datos(callback):
    return [[b.callback_data for b in fila] for fila in callback.inline_keyboard]


# ── La firma ─────────────────────────────────────────────────────────────────

def test_el_caso_real_nada_deja_quien_dia_y_hora(tmp_db):
    """Pulsar «Nada» ya no deja el aviso mudo: dice qué se decidió, quién y cuándo."""
    bot = _Bot()
    q = _Q(f"tnote:nada:{GRUPO}:8:5", DUEÑO, DUEÑO, 40, nombre="Jonatan")
    tmp_db.apuntar_revision(DUEÑO, 40, 8, "x")
    asyncio.run(equipo.firmar(_ctx(tmp_db, bot), q, "\n\n👌 <b>Nada</b>"))
    texto = bot.editados[(DUEÑO, 40)]["text"]
    assert texto.startswith("🤔 <b>Algo que he dejado pasar</b>\n\n👌 <b>Nada</b>\n")
    assert re.search(r"Lo decidió Jonatan el \d\d/\d\d/\d{4} a las \d\d:\d\d\.", texto)
    assert bot.editados[(DUEÑO, 40)]["reply_markup"] is None
    assert tmp_db.pop_revisiones(8) == []          # decidido: un ban posterior no lo reabre


def test_el_callback_del_aviso_de_confianza_firma(tmp_db):
    bot = _Bot()
    q = _Q(f"tnote:nada:{GRUPO}:8:5", DUEÑO, DUEÑO, 40, nombre="Jonatan")
    asyncio.run(handlers.on_trust_notice_callback(SimpleNamespace(callback_query=q),
                                                  _ctx(tmp_db, bot)))
    texto = bot.editados[(DUEÑO, 40)]["text"]
    assert "Nada: se queda como está" in texto and "Lo decidió Jonatan" in texto
    fila = tmp_db.recent_actions(1)[0]
    assert fila["rule"] == "admin_trust_notice" and '"por": 1' in fila["payload_json"]


def test_si_no_cabe_quita_botones_y_lo_dice_en_una_respuesta(tmp_db):
    bot = _Bot()
    q = _Q("x", DUEÑO, DUEÑO, 40, texto="a" * 4090)
    asyncio.run(equipo.firmar(_ctx(tmp_db, bot), q, "\n\n👌 <b>Nada</b>"))
    assert (DUEÑO, 40) in bot.sin_botones
    respuesta = bot.enviados[-1]
    assert respuesta["reply_to_message_id"] == 40 and "Lo decidió Ana" in respuesta["text"]
    assert respuesta["disable_notification"] is True


def test_la_firma_cabe_en_los_dos_idiomas():
    from src.i18n import t
    for lang in ("es", "en"):
        texto = t("eq.firma", _lang=lang, quien="Ana", dia="13/12/2026", hora="21:04")
        assert "Ana" in texto and "13/12/2026" in texto and "21:04" in texto


# ── El reparto ───────────────────────────────────────────────────────────────

def test_sin_equipo_el_aviso_sale_igual_que_antes(tmp_db):
    bot = _Bot()
    m = asyncio.run(equipo.enviar(bot, tmp_db, CFG, GRUPO, text="aviso",
                                  reply_markup=_teclado(), disable_notification=True))
    assert [e["chat_id"] for e in bot.enviados] == [DUEÑO] and m.message_id == 101
    assert tmp_db.copias_de_aviso(DUEÑO, 101) == []


def test_copia_a_los_elegidos_que_son_admins_de_ese_grupo(tmp_db):
    for uid in (ANA, PEPE):
        equipo.poner(tmp_db, uid, True)
    bot = _Bot()
    asyncio.run(equipo.enviar(bot, tmp_db, CFG, GRUPO, text="aviso", reply_markup=_teclado(),
                              disable_notification=True))
    assert [e["chat_id"] for e in bot.enviados] == [DUEÑO, ANA]     # Pepe no es admin ahí
    dueño, ana = bot.enviados
    # El del dueño, entero; la copia, sin la tuerca ni el silenciar (son del dueño).
    assert _datos(dueño["reply_markup"])[1:] == [[f"susrev:gear:{GRUPO}:8"], ["npref:off:trust_skip"]]
    assert _datos(ana["reply_markup"]) == [[f"tnote:nada:{GRUPO}:8:5", f"tnote:ban:{GRUPO}:8:5"]]
    assert ana["disable_notification"] is True and ana["text"] == "aviso"
    assert tmp_db.copias_de_aviso(DUEÑO, 101) == [(DUEÑO, 101), (ANA, 102)]
    assert tmp_db.principal_de_aviso(ANA, 102) == (DUEÑO, 101)


def test_de_otro_grupo_no_le_llega(tmp_db):
    equipo.poner(tmp_db, ANA, True)
    bot = _Bot()
    asyncio.run(equipo.enviar(bot, tmp_db, CFG, OTRO_GRUPO, text="aviso"))
    assert [e["chat_id"] for e in bot.enviados] == [DUEÑO]


def test_los_avisos_tecnicos_no_se_reparten(tmp_db):
    """Sin grupo de origen (errores, versiones…) no hay copias."""
    equipo.poner(tmp_db, ANA, True)
    bot = _Bot()
    asyncio.run(equipo.enviar(bot, tmp_db, CFG, None, text="error"))
    assert [e["chat_id"] for e in bot.enviados] == [DUEÑO]


def test_quien_no_abrio_el_bot_no_tumba_el_aviso_y_queda_apuntado(tmp_db):
    equipo.poner(tmp_db, ANA, True)
    equipo.poner(tmp_db, LUIS, True)
    bot = _Bot(cerrados={ANA})
    asyncio.run(equipo.enviar(bot, tmp_db, CFG, GRUPO, text="aviso"))
    assert [e["chat_id"] for e in bot.enviados] == [DUEÑO, LUIS]
    assert equipo.sin_abrir(tmp_db) == {ANA}


def test_el_error_del_aviso_principal_se_propaga_como_antes(tmp_db):
    bot = _Bot(cerrados={DUEÑO})
    with pytest.raises(Forbidden):
        asyncio.run(equipo.enviar(bot, tmp_db, CFG, GRUPO, text="aviso"))


def test_la_copia_del_mensaje_tambien_va_y_no_se_agrupa(tmp_db):
    equipo.poner(tmp_db, ANA, True)
    bot = _Bot()
    asyncio.run(equipo.enviar(bot, tmp_db, CFG, GRUPO, "copy_message", from_chat_id=GRUPO,
                              message_id=9))
    assert [(e["chat_id"], e["copia_de"]) for e in bot.enviados] == [(DUEÑO, 9), (ANA, 9)]
    assert tmp_db.copias_de_aviso(DUEÑO, 101) == []


def test_las_revisiones_apuntan_tambien_las_copias(tmp_db):
    equipo.poner(tmp_db, ANA, True)
    bot = _Bot()
    m = asyncio.run(equipo.enviar(bot, tmp_db, CFG, GRUPO, text="revisa"))
    revisiones.apuntar(tmp_db, m, 8, "revisa")
    cerrados = asyncio.run(revisiones.cerrar_por_ban(bot, tmp_db, 8, "bio_spam"))
    assert cerrados == 2 and set(bot.editados) == {(DUEÑO, 101), (ANA, 102)}


# ── Decidir en equipo ────────────────────────────────────────────────────────

def _aviso_con_copias(tmp_db, bot):
    equipo.poner(tmp_db, ANA, True)
    equipo.poner(tmp_db, LUIS, True)
    asyncio.run(equipo.enviar(bot, tmp_db, CFG, GRUPO, text="🤔 aviso"))
    return {e["chat_id"]: e["message_id"] for e in bot.enviados}


def test_lo_que_decide_uno_lo_ven_todos(tmp_db):
    bot = _Bot()
    ids = _aviso_con_copias(tmp_db, bot)
    q = _Q(f"tnote:nada:{GRUPO}:8:5", ANA, ANA, ids[ANA], texto="🤔 aviso")
    ctx = _ctx(tmp_db, bot)
    assert asyncio.run(equipo.puede_decidir(ctx, q, GRUPO))
    assert asyncio.run(equipo.reclamar(ctx, q))
    asyncio.run(equipo.firmar(ctx, q, "\n\n👌 <b>Nada</b>"))
    assert set(bot.editados) == {(DUEÑO, ids[DUEÑO]), (ANA, ids[ANA]), (LUIS, ids[LUIS])}
    textos = {v["text"] for v in bot.editados.values()}
    assert len(textos) == 1 and "Lo decidió Ana" in textos.pop()


def test_el_segundo_que_pulsa_no_hace_nada_y_ve_quien_decidio(tmp_db):
    bot = _Bot()
    ids = _aviso_con_copias(tmp_db, bot)
    ctx = _ctx(tmp_db, bot)
    ana = _Q("x", ANA, ANA, ids[ANA], texto="🤔 aviso")
    assert asyncio.run(equipo.reclamar(ctx, ana))
    asyncio.run(equipo.firmar(ctx, ana, "\n\n👌 <b>Nada</b>"))
    bot.editados.clear()
    luis = _Q("x", LUIS, LUIS, ids[LUIS], texto="🤔 aviso", nombre="Luis")
    assert not asyncio.run(equipo.reclamar(ctx, luis))
    assert luis.respuestas == ["Ya lo decidió Ana."]
    assert "Lo decidió Ana" in bot.editados[(LUIS, ids[LUIS])]["text"]


def test_un_banear_del_equipo_es_federado_y_firmado(tmp_db):
    """Decisión del admin: «En todos, como tú»."""
    for cid in (GRUPO, OTRO_GRUPO):
        tmp_db.upsert_bot_chat(cid, f"G{cid}", "supergroup", True, True, True)
    bot = _Bot()
    baneos = []

    async def ban_chat_member(chat_id, user_id, **kw):
        baneos.append(chat_id)

    async def delete_message(**kw):
        return True

    async def delete_messages(**kw):
        return True

    bot.ban_chat_member, bot.delete_message, bot.delete_messages = (
        ban_chat_member, delete_message, delete_messages)
    ids = _aviso_con_copias(tmp_db, bot)
    q = _Q(f"tnote:ban:{GRUPO}:8:5", ANA, ANA, ids[ANA], texto="🤔 aviso")
    asyncio.run(handlers.on_trust_notice_callback(SimpleNamespace(callback_query=q),
                                                  _ctx(tmp_db, bot)))
    assert sorted(baneos) == [OTRO_GRUPO, GRUPO] and tmp_db.is_banned(8)
    assert all("Lo decidió Ana" in v["text"] for v in bot.editados.values())
    assert len(bot.editados) == 3


@pytest.mark.parametrize("quien,donde,puede", [
    (DUEÑO, DUEÑO, True),
    (ANA, ANA, True),        # elegida, admin del grupo y en su privado
    (PEPE, PEPE, False),     # elegido, pero no es admin de ese grupo
    (LUIS, LUIS, False),     # admin del grupo, pero no elegido
    (ANA, DUEÑO, False),     # elegida, pero pulsa en un chat que no es el suyo
])
def test_quien_puede_decidir(tmp_db, quien, donde, puede):
    equipo.poner(tmp_db, ANA, True)
    equipo.poner(tmp_db, PEPE, True)
    q = _Q("x", quien, donde, 5)
    assert asyncio.run(equipo.puede_decidir(_ctx(tmp_db, _Bot()), q, GRUPO)) is puede
    assert (q.respuestas == []) is puede


@pytest.mark.parametrize("quien,puede", [(ANA, True), (PEPE, False)])
def test_en_el_grupo_de_moderacion_deciden_sus_admins(tmp_db, quien, puede):
    cfg = SimpleNamespace(admin_user_id=DUEÑO, admin_notify_chat_id=MOD, shadow=False, mode="active")
    q = _Q("x", quien, MOD, 5)
    bot = _Bot(mod_admins={ANA})
    assert asyncio.run(equipo.puede_decidir(_ctx(tmp_db, bot, cfg), q, GRUPO)) is puede


def test_el_equipo_no_ensena_al_clasificador(tmp_db, monkeypatch):
    """Enseñar es del dueño: con «Legítimo» de alguien del equipo no se guarda muestra."""
    equipo.poner(tmp_db, ANA, True)
    monkeypatch.setattr(tmp_db, "mensaje_reciente",
                        lambda c, m: (8, "hola, ¿alguien sabe cómo activar el modo oscuro?"))
    guardadas = []
    monkeypatch.setattr(tmp_db, "add_sample", lambda **kw: guardadas.append(kw))
    for quien, chat in ((ANA, ANA), (DUEÑO, DUEÑO)):
        q = _Q(f"prev:legit:{GRUPO}:8:5:0", quien, chat, 30 + quien)
        asyncio.run(handlers.on_pending_review_callback(SimpleNamespace(callback_query=q),
                                                        _ctx(tmp_db, _Bot())))
    assert [g["added_by"] for g in guardadas] == [DUEÑO]


# ── El panel y el privado del elegido ───────────────────────────────────────

def test_candidatos_son_los_admins_humanos_de_los_grupos_sin_el_dueño(tmp_db):
    for cid in (GRUPO, OTRO_GRUPO):
        tmp_db.upsert_bot_chat(cid, f"G{cid}", "supergroup", True, True, True)
    equipo.poner(tmp_db, PEPE, True)            # elegido que ya no es admin de nada
    gente = asyncio.run(equipo.candidatos(_Bot(), tmp_db, CFG))
    assert [(u, g) for u, _, g in gente] == [(LUIS, 2), (ANA, 1), (PEPE, 0)]


def test_elegir_avisa_por_privado_y_quien_no_abrio_el_bot_queda_marcado(tmp_db):
    dueño = SimpleNamespace(id=DUEÑO, first_name="Jonatan", last_name=None)
    bot = _Bot(cerrados={ANA})
    toque = asyncio.run(equipo.cambiar(bot, tmp_db, CFG, ANA, dueño))
    assert ANA in equipo.elegidos(tmp_db) and equipo.sin_abrir(tmp_db) == {ANA}
    assert "no ha abierto el bot" in toque
    teclas = _datos(equipo.teclado(tmp_db, [(ANA, "Ana", 1)]))
    assert teclas[0] == ["npref:eqm:"]          # arriba, quién los recibe (L78)
    assert teclas[1] == [f"npref:eqt:{ANA}"]
    etiqueta = equipo.teclado(tmp_db, [(ANA, "Ana", 1)]).inline_keyboard[1][0].text
    assert etiqueta.startswith("✅ Ana") and etiqueta.endswith("⚠️")
    # Abre el bot: ya se le puede escribir.
    ctx = _ctx(tmp_db, bot)
    assert asyncio.run(equipo.al_abrir(ctx, ANA)) and equipo.sin_abrir(tmp_db) == set()
    # Y quitarlo se lo dice, en silencio.
    bot.cerrados.clear()
    asyncio.run(equipo.cambiar(bot, tmp_db, CFG, ANA, dueño))
    assert ANA not in equipo.elegidos(tmp_db)
    assert bot.enviados[-1]["chat_id"] == ANA and bot.enviados[-1]["disable_notification"] is True


def test_el_panel_de_alertas_lleva_la_fila_del_equipo(tmp_db):
    from src import admin
    equipo.poner(tmp_db, ANA, True)
    filas = admin._alertas_keyboard(tmp_db, CFG).inline_keyboard
    assert filas[-1][0].callback_data == "npref:eq:" and "1" in filas[-1][0].text


# ── Meta-tests: que ningún aviso ni botón nuevo se quede fuera ───────────────

SRC = Path("src")
DECISIONES = {   # callback → ¿lo decide también el equipo?
    ("handlers.py", "on_trust_notice_callback"): True,
    ("handlers.py", "on_pending_review_callback"): True,
    ("handlers.py", "on_flood_callback"): True,
    ("handlers.py", "on_no_era_spam_callback"): True,
    ("admin.py", "on_suspicious_review_callback"): True,
    ("cuenta_robada.py", "on_callback"): False,     # su propia regla: admins del grupo
    ("handlers.py", "on_manual_ban_callback"): False,   # vigilan a otros admins: del dueño
    ("handlers.py", "on_readmision_callback"): False,
    ("handlers.py", "on_abuse_callback"): False,
}


def _fn(fichero, nombre):
    arbol = ast.parse((SRC / fichero).read_text(encoding="utf-8"))
    return next(n for n in ast.walk(arbol)
                if isinstance(n, ast.AsyncFunctionDef) and n.name == nombre)


def _llamadas(fn):
    return {ast.unparse(n.func) for n in ast.walk(fn) if isinstance(n, ast.Call)}


@pytest.mark.parametrize("fichero,nombre", sorted(DECISIONES))
def test_cada_boton_de_decision_reclama_y_firma(fichero, nombre):
    llamadas = _llamadas(_fn(fichero, nombre))
    assert "equipo.reclamar" in llamadas and "equipo.firmar" in llamadas
    # Nada de editar el aviso a mano: dejaría las copias de los demás con botones.
    assert not {"q.edit_message_text", "query.edit_message_text"} & llamadas
    assert ("equipo.puede_decidir" in llamadas) is DECISIONES[(fichero, nombre)]


def test_no_hay_mas_botones_de_decision_sin_firmar():
    """Todo callback registrado que edita el mensaje con su resultado pasa por aquí."""
    registrados = re.findall(r"CallbackQueryHandler\(([\w.]+), pattern=r\"\^(\w+):",
                             (SRC / "main.py").read_text(encoding="utf-8"))
    sin_decision = {"verify", "pick", "twk", "npref", "rprop", "cfg", "clean", "eqme"}
    nombres = {fn.split(".")[-1] for fn, prefijo in registrados if prefijo not in sin_decision}
    assert nombres == {n for _, n in DECISIONES} | {n for _, n in AMPLIACIONES}


# Amplían una decisión ya tomada y firmada (L78): firman debajo, sin reclamar, y solo
# los pulsa el dueño.
AMPLIACIONES = {("handlers.py", "on_equipo_extender_callback")}


@pytest.mark.parametrize("fichero,nombre", sorted(AMPLIACIONES))
def test_ampliar_una_decision_firma_y_es_del_dueño(fichero, nombre):
    fn = _fn(fichero, nombre)
    llamadas = _llamadas(fn)
    assert "equipo.firmar" in llamadas and "equipo.reclamar" not in llamadas
    assert "cfg.admin_user_id" in ast.unparse(fn)


ENVIOS_DEL_EQUIPO = {
    ("handlers.py", "_send_trust_notice"), ("handlers.py", "_send_review_request"),
    ("handlers.py", "_avisar_imagen_dudosa"), ("handlers.py", "_antiflood_apply"),
    ("handlers.py", "_apply_action"), ("handlers.py", "_robada_por_imagen"),
    ("handlers.py", "_bot_añadido"), ("handlers.py", "_moderate_channel_message"),
    ("handlers.py", "_moderate_via_bot_message"), ("handlers.py", "_reenviar_si_no_se_cita"),
    ("verification.py", "_send_suspicious_review"), ("verification.py", "avisar_han_mudo"),
    ("admin_report.py", "handle_admin_mention"), ("antiraid.py", "avisar"),
    ("barrido_bios.py", "_avisar"), ("cuenta_robada.py", "_avisar_admins"),
}


def test_los_avisos_de_moderacion_van_por_el_equipo_y_ninguno_a_pelo():
    usan, a_pelo = set(), []
    for f in sorted(SRC.glob("*.py")):
        for fn in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            llamadas = _llamadas(fn)
            if {"equipo.enviar", "equipo.reenviar"} & llamadas:
                usan.add((f.name, fn.name))
                for n in ast.walk(fn):
                    if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                            and n.func.attr in ("send_message", "copy_message", "send_photo", "forward_message")
                            and any(k.arg == "chat_id" and "admin_notify_chat_id" in ast.unparse(k.value)
                                    for k in n.keywords)):
                        a_pelo.append(f"{f.name}:{n.lineno}")
    assert usan == ENVIOS_DEL_EQUIPO
    assert not a_pelo, f"aviso de moderación que se salta al equipo: {a_pelo}"
