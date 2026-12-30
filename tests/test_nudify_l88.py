"""L88: el destino que se anuncia como web de «nudify», y la prueba dentro del aviso.

Caso real (29-dic-2026, Domótica): «Pepe» entró con la bio en un solo enlace privado a
«Aprovechen», un canal de 52 suscriptores cuya descripción era un enlace de referido a
una web de desnudar fotos con IA. El bot lo leyó y salió limpio. Al abrir el perfil, el
admin ya no vio el enlace (lo había quitado), y el aviso solo citaba el título.
"""
from __future__ import annotations

from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from src import handlers, link_reader, recien_llegados, verification
from src.db import DB
from src.detectors import link_target
from src.link_reader import Destino

CHAT = -1001156069668
BIO = "https://t.me/+AbCdEfGhIjKlMnOp"
USER = NS(id=9000000001, username=None, first_name="Pepe", last_name=None)
REAL = "https://link.nudify.systems/?r=Abc123"


def _destino(titulo="Aprovechen", descripcion=REAL):
    return Destino(titulo=titulo, descripcion=descripcion, url=BIO)


@pytest.mark.parametrize("titulo, descripcion", [
    ("Aprovechen", REAL),
    ("AINudify bot", ""),
    ("𝐍𝐮𝐝𝐢𝐟𝐲 𝐅𝐫𝐞𝐞", ""),
    ("Undress AI", "best tool"),
    ("Fotos", "Undress any girl in seconds"),
    ("AI undresser", ""),
    ("DeepNude 2026", ""),
    ("ClothOff oficial", ""),
    ("Bot", "Desnuda a cualquier chica con una foto"),
    ("Bot", "Quita la ropa a tus amigas con IA"),
    ("Famosas desnudas con IA", ""),
])
def test_el_destino_que_se_anuncia_asi_es_spam(titulo, descripcion):
    hit = link_target.check(_destino(titulo, descripcion))
    assert hit and hit.rule == "link_target_spam"


@pytest.mark.parametrize("titulo, descripcion", [
    ("Aprovechen", "Ofertas de la semana en domótica"),
    ("IA en español", "La IA desnuda sus límites: noticias y análisis"),
    ("Desnudando la tecnología", "Podcast semanal"),
    ("Moda", "Undressed: el estilo de los 90"),
    ("Hogar", "Cómo quitar la ropa de la secadora sin arrugas"),
    ("Fotografía", "Fotos con IA, retoque y edición"),
])
def test_un_canal_normal_no(titulo, descripcion):
    assert not link_target.check(_destino(titulo, descripcion))


def test_preguntar_como_bloquearlas_no_es_un_anuncio():
    """La marca va en la lista del destino, no en `adult_explicit` (L24)."""
    texto = "¿Cómo bloqueo en el router webs como https://nudify.example.com? Es por mi hijo"
    msg = NS(text=texto, caption=None, entities=[], caption_entities=[])
    assert not link_target.check_anuncio(msg)
    msg.text = "Tetas gratis https://nudify.example.com"
    assert link_target.check_anuncio(msg)


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    db = DB(str(tmp_path / "t.db"))
    cfg = NS(mode="active", shadow=False, allowed_scripts=["latin"], admin_notify_chat_id=14573395)
    bot, aplicar = AsyncMock(), AsyncMock()
    bot.send_message.return_value = NS(chat_id=14573395, message_id=901)
    monkeypatch.setattr(handlers, "_apply_action", aplicar)
    monkeypatch.setattr(handlers, "_se_modera", lambda db, cfg, cid: False)

    async def revisar(destino):
        async def leer(context, urls, **kw):
            return destino
        monkeypatch.setattr(link_reader, "leer", leer)
        return await recien_llegados.revisar_destino_bio(
            NS(bot_data={}, bot=bot), db, cfg, CHAT, "Alexa", USER, BIO, "join")
    return NS(db=db, bot=bot, aplicar=aplicar, revisar=revisar)


@pytest.mark.asyncio
async def test_el_caso_real_es_ban_y_guarda_la_descripcion(entorno):
    assert await entorno.revisar(_destino()) is True
    decision = entorno.aplicar.await_args.kwargs["decision"]
    assert decision.action == "ban" and decision.payload["destino_desc"] == REAL
    entorno.bot.send_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_el_aviso_trae_el_enlace_la_hora_y_lo_que_dice_el_destino(entorno):
    """Lo que la persona puede borrar de su perfil tiene que quedar en el aviso."""
    assert await entorno.revisar(_destino(descripcion="Todo <gratis> & más")) is False
    texto = entorno.bot.send_message.await_args.kwargs["text"]
    assert BIO in texto and "lo ha quitado" in texto
    assert "<blockquote expandable>Todo &lt;gratis&gt; &amp; más</blockquote>" in texto
    assert texto.index("Motivo") < texto.index(BIO) < texto.index("Ya está DENTRO")
    with entorno.db._cur() as c:
        fila = c.execute("SELECT payload_json FROM moderation_log WHERE rule='bio_enlace_privado'").fetchone()
    assert "destino_desc" in fila["payload_json"]


@pytest.mark.asyncio
async def test_sin_poder_leer_el_destino_el_aviso_trae_al_menos_el_enlace(entorno):
    assert await entorno.revisar(None) is False
    texto = entorno.bot.send_message.await_args.kwargs["text"]
    assert BIO in texto and "blockquote" not in texto


@pytest.mark.asyncio
async def test_los_demas_avisos_de_sospechoso_no_cambian(entorno):
    await verification._send_suspicious_review(
        NS(bot=entorno.bot), entorno.db, NS(admin_notify_chat_id=14573395), NS(id=CHAT, title="Alexa"),
        USER, [("bio_enlace_privado_ilegible", {})], None)
    assert "🔗" not in entorno.bot.send_message.await_args.kwargs["text"]
