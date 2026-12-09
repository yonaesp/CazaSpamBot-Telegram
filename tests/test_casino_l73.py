"""El casino en una foto, otra vez: expulsión en vez de ban, y una lectura perdida (L73).

Caso real (8 y 9-dic-2026). El mismo timo de L68 llegó dos veces más: la foto de una
pantalla con el perfil falso de un famoso y su post fijado («lanzo mi casino de
criptomonedas; regalo $3,200; código promocional…; el post se borra en una hora»).

- El 9-dic el OCR la leyó (908 caracteres, enderezada) y saltó el ancla del bono:
  60 + 10 = 70, **expulsión**. La cuenta podía volver a entrar. Y el aviso decía
  «publicó el testimonio típico de una estafa de inversión», que no estaba en la foto.
- El 8-dic, la misma foto en otro grupo: Tesseract agotó sus 8 s dos veces con la
  máquina saturada, la lectura dio vacío y el bot lo tomó por «sin texto». Estuvo
  2 h 30 min, hasta que la baneó otro admin a mano.

Medido con la misma imagen y un solo núcleo: 10,1 s con los 4 hilos de Tesseract y
1,1 s con uno; con tres procesos compitiendo, más de 60 s frente a 12 s.
"""
from __future__ import annotations

import ast
import asyncio
import subprocess
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from src import handlers, ocr, rule_explain
from src.db import DB
from src.detectors import investment_scam as inv

# Lo que leyó el OCR el 9-dic, con la imagen enderezada (recortado por delante).
LEIDO = (
    "MrBeast 0 E @MrBeast Beast Games Strong Vs Smart Is Out Now! © Media Personality © "
    "Follow me for a cookie @ linktr.ee/beastgames & Joined April 2014 > 2,255 Following "
    "Z337MFoliowers 6 Subscriptions ary Followed by Kai Cenat, adin, and Dream Posts Replies "
    "Subs Highlights Media A Pinned © MrBeast Y) E @MrSeast - 47 minutes ago O. lam pleased to "
    "announce the launch of my own cryptocurrency casino. To celebrate, | am giving away $3,200 "
    "to everyone who registers, and you can withdraw the bonus immediately. How to claim your "
    "reward: 1. Go to buovex.com 2. Enter the special promo code: FORTUNE 3. Receive your "
    "$3,200 bonus - play or withdraw. This post will be deleted one hour after publication, so "
    "only the fastest will get the bonus. Don't miss your chance!6% O 12K Y 5.3K O 24K ht 12M LE"
)
# El timo sin la captura ni la prisa: solo el ancla.
SOLO_BONO = ("Nuevo casino online: regístrate con el código promocional VIP y recibe "
             "un bono de 500€ que puedes retirar al instante")
# La captura de un perfil de verdad, con prisa y todo, pero sin bono.
PERFIL_NORMAL = (
    "Linus Tech Tips @LinusTech Joined May 2009 1,024 Following 2.1M Followers Posts Replies "
    "Highlights Media Pinned New video is out now, this post will be deleted tomorrow. "
    "Don't miss your chance to watch it")


def _check(texto: str, primero: bool = True):
    return inv.check(NS(text=texto, caption=None), is_first_msg=primero)


# ------------------------------------------------------------------ la puntuación

def test_el_caso_real_llega_a_ban():
    hit = _check(LEIDO)
    assert hit.rule == "investment_scam"
    assert hit.payload["casino_bonus"] and hit.payload["urgency"] and hit.payload["social_profile"]
    assert hit.score == 130          # 60 del bono + 30 + 30 + 10 del primer mensaje


def test_el_bono_solo_sigue_en_expulsion():
    hit = _check(SOLO_BONO)
    assert hit.score == 70
    assert not hit.payload["urgency"] and not hit.payload["social_profile"]


def test_con_una_de_las_dos_ya_es_ban_en_el_primer_mensaje():
    assert _check(SOLO_BONO + ". Solo los más rápidos se lo llevan").score == 100


def test_la_captura_y_la_prisa_sin_bono_no_son_nada():
    """Sueltas son una captura cualquiera y una frase de tienda."""
    assert not _check(PERFIL_NORMAL)
    assert not _check("Oferta por tiempo limitado en portátiles, no pierdas la oportunidad: "
                      "los primeros 50 usuarios se llevan un ratón de regalo")


def test_la_prisa_no_cuenta_como_señal_para_pasar_la_criba():
    """Una sola señal floja más la prisa sigue siendo una sola señal."""
    assert not _check("Passive income for everyone with this method, do not wait. "
                      "Don't miss your chance, limited time only")


@pytest.mark.parametrize("texto,es", [
    (LEIDO, True),
    ("Posts Replies subs Highlights Media A Pinned on @mrBeast- 47 minutes ago", True),
    ("Tengo 300 seguidores en el canal y subo vídeos de domótica", False),
    ("Joined the group yesterday, pinned the rules, thanks", False),
    ("", False),
])
def test_la_captura_pide_tres_rasgos_de_la_pantalla(texto, es):
    assert inv._captura_de_perfil(texto) is es


# ------------------------------------------------------------------ Tesseract con un hilo

def _tesseract_falso(monkeypatch, texto="hola", rc=0, tarda=False):
    visto = {}

    def run(orden, **kw):
        visto.update(kw, orden=orden)
        if tarda:
            raise subprocess.TimeoutExpired(orden, kw["timeout"])
        if rc == 0:
            Path(orden[2] + ".txt").write_text(texto, encoding="utf-8")
        return NS(returncode=rc, stderr=b"Error opening data file spa.traineddata")
    monkeypatch.setattr(ocr.subprocess, "run", run)
    monkeypatch.setattr(ocr, "idiomas", lambda: "spa+eng")
    return visto


def test_tesseract_va_con_un_hilo(monkeypatch):
    """Con 4, y la CPU disputada, tarda nueve veces más y no acaba."""
    monkeypatch.delenv("OMP_THREAD_LIMIT", raising=False)
    visto = _tesseract_falso(monkeypatch, "INSTALACIÓN DE SOFTWARE")
    assert ocr._leer_sincrono(b"img") == "INSTALACIÓN DE SOFTWARE"
    assert visto["env"]["OMP_THREAD_LIMIT"] == "1"
    assert visto["timeout"] == ocr.TIMEOUT_S


def test_el_entorno_puede_cambiar_los_hilos(monkeypatch):
    monkeypatch.setenv("OMP_THREAD_LIMIT", "2")
    visto = _tesseract_falso(monkeypatch)
    ocr._leer_sincrono(b"img", 60.0)
    assert visto["env"]["OMP_THREAD_LIMIT"] == "2"
    assert visto["timeout"] == 60.0


def test_no_acabar_a_tiempo_no_es_no_tener_texto(monkeypatch):
    _tesseract_falso(monkeypatch, tarda=True)
    monkeypatch.setattr(ocr, "_disponible", True)
    with pytest.raises(ocr.Agotada):
        ocr._leer_sincrono(b"img")
    assert asyncio.run(ocr.leer_con_estado(b"img")) == ("", True)
    assert asyncio.run(ocr.leer(b"img")) == ""          # `leer` sigue sin lanzar nunca


def test_el_tope_del_bucle_tambien_cuenta_como_agotada(monkeypatch):
    import time as _t
    monkeypatch.setattr(ocr, "_disponible", True)
    monkeypatch.setattr(ocr, "TIMEOUT_S", 0.05)
    monkeypatch.setattr(ocr, "_leer_sincrono", lambda d: (_t.sleep(4), "x" * 40)[1])  # noqa: ASYNC251 — corre en el hilo del OCR
    assert asyncio.run(ocr.leer_con_estado(b"img")) == ("", True)


def test_una_imagen_sin_letras_no_esta_agotada(monkeypatch):
    _tesseract_falso(monkeypatch, texto="")
    monkeypatch.setattr(ocr, "_disponible", True)
    assert asyncio.run(ocr.leer_con_estado(b"img")) == ("", False)


def test_si_tesseract_falla_lo_dice_en_el_log(monkeypatch, caplog):
    """Un idioma que falta tumbaba la lectura con una línea INFO que nadie leía."""
    _tesseract_falso(monkeypatch, rc=1)
    monkeypatch.setattr(ocr, "_disponible", True)
    with caplog.at_level("WARNING", logger="src.ocr"):
        assert asyncio.run(ocr.leer_con_estado(b"img")) == ("", False)
    assert "spa.traineddata" in caplog.text


def test_nadie_llama_a_leer_a_secas():
    """`ocr.leer` no distingue «sin texto» de «no dio tiempo»: fuera de `ocr.py` se usa
    `leer_con_estado`, para que nadie apunte como leída una imagen que no leyó."""
    for ruta in Path("src").rglob("*.py"):
        if ruta.name == "ocr.py":
            continue
        for nodo in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"))):
            if (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute)
                    and nodo.func.attr == "leer" and isinstance(nodo.func.value, ast.Name)
                    and nodo.func.value.id == "ocr"):
                raise AssertionError(f"{ruta}:{nodo.lineno} llama a ocr.leer()")


# ------------------------------------------------------------------ el reintento

class _Bot:
    async def get_file(self, file_id):
        async def bajar():
            return bytearray(b"img")
        return NS(download_as_bytearray=bajar)


class _Escena:
    """Un primer mensaje con foto, con el OCR, la base y los avisos de mentira."""

    def __init__(self, monkeypatch, lecturas, *, trust=0, baneado=False, ya_actuado=False,
                 suave=False):
        self.lecturas = list(lecturas)      # lo que da cada llamada: (texto, agotada)
        self.llamadas: list[tuple] = []     # (preparar, tope)
        self.tareas: list = []
        self.acciones: list = []
        self.avisos: list = []
        self.db = NS(user_trust_score=lambda c, u: trust, is_banned=lambda u: baneado,
                     hubo_accion_en=lambda c, m: ya_actuado)
        self.cfg = NS(url_blocklist=[], ban_score=100, kick_score=70, mute_score=40,
                      first_msg_attack_action="ban", soft_ban=suave, llm_veto=False)
        self.msg = NS(photo=[NS(file_id="f", file_size=100)], document=None, chat_id=-100,
                      message_id=7, chat=NS(id=-100, title="W10"))
        self.user = NS(id=5, username=None, first_name="x")
        self.context = NS(bot=_Bot(), bot_data={},
                          application=NS(create_task=lambda c, **k: self.tareas.append(c)))

        async def leer(datos, *, preparar=False, tope=None):
            self.llamadas.append((preparar, tope))
            return self.lecturas.pop(0)

        async def aplicar(context, db, cfg, **kw):
            self.acciones.append(kw)

        async def avisar(context, db, cfg, msg, user, texto, puntos, motivo, sin_leer=False):
            self.avisos.append((texto, puntos, motivo, sin_leer))
        monkeypatch.setattr(ocr, "_disponible", True)
        monkeypatch.setattr(ocr, "leer_con_estado", leer)
        monkeypatch.setattr(handlers, "_ocr_activo", lambda db, chat: True)
        monkeypatch.setattr(handlers, "_chat_money_guard", lambda db, chat: "normal")
        monkeypatch.setattr(handlers.destinos, "fichados", lambda db: set())
        monkeypatch.setattr(handlers, "_apply_action", aplicar)
        monkeypatch.setattr(handlers, "_avisar_imagen_dudosa", avisar)
        handlers._IMAGENES_LEIDAS.clear()

    def en_la_ruta(self):
        return asyncio.run(handlers._hits_de_la_imagen(
            self.context, self.db, self.cfg, self.msg, self.user, avisar=False))

    def reintento(self):
        asyncio.run(handlers._reintentar_imagen_aparte(
            self.context, self.db, self.cfg, self.msg, self.user, b"img"))


def test_si_no_da_tiempo_no_se_lee_dos_veces_y_se_reintenta_aparte(monkeypatch):
    e = _Escena(monkeypatch, [("", True)])
    assert e.en_la_ruta() == []
    assert e.llamadas == [(False, None)]        # la enderezada no gasta otro tope
    assert len(e.tareas) == 1
    e.tareas[0].close()
    # El perdón de este mismo mensaje no la relee ni lanza otro reintento.
    assert e.en_la_ruta() == []
    assert len(e.tareas) == 1 and len(e.llamadas) == 1


def test_leida_a_tiempo_no_hay_reintento_y_dice_que_salio_de_la_imagen(monkeypatch):
    e = _Escena(monkeypatch, [("", False), (LEIDO, False)])
    reales = [h for h in e.en_la_ruta() if h]
    assert [h.rule for h in reales] == ["investment_scam"] and not e.tareas
    assert reales[0].payload["de_imagen"] is True
    assert reales[0].payload["texto_imagen"] == LEIDO[:600]
    assert reales[0].payload["casino_bonus"] is True     # lo del detector no se pierde


def test_el_reintento_lee_sin_prisa_y_banea(monkeypatch):
    e = _Escena(monkeypatch, [("", False), (LEIDO, False)])
    e.reintento()
    assert e.llamadas == [(False, ocr.TIMEOUT_REINTENTO_S), (True, ocr.TIMEOUT_REINTENTO_S)]
    assert len(e.acciones) == 1 and not e.avisos
    d = e.acciones[0]["decision"]
    assert (d.action, d.score, d.rule) == ("ban", 130, "investment_scam")
    assert e.acciones[0]["message_id"] == 7 and e.acciones[0]["user_id"] == 5


def test_con_algo_de_confianza_el_reintento_pregunta_en_vez_de_actuar(monkeypatch):
    e = _Escena(monkeypatch, [(LEIDO, False)], trust=55)
    e.reintento()
    assert not e.acciones and len(e.avisos) == 1
    assert e.avisos[0][0] == LEIDO and e.avisos[0][1] == 130 and e.avisos[0][3] is False


def test_en_modo_suave_el_reintento_tampoco_actua_solo(monkeypatch):
    e = _Escena(monkeypatch, [(LEIDO, False)], suave=True)
    e.reintento()
    assert not e.acciones and len(e.avisos) == 1


@pytest.mark.parametrize("estado", [{"baneado": True}, {"ya_actuado": True}])
def test_si_ya_cayo_mientras_tanto_el_reintento_no_hace_nada(monkeypatch, estado):
    e = _Escena(monkeypatch, [(LEIDO, False)], **estado)
    e.reintento()
    assert not e.acciones and not e.avisos


def test_leida_y_limpia_el_reintento_calla(monkeypatch):
    e = _Escena(monkeypatch, [("Foto de mi escritorio con dos monitores y un teclado", False),
                              ("", False)])
    e.reintento()
    assert not e.acciones and not e.avisos


def test_si_tampoco_se_puede_leer_despues_lo_dice(monkeypatch, caplog):
    """No poder leer no puede quedarse mudo."""
    e = _Escena(monkeypatch, [("", True)])
    with caplog.at_level("WARNING", logger="src.handlers"):
        e.reintento()
    assert not e.acciones
    assert len(e.avisos) == 1 and e.avisos[0][3] is True      # «no he podido leerla»
    assert "SIN LEER" in caplog.text


def test_de_un_veterano_no_se_avisa_pero_queda_en_el_log(monkeypatch, caplog):
    e = _Escena(monkeypatch, [("", True)], trust=80)
    with caplog.at_level("WARNING", logger="src.handlers"):
        e.reintento()
    assert not e.avisos and "SIN LEER" in caplog.text


def test_un_fallo_en_el_reintento_no_se_propaga(monkeypatch):
    e = _Escena(monkeypatch, [])                # sin lecturas: `pop` revienta
    e.reintento()
    assert not e.acciones and not e.avisos


def test_hubo_accion_en(tmp_path):
    db = DB(str(tmp_path / "a.db"))
    assert db.hubo_accion_en(-100, 7) is False
    db.log_action(chat_id=-100, user_id=5, username=None, message_id=7, rule="jfm_fast",
                  action="noop_solo_forma", score=30, mode="active", payload={})
    assert db.hubo_accion_en(-100, 7) is False       # un «no se castiga» no cuenta
    db.log_action(chat_id=-100, user_id=5, username=None, message_id=7, rule="investment_scam",
                  action="kick", score=70, mode="active", payload={})
    assert db.hubo_accion_en(-100, 7) is True
    assert db.hubo_accion_en(-100, 8) is False


# ------------------------------------------------------------------ el motivo del aviso

def test_el_aviso_del_casino_no_habla_de_un_testimonio():
    datos = dict(_check(LEIDO).payload, de_imagen=True)
    motivo = rule_explain.explain("investment_scam", {"investment_scam": datos})
    assert "bono" in motivo and "código promocional" in motivo
    assert "testimonio" not in motivo
    assert motivo.endswith("El texto estaba dentro de la imagen.")


def test_el_sorteo_y_el_testimonio_tienen_cada_uno_su_frase():
    generica = rule_explain.explain("investment_scam")
    assert "testimonio" in generica
    sorteo = rule_explain.explain("investment_scam", {"investment_scam": {"crypto_giveaway": True}})
    assert "sorteo" in sorteo and sorteo != generica
    for datos in ({"multiplier": 12.7, "casino_bonus": False}, {"skeptic_flip": True}, {}, None):
        assert rule_explain.explain("investment_scam", {"investment_scam": datos}) == generica


def test_en_una_combinacion_cada_regla_conserva_su_frase():
    motivo = rule_explain.explain(
        "jfm_fast+investment_scam",
        {"investment_scam": {"casino_bonus": True, "de_imagen": True}, "trust": 10})
    assert rule_explain.explain("jfm_fast") in motivo and "bono" in motivo
    assert motivo.count("dentro de la imagen") == 1
    # Sin payload, o con uno raro, todo sigue como antes.
    assert rule_explain.explain("jfm_fast+investment_scam", "x") == \
        rule_explain.explain("jfm_fast+investment_scam")


def test_los_avisos_de_accion_pasan_el_payload_a_la_explicacion():
    """Sin él, `explain` no puede saber qué timo fue ni que salió de una imagen."""
    arbol = ast.parse(Path("src/handlers.py").read_text(encoding="utf-8"))
    llamadas = [n for n in ast.walk(arbol) if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute) and n.func.attr == "explain"
                and isinstance(n.func.value, ast.Name) and n.func.value.id == "rule_explain"
                and ast.unparse(n.args[0]) == "decision.rule"]
    assert len(llamadas) == 2
    assert all(len(n.args) == 2 and ast.unparse(n.args[1]) == "decision.payload"
               for n in llamadas)
