"""Un privado no es un grupo: que alguien bloquee al bot no es perder un grupo.

Caso real (10-dic-2026). Una persona escribió al bot por privado, recibió el mensaje
de «el bot es de código abierto» y lo bloqueó, lo desbloqueó y lo volvió a bloquear.
Telegram manda ese bloqueo como `my_chat_member` con estado «kicked» en un chat de
tipo privado, cuyo id es el de la persona. El bot lo tomó por un grupo: al admin le
llegó dos veces «⚠️ Perdí acceso a un grupo: me han BANEADO de 7536503030», con el id
de la persona en el lugar del grupo, y el privado quedó apuntado en `bot_chats`,
donde salía en `/chats` como un grupo sin permisos.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace as NS

from src import handlers
from src.db import DB

ADMIN = 1
PERSONA = 7536503030


class _Bot:
    def __init__(self):
        self.enviados: list[dict] = []
        self.consultas: list[int] = []

    async def send_message(self, **kw):
        self.enviados.append(kw)

    async def get_chat_member(self, chat_id, user_id):
        self.consultas.append(chat_id)
        return NS(status="member")


def _contexto(tmp_path):
    db = DB(str(tmp_path / "t.db"))
    cfg = NS(admin_user_id=ADMIN, admin_notify_chat_id=ADMIN, notify_bot_removed=True,
             shadow=False)
    bot = _Bot()
    return db, bot, NS(bot=bot, bot_data={"cfg": cfg, "db": db})


def _cambio(chat, antes: str, despues: str, quien: int):
    return NS(my_chat_member=NS(
        chat=chat, old_chat_member=NS(status=antes), new_chat_member=NS(status=despues),
        from_user=NS(id=quien, username="alguien", first_name="Alguien")))


def _privado():
    return NS(id=PERSONA, type="private", title=None, username="alguien")


def _grupo():
    return NS(id=-100200, type="supergroup", title="Grupo ajeno", username=None)


def test_bloquear_al_bot_por_privado_no_avisa_ni_se_apunta(tmp_path, caplog):
    db, bot, ctx = _contexto(tmp_path)
    caplog.set_level("INFO", logger="src.handlers")
    for antes, despues in (("member", "kicked"), ("kicked", "member"), ("member", "kicked")):
        asyncio.run(handlers.on_my_chat_member(_cambio(_privado(), antes, despues, PERSONA), ctx))
    assert bot.enviados == []
    with db._cur() as c:
        assert c.execute("SELECT COUNT(*) FROM bot_chats").fetchone()[0] == 0
    assert f"privado: user={PERSONA} (alguien) bloquea al bot" in caplog.text
    assert f"privado: user={PERSONA} (alguien) desbloquea al bot" in caplog.text


def test_que_te_echen_de_un_grupo_sigue_avisando(tmp_path):
    db, bot, ctx = _contexto(tmp_path)
    asyncio.run(handlers.on_my_chat_member(_cambio(_grupo(), "member", "kicked", 99), ctx))
    (aviso,) = bot.enviados
    assert "Perdí acceso a un grupo" in aviso["text"] and "Grupo ajeno" in aviso["text"]
    assert [r["chat_id"] for r in db.all_chats()] == [-100200]


def test_los_privados_que_ya_estaban_apuntados_no_salen_como_grupos(tmp_path):
    db, _bot, _ctx = _contexto(tmp_path)
    db.upsert_bot_chat(PERSONA, None, "private", False, False, False)
    db.upsert_bot_chat(-100300, "Windows 10", "supergroup", True, True, True)
    db.upsert_bot_chat(-100400, None, None, False, False, False)      # fila vieja sin tipo
    assert sorted(r["chat_id"] for r in db.all_chats()) == [-100400, -100300]


def test_la_actividad_en_un_privado_no_registra_un_chat(tmp_path):
    db, bot, ctx = _contexto(tmp_path)
    asyncio.run(handlers._ensure_chat_registered(ctx, db, _privado()))
    assert bot.consultas == []
    with db._cur() as c:
        assert c.execute("SELECT COUNT(*) FROM bot_chats").fetchone()[0] == 0
