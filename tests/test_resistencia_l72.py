"""Una lista externa caída no frena al bot, y se apunta por dónde entra cada uno (L72).

Que lols, CAS y el perfil se pidan a la vez se prueba en `scripts/simular.py`, con la
entrada y el primer mensaje de verdad.
"""
import ast
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest
from telegram import ChatMemberUpdated

from src import cortacircuitos, scanuser_cmd
from src.db import DB
from src.detectors import cas, lols_bot
from src.handlers import _ADELANTADAS, _adelantar, _via_de_entrada


class _Sesion:
    """Contesta lo que toca a cada lista, o falla; cuenta las preguntas."""

    def __init__(self, datos=None, status=200, error=None):
        self.datos, self.status, self.error, self.n = datos, status, error, 0

    def get(self, url, **kw):
        self.n += 1
        return self

    async def __aenter__(self):
        if self.error:
            raise self.error
        return self

    async def __aexit__(self, *a):
        return False

    async def json(self, content_type=None):
        return self.datos


@pytest.fixture
def reloj(monkeypatch):
    ahora = [1000.0]
    monkeypatch.setattr(cortacircuitos.time, "monotonic", lambda: ahora[0])
    return ahora


# ------------------------------------------------------------- el cortacircuitos

@pytest.mark.asyncio
@pytest.mark.parametrize("caida", [
    {"error": TimeoutError()}, {"status": 502}, {"datos": ["no es un objeto"]}])
async def test_lols_caido_se_deja_de_preguntar_y_se_vuelve_a_probar(reloj, caplog, caida):
    caplog.set_level(logging.WARNING)
    rota = _Sesion(**caida)
    for _ in range(10):
        assert not await lols_bot.check(1, rota)
    assert rota.n == cortacircuitos.FALLOS and not lols_bot.corte.sano
    reloj[0] += cortacircuitos.PAUSA_S + 1
    assert not await lols_bot.check(1, rota) and not await lols_bot.check(1, rota)
    assert rota.n == cortacircuitos.FALLOS + 1, "tras la pausa, una prueba y otra vez a esperar"
    reloj[0] += cortacircuitos.PAUSA_S + 1
    buena = _Sesion({"ok": True, "banned": True, "offenses": 2})
    assert (await lols_bot.check(1, buena)).rule == "lols_match"
    assert lols_bot.corte.sano
    assert "lols.bot no responde" in caplog.text and "lols.bot vuelve a responder (8 consultas saltadas)" in caplog.text


@pytest.mark.asyncio
async def test_dos_fallos_sueltos_no_cortan_nada():
    rota, buena = _Sesion(error=OSError("red")), _Sesion({"banned": False, "offenses": 0})
    for _ in range(4):
        await lols_bot.check(1, rota)
        await lols_bot.check(1, rota)
        await lols_bot.check(1, buena)
    assert (rota.n, buena.n) == (8, 4)


@pytest.mark.asyncio
async def test_cas_caido_no_se_guarda_como_limpio_ni_al_saltarlo(tmp_db, monkeypatch):
    monkeypatch.setenv(cas.ENV_CLAVE, "clave")
    rota = _Sesion(error=TimeoutError())
    for uid in range(1, 8):
        assert not await cas.check(uid, rota, tmp_db, 3600)
        assert tmp_db.cas_lookup(uid, 3600) is None
    assert rota.n == cortacircuitos.FALLOS
    # Lo que ya se sabía sigue valiendo con CAS caído.
    tmp_db.cas_store(99, 3)
    assert (await cas.check(99, rota, tmp_db, 3600)).payload["offenses"] == 3
    # Y el vigía diario pregunta de verdad aunque esté en pausa.
    assert (await cas.consultar(5, _Sesion({"ok": False, "description": "Record not found."})))[0] == cas.OK


@pytest.mark.asyncio
async def test_una_clave_rechazada_no_es_una_caida(tmp_db, monkeypatch):
    """CAS contesta al momento: no hay espera que ahorrar, y de la clave avisa `cas_vigia`."""
    monkeypatch.setenv(cas.ENV_CLAVE, "clave")
    sesion = _Sesion({"ok": False, "error_code": 401, "description": "Unauthorized"}, status=401)
    for uid in range(6):
        await cas.check(uid, sesion, tmp_db, 3600)
    assert sesion.n == 6 and cas.corte.sano


@pytest.mark.asyncio
async def test_scanuser_no_dice_limpio_si_lols_no_contesta(tmp_db):
    cfg = SimpleNamespace(cas_enabled=False, lols_enabled=True)

    async def informe(sesion):
        ctx = SimpleNamespace(bot_data={"http": sesion, "db": tmp_db})
        return await scanuser_cmd._listas_externas(ctx, cfg, 1)
    assert await informe(_Sesion(error=TimeoutError())) == [scanuser_cmd.t("scanuser.lols_error")]
    assert await informe(_Sesion({"banned": False})) == [scanuser_cmd.t("scanuser.lols_clean")]


@pytest.mark.asyncio
async def test_una_consulta_adelantada_que_revienta_no_deja_mudo_a_nadie(caplog):
    async def revienta():
        raise RuntimeError("base bloqueada")
    tarea = _adelantar(revienta())
    assert tarea in _ADELANTADAS
    assert await tarea is None and "base bloqueada" in caplog.text
    assert tarea not in _ADELANTADAS


# ------------------------------------------------------------- por dónde entra

def _entrada(quien=5, **campos):
    u = {"id": 5, "is_bot": False, "first_name": "Ana"}
    return ChatMemberUpdated.de_json({
        "chat": {"id": -1001, "type": "supergroup", "title": "g"}, "date": 1_800_000_000,
        "from": {**u, "id": quien}, "old_chat_member": {"status": "left", "user": u},
        "new_chat_member": {"status": "member", "user": u}, **campos}, None)


def _enlace(**mas):
    return {"invite_link": "https://t.me/+SecretoQueFunciona", "creator": {"id": 1, "is_bot": False, "first_name": "x"},
            "creates_join_request": False, "is_primary": False, "is_revoked": False, **mas}


def test_por_donde_entra_cada_uno():
    assert _via_de_entrada(_entrada()) == "directo"
    assert _via_de_entrada(_entrada(quien=8)) == "añadido"
    assert _via_de_entrada(_entrada(quien=8, via_join_request=True)) == "solicitud"
    assert _via_de_entrada(_entrada(via_chat_folder_invite_link=True, invite_link=_enlace())) == "carpeta"
    assert _via_de_entrada(_entrada(invite_link=_enlace(name="web"))) == "enlace:web"


def test_del_enlace_no_se_guarda_la_direccion():
    via = _via_de_entrada(_entrada(invite_link=_enlace()))
    assert via.startswith("enlace:") and len(via) == len("enlace:") + 8 and "Secreto" not in via
    otro = _via_de_entrada(_entrada(invite_link=_enlace(invite_link="https://t.me/+Otro")))
    assert otro != via


def test_se_guarda_la_ultima_entrada_y_lo_de_antes_no_se_pierde(tmp_db):
    tmp_db.record_join(-1, 5, "ana", join_ts=10.0, via="enlace:web")
    tmp_db.record_join(-1, 5, "ana", join_ts=20.0)
    assert tmp_db.get_seen(-1, 5)["join_via"] == "enlace:web"
    tmp_db.record_join(-1, 5, "ana", join_ts=30.0, via="directo")
    fila = tmp_db.get_seen(-1, 5)
    assert (fila["join_via"], fila["join_ts"]) == ("directo", 10.0)


def test_una_base_anterior_gana_la_columna_sin_perder_filas(tmp_path):
    ruta = str(tmp_path / "vieja.db")
    db = DB(ruta)
    db.record_join(-1, 5, "ana", join_ts=10.0)
    db._conn.execute("ALTER TABLE seen_users DROP COLUMN join_via")
    db._conn.commit()
    db.close()
    db = DB(ruta)
    assert db.get_seen(-1, 5)["join_via"] is None and db.get_seen(-1, 5)["join_ts"] == 10.0
    db.close()


def test_por_donde_entra_no_decide_nada():
    """`via` solo va a la base y al log: nunca a un `if`, a un detector ni a una puntuación."""
    arbol = ast.parse(Path("src/handlers.py").read_text())
    fn = next(n for n in ast.walk(arbol) if isinstance(n, ast.AsyncFunctionDef) and n.name == "on_chat_member")
    usos = [n for n in ast.walk(fn) if isinstance(n, ast.Name) and n.id == "via" and isinstance(n.ctx, ast.Load)]
    permitidos = [n for c in ast.walk(fn) if isinstance(c, ast.Call) and ast.unparse(c.func) in ("db.record_join", "log.info")
                  for n in (*c.args, *(k.value for k in c.keywords)) if isinstance(n, ast.Name) and n.id == "via"]
    assert len(usos) == 2 and {id(n) for n in usos} == {id(n) for n in permitidos}
    for f in Path("src").rglob("*.py"):
        if f.name != "db.py":
            assert "join_via" not in f.read_text(), f"{f} lee por dónde entró"
