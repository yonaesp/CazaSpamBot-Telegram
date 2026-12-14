"""Un «Conflict» de getUpdates suelto no es un error interno; repetido, avisa (L77).

El 14-dic llegó «⚠️ Error interno del bot · Conflict: terminated by other getUpdates
request» por uno solo, sin otra copia del bot en ningún sitio, y el sondeo siguió solo.
Con otra copia de verdad se repite cada pocos segundos, y eso sí hay que avisarlo, con
un texto que diga qué hacer.
"""
from __future__ import annotations

import logging
import time
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock

import pytest
from telegram.error import Conflict

from src import main
from src.i18n import t

MSG = "Conflict: terminated by other getUpdates request; make sure that only one bot instance is running"


@pytest.fixture
def reloj(monkeypatch):
    r = {"ahora": 1_800_000_000.0}
    monkeypatch.setattr(time, "time", lambda: r["ahora"])
    return r


def _ctx(err, bot_data):
    ctx = MagicMock()
    ctx.error = err
    ctx.bot_data = bot_data
    ctx.bot.send_message = AsyncMock()
    return ctx


def _datos():
    return {"cfg": NS(admin_notify_chat_id=345), "db": None}


async def _conflicto(bot_data):
    ctx = _ctx(Conflict(MSG), bot_data)
    await main._on_error(None, ctx)
    return ctx.bot.send_message


@pytest.mark.asyncio
async def test_el_caso_real_un_conflicto_suelto_no_avisa(caplog, reloj):
    with caplog.at_level(logging.WARNING, logger="antispam"):
        envio = await _conflicto(_datos())
    envio.assert_not_awaited()
    assert any("Conflicto de lectura" in r.getMessage() for r in caplog.records)
    assert not any(r.levelno >= logging.ERROR for r in caplog.records)


@pytest.mark.asyncio
async def test_conflictos_sueltos_separados_no_suman(reloj):
    datos = _datos()
    for _ in range(5):
        envio = await _conflicto(datos)
        envio.assert_not_awaited()
        reloj["ahora"] += main._CONFLICTO_VENTANA_S // 2 + 1


@pytest.mark.asyncio
async def test_otra_copia_de_verdad_avisa_una_vez_por_hora(caplog, reloj):
    datos, envios = _datos(), []
    with caplog.at_level(logging.WARNING, logger="antispam"):
        for _ in range(40):           # cada copia corta a la otra cada pocos segundos
            envios.append(await _conflicto(datos))
            reloj["ahora"] += 30
    hechos = [e for e in envios if e.await_count]
    assert len(hechos) == 1
    kw = hechos[0].await_args.kwargs
    assert kw["chat_id"] == 345 and "Otra copia del bot" in kw["text"]
    assert "Error interno" not in kw["text"]
    assert kw["disable_notification"] is False   # suena: el grupo queda con menos protección
    assert not envios[0].await_count and not envios[1].await_count   # los dos primeros, no
    assert any("Otra copia del bot lee" in r.getMessage() for r in caplog.records)
    # Pasada la hora, si sigue, vuelve a avisar
    reloj["ahora"] += main._CONFLICTO_AVISO_CADA_S
    for _ in range(3):
        ultimo = await _conflicto(datos)
        reloj["ahora"] += 10
    ultimo.assert_awaited_once()


@pytest.mark.asyncio
async def test_los_demas_errores_siguen_avisando_y_no_se_pisan(reloj):
    datos = _datos()
    ctx = _ctx(RuntimeError("roto"), datos)
    await main._on_error(None, ctx)
    assert "Error interno" in ctx.bot.send_message.await_args.kwargs["text"]
    # El freno del error interno no tapa el aviso de otra copia, ni al revés
    for _ in range(3):
        envio = await _conflicto(datos)
    envio.assert_awaited_once()
    reloj["ahora"] += 601
    ctx = _ctx(RuntimeError("otra vez"), datos)
    await main._on_error(None, ctx)
    ctx.bot.send_message.assert_awaited_once()


@pytest.mark.parametrize("lang,frase", [("es", "Otra copia"), ("en", "Another copy")])
def test_el_texto_dice_que_hacer_en_los_dos_idiomas(lang, frase):
    txt = t("main.conflicto", _lang=lang, n=4, min=5)
    assert frase in txt and "@BotFather" in txt and ".env" in txt
    assert "{" not in txt and "—" not in txt


def test_los_tests_no_cargan_el_env_real():
    """Importar la configuración no mete el .env de producción en el entorno de los tests.
    Sin valores en la aserción: si fallara, no debe enseñar ningún secreto."""
    import importlib
    import os

    from src import config
    importlib.reload(config)
    cargado = "TELEGRAM_BOT_TOKEN" in os.environ and "ADMIN_USER_ID" in os.environ
    assert not cargado, "los tests han cargado el .env real"
