"""La foto mandada a los pocos segundos de entrar, y un aviso de ban que se pueda deshacer (L79).

Caso real (17-dic-2026, 02:33, Windows 11): «enchantment» entró, pulsó el botón de
verificación a los 3 s y a los 9 s mandó la portada de una noticia de Computer Hoy sobre
Windows 11. `jfm_fast` (30) + `first_msg_media` (90) = 120: baneado en los cuatro grupos.
El bot había leído la imagen dos veces sin encontrar nada y el perfil era normal. El aviso
decía «con un perfil sospechoso» (falso), el nombre llegaba sin enlace y no había forma de
deshacerlo desde allí. El admin: «no era spam […] estaría bien poner el perfil clicable».
"""
from __future__ import annotations

import ast
import asyncio
import json
import re
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from telegram.error import BadRequest

from src import admin, equipo, federation, handlers, i18n, ocr, orden, rule_explain
from src.detectors import Hit
from tests.test_aviso_accion import ADMIN_DM, CHAT, _Telegram
from tests.test_aviso_accion import _ctx as _ctx_accion
from tests.test_equipo_l76 import ANA, CFG, DUEÑO, GRUPO, LUIS, _Bot, _ctx, _Q
from tests.test_protecciones_criticas import _cfg, _db

UID, MSG = 9090784219, 62495
NOTICIA = "Es oficial, a partir de 2027 ya no podrás usar Rufus para saltarte los requisitos"


def _hit(rule: str, score: int, **payload) -> Hit:
    return Hit(rule=rule, score=score, reason=rule, payload=payload or None)


FOTO = _hit("first_msg_media", 90, media_type="foto", caption_len=0, is_suspicious=False)
PRISA = _hit("jfm_fast", 30, delta_s=9)
EL_CASO = [PRISA, FOTO]


def _msg(**kw):
    base = dict(photo=[NS(file_id="f", file_size=100)], video=None, animation=None, sticker=None,
                document=None, video_note=None, caption=None, text=None, entities=None,
                caption_entities=None, forward_origin=None, reply_markup=None, via_bot=None,
                chat_id=-100, message_id=MSG, chat=NS(id=-100, title="W11"))
    base.update(kw)
    return NS(**base)


# ── 1. La foto leída y limpia no se castiga por la prisa ─────────────────────

@pytest.fixture
def perdon(monkeypatch):
    """`_perdon_por_contenido_limpio` con la lectura de verdad; solo se finge Tesseract."""
    tareas: list = []

    def _corre(real, msg=None, lecturas=((NOTICIA, False), (NOTICIA, False)), baja=True, activo=True,
               hits=()):
        pendientes = list(lecturas)

        async def leer(datos, *, preparar=False, tope=None):
            return pendientes.pop(0)

        async def get_file(fid):
            if not baja:
                raise BadRequest("file is too big")

            async def bytes_():
                return bytearray(b"img")
            return NS(download_as_bytearray=bytes_)
        monkeypatch.setattr(ocr, "_disponible", True)
        monkeypatch.setattr(ocr, "leer_con_estado", leer)
        monkeypatch.setattr(handlers, "_ocr_activo", lambda db, chat: activo)
        monkeypatch.setattr(handlers, "_juzgar_texto_de_imagen", lambda *a, **k: list(hits))
        handlers._IMAGENES_LEIDAS.clear()
        ctx = NS(bot=NS(get_file=get_file), bot_data={},
                 application=NS(create_task=lambda c, **k: (tareas.append(c), c.close())))
        cfg = NS(ban_score=100, kick_score=70, mute_score=40)
        m = msg or _msg()
        return asyncio.run(handlers._perdon_por_contenido_limpio(
            ctx, None, cfg, m, m, NS(id=UID), real))
    yield _corre
    handlers._IMAGENES_LEIDAS.clear()


def test_el_caso_real_no_se_castiga(perdon):
    assert perdon(EL_CASO) == i18n.t("reason.foto_con_prisa")
    assert perdon(list(reversed(EL_CASO))) == i18n.t("reason.foto_con_prisa")


def test_una_foto_sin_letras_tampoco(perdon):
    """Decisión del admin: «cualquier foto que el bot haya podido mirar, tenga texto o no»."""
    assert perdon(EL_CASO, lecturas=(("", False), ("", False)))


def test_con_un_pie_largo_y_limpio_tampoco(perdon):
    pie = "Hola, me sale este error al actualizar y no sé qué hacer con el disco, ¿alguna idea?"
    assert perdon(EL_CASO, _msg(caption=pie))


@pytest.mark.parametrize("caso", [
    dict(lecturas=(("", True),)),        # Tesseract no acabó: no se sabe qué pone
    dict(baja=False),                    # Telegram no da el fichero
    dict(activo=False),                  # el chat tiene apagada la lectura de imágenes
    dict(hits=[_hit("investment_scam", 90)]),
])
def test_si_no_se_ha_mirado_o_dice_algo_sigue_el_ban(perdon, caso):
    assert perdon(EL_CASO, **caso) == ""


def test_si_no_se_ha_mirado_el_adjunto_sin_prisa_sigue_perdonado(perdon):
    """La puerta de L64 no cambia: sin prisa no pide haber leído la imagen."""
    assert perdon([FOTO], activo=False) == i18n.t("reason.solo_adjunto", cual=orden.cual_mensaje(1))


@pytest.mark.parametrize("campo", ["sticker", "video", "animation", "video_note"])
def test_lo_que_no_se_puede_leer_sigue_cayendo_con_prisa(perdon, campo):
    assert perdon(EL_CASO, _msg(photo=None, **{campo: NS(mime_type="x/y")})) == ""


@pytest.mark.parametrize("real", [
    [_hit("jfm_too_fast", 80, delta_s=3), FOTO],
    [_hit("jfm_cron", 60, delta_s=86400), FOTO],
    [PRISA, _hit("first_msg_media", 140, is_suspicious=True)],
    [PRISA, _hit("first_msg_media", 90)],                  # sin saber si es sospechoso
    [PRISA, FOTO, _hit("commercial_ad", 40)],
    [PRISA, _hit("forward_first_msg", 80, origin_type="user")],
    [PRISA],
])
def test_las_demas_combinaciones_siguen_igual(perdon, real):
    assert perdon(real) == ""


@pytest.mark.parametrize("extra", [
    dict(caption="mira https://astrurl.io/p"), dict(caption="escribe a @canaldeofertas"),
    dict(caption="pincha aquí", caption_entities=(NS(type="text_link"),)),
    dict(forward_origin=object()), dict(reply_markup=object()), dict(via_bot=object()),
    dict(caption="Hola a todos, dejo por aquí el canal con todo lo que hace falta: t.me/loquesea"),
])
def test_con_un_enlace_un_reenvio_o_botones_sigue_el_ban(perdon, extra):
    assert perdon(EL_CASO, _msg(**extra)) == ""


# ── 2. El motivo no dice lo que no es ────────────────────────────────────────

@pytest.mark.parametrize("lang,sospechoso,segundos", [("es", "sospechoso", "a los 9 s"),
                                                     ("en", "suspicious", "9 s after")])
def test_el_motivo_del_caso_real(lang, sospechoso, segundos):
    try:
        i18n.set_lang(lang)
        datos = {"jfm_fast": {"delta_s": 9}, "first_msg_media": {"is_suspicious": False}}
        texto = rule_explain.explain("jfm_fast+first_msg_media", datos)
        assert sospechoso not in texto and segundos in texto and "{" not in texto
        datos["first_msg_media"]["is_suspicious"] = True
        assert sospechoso in rule_explain.explain("jfm_fast+first_msg_media", datos)
    finally:
        i18n.set_lang("es")


# ── 3. El mensaje se reenvía y la persona va enlazada ────────────────────────

def test_se_reenvia_y_al_equipo_tambien(tmp_db):
    equipo.poner(tmp_db, ANA, True)
    bot = _Bot()
    asyncio.run(equipo.reenviar(bot, tmp_db, CFG, GRUPO, 5, disable_notification=True))
    assert [(e["chat_id"], e.get("reenvio_de")) for e in bot.enviados] == [(DUEÑO, 5), (ANA, 5)]
    assert tmp_db.copias_de_aviso(DUEÑO, 101) == []        # sin botones: nada que firmar


def test_si_no_se_deja_reenviar_se_copia(tmp_db):
    bot = _Bot()

    async def no(**kw):
        raise BadRequest("Message can't be forwarded")
    bot.forward_message = no
    asyncio.run(equipo.reenviar(bot, tmp_db, CFG, GRUPO, 5, disable_notification=True))
    assert [e.get("copia_de") for e in bot.enviados] == [5]


def test_si_tampoco_se_puede_copiar_lo_dice(tmp_db):
    bot = _Bot()

    async def no(**kw):
        raise BadRequest("Message to copy not found")
    bot.forward_message = bot.copy_message = no
    with pytest.raises(BadRequest):
        asyncio.run(equipo.reenviar(bot, tmp_db, CFG, GRUPO, 5, disable_notification=True))


OCULTA = NS(type="hidden_user", sender_user_name="enchantment")


@pytest.mark.parametrize("origen,nombre,oculta", [
    (OCULTA, "enchantment", True),
    (NS(type="hidden_user", sender_user_name="Ana López"), "Ana", True),
    (NS(type="hidden_user", sender_user_name="Otro"), "enchantment", False),  # reenviaba lo de otro
    (NS(type="user", sender_user=NS(id=UID)), "enchantment", False),
    (OCULTA, None, False), (None, "enchantment", False),
])
def test_saber_si_oculta_su_cuenta(origen, nombre, oculta):
    assert equipo.oculta_su_cuenta(NS(forward_origin=origen), nombre) is oculta
    assert equipo.oculta_su_cuenta(None, nombre) is False


@pytest.fixture
def db(tmp_path):
    d = _db(tmp_path, n_chats=3)
    d.upsert_bot_chat(CHAT, "💻 Windows 11 en Español", "supergroup", True, True, True, username="Windows11ESP")
    return d


def _aplicar(db, monkeypatch, *, origen=None, username=None, accion="ban", perfil="Perfil: bio y fotos\n"):
    monkeypatch.setattr(handlers.notify_prefs, "sin_sonido", lambda db, importante: True)
    tg = _Telegram([MSG])
    tg.origen = origen
    vistos = []

    async def _perfil(context, target, chat_id):
        vistos.append(MSG in tg.vivos[CHAT])
        return perfil
    monkeypatch.setattr(handlers, "_perfil_para_aviso", _perfil)
    cfg = _cfg(admin_notify_chat_id=ADMIN_DM)
    decision = NS(action=accion, rule="jfm_fast+first_msg_media", score=120, reason="x",
                  payload={"jfm_fast": {"delta_s": 9}, "first_msg_media": {"is_suspicious": False}})
    asyncio.run(handlers._apply_action(
        _ctx_accion(db, cfg, tg), db, cfg, chat_id=CHAT, chat_title="W11", user_id=UID, username=username,
        message_id=MSG, decision=decision, original_text="", first_name="enchantment"))
    aviso = next(e for e in tg.enviados if e["chat_id"] == ADMIN_DM)
    return tg, aviso, vistos


def test_quien_oculta_su_cuenta_sale_con_su_perfil_y_el_mensaje_ya_fuera(db, monkeypatch):
    tg, aviso, vistos = _aplicar(db, monkeypatch, origen=OCULTA)
    assert "Oculta su cuenta" in aviso["text"] and "Perfil: bio y fotos" in aviso["text"]
    assert vistos == [False], "el mensaje seguía en el grupo mientras se leía el perfil"
    assert tg.copiados == [MSG] and "{" not in aviso["text"]


def test_con_la_cuenta_visible_va_el_enlace_y_no_se_lee_el_perfil(db, monkeypatch):
    _tg, aviso, vistos = _aplicar(db, monkeypatch, origen=NS(type="user", sender_user=NS(id=UID)))
    assert f'<a href="tg://user?id={UID}">enchantment</a>' in aviso["text"]
    assert vistos == [] and "Oculta" not in aviso["text"]


def test_con_arroba_el_enlace_es_el_que_abre_siempre(db, monkeypatch):
    _tg, aviso, vistos = _aplicar(db, monkeypatch, origen=OCULTA, username="enchant")
    assert '<a href="https://t.me/enchant">enchantment</a> (@enchant)' in aviso["text"] and vistos == []


def test_si_leer_el_perfil_revienta_el_aviso_sale_igual(db, monkeypatch):
    async def _peta(*a, **k):
        raise RuntimeError("Telethon caído")
    monkeypatch.setattr(handlers, "_perfil_para_aviso", _peta)
    ctx = NS(bot_data={})
    texto = asyncio.run(handlers._perfil_si_se_oculta(
        ctx, CHAT, UID, "enchantment", None, NS(forward_origin=OCULTA)))
    assert texto == i18n.t("hdl.cuenta_oculta")


def test_ningun_aviso_por_privado_escribe_el_enlace_por_id_a_mano():
    """Pasan por `enlaces.al_perfil`, que usa el @ si lo hay. Los que se quedan se
    publican en el propio grupo, donde la mención por id sí funciona."""
    en_el_grupo = {"verification.py", "warns_mod.py", "topweekly.py", "cuenta_robada.py", "quips.py",
                   "enlaces.py"}
    for f in sorted(Path("src").rglob("*.py")):
        if f.name in en_el_grupo:
            continue
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            assert not (isinstance(n, ast.JoinedStr) and "tg://user?id=" in ast.unparse(n)), f"{f}:{n.lineno}"
    for f in Path("src/locales").glob("*.json"):
        assert not [k for k, v in json.loads(f.read_text(encoding="utf-8")).items() if "tg://user" in v], f


# ── 4. «No era spam» ─────────────────────────────────────────────────────────

def _boton(aviso):
    kb = aviso.get("reply_markup")
    return kb.inline_keyboard[0][0].callback_data if kb else None


def test_el_aviso_de_ban_trae_el_boton_y_el_de_expulsion_no(db, monkeypatch):
    _tg, aviso, _ = _aplicar(db, monkeypatch)
    m = re.fullmatch(r"nospam:(\d+)", _boton(aviso))
    fila = db.get_action(int(m.group(1)))
    assert (fila["user_id"], fila["message_id"], fila["action"]) == (UID, MSG, "ban")
    _tg, aviso, _ = _aplicar(db, monkeypatch, accion="kick")
    assert _boton(aviso) is None


def _baneado(tmp_db, regla="jfm_fast+first_msg_media"):
    for c in (GRUPO, -200200):
        tmp_db.upsert_bot_chat(c, "g", "supergroup", True, True, True)
    tmp_db.add_ban(UID, "x", regla, GRUPO, True)
    tmp_db.guardar_mensaje_reciente(GRUPO, UID, MSG, "Hola, buenas tardes a todos")
    return tmp_db.log_action(chat_id=GRUPO, user_id=UID, username=None, message_id=MSG, rule=regla,
                             action="ban", score=120, mode="active", payload={})


def _pulsa(tmp_db, aid, quien, chat=None, bot=None):
    bot = bot or _Bot()
    bot.desbaneos = getattr(bot, "desbaneos", [])

    async def unban(chat_id, user_id, **kw):
        bot.desbaneos.append(chat_id)
    bot.unban_chat_member = unban
    q = _Q(f"nospam:{aid}", quien, chat or quien, 40, texto="☝️ Acción antispam")
    asyncio.run(handlers.on_no_era_spam_callback(NS(callback_query=q), _ctx(tmp_db, bot)))
    return bot, q


@pytest.fixture(autouse=True)
def _sin_cache():
    equipo._es_admin_cache.clear()
    yield
    equipo._es_admin_cache.clear()


def test_el_dueño_lo_deshace_en_todos_y_queda_firmado(tmp_db):
    aid = _baneado(tmp_db)
    bot, _q = _pulsa(tmp_db, aid, DUEÑO)
    assert sorted(bot.desbaneos) == sorted([GRUPO, -200200]) and not tmp_db.is_banned(UID)
    texto = bot.editados[(DUEÑO, 40)]["text"]
    assert "No era spam" in texto and "2 de 2" in texto and "Lo decidió" in texto
    fila = tmp_db.recent_actions(1)[0]
    p = json.loads(fila["payload_json"])
    assert fila["rule"] == "manual_admin_unban" and p["por"] == DUEÑO and p["accion"] == aid
    assert tmp_db.recent_sample_texts(label="ham", limit=5, since_days=1), "lo que juzga el dueño enseña"


def test_cada_regla_se_calla_por_separado(tmp_db):
    """`/notspam` callaba «a+b», y al juzgar se pregunta por «a» y por «b»: no callaba nada."""
    _pulsa(tmp_db, _baneado(tmp_db), DUEÑO)
    assert tmp_db.is_suppressed(UID, "jfm_fast") and tmp_db.is_suppressed(UID, "first_msg_media")
    assert not tmp_db.is_suppressed(UID, "commercial_ad")


def test_el_comando_usa_la_misma_funcion(tmp_db, monkeypatch):
    aid = _baneado(tmp_db)
    bot = _Bot()

    async def unban(chat_id, user_id, **kw):
        return True
    bot.unban_chat_member = unban
    dicho = []

    async def responde(texto, **kw):
        dicho.append(texto)
    ctx = _ctx(tmp_db, bot)
    ctx.args = [str(aid)]
    upd = NS(effective_user=NS(id=DUEÑO), effective_message=NS(reply_text=responde),
             effective_chat=NS(id=DUEÑO, type="private"))
    asyncio.run(admin.cmd_notspam(upd, ctx))
    assert dicho and not tmp_db.is_banned(UID) and tmp_db.is_suppressed(UID, "jfm_fast")
    assert tmp_db.recent_actions(1)[0]["rule"] == "manual_admin_unban"       # antes no se auditaba


def test_un_elegido_puede_pero_no_enseña(tmp_db):
    aid = _baneado(tmp_db)
    equipo.poner(tmp_db, ANA, True)
    _pulsa(tmp_db, aid, ANA)
    assert not tmp_db.is_banned(UID)
    assert not tmp_db.recent_sample_texts(label="ham", limit=5, since_days=1)


def test_quien_se_apunto_solo_no_levanta_un_ban_de_todos_ni_lo_bloquea(tmp_db):
    aid = _baneado(tmp_db)
    equipo.poner_modo(tmp_db, "libre")
    equipo.cambiar_lo_mio(tmp_db, LUIS)
    bot, q = _pulsa(tmp_db, aid, LUIS)
    assert tmp_db.is_banned(UID) and not bot.desbaneos
    assert q.respuestas == [i18n.t("hdl.nospam_solo_elegidos")]
    _pulsa(tmp_db, aid, DUEÑO)                  # y no lo ha dejado reclamado
    assert not tmp_db.is_banned(UID)


def test_un_extraño_no_puede(tmp_db):
    aid = _baneado(tmp_db)
    _bot, q = _pulsa(tmp_db, aid, 999)
    assert tmp_db.is_banned(UID) and q.respuestas == [i18n.t("eq.no_puedes")]


def test_dos_veces_no_hace_nada_dos_veces(tmp_db):
    aid = _baneado(tmp_db)
    bot, _ = _pulsa(tmp_db, aid, DUEÑO)
    n = len(bot.desbaneos)
    _pulsa(tmp_db, aid, DUEÑO, bot=bot)
    assert len(bot.desbaneos) == n


@pytest.mark.parametrize("dato", ["999999", "x"])
def test_un_boton_sin_fila_lo_dice(tmp_db, dato):
    bot, q = _pulsa(tmp_db, dato, DUEÑO)
    assert len(q.respuestas) == 1 and not bot.desbaneos


def test_el_ban_se_deshace_por_un_solo_sitio():
    """El botón y el comando, por `federation.no_era_spam`."""
    assert "no_era_spam" in ast.unparse(_fn("handlers.py", "on_no_era_spam_callback"))
    assert "no_era_spam" in ast.unparse(_fn("admin.py", "cmd_notspam"))
    assert callable(federation.no_era_spam)


def _fn(fichero, nombre):
    arbol = ast.parse((Path("src") / fichero).read_text(encoding="utf-8"))
    return next(n for n in ast.walk(arbol) if isinstance(n, ast.AsyncFunctionDef) and n.name == nombre)
