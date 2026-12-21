"""Los avisos dicen qué mensaje era, no «primer mensaje» de cualquiera de los tres (L80).

Caso real (21-dic-2026, Windows 10): «Agustín» entró el 16-dic y el 21 escribió a las
17:47 una pregunta normal sobre el soporte de Windows 10. A los 10 s mandó un sticker.
`first_msg_media` mira los `FIRST_MSG_WINDOW` (3) primeros mensajes, saltó con 90 y el
perdón de L64 lo dejó en un aviso: «primer mensaje es sticker … un adjunto en su primer
mensaje». Era el segundo. El admin decidió que se siga avisando, con el número real.

Medido en todo `moderation_log`: de las reglas que dicen «primer mensaje», 55 acciones
cayeron sobre un mensaje que no era el primero (jfm_fast 22, first_msg_media 15,
external_mention_or_link 12, commercial_ad 2, forward_first_msg 2, jfm_too_fast 1,
investment_scam 1).
"""
from __future__ import annotations

import ast
import asyncio
import json
import re
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from src import handlers, i18n, orden, rule_explain
from src.detectors import emoji_only, external_reply, jfm_delta, unicode_script
from src.detectors import first_msg_media as media_det
from src.detectors import forward_first_msg as fwd_det

RAIZ = Path(__file__).resolve().parent.parent
PRIMER = re.compile(r"primer mensaje|first message(?!s)", re.I)


def _msg(**kw):
    base = dict(photo=None, video=None, animation=None, sticker=None, document=None,
                video_note=None, caption=None, text=None, entities=None,
                caption_entities=None, forward_origin=None, reply_markup=None, via_bot=None)
    base.update(kw)
    return NS(**base)


# ------------------------------------------------------------------ el caso

def test_el_sticker_de_agustin_es_su_segundo_mensaje(monkeypatch):
    """Del detector al aviso: el motivo, el perdón y la explicación dicen «segundo»."""
    msg = _msg(sticker=NS(set_name="pepe", emoji="☕", is_animated=False))
    hit = media_det.check(msg, is_first_msg=True, is_suspicious=False,
                          suspicious_reasons=[], n_mensaje=2)
    assert hit.score == 90 and hit.payload["n_mensaje"] == 2
    assert hit.reason.startswith("segundo mensaje es sticker")

    async def _sin_imagen(*a, **kw):
        return []
    monkeypatch.setattr(handlers, "_hits_de_la_imagen", _sin_imagen)
    motivo = asyncio.run(handlers._perdon_por_contenido_limpio(
        None, None, NS(), msg, msg, NS(id=8861657340), [hit]))
    assert motivo == ("Sin castigo: lo único que hay es un adjunto en su segundo mensaje "
                      "y el perfil no es sospechoso")      # se sigue avisando (admin, 21-dic)

    explicacion = rule_explain.explain("first_msg_media", {"first_msg_media": hit.payload})
    assert explicacion == "Su segundo mensaje fue un adjunto (foto, vídeo, sticker…)."
    for texto in (hit.reason, motivo, explicacion):
        assert not PRIMER.search(texto), texto


def test_el_primer_mensaje_sigue_diciendo_primero():
    hit = media_det.check(_msg(photo=[object()]), is_first_msg=True, is_suspicious=True,
                          suspicious_reasons=["cuenta reciente"], n_mensaje=1)
    assert hit.reason.startswith("primer mensaje es foto")
    assert rule_explain.explain("first_msg_media", {"first_msg_media": hit.payload}) == (
        "Su primer mensaje fue un adjunto (foto, vídeo, sticker…), con un perfil sospechoso.")


def test_sin_payload_la_explicacion_de_siempre():
    """Las filas viejas de `moderation_log` no traen el número: no se inventa."""
    assert rule_explain.explain("first_msg_media") == i18n.t("rule.first_msg_media")
    assert "{" not in rule_explain.explain("external_mention_or_link")


# ------------------------------------------------------------- el ordinal

@pytest.mark.parametrize("n, es, en", [
    (1, "primer mensaje", "first message"),
    (2, "segundo mensaje", "second message"),
    (3, "tercer mensaje", "third message"),
    (4, "mensaje n.º 4", "message #4"),
    (None, "primer mensaje", "first message"),
    (0, "primer mensaje", "first message"),
    (True, "primer mensaje", "first message"),        # un bool no es un número de mensaje
])
def test_cual_mensaje(n, es, en):
    assert orden.cual_mensaje(n, "es") == es
    assert orden.cual_mensaje(n, "en") == en


# ------------------------------------------------- la clase: los demás detectores

def test_reenvio_en_el_tercero():
    canal = NS(type="channel", username="spamchan", title="Spam")
    msg = NS(forward_from_chat=canal, forward_from=None, forward_sender_name=None, forward_origin=None)
    hit = fwd_det.check(msg, is_first_msg=True, n_mensaje=3)
    assert "tercer mensaje" in hit.reason and not PRIMER.search(hit.reason)
    assert rule_explain.explain("forward_first_msg", {"forward_first_msg": hit.payload}) == (
        "Su tercer mensaje fue un reenvío de un canal o bot (patrón de spam).")


def test_solo_emojis_en_el_segundo():
    hit = emoji_only.check(NS(text="🔥🔥🔥🔥🔥", caption=None), is_first_msg=True, n_mensaje=2)
    assert "segundo mensaje" in hit.reason and not PRIMER.search(hit.reason)
    assert "segundo mensaje" in rule_explain.explain(
        "emoji_only_first_msg", {"emoji_only_first_msg": hit.payload})


def test_alfabeto_dice_cual_y_el_tardio_no_dice_ninguno():
    texto = "Привет всем друзья мои дорогие"
    hit = unicode_script.check(texto, True, ["latin"], 0.5, n_mensaje=2)
    assert "segundo mensaje" in hit.reason
    assert "segundo mensaje" in rule_explain.explain(
        "non_allowed_script", {"non_allowed_script": hit.payload})
    tarde = unicode_script.check(texto, False, ["latin"], 0.5, n_mensaje=57)
    assert "n_mensaje" not in tarde.payload
    exp = rule_explain.explain("non_allowed_script", {"non_allowed_script": tarde.payload})
    assert exp and not PRIMER.search(exp) and "57" not in exp


def test_cita_de_canal_en_el_segundo():
    canal = NS(type="channel", username="senales", title="Señales", id=-100123)
    msg = NS(external_reply=NS(chat=canal))
    hit = external_reply.check(msg, is_first_msg=True, n_mensaje=2)
    assert hit.reason.endswith("en segundo mensaje")
    tarde = external_reply.check(msg, is_first_msg=False, n_mensaje=9)
    assert not PRIMER.search(rule_explain.explain(
        "external_quote_channel", {"external_quote_channel": tarde.payload}))


def test_la_prisa_no_dice_primer_mensaje():
    """Desde L69 la prisa se mide sobre ESTE mensaje, que puede ser el 2.º o el 3.º."""
    hit = jfm_delta.check(is_first_msg=True, delta_seconds=21)
    assert hit and "21" in hit.reason and not PRIMER.search(hit.reason)


# ------------------------------------------------------------------ meta-tests

# Los únicos textos de motivo o de explicación que pueden decir «primer mensaje»:
# `reason.jfm_cron` (solo se mira en el primero, L69) y las explicaciones de siempre,
# que se usan sin payload y tienen su variante `.n` con el número.
PUEDEN_DECIR_PRIMERO = {
    "reason.jfm_cron",
    "rule.first_msg_media", "rule.first_msg_media.normal",
    "rule.forward_first_msg", "rule.emoji_only_first_msg",
}


@pytest.mark.parametrize("lang", ["es", "en"])
def test_ningun_motivo_dice_primer_mensaje_a_ciegas(lang):
    textos = json.loads((RAIZ / "src" / "locales" / f"{lang}.json").read_text(encoding="utf-8"))
    malos = [k for k, v in textos.items()
             if k.split(".")[0] in ("reason", "rule", "hdl") and PRIMER.search(v)
             and k not in PUEDEN_DECIR_PRIMERO]
    assert not malos, f"dicen «primer mensaje» sin saber cuál es: {malos}"
    for k in PUEDEN_DECIR_PRIMERO - {"reason.jfm_cron"}:
        assert "{cual}" in textos[f"{k}.n"], k


def _detectores_con_ordinal() -> set[str]:
    return {p.stem for p in (RAIZ / "src" / "detectors").glob("*.py")
            if "cual_mensaje" in p.read_text(encoding="utf-8")}


def test_toda_llamada_en_los_primeros_mensajes_pasa_cual_es():
    """Un detector que escribe el ordinal y no lo recibe vuelve a decir «primer mensaje»."""
    arbol = ast.parse((RAIZ / "src" / "handlers.py").read_text(encoding="utf-8"))
    alias = {a.asname or a.name: a.name for n in ast.walk(arbol)
             if isinstance(n, ast.ImportFrom) and n.module == "detectors" for a in n.names}
    con_ordinal = _detectores_con_ordinal()
    assert {"first_msg_media", "forward_first_msg", "commercial_ad", "investment_scam",
            "emoji_only", "premium_new_link", "story_share", "unicode_script",
            "external_reply"} <= con_ordinal
    revisadas = 0
    for fn in ast.walk(arbol):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if fn.name not in ("on_message", "_juzgar_texto_de_imagen"):
            continue
        for n in ast.walk(fn):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                    and n.func.attr == "check" and isinstance(n.func.value, ast.Name)
                    and alias.get(n.func.value.id) in con_ordinal | {"external_mention"}):
                kws = {k.arg for k in n.keywords}
                assert kws & {"n_mensaje", "msg_count"}, (
                    f"{fn.name}:{n.lineno} {n.func.value.id}.check sin n_mensaje")
                revisadas += 1
    assert revisadas >= 12
