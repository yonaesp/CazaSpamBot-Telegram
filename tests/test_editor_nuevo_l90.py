"""Los mensajes del editor nuevo se leen, y las reacciones del baneado se quitan (L90)."""
import ast
import asyncio
import datetime as dt
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from telegram import Message, Update
from telegram.error import BadRequest
from telethon.tl import types as tl

from src import federation, mensaje_rico
from src.db import DB
from src.detectors import trozo_entidad
from tests.test_contenido_extra_l71 import _hits


def _crudo(*bloques, **campos):
    return {"message_id": 7, "date": int(dt.datetime.now().timestamp()),
            "chat": {"id": -1001, "type": "supergroup", "title": "g"},
            "from": {"id": 5, "is_bot": False, "first_name": "Ana"},
            "rich_message": {"blocks": list(bloques)}, **campos}


def _rico(*bloques, **campos) -> Message:
    m = Message.de_json(_crudo(*bloques, **campos), None)
    mensaje_rico.preparar(m)
    return m


def _p(*texto):
    return {"type": "paragraph", "text": list(texto) if len(texto) != 1 else texto[0]}


def _marcas(m):
    txt = m.text or m.caption
    return [(str(e.type), trozo_entidad(txt, e.offset, e.length), e.url)
            for e in (*(m.entities or ()), *(m.caption_entities or ()))]


def test_se_leen_todos_los_bloques_y_en_orden():
    m = _rico(
        {"type": "heading", "size": 1, "text": "Título"},
        _p("uno ", {"type": "bold", "text": ["dos ", {"type": "italic", "text": "tres"}]}),
        {"type": "divider"},
        {"type": "list", "items": [{"label": "1.", "blocks": [_p("lista"), _p("sigue")]}]},
        {"type": "table", "caption": "pie de tabla", "cells": [[{"text": "a"}, {}, {"text": "b"}], [{"text": "c"}]]},
        {"type": "details", "summary": "resumen", "blocks": [_p("escondido")]},
        {"type": "blockquote", "blocks": [_p("cita")], "credit": "autor"},
        {"type": "pullquote", "text": "destacado"},
        {"type": "collage", "blocks": [], "caption": {"text": "pie", "credit": "foto de"}},
        {"type": "mathematical_expression", "expression": "x^2"},
        {"type": "footer", "text": "final"})
    assert m.text.split("\n") == ["Título", "uno dos tres", "1. lista", "sigue", "a b", "c", "pie de tabla",
                                  "resumen", "escondido", "cita", "autor", "destacado", "pie", "foto de", "x^2", "final"]


def test_enlaces_y_menciones_quedan_en_su_sitio_aunque_haya_emojis_delante():
    m = _rico(_p("🔥🔥 ", {"type": "url", "text": "aquí", "url": "https://t.me/+AbCdEf123"}, " y ",
                 {"type": "url", "text": "t.me/+Xyz98765", "url": "https://t.me/+Xyz98765"}, " o ",
                 {"type": "mention", "text": "@grupo_packs", "username": "grupo_packs"}, " de ",
                 {"type": "text_mention", "text": "Luis", "user": {"id": 9, "is_bot": False, "first_name": "Luis"}}))
    assert _marcas(m) == [("text_link", "aquí", "https://t.me/+AbCdEf123"), ("url", "t.me/+Xyz98765", None),
                          ("mention", "@grupo_packs", None), ("text_mention", "Luis", None)]
    assert m.entities[-1].user.id == 9


def test_una_mencion_con_otro_texto_dice_a_quien_apunta():
    m = _rico(_p("escribe a ", {"type": "mention", "text": "mi socio", "username": "grupo_packs"}))
    assert _marcas(m) == [("text_link", "mi socio", "https://t.me/grupo_packs")]


def test_un_enlace_sin_marcar_se_marca_menos_en_el_codigo():
    assert _marcas(_rico(_p("entra en t.me/+AbCdEf123"))) == [("url", "t.me/+AbCdEf123", None)]
    for codigo in ({"type": "pre", "text": "irm https://get.ejemplo.dev/x | iex"},
                   _p({"type": "code", "text": "curl https://get.ejemplo.dev/x"})):
        assert [t for t, *_ in _marcas(_rico(codigo))] in (["pre"], ["code"])


@pytest.mark.parametrize("bloques", [
    [_p("🔥 Packs gratis, ", {"type": "url", "text": "entra", "url": "https://t.me/+AbCdEf123"})],
    [{"type": "table", "cells": [[{"text": "Busco 5 personas serias, se gana entre 200 y 300 euros al día desde el móvil"}, {"text": "escribidme por privado"}]]}],
    [_p("全天在线 诚信为本 招聘演员 日结三千")]])
def test_el_mismo_spam_salta_igual_que_escrito_normal(bloques):
    m = _rico(*bloques)
    normal = Message.de_json({**_crudo(), "text": m.text, "entities": [e.to_dict() for e in m.entities]}, None)
    assert _hits(m) and [(h.rule, h.score) for h in _hits(m)] == [(h.rule, h.score) for h in _hits(normal)]


def test_un_tutorial_normal_no_dispara_nada():
    assert not _hits(_rico({"type": "heading", "size": 2, "text": "Cómo arreglé el error 0x800f0922"},
                           _p("Abrí ", {"type": "code", "text": "services.msc"}, " y reinicié Windows Update."),
                           {"type": "pre", "text": "sfc /scannow"}))


def test_con_foto_es_una_foto_con_pie():
    foto = {"type": "photo", "photo": [{"file_id": "a", "file_unique_id": "b", "width": 1, "height": 1}]}
    con_pie = _rico(_p("hola a todos"), foto)
    assert con_pie.photo[0].file_id == "a" and con_pie.caption == "hola a todos" and con_pie.text is None
    sola = _rico(foto)
    assert sola.photo and not sola.text and not sola.caption      # así la lee el OCR


def test_los_botones_solo_cuentan_como_botones_si_los_puso_un_bot():
    boton = {"type": "buttons", "buttons": [{"text": "Entrar", "url": "https://t.me/+AbCdEf123"}]}
    assert _marcas(_rico(boton)) == [("text_link", "Entrar", "https://t.me/+AbCdEf123")]
    assert _rico(boton).reply_markup is None
    via = _rico(boton, via_bot={"id": 8, "is_bot": True, "first_name": "b"})
    assert via.reply_markup.inline_keyboard[0][0].url == "https://t.me/+AbCdEf123"


def test_un_mensaje_normal_no_se_toca_y_repetir_no_duplica():
    m = Message.de_json({**_crudo(_p("otra cosa")), "text": "hola"}, None)
    assert not mensaje_rico.preparar(m) and m.text == "hola"
    r = _rico(_p("hola t.me/+AbCdEf123"))
    antes = r.text, r.entities
    assert not mensaje_rico.preparar(r) and (r.text, r.entities) == antes


def test_tambien_el_editado_y_aquel_al_que_se_responde():
    upd = Update.de_json({"update_id": 1, "edited_message": {
        **_crudo(_p("editado")), "reply_to_message": _crudo(_p("respondido"))}}, None)
    asyncio.run(mensaje_rico.al_llegar(upd, None))
    assert upd.effective_message.text == "editado" and upd.effective_message.reply_to_message.text == "respondido"


@pytest.mark.parametrize("raro", [
    {"blocks": "x"}, {"blocks": [None, 3, {"type": "nuevo"}]}, {"blocks": [{"type": "photo", "photo": [{}]}]},
    {"blocks": [{"type": "table", "cells": [None, ["x"]]}]}, {"blocks": [{"type": "list", "items": [None, {}]}]}])
def test_un_bloque_raro_no_tumba_la_moderacion(raro):
    upd = Update.de_json({"update_id": 1, "message": {**_crudo(), "rich_message": raro}}, None)
    asyncio.run(mensaje_rico.al_llegar(upd, None))
    assert upd.message.message_id == 7


def test_una_foto_ilegible_no_esconde_el_texto():
    m = _rico(_p("entra en t.me/+AbCdEf123"), {"type": "photo", "photo": [{}]})
    assert m.text == "entra en t.me/+AbCdEf123" and not m.photo


def test_un_anidado_sin_fin_no_agota_la_pila():
    t: object = "fondo"
    for _ in range(300):
        t = {"type": "bold", "text": t}
    b = _p("arriba")
    for _ in range(300):
        b = {"type": "blockquote", "blocks": [b]}
    m = _rico(_p("hola"), _p(t), b)
    assert m.text.startswith("hola")


def test_cuando_ptb_lo_soporte_se_sigue_leyendo():
    dato = {"blocks": [_p("hola")]}
    assert mensaje_rico.crudo(NS(api_kwargs={}, rich_message=NS(to_dict=lambda: dato))) == dato


def test_se_lee_antes_que_ningun_otro_handler():
    """Registrado después, o en el mismo grupo, los filtros verían el mensaje vacío."""
    arbol = ast.parse(Path("src/main.py").read_text())
    altas = [n for n in ast.walk(arbol) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "add_handler"]
    grupos = {ast.unparse(a): next((ast.literal_eval(k.value) for k in a.keywords if k.arg == "group"), 0) for a in altas}
    suyo = [g for c, g in grupos.items() if "mensaje_rico.al_llegar" in c]
    assert suyo == [-1] and sorted(grupos.values())[:2] == [-1, 0]


def test_por_la_cuenta_secundaria_tambien_se_lee():
    P, T = tl.PageBlockParagraph, tl.TextPlain
    rico = NS(message="", rich_message=NS(blocks=[
        P(tl.TextConcat([T("🔥 "), tl.TextBold(T("packs")), tl.TextUrl(T(" aquí"), "https://t.me/+AbC", 0)])),
        tl.PageBlockTable(T("tabla"), [tl.PageTableRow([tl.PageTableCell(text=T("a")), tl.PageTableCell(text=T("b"))])]),
        tl.PageBlockList([tl.PageListItemText(T("punto"))])]))
    leido = mensaje_rico.texto_mtproto(rico)
    assert "🔥 packs aquí (https://t.me/+AbC)" in leido and "tabla" in leido and "a b" in leido and "punto" in leido
    assert mensaje_rico.texto_mtproto(NS(message="hola", rich_message=None)) == "hola"
    assert mensaje_rico.texto_mtproto(NS(message=None)) == ""


# ------------------------------------------------- reacciones del baneado
def test_se_quitan_en_cada_grupo_y_un_fallo_no_para_el_resto(tmp_path):
    db = DB(tmp_path / "t.db")
    for chat in (-1, -1, -2):
        db.record_reaction(chat, 5, 1, ["👍"])
    db.record_reaction(-3, 6, 1, ["👍"])
    bot = NS(delete_all_message_reactions=AsyncMock(side_effect=[BadRequest("not enough rights"), True]))
    assert asyncio.run(federation.retirar_reacciones(bot, db, 5)) == 1
    assert sorted(c.kwargs["chat_id"] for c in bot.delete_all_message_reactions.await_args_list) == [-2, -1]
    assert {c.kwargs["user_id"] for c in bot.delete_all_message_reactions.await_args_list} == {5}
    roto = NS(chats_con_reacciones=lambda u: 1 / 0)
    assert asyncio.run(federation.retirar_reacciones(bot, roto, 5)) == 0


def test_solo_se_quitan_si_el_ban_se_aplico():
    fn = next(n for n in ast.walk(ast.parse(Path("src/handlers.py").read_text()))
              if isinstance(n, ast.AsyncFunctionDef) and n.name == "on_message_reaction")
    guarda = next(n for n in ast.walk(fn) if isinstance(n, ast.If) and "retirar_reacciones" in ast.unparse(n.body[0]))
    assert ast.unparse(guarda.test) == "not cfg.shadow and db.is_banned(user.id)"
