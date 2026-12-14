"""El aviso de error dice dónde, qué, en qué afecta, si reiniciar y si avisar (L78).

El admin, 14-dic-2026, tras «⚠️ Error interno del bot · Conflict: …»: «estaría bien que
el mensaje se explique mejor, en castellano si es el idioma principal y si es posible, y
que diga en qué afecta, si se debe reiniciar, si contactar en github con el creador si
no pasa nada etc».
"""
from __future__ import annotations

import datetime as dt
import re
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock

import pytest
from telegram import CallbackQuery, Chat, Message, Update, User
from telegram.error import BadRequest, Forbidden

from src import main

AHORA = dt.datetime(2026, 12, 14, 22, 24, tzinfo=dt.timezone.utc)


def _upd_grupo(titulo="Windows 10"):
    chat = Chat(id=-1001190184646, type="supergroup", title=titulo)
    return Update(update_id=1, message=Message(message_id=5, date=AHORA, chat=chat))


def _upd_boton():
    q = CallbackQuery(id="1", from_user=User(id=9, first_name="Ana", is_bot=False), chat_instance="x")
    return Update(update_id=2, callback_query=q)


def _ctx(job=None):
    ctx = MagicMock()
    ctx.job = job
    ctx.bot_data = {"cfg": NS(admin_notify_chat_id=345), "db": None}
    ctx.bot.send_message = AsyncMock()
    return ctx


@pytest.mark.parametrize("err,clave,del_bot", [
    (BadRequest("Query is too old and response timeout expired or query id is invalid"), "query_vieja", False),
    (BadRequest("Not enough rights to restrict/unrestrict chat member"), "sin_permisos", False),
    (BadRequest("Chat not found"), "chat_no_existe", False),
    (Forbidden("Forbidden: bot was blocked by the user"), "bloqueado", False),
    (BadRequest("Can't parse entities: unclosed start tag at byte offset 30"), "formato_roto", True),
    (BadRequest("Message is too long"), "muy_largo", True),
    (BadRequest("Message to delete not found"), "ya_borrado", False),
    (RuntimeError("algo raro"), "desconocido", True),
])
def test_cada_error_conocido_tiene_su_explicacion(err, clave, del_bot):
    assert main._explicar_error(err) == (clave, del_bot)
    assert not main.t(f"main.err.que.{clave}").startswith("main.")


def test_donde_paso():
    assert "Windows 10" in main._donde_del_error(_upd_grupo(), _ctx())[0]
    assert main._donde_del_error(_upd_grupo(), _ctx())[1] == "mensaje"
    assert main._donde_del_error(_upd_boton(), _ctx())[1] == "mensaje"
    texto, tipo = main._donde_del_error(None, _ctx(job=NS(name="recien_llegados")))
    assert tipo == "tarea" and "recien_llegados" in texto
    assert main._donde_del_error(None, _ctx())[1] == "lectura"


def _aviso(update, err, ctx=None):
    ctx = ctx or _ctx()
    ctx.error = err
    import asyncio
    asyncio.run(main._on_error(update, ctx))
    return ctx.bot.send_message.await_args.kwargs["text"]


def _equilibrado(texto):
    for tag in ("b", "i", "code", "a"):
        assert len(re.findall(rf"<{tag}[ >]", texto)) == texto.count(f"</{tag}>"), tag


def test_el_aviso_dice_donde_que_en_que_afecta_si_reiniciar_y_si_avisar():
    texto = _aviso(_upd_grupo(), BadRequest("Not enough rights to delete a message"))
    for trozo in ("Dónde:", "Windows 10", "Qué ha pasado:", "permiso de admin",
                  "En qué afecta:", "¿Hay que reiniciar?", "¿Avisar en GitHub?",
                  "No es un fallo del bot", "sigue funcionando"):
        assert trozo in texto, trozo
    assert "<a href" not in texto
    _equilibrado(texto)


def test_un_fallo_del_bot_trae_el_enlace_a_github_sin_datos_de_nadie(monkeypatch):
    monkeypatch.delenv("REPO_URL", raising=False)
    err = RuntimeError("fallo con el chat -1001190184646, el usuario 7643836730 y @spammer_x")
    texto = _aviso(_upd_grupo(), err)
    enlace = re.search(r'<a href="([^"]+)">', texto).group(1)
    assert enlace.startswith("https://github.com/yonaesp/CazaSpamBot-Telegram/issues/new?title=")
    assert "&amp;body=" in enlace                     # HTML válido para Telegram
    for dato in ("1190184646", "7643836730", "spammer_x", "Windows"):
        assert dato not in enlace, dato
    _equilibrado(texto)


def test_sin_repo_en_github_lo_dice_sin_enlace(monkeypatch):
    monkeypatch.setenv("REPO_URL", "")
    texto = _aviso(None, RuntimeError("x"), _ctx(job=NS(name="maintenance")))
    assert "<a href" not in texto and "quien lo mantiene" in texto
    assert "esa pasada de la tarea" in texto


def test_si_no_se_puede_explicar_el_aviso_sale_igual(monkeypatch):
    def roto(*a, **k):
        raise ValueError("roto")
    monkeypatch.setattr(main, "_texto_error", roto)
    texto = _aviso(None, RuntimeError("lo de verdad"))
    assert "RuntimeError" in texto and "lo de verdad" in texto


def test_el_aviso_de_otra_copia_lleva_las_mismas_preguntas():
    texto = main.t("main.conflicto", n=3, min=5)
    for trozo in ("Qué ha pasado:", "En qué afecta:", "¿Hay que reiniciar?", "¿Avisar en GitHub?"):
        assert trozo in texto, trozo
    _equilibrado(texto)
