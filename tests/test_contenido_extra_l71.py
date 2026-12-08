"""Encuestas, listas de tareas, lugares y vista previa: lo que va fuera de `text` y `caption` (L71)."""
import datetime as dt
from pathlib import Path

import pytest
from telegram import Message, MessageEntity

from src import contenido_extra
from src.detectors import commercial_ad, external_mention, investment_scam, offplatform_contact
from src.detectors import tg_deeplink, trozo_entidad, unicode_script, url_blocklist

LATINO = ["LATIN"]


def _msg(**campos) -> Message:
    return Message.de_json({
        "message_id": 7, "date": int(dt.datetime.now().timestamp()),
        "chat": {"id": -1001, "type": "supergroup", "title": "g"},
        "from": {"id": 5, "is_bot": False, "first_name": "Ana"}, **campos}, None)


def _encuesta(pregunta, *opciones, **mas):
    return _msg(poll={
        "id": "1", "question": pregunta, "total_voter_count": 0, "is_closed": False, "is_anonymous": True,
        "type": "regular", "allows_multiple_answers": False, "allows_revoting": False, "members_only": False,
        "options": [{"text": o, "voter_count": 0, "persistent_id": str(i)} for i, o in enumerate(opciones)],
        **mas})


def _lista(titulo, *tareas):
    return _msg(checklist={"title": titulo, "tasks": [{"id": i, "text": x} for i, x in enumerate(tareas, 1)]})


def _lugar(titulo, direccion, **mas):
    return _msg(venue={"location": {"latitude": 1.0, "longitude": 1.0}, "title": titulo, "address": direccion, **mas})


def _enlaces(m):
    return [trozo_entidad(m.text or m.caption, e.offset, e.length) if e.type != "text_link" else e.url
            for e in (*(m.entities or ()), *(m.caption_entities or ())) if e.type in ("url", "text_link", "mention")]


def _hits(m):
    """Los detectores de contenido, como en el primer mensaje."""
    return [h for h in (
        unicode_script.check(m.text or m.caption, is_first_msgs=True, allowed_scripts=LATINO, threshold=0.3),
        external_mention.check(m, chat_id=-1001, is_first_msg=True, detect_user_mentions=True, detect_tg_links=True,
                               is_user_in_chat=lambda *a: False, resolve_username=lambda u: None),
        url_blocklist.check(m, ["bit.ly", "wa.me"], is_first_msg=True),
        tg_deeplink.check(m, is_first_msg=True),
        commercial_ad.check(m, is_first_msg=True),
        investment_scam.check(m, is_first_msg=True),
        offplatform_contact.check(m, is_first_msg=True)) if h]


def test_la_encuesta_se_lee_entera_y_el_resto_del_mensaje_es_el_real():
    real = _encuesta("¿Cuál?", "Una", "Otra", explanation="Porque sí")
    m, de_formulario = contenido_extra.completar(real)
    assert de_formulario and m.caption == "¿Cuál?\nUna\nOtra\nPorque sí"
    assert (m.message_id, m.chat_id, m.from_user.id, m.poll) == (7, -1001, 5, real.poll)


def test_un_enlace_sin_marcar_en_la_pregunta_cuenta_aunque_lleve_emojis_delante():
    """Telegram no marca los enlaces de la pregunta, y las posiciones van en UTF-16."""
    m, _ = contenido_extra.completar(_encuesta("🔥🔥 Packs gratis t.me/+AbCdEf123", "👉 Sí", "@grupo_packs"))
    assert _enlaces(m) == ["t.me/+AbCdEf123", "@grupo_packs"]
    assert "external_mention_or_link" in {h.rule for h in _hits(m)}


def test_las_entidades_de_la_explicacion_se_desplazan_y_no_se_duplican():
    expl = "😀 mira https://bit.ly/x1 o aquí"
    m, _ = contenido_extra.completar(_encuesta(
        "¿🧩 Cuánto?", "1", "2", explanation=expl, explanation_entities=[
            {"type": "url", "offset": 8, "length": 17},
            {"type": "text_link", "offset": 28, "length": 4, "url": "https://t.me/+zzz"}]))
    assert sorted(_enlaces(m)) == ["https://bit.ly/x1", "https://t.me/+zzz"]
    oculto = next(e for e in m.caption_entities if e.type == "text_link")
    assert trozo_entidad(m.caption, oculto.offset, oculto.length) == "aquí"
    assert "url_blocklist" in {h.rule for h in _hits(m)}


def test_lista_de_tareas_y_lugar_inventado_se_leen():
    m, de_formulario = contenido_extra.completar(_lista("Gana dinero", "Entra en t.me/+AbCdEf123", "Cobra"))
    assert de_formulario and _enlaces(m) == ["t.me/+AbCdEf123"]
    m, _ = contenido_extra.completar(_lugar("赚钱项目日结", "联系我们加入群组"))
    assert "non_allowed_script" in {h.rule for h in _hits(m)}


def test_un_sitio_del_mapa_no_se_juzga_por_el_alfabeto_de_su_pais():
    real = _lugar("東京タワー", "東京都港区芝公園", google_place_id="abc")
    assert contenido_extra.completar(real) == (real, False)
    # El id lo puede poner cualquiera: con un enlace dentro se lee igual.
    m, de_formulario = contenido_extra.completar(_lugar("Packs", "t.me/+AbCdEf123", foursquare_id="abc"))
    assert de_formulario and _enlaces(m) == ["t.me/+AbCdEf123"]


@pytest.mark.parametrize("real", [
    _encuesta("¿Qué versión de Windows usáis?", "Windows 10", "Windows 11", "Linux"),
    _encuesta("¿Cuánto pagáis de luz al mes?", "Menos de 50€", "Entre 50€ y 100€", "Más de 100€"),
    _encuesta("¿Cuánto os costó el portátil?", "300€", "500€", "1000€", "Más de 1500€"),
    _encuesta("¿Merece la pena pagar la licencia?", "Sí", "No", "Solo en el trabajo"),
    _encuesta("👍 o 👎", "👍👍👍", "👎👎👎"),
    _encuesta("@admin ¿cambiamos las reglas?", "Sí", "No"),
    _encuesta("¿Edge y/o Chrome?", "Edge", "Chrome", "Los dos"),
    _lista("Migrar a Windows 11", "Copia de seguridad", "Comprobar TPM 2.0", "Instalar los drivers"),
    _lugar("Bar Manolo", "Calle Mayor 5, Alicante"),
])
def test_lo_que_publica_una_persona_normal_no_dispara_nada(real):
    m, _ = contenido_extra.completar(real)
    assert _hits(m) == []


def test_la_vista_previa_de_algo_no_escrito_es_un_enlace_mas():
    real = _msg(text="😀 mirad esto", link_preview_options={"url": "https://t.me/+AbCdEf123"})
    m, de_formulario = contenido_extra.completar(real)
    assert not de_formulario and m.text == real.text and _enlaces(m) == ["https://t.me/+AbCdEf123"]
    assert "external_mention_or_link" in {h.rule for h in _hits(m)}
    assert isinstance(m.entities, tuple) and isinstance(m.caption_entities, tuple)
    foto, _ = contenido_extra.completar(_msg(caption="mirad", link_preview_options={"url": "https://t.me/+AbC"}))
    assert _enlaces(foto) == ["https://t.me/+AbC"]


@pytest.mark.parametrize("opciones", [
    {"url": "https://www.Xataka.com/nota/"}, {"is_disabled": True, "url": "https://t.me/+AbC"}, {"show_above_text": True}])
def test_una_vista_previa_normal_no_toca_el_mensaje(opciones):
    real = _msg(text="leed xataka.com/nota", entities=[{"type": "url", "offset": 5, "length": 15}],
                link_preview_options=opciones)
    assert contenido_extra.completar(real)[0] is real


def test_una_vista_previa_distinta_no_puntua_por_si_sola():
    m, _ = contenido_extra.completar(_msg(text="leed esto", link_preview_options={"url": "https://xataka.com/n"}))
    assert _enlaces(m) == ["https://xataka.com/n"] and _hits(m) == []


def test_un_mensaje_corriente_vuelve_tal_cual():
    for real in (_msg(text="hola"), _msg(), _msg(location={"latitude": 1.0, "longitude": 1.0})):
        assert contenido_extra.completar(real) == (real, False)


def test_el_modulo_no_decide_nada():
    fuente = Path("src/contenido_extra.py").read_text()
    for palabra in ("Hit", "score", "rule="):
        assert palabra not in fuente


def test_la_entidad_sintetica_es_de_las_que_miran_los_detectores():
    m, _ = contenido_extra.completar(_encuesta("tg://resolve?domain=estafa", "Sí", "No"))
    assert [e.type for e in m.caption_entities] == [MessageEntity.URL]
    assert "tg_deeplink" in {h.rule for h in _hits(m)}
