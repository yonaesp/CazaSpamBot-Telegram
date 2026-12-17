"""El aviso por privado lleva enlace al mensaje, y dice la verdad sobre por qué.

Caso real (19-sep-2026, Windows 11): a «Eduardo», **confianza 1/10**, preguntando
por qué su PC no se veía a sí misma en la red local, le llegó al admin un aviso
encabezado «Algo raro de alguien de confianza» y rematado con «su historial le
avala». Ninguna de las dos cosas era cierta: el aviso venía del perdón por señales
de forma (`first_msg_media` en solitario), que se dispara justamente con gente
recién llegada. Y no traía forma de ir al mensaje: había que buscarlo a mano.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src import handlers, notify_prefs
from src.i18n import t, set_lang


def _msg(chat_id=-1001190184646, username=None, mid=60588):
    return SimpleNamespace(message_id=mid, chat_id=chat_id,
                           chat=SimpleNamespace(id=chat_id, username=username, title="W11"))


# --- el permalink ------------------------------------------------------------

def test_grupo_publico_usa_su_username():
    """La forma que el propio admin pegó en el chat."""
    assert handlers._enlace_al_mensaje(_msg(username="Windows11ESP")) == \
        "https://t.me/Windows11ESP/60588"


def test_supergrupo_privado_usa_la_forma_c():
    """Se le quita el prefijo `-100` al chat_id, no el signo solo."""
    assert handlers._enlace_al_mensaje(_msg()) == "https://t.me/c/1190184646/60588"


def test_un_grupo_basico_no_tiene_permalink():
    """No existe, así que no se inventa: la línea del enlace desaparece."""
    assert handlers._enlace_al_mensaje(_msg(chat_id=-4512345)) is None
    assert handlers._enlace_al_mensaje(_msg(chat_id=2089088627)) is None   # un DM


def test_sin_message_id_no_se_construye_nada():
    assert handlers._enlace_al_mensaje(_msg(mid=None)) is None
    assert handlers._enlace_al_mensaje(SimpleNamespace(message_id=1, chat=None)) is None


# --- el texto del aviso ------------------------------------------------------

@pytest.fixture(autouse=True)
def _idioma_limpio():
    """Sin esto, una aserción que falle dentro del bucle deja el idioma en `en`
    y contamina los tests siguientes."""
    yield
    set_lang("es")


def _render(avala: bool, url: str | None):
    return t("hdl.trust_notice_dm",
             cabecera=t("hdl.tn.head_trusted" if avala else "hdl.tn.head_no_evidence"),
             pie=t("hdl.tn.foot_trusted" if avala else "hdl.tn.foot_no_evidence"),
             enlace=t("hdl.enlace_al_msg", url=url) if url else "",
             uid=2089088627, name="Eduardo", trust="🔴 1/10", chat="W11",
             rules="first_msg_media", action="ban", reason="x", text="y")


def test_el_enlace_sale_en_el_aviso():
    for lang in ("es", "en"):
        set_lang(lang)
        txt = _render(True, "https://t.me/Windows11ESP/60588")
        assert 'href="https://t.me/Windows11ESP/60588"' in txt


def test_sin_permalink_no_queda_ni_rastro_de_la_linea():
    """Ni un `<a href="None">` ni un `{enlace}` a medio rellenar."""
    for lang in ("es", "en"):
        set_lang(lang)
        txt = _render(True, None)
        assert "None" not in txt and "{" not in txt and "<a" not in txt


def test_sin_confianza_el_aviso_NO_dice_que_el_historial_avala():
    """El encabezado falso que destapó esto: confianza 1/10 y «de confianza»."""
    for lang in ("es", "en"):
        set_lang(lang)
        txt = _render(False, None).lower()
        for mentira in ("de confianza", "historial", "trusted", "history"):
            assert mentira not in txt, f"[{lang}] sigue diciendo «{mentira}»"


def test_con_confianza_se_conserva_el_texto_de_siempre():
    set_lang("es")
    txt = _render(True, None)
    assert "confianza" in txt.lower() and "historial" in txt.lower()


# --- invariantes -------------------------------------------------------------

def test_los_dos_perdones_sin_historial_lo_declaran():
    """El perdón por forma y el veto del modelo mandan `avala_historial=False`.

    Se cuenta sobre el fuente porque el fallo es invisible: el aviso se manda
    igual, solo que mintiendo. Si aparece un quinto llamador, que se piense a qué
    variante pertenece.
    """
    fuente = Path("src/handlers.py").read_text(encoding="utf-8")
    llamadas = fuente.count("await _send_trust_notice(")
    assert llamadas == 4, f"hay {llamadas} llamadas; revisa la variante de la nueva"
    assert fuente.count("avala_historial=False") == 2


def test_las_claves_nuevas_estan_en_los_dos_idiomas():
    claves = {"hdl.tn.head_trusted", "hdl.tn.head_no_evidence",
              "hdl.tn.foot_trusted", "hdl.tn.foot_no_evidence", "hdl.enlace_al_msg"}
    for lang in ("es", "en"):
        d = json.loads(Path(f"src/locales/{lang}.json").read_text(encoding="utf-8"))
        assert claves <= set(d), f"faltan en {lang}: {claves - set(d)}"


# --- y ahora ejerciendo la función DE VERDAD ---------------------------------
#
# Los de arriba llaman a `t()` con las claves que `_send_trust_notice` DEBERÍA
# pasar. Si alguien le quita el `if avala_historial else` del cuerpo, o le cambia
# el nombre al kwarg, todos siguen en verde y el aviso miente igual: es la trampa
# que este repo tiene documentada («Tests que pasan en verde sin comprobar nada»).
# Estos invocan la función y leen el texto que se le manda a Telegram.

def _enviar(avala: bool, chat_id=-1001190184646, username="Windows11ESP", monkeypatch=None):
    capturado = {}

    async def _send_message(**kw):
        capturado.update(kw)
        return SimpleNamespace(message_id=1)

    monkeypatch.setattr(notify_prefs, "effective", lambda *a, **k: True)
    monkeypatch.setattr(handlers, "_trust_score_cached", lambda *a, **k: 1)
    context = SimpleNamespace(bot=SimpleNamespace(send_message=_send_message), bot_data={})
    cfg = SimpleNamespace(admin_notify_chat_id=14573395)
    msg = SimpleNamespace(
        message_id=60588, chat_id=chat_id, text="Mi PC no aparece en red de mi propia PC",
        caption=None, chat=SimpleNamespace(id=chat_id, username=username, title="W11"))
    user = SimpleNamespace(id=2089088627, first_name="Eduardo", username=None)
    asyncio.run(handlers._send_trust_notice(
        context, None, cfg, msg, user, rules=["first_msg_media"],
        reason="primer mensaje es foto", proposed_action="ban", trust=1,
        avala_historial=avala))
    return capturado


def test_la_funcion_mete_el_enlace_de_verdad(monkeypatch):
    env = _enviar(True, monkeypatch=monkeypatch)
    assert 'href="https://t.me/Windows11ESP/60588"' in env["text"]
    assert env["parse_mode"] == "HTML"
    assert env["disable_web_page_preview"] is True
    assert env["chat_id"] == 14573395
    assert env["reply_markup"] is not None


def test_la_funcion_no_dice_historial_cuando_no_lo_hay(monkeypatch):
    """El caso de Eduardo, entero y por el camino real."""
    env = _enviar(False, monkeypatch=monkeypatch)
    bajo = env["text"].lower()
    assert "historial" not in bajo and "de confianza" not in bajo
    assert "dejado pasar" in bajo


def test_la_funcion_conserva_el_texto_viejo_con_trust_alto(monkeypatch):
    env = _enviar(True, monkeypatch=monkeypatch)
    assert "historial" in env["text"].lower()


def test_en_un_grupo_basico_no_manda_ningun_enlace(monkeypatch):
    env = _enviar(True, chat_id=-4512345, username=None, monkeypatch=monkeypatch)
    # El único enlace es el de la persona (L79): al mensaje no hay.
    assert "t.me/" not in env["text"] and env["text"].count("<a ") == 1
    assert "None" not in env["text"] and "{" not in env["text"]


def test_sin_destino_de_avisos_no_se_manda_nada(monkeypatch):
    """La guarda de arriba, que hasta ahora no ejercía nadie."""
    monkeypatch.setattr(notify_prefs, "effective", lambda *a, **k: True)
    enviados = []

    async def _send_message(**kw):
        enviados.append(kw)

    context = SimpleNamespace(bot=SimpleNamespace(send_message=_send_message), bot_data={})
    msg = SimpleNamespace(message_id=1, chat_id=-100123, text="x", caption=None,
                          chat=SimpleNamespace(id=-100123, username=None, title="t"))
    asyncio.run(handlers._send_trust_notice(
        context, None, SimpleNamespace(admin_notify_chat_id=None), msg,
        SimpleNamespace(id=1, first_name="a", username=None),
        rules=["r"], reason="x", proposed_action="ban", trust=1))
    assert enviados == []


def test_el_aviso_silenciado_no_se_manda(monkeypatch):
    monkeypatch.setattr(notify_prefs, "effective", lambda *a, **k: False)
    enviados = []

    async def _send_message(**kw):
        enviados.append(kw)

    context = SimpleNamespace(bot=SimpleNamespace(send_message=_send_message), bot_data={})
    msg = SimpleNamespace(message_id=1, chat_id=-100123, text="x", caption=None,
                          chat=SimpleNamespace(id=-100123, username=None, title="t"))
    asyncio.run(handlers._send_trust_notice(
        context, None, SimpleNamespace(admin_notify_chat_id=1), msg,
        SimpleNamespace(id=1, first_name="a", username=None),
        rules=["r"], reason="x", proposed_action="ban", trust=1))
    assert enviados == []


# --- los otros tres avisos por privado ---------------------------------------
#
# Mismo hueco, pedido después: quien los recibe tenía que buscar el mensaje a mano.
# Comparten la clave `hdl.enlace_al_msg` en vez de tener cada uno la suya, que es
# como acaba una desactualizada.

def test_los_cinco_avisos_por_privado_admiten_enlace():
    for lang in ("es", "en"):
        d = json.loads(Path(f"src/locales/{lang}.json").read_text(encoding="utf-8"))
        for clave in ("hdl.trust_notice_dm", "hdl.ocr_review_dm",
                      "hdl.review_dm", "report.admin_dm",
                      # el mismo aviso de confianza, ya resuelto por su autor
                      "hdl.tn_corregido"):
            assert "{enlace}" in d[clave], f"[{lang}] {clave} sin hueco de enlace"


def test_los_cinco_lo_rellenan_desde_el_codigo():
    """Un `{enlace}` en la plantilla que nadie rellena revienta el aviso entero
    con un KeyError, y el admin se queda sin enterarse de nada."""
    fuentes = (Path("src/handlers.py").read_text(encoding="utf-8")
               + Path("src/admin_report.py").read_text(encoding="utf-8"))
    assert fuentes.count('enlace=t("hdl.enlace_al_msg"') == 5


def test_el_reporte_de_admin_enlaza_al_mensaje_REPORTADO():
    """No al del reportante: la copia que se manda llega sin el hilo alrededor,
    y lo que hace falta mirar es el contexto donde se escribió."""
    fuente = Path("src/admin_report.py").read_text(encoding="utf-8")
    assert "enlaces.al_mensaje(msg.chat, reported_msg_id)" in fuente


def test_enlaces_al_mensaje_acepta_un_id_distinto_del_de_su_msg():
    from src import enlaces
    chat = SimpleNamespace(id=-1001190184646, username=None)
    assert enlaces.al_mensaje(chat, 999) == "https://t.me/c/1190184646/999"
    assert enlaces.al_mensaje(chat, None) is None


def test_el_helper_de_handlers_sigue_delegando():
    """`handlers._enlace_al_mensaje` es la puerta que usan los avisos de ahí."""
    assert handlers._enlace_al_mensaje(_msg(username="W11ESP")) == "https://t.me/W11ESP/60588"
    assert handlers._enlace_al_mensaje(_msg(), message_id=7) == "https://t.me/c/1190184646/7"


# --- el porqué de la confianza (1-oct-2026) -----------------------------------

def test_la_confianza_explica_de_donde_sale(tmp_path):
    """«🟢 9/10» a secas no explicaba nada: era una cuenta desde 2018 con 70
    mensajes, casi seguro robada. El aviso enseña los datos, no solo el número."""
    import time as _t
    from src.db import DB
    db = DB(str(tmp_path / "t.db"))
    with db._cur() as c:
        c.execute("INSERT INTO seen_users (chat_id, user_id, first_seen_ts, msg_count) "
                  "VALUES (?, ?, ?, ?)", (-100, 7, _t.mktime((2018, 12, 13, 17, 30, 0, 0, 0, -1)), 70))
    txt = handlers._porque_confianza(db, -100, 7)
    assert "13/12/2018" in txt and "70" in txt
    assert handlers._porque_confianza(db, -100, 999) == ""      # sin datos, nada


def test_los_dos_avisos_con_confianza_la_explican():
    fuente = Path("src/handlers.py").read_text(encoding="utf-8")
    assert fuente.count("_trust.render_trust(trust) + _porque_confianza(") == 2
