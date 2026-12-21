"""Bienvenida con plantilla del grupo, frases por fechas y saludos seguidos (L81)."""
import time
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest

from src import verification as v
from src.db import DB

CID = -100200
PLANTILLA = ('# comentario\n📌 <a href="https://t.me/x/2"><b>Anclado</b></a>: normas.\n\n'
             '{saludo}\n\n🔑 <a href="https://e.com/claves">Claves</a>\n')


@pytest.fixture
def carpeta(tmp_path, monkeypatch):
    d = tmp_path / "welcomes"
    d.mkdir()
    monkeypatch.setattr(v, "_WELCOMES_DIR", d)
    (d / f"{CID}.txt").write_text("Hola {name}.\n", encoding="utf-8")
    return d


@pytest.fixture
def db(tmp_path):
    db = DB(str(tmp_path / "t.db"))
    db.ensure_chat_settings(CID)
    db.add_welcome_button(CID, "📌 Mensaje anclado", "https://t.me/x/2")
    return db


class Cola:
    """Imita la JobQueue: guarda los jobs vivos por nombre y su hora."""

    def __init__(self):
        self.jobs = []

    def run_once(self, fn, when, data=None, name=None):
        job = MagicMock(data=data, when=when, fn=fn)
        job.name = name
        job.schedule_removal = lambda: self.jobs.remove(job)
        self.jobs.append(job)

    def get_jobs_by_name(self, name):
        return tuple(j for j in self.jobs if j.name == name)

    def horas(self):
        ids = [j.data["message_id"] for j in self.jobs]
        assert len(ids) == len(set(ids)), f"dos borrados para el mismo mensaje: {ids}"
        return {j.data["message_id"]: j.when for j in self.jobs}


def _ctx(db):
    ctx = MagicMock()
    ctx.bot = AsyncMock()
    ctx.bot_data = {"db": db}
    ctx.application.job_queue = Cola()
    return ctx


def _bienvenida(db, user_id, msg_id, hace=0):
    db.add_pending_verification(CID, user_id, msg_id, False)
    db.mark_verified(CID, user_id)
    with db._cur() as c:
        c.execute("UPDATE pending_verifications SET verified_at=? WHERE user_id=?",
                  (time.time() - hace, user_id))


# ------------------------------------------------------------------ plantilla

def test_sin_plantilla_todo_sigue_igual(carpeta, db):
    texto, teclado = v._build_welcome_content(db, CID, "@ana")
    assert texto.startswith("Hola @ana.") and v.t("welcome.footer_fixed") in texto
    assert teclado is not None


def test_la_plantilla_rodea_la_frase_y_quita_el_boton(carpeta, db):
    (carpeta / f"{CID}.plantilla.txt").write_text(PLANTILLA, encoding="utf-8")
    texto, teclado = v._build_welcome_content(db, CID, "@ana", verified=True)
    assert texto.startswith(v.t("verif.ok_header") + "📌 <a")
    assert texto.index("t.me/x/2") < texto.index("Hola @ana.") < texto.index("e.com/claves")
    assert "comentario" not in texto and v.t("welcome.footer_fixed") not in texto
    assert teclado is None


@pytest.mark.parametrize("mala", ["📌 Sin sitio para la frase", "<b>Roto {saludo}", "{saludo}</a>"])
def test_una_plantilla_inservible_no_deja_sin_bienvenida(carpeta, db, mala):
    (carpeta / f"{CID}.plantilla.txt").write_text(mala, encoding="utf-8")
    texto, teclado = v._build_welcome_content(db, CID, "@ana")
    assert "Hola @ana." in texto and v.t("welcome.footer_fixed") in texto and teclado is not None


def test_un_nombre_con_llaves_no_rompe_la_plantilla(carpeta, db):
    (carpeta / f"{CID}.plantilla.txt").write_text(PLANTILLA, encoding="utf-8")
    texto, _ = v._build_welcome_content(db, CID, "{saludo}{x}")
    assert "Hola {saludo}{x}." in texto


# ------------------------------------------------------------ frases por fechas

@pytest.mark.parametrize("dia,navidad", [
    (date(2026, 11, 30), False), (date(2026, 12, 1), True), (date(2026, 12, 25), True),
    (date(2027, 1, 6), True), (date(2027, 1, 7), False), (date(2027, 6, 1), False)])
def test_la_navidad_entra_y_sale_sola(carpeta, monkeypatch, dia, navidad):
    (carpeta / f"{CID}.12-01_01-06.txt").write_text("Navidad {name}\n", encoding="utf-8")
    monkeypatch.setattr(v, "_hoy", lambda: dia)
    assert v._load_welcome_pack(CID) == (["Navidad {name}"] if navidad else ["Hola {name}."])


def test_un_tramo_dentro_del_mismo_ano_y_vacio(carpeta, monkeypatch):
    (carpeta / f"{CID}.10-25_11-02.txt").write_text("Susto {name}\n", encoding="utf-8")
    monkeypatch.setattr(v, "_hoy", lambda: date(2026, 10, 31))
    assert v._load_welcome_pack(CID) == ["Susto {name}"]
    monkeypatch.setattr(v, "_hoy", lambda: date(2026, 12, 31))
    assert v._load_welcome_pack(CID) == ["Hola {name}."]
    (carpeta / f"{CID}.12-01_01-06.txt").write_text("# nada\n", encoding="utf-8")
    assert v._load_welcome_pack(CID) == ["Hola {name}."]


# ------------------------------------------------------- cuánto dura y seguidas

def _amistosa(ctx, db, user_id=9, msg_id=500):
    ctx.bot.send_message.return_value = MagicMock(message_id=msg_id)
    chat, user = MagicMock(id=CID), MagicMock(id=user_id, username="ana")
    return v._send_friendly_welcome(ctx, db, chat, user, db.get_chat_settings(CID))


@pytest.mark.asyncio
@pytest.mark.parametrize("ajuste,espera", [(None, 900), (10800, 10800), (300, 900), (0, 900)])
async def test_la_amistosa_dura_lo_que_la_verificada_si_es_mas(carpeta, db, ajuste, espera):
    if ajuste is not None:
        db.update_chat_setting(CID, "verified_ttl_s", ajuste)
    ctx = _ctx(db)
    await _amistosa(ctx, db)
    assert ctx.application.job_queue.horas() == {500: espera}
    envio = ctx.bot.send_message.await_args.kwargs
    assert envio["disable_notification"] is True and envio["disable_web_page_preview"] is True


@pytest.mark.asyncio
async def test_varias_seguidas_dejan_solo_la_ultima(carpeta, db):
    """La de hace 2 h se va ya, la de hace 5 min espera a sus 15 y la nueva dura 3 h."""
    db.update_chat_setting(CID, "verified_ttl_s", 10800)
    _bienvenida(db, 1, 100, hace=7200)
    _bienvenida(db, 2, 110, hace=300)
    ctx = _ctx(db)
    v._programar_borrado(ctx, CID, 100, 1, 3600, nombre=f"del_friendly_welcome_{CID}_100")
    v._programar_borrado(ctx, CID, 110, 2, 10500, nombre=f"del_verified_welcome_{CID}_110")
    await _amistosa(ctx, db)
    horas = ctx.application.job_queue.horas()
    assert horas[100] == 1 and 590 <= horas[110] <= 600 and horas[500] == 10800
    with db._cur() as c:       # y sobrevive a un reinicio
        vence = dict(c.execute("SELECT message_id, vence FROM borrados_pendientes").fetchall())
    assert vence[110] - time.time() <= 600 < vence[500] - time.time()


@pytest.mark.asyncio
async def test_si_alguien_escribio_en_medio_se_quedan_las_dos(carpeta, db):
    db.update_chat_setting(CID, "verified_ttl_s", 10800)
    _bienvenida(db, 1, 100, hace=7200)
    db.guardar_mensaje_reciente(CID, 77, 300, "hola")
    ctx = _ctx(db)
    await _amistosa(ctx, db)
    assert ctx.application.job_queue.horas() == {500: 10800}


@pytest.mark.asyncio
async def test_un_aviso_sin_verificar_ni_borra_ni_se_borra(carpeta, db):
    """Quien no pulsa el botón no deja saludo: no puede llevarse el de otra persona."""
    db.update_chat_setting(CID, "verified_ttl_s", 10800)
    _bienvenida(db, 1, 100, hace=7200)
    db.add_pending_verification(CID, 2, 200, False)
    ctx = _ctx(db)
    v._recortar_seguidas(ctx, db, CID, db.get_chat_settings(CID))
    assert ctx.application.job_queue.horas() == {}


@pytest.mark.parametrize("ajuste", [None, 0, 900])
def test_quien_no_alarga_la_bienvenida_no_nota_nada(carpeta, db, ajuste):
    if ajuste is not None:
        db.update_chat_setting(CID, "verified_ttl_s", ajuste)
    _bienvenida(db, 1, 100, hace=60)
    _bienvenida(db, 2, 110)
    ctx = _ctx(db)
    v._recortar_seguidas(ctx, db, CID, db.get_chat_settings(CID))
    assert ctx.application.job_queue.horas() == {}


# ---------------------------------------------------------------- «Soy humano»

def _pulsar(ctx, user_id):
    q = MagicMock(data=f"{v.CALLBACK_PREFIX}:{CID}:{user_id}", answer=AsyncMock())
    q.from_user = MagicMock(id=user_id, username="ana")
    return v.on_callback(MagicMock(callback_query=q), ctx)


@pytest.fixture
def desmutea(monkeypatch):
    monkeypatch.setattr(v, "restringir_seguro", AsyncMock(return_value=True))


@pytest.mark.asyncio
async def test_al_verificarse_dura_tres_horas_y_recorta_la_anterior(carpeta, db, desmutea):
    db.update_chat_setting(CID, "verified_ttl_s", 10800)
    _bienvenida(db, 1, 100, hace=7200)
    db.add_pending_verification(CID, 2, 200, False)
    ctx = _ctx(db)
    v.borrado_diferido.programar(ctx, CID, 200, 900, nombre=f"del_welcome_{CID}_200")
    await _pulsar(ctx, 2)
    assert ctx.application.job_queue.horas() == {100: 1, 200: 10800}


@pytest.mark.asyncio
async def test_no_borrar_nunca_olvida_la_hora_del_aviso(carpeta, db, desmutea):
    """El aviso de «Soy humano» deja apuntados sus 15 min; con 0 el barrido borraba
    a esa hora el mensaje que el admin quería permanente."""
    db.update_chat_setting(CID, "verified_ttl_s", 0)
    db.add_pending_verification(CID, 2, 200, False)
    ctx = _ctx(db)
    v.borrado_diferido.programar(ctx, CID, 200, 900, nombre=f"del_welcome_{CID}_200")
    await _pulsar(ctx, 2)
    assert ctx.application.job_queue.horas() == {}
    assert db.borrados_vencidos(time.time() + 10**6) == []


@pytest.mark.asyncio
async def test_borrar_la_vieja_no_pierde_la_verificacion_nueva(db):
    """Salió, volvió a entrar y tiene otro botón sin pulsar: si el borrado de la
    bienvenida vieja se lleva esa fila, se queda silenciado para siempre."""
    db.add_pending_verification(CID, 2, 300, False)
    ctx = _ctx(db)
    ctx.job = MagicMock(data={"chat_id": CID, "message_id": 200, "user_id": 2})
    await v._delete_friendly_welcome_job(ctx)
    assert db.get_pending(CID, 2)["welcome_msg_id"] == 300
    ctx.job.data["message_id"] = 300
    await v._delete_friendly_welcome_job(ctx)
    assert db.get_pending(CID, 2) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("con_plantilla", [True, False])
async def test_con_plantilla_el_boton_llega_sin_sonido(carpeta, db, monkeypatch, con_plantilla):
    if con_plantilla:
        (carpeta / f"{CID}.plantilla.txt").write_text(PLANTILLA, encoding="utf-8")
    db.update_chat_setting(CID, "verification_enabled", 1)
    monkeypatch.setattr(v.user_signals, "fetch", AsyncMock(return_value=None))
    monkeypatch.setattr(v, "_is_very_legit_profile", lambda *a, **k: (False, []))
    ctx = _ctx(db)
    ctx.bot_data["cfg"] = MagicMock(shadow=False)
    ctx.bot.send_message.return_value = MagicMock(message_id=700)
    chat = MagicMock(id=CID, title="G")
    user = MagicMock(id=5, username="ana", first_name="Ana", last_name=None, is_bot=False)
    await v.on_join(MagicMock(), ctx, chat, user)
    con_boton = [c.kwargs for c in ctx.bot.send_message.await_args_list
                 if c.kwargs["chat_id"] == CID]
    assert [k["disable_notification"] for k in con_boton] == [con_plantilla]
