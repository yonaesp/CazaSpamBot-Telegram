"""La cuenta robada que vuelve con el timo en una foto (L74).

Caso real (9-dic-2026). El timo del casino de L68 y L73, otra vez, pero esta vez no lo
publicó una cuenta recién llegada: lo publicó una con 58 mensajes antiguos y confianza
90, callada desde hacía 17 meses. Tres cosas lo dejaron pasar 40 minutos, hasta que un
admin la baneó a mano:

- El bot solo leía la imagen de los primeros mensajes, y este no lo era.
- Leída tal cual, la foto daba 90 (expulsión); enderezada, 120. La segunda lectura
  solo se hacía si la primera no daba nada.
- Y con 120 tampoco habría caído: la confianza la protegía. Pero la confianza es justo
  lo que le han robado.

Decisión del admin: quien vuelve tras meses callado con una imagen que llega a ban se
trata como la cuenta robada que aparece con la bio de spam. Si no se puede saber cuánto
llevaba callada, no se banea.
"""
from __future__ import annotations

import ast
import asyncio
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from src import cuenta_robada as cr
from src import handlers, ocr
from src.db import DB
from src.detectors import Hit
from src.detectors import investment_scam as inv

CHAT, OTRO, DUENO = -100, -200, 999
DIA = 86400
UID, MSG = 8, 77

# Lo que leyó el OCR de la foto del 9-dic: tal cual y enderezada.
TAL_CUAL = (
    "+ MrBeast@ goa Es Wo Y >i You Kon ii. EN EAS: % ‘ ee \" MirBeast9 E 4 1 want to make the "
    "world a better place ES Media Personality O Follow me fora cookie 2 linkt.2e/beastaames "
    "aarafollowing ssmFoliowers @SubseHnsons Posts Replies subs Highlights Media aro @MrBeast - "
    "47 minutes ago a. E am pleased to announce the launch of my Ou exyptocurrency casino Lam "
    "eased a ena te vo moe To cae ME Eo! Ene our orgs 200 weveryone wo regar andyouean Wane the "
    "bonus immediately. How to claim your reward: 4. Goto bauwex.com S.Entertne special promo "
    "code: LEGEND. 2, Reseive your $3,200 bonus - play or witha. “Tis post willbe deleted an "
    "hour after publication only the fastest will Pre ee about the bonus. The promotion wil "
    "last fOr several days, so dorit miss your chancel a Lon aro with BAUWEX advertising, so stay"
)
PREPARADA = (
    "MrBeast Y El aMrBeast | want to make the world a better place & Media Personality © Follow "
    "me fora cookie @ linktr.ee/beastgames 2,312 Following 35M Followers 6 Subscriptions Posts "
    "Replies Subs Highlights Media A Pinned ES | MrBeast @ E @MrBeast - 47 minutes ago D + -* * "
    "Lam pleased to announce the launch of my own cryptocurrency casino linked to our recent "
    "launch of the Vyro project. To celebrate this big event, | am giving away $3,200 to "
    "everyone who registers, and you can withdraw the bonus immediately. How to claim your "
    "reward: 1. Go to bauwex.com 2. Enter the special promo code: LEGEND 3. Receive your $3,200 "
    "bonus - play or withdraw. This post will be deleted an hour after publication, so only the "
    "fastest will find out about the bonus. The promotion will last for several days, so don't "
    "miss your chance! (SPS sra olé WUro with BAUWEX advertising, so stay"
)


def _puntos(texto: str) -> int:
    return inv.check(NS(text=texto, caption=None), is_first_msg=False).score


def test_la_foto_real_solo_llega_a_ban_enderezada():
    """De quien ya había escrito no hay +10 de primer mensaje: 90 no es ban."""
    assert _puntos(TAL_CUAL) == 90
    assert _puntos(PREPARADA) == 120


# ------------------------------------------------------------------ quién vuelve

@pytest.mark.parametrize("fila, vuelve", [
    (None, False),                                              # no consta en el grupo
    ({"msg_count": 0, "last_msg_ts": None}, False),             # entró y no ha escrito
    ({"msg_count": 58, "last_msg_ts": None}, True),             # historial importado, sin fecha
    ({"msg_count": 58, "last_msg_ts": -400 * DIA}, True),
    ({"msg_count": 58, "last_msg_ts": -89 * DIA}, False),
    ({"msg_count": 58, "last_msg_ts": -3600}, False),
])
def test_vuelve_de_un_silencio(fila, vuelve):
    ahora = time.time()
    if fila and fila["last_msg_ts"]:
        fila = {**fila, "last_msg_ts": ahora + fila["last_msg_ts"]}
    assert cr.vuelve_de_un_silencio(fila, ahora) is vuelve


def test_la_imagen_se_lee_en_los_primeros_mensajes_y_al_volver_de_un_silencio():
    """Y en ningún otro: leer cada foto del grupo serían cientos de lecturas al día."""
    arbol = ast.parse(Path("src/handlers.py").read_text())
    (fn,) = [n for n in ast.walk(arbol)
             if isinstance(n, ast.AsyncFunctionDef) and n.name == "on_message"]
    puertas = [n for n in ast.walk(fn) if isinstance(n, ast.If) and any(
        isinstance(c, ast.Call) and getattr(c.func, "id", "") == "_hits_de_la_imagen"
        for c in ast.walk(n) if c is not n.test)]
    puerta = ast.unparse(min(puertas, key=lambda n: n.end_lineno - n.lineno).test)
    assert puerta == ("(is_first or vuelve_callado) and (not (msg.text or msg.caption)) "
                      "and (msg.photo or msg.document or _sticker_fijo(msg))")


def test_de_quien_vuelve_la_imagen_no_se_juzga_como_primer_mensaje():
    """La puerta de entrada es otra, pero los puntos son los de ese texto escrito por él."""
    fuente = Path("src/handlers.py").read_text()
    assert "diferido=_aviso_imagen, primero=is_first," in fuente
    i = fuente.index("def _juzgar_texto_de_imagen(")
    cuerpo = fuente[i:fuente.index("\nasync def ", i)]
    assert "is_first_msg=True" not in cuerpo and cuerpo.count("is_first_msg=primero") == 4


# ------------------------------------------------------------------ cuánto llevaba callada

class _Cliente:
    """Lo que se usa de Telethon: los mensajes de una persona anteriores a uno dado."""

    def __init__(self, hace_dias=(), roto=False):
        self.hace_dias, self.roto = list(hace_dias), roto
        self.pedidos: list[tuple] = []

    async def iter_messages(self, chat_id, from_user=None, limit=None, max_id=None):
        self.pedidos.append((chat_id, from_user, max_id))
        if self.roto:
            raise RuntimeError("SEARCH_QUERY_EMPTY")
        for dias, accion in self.hace_dias:
            yield NS(date=datetime.fromtimestamp(time.time() - dias * DIA, tz=timezone.utc),
                     action=accion)


def _db(tmp_path) -> DB:
    db = DB(str(tmp_path / "t.db"))
    for cid in (CHAT, OTRO):
        db.upsert_bot_chat(cid, "Grupo", "supergroup", True, True, True)
    return db


def _escribio(db: DB, chat: int, uid: int, msgs: int, hace_dias: float | None) -> None:
    """`hace_dias=None`: historial importado, sin fecha de último mensaje."""
    for _ in range(msgs):
        db.record_message(chat, uid, None)
    with db._cur() as c:
        c.execute("UPDATE seen_users SET last_msg_ts=? WHERE chat_id=? AND user_id=?",
                  (None if hace_dias is None else time.time() - hace_dias * DIA, chat, uid))


def _ultimo(db, cliente, previo):
    return asyncio.run(cr.ultimo_antes_de(cliente, db, CHAT, UID, MSG, previo))


def test_si_la_base_tiene_fecha_no_se_pregunta_a_telegram(tmp_path):
    db, cliente = _db(tmp_path), _Cliente([(1, None)])
    previo = time.time() - 400 * DIA
    assert _ultimo(db, cliente, previo) == previo and cliente.pedidos == []


def test_si_escribio_hace_poco_en_otro_grupo_no_llevaba_callada(tmp_path):
    db, cliente = _db(tmp_path), _Cliente()
    _escribio(db, OTRO, UID, 5, hace_dias=3)
    ts = _ultimo(db, cliente, None)
    assert time.time() - ts < 4 * DIA and cliente.pedidos == []


def test_sin_fecha_se_pregunta_por_lo_anterior_a_este_mensaje(tmp_path):
    """Sin `max_id` contestaría con el mensaje de ahora, y nadie llevaría callado nada."""
    db = _db(tmp_path)
    cliente = _Cliente([(0, "MessageActionChatAddUser"), (520, None)])
    ts = _ultimo(db, cliente, None)
    assert 519 * DIA < time.time() - ts < 521 * DIA
    assert cliente.pedidos == [(CHAT, UID, MSG)]


def test_sin_cuenta_secundaria_o_si_falla_no_se_sabe(tmp_path):
    db = _db(tmp_path)
    assert _ultimo(db, None, None) is None
    assert _ultimo(db, _Cliente(roto=True), None) is None


def test_veterano_sin_contar_el_mensaje_que_se_juzga(tmp_path):
    db = _db(tmp_path)
    _escribio(db, CHAT, UID, 3, hace_dias=400)       # dos de antes y el de ahora
    assert cr.es_veterano(db, UID) and not cr.es_veterano(db, UID, sin_contar=1)


# ------------------------------------------------------------------ las dos lecturas

def _ocr_falso(monkeypatch, lecturas: dict) -> list:
    pedidas: list = []

    async def leer(datos, *, preparar=False, tope=None):
        pedidas.append(preparar)
        return lecturas.get(preparar, ""), False
    monkeypatch.setattr(ocr, "_disponible", True)
    monkeypatch.setattr(ocr, "leer_con_estado", leer)
    monkeypatch.setattr(handlers, "_chat_money_guard", lambda db, chat: "normal")
    monkeypatch.setattr(handlers.destinos, "fichados", lambda db: set())
    return pedidas


_CFG_OCR = NS(url_blocklist=[], ban_score=100, kick_score=70, mute_score=40)
_MSG_OCR = NS(photo=[NS(file_id="f", file_size=100)], document=None, chat_id=CHAT, message_id=MSG,
              chat=NS(id=CHAT, title="Grupo"))


def _leer(primero=False):
    texto, hits, agotada = asyncio.run(handlers._leer_y_juzgar(
        NS(), _CFG_OCR, _MSG_OCR, NS(id=UID), b"img", primero=primero))
    return texto, sum(h.score for h in hits if h), agotada


def test_si_la_primera_lectura_no_llega_a_ban_se_lee_tambien_enderezada(monkeypatch):
    pedidas = _ocr_falso(monkeypatch, {False: TAL_CUAL, True: PREPARADA})
    texto, puntos, _ = _leer()
    assert pedidas == [False, True] and puntos == 120 and texto == PREPARADA


def test_si_la_primera_ya_llega_a_ban_no_hay_segunda_lectura(monkeypatch):
    pedidas = _ocr_falso(monkeypatch, {False: PREPARADA})
    assert _leer()[1] == 120 and pedidas == [False]


def test_una_segunda_lectura_peor_no_pisa_la_primera(monkeypatch):
    _ocr_falso(monkeypatch, {False: TAL_CUAL, True: "Posts Replies Highlights Media"})
    texto, puntos, _ = _leer()
    assert puntos == 90 and texto == TAL_CUAL


# ------------------------------------------------------------------ la cuenta robada

class _Bot:
    ADMINS = {DUENO: "YonaPN", 501: "ana_mod"}

    def __init__(self):
        self.orden: list[str] = []
        self.enviados: list[dict] = []

    async def get_chat_member(self, chat_id, user_id):
        return NS(status="administrator" if user_id in self.ADMINS else "member",
                  user=NS(id=user_id, username=self.ADMINS.get(user_id), first_name="Ana",
                          is_bot=False))

    async def forward_message(self, **kw):
        self.orden.append("copia")

    async def ban_chat_member(self, chat_id, user_id, **kw):
        self.orden.append(f"ban {chat_id}")

    async def delete_messages(self, chat_id, message_ids):
        self.orden.append("limpieza")

    async def delete_message(self, chat_id, message_id):
        self.orden.append(f"borra {message_id}")

    async def send_message(self, **kw):
        self.enviados.append(kw)
        return NS(message_id=900 + len(self.enviados))


CFG = NS(admin_notify_chat_id=DUENO, admin_user_id=DUENO, mode="active", shadow=False)
_BONO = {"de_imagen": True, "texto_imagen": PREPARADA[:600], "casino_bonus": True,
         "urgency": True, "social_profile": True}


def _imagen(puntos=120) -> Hit:
    return Hit(rule="investment_scam", score=puntos, reason="bono con código", payload=dict(_BONO))


class _Caso:
    """Un veterano publica una foto; la base y el Bot API, de mentira pero enteros."""

    def __init__(self, tmp_path, *, msgs=58, hace_dias: float | None = 520, cliente=None,
                 cfg=CFG, uid=UID, saluda_antes=False):
        self.db, self.bot, self.cfg, self.uid = _db(tmp_path), _Bot(), cfg, uid
        _escribio(self.db, CHAT, uid, msgs, hace_dias)
        # Como en `on_message`: la vuelta se mira con la fila de antes, y después se
        # apunta el mensaje. Si antes de la foto saludó, la foto es el segundo.
        memoria: dict = {}
        for mid in ([MSG - 1] if saluda_antes else []) + [MSG]:
            self.vuelta = cr.vuelta(memoria, CHAT, uid, self.db.get_seen(CHAT, uid), mid, time.time())
            self.db.record_message(CHAT, uid, None)
            self.db.update_last_message(CHAT, uid, mid, None)
        reporter = NS(get_client=lambda: cliente) if cliente is not None else None
        self.context = NS(bot=self.bot, bot_data={"reporter": reporter}, application=None)
        self.msg = NS(chat_id=CHAT, message_id=MSG,
                      chat=NS(id=CHAT, title="Grupo", username="grupo_de_prueba"))
        self.user = NS(id=uid, username=None, first_name="Marta", last_name=None)

    def juzga(self, hits=None) -> bool:
        return asyncio.run(handlers._robada_por_imagen(
            self.context, self.db, self.cfg, self.msg, self.user,
            hits or [_imagen()], 100, self.vuelta))

    @property
    def al_dueno(self) -> list[dict]:
        return [e for e in self.bot.enviados if e["chat_id"] == DUENO]

    @property
    def al_grupo(self) -> list[dict]:
        return [e for e in self.bot.enviados if e["chat_id"] == CHAT]


def test_el_veterano_callado_que_vuelve_con_el_timo_es_cuenta_robada(tmp_path):
    c = _Caso(tmp_path)
    assert c.juzga() is True and c.db.is_banned(UID)
    # La copia para el admin, antes de que la limpieza del ban se lleve el mensaje.
    assert c.bot.orden[0] == "copia" and f"ban {CHAT}" in c.bot.orden
    assert f"ban {OTRO}" in c.bot.orden, "federado: en todos los grupos"
    assert c.bot.orden[-1] == f"borra {MSG}"
    fila = c.db.recent_actions(1)[0]
    assert (fila["rule"], fila["action"], fila["message_id"], fila["score"]) == \
        ("cuenta_robada", "ban", MSG, 120)
    assert '"via": "imagen"' in fila["payload_json"] and "bauwex" in fila["payload_json"]
    (dm,) = c.al_dueno
    assert "Ha vuelto con una imagen" in dm["text"] and "58 mensajes" in dm["text"]
    assert "bono de dinero de un casino" in dm["text"]
    assert [b.callback_data for b in dm["reply_markup"].inline_keyboard[0]] == \
        [f"robada:ok:{CHAT}:{UID}", f"robada:unban:{CHAT}:{UID}"]
    (aviso,) = c.al_grupo
    assert "Marta (id: 8)" in aviso["text"] and "ha publicado un timo" in aviso["text"]
    assert "tg://user" not in aviso["text"]


def test_se_audita_antes_de_banear(tmp_path):
    """La limpieza del ban borra el mensaje, y nada se borra sin dejarlo apuntado."""
    c = _Caso(tmp_path)
    visto: list = []
    ban = c.bot.ban_chat_member

    async def banea(chat_id, user_id, **kw):
        visto.append(c.db.recent_actions(1)[0]["rule"])
        await ban(chat_id, user_id)
    c.bot.ban_chat_member = banea
    c.juzga()
    assert visto and set(visto) == {"cuenta_robada"}


def test_lo_que_se_lee_en_la_foto_no_se_ficha_como_destino(tmp_path):
    """El OCR lee también el enlace del perfil que la foto imita: ficharlo castigaría a
    quien lo lleve de verdad."""
    c = _Caso(tmp_path)
    c.juzga()
    assert c.db.destinos_fichados() == set()


def test_sin_fecha_en_la_base_decide_lo_que_diga_telegram(tmp_path):
    c = _Caso(tmp_path, hace_dias=None, cliente=_Cliente([(520, None)]))
    assert c.juzga() is True and c.db.is_banned(UID)
    assert "Escribió 58 mensajes" in c.al_dueno[0]["text"]


@pytest.mark.parametrize("cliente", [None, _Cliente(roto=True)])
def test_sin_saber_cuanto_llevaba_callada_no_se_banea(tmp_path, cliente):
    """Sigue la ruta de siempre, y a un veterano eso le da un aviso al admin."""
    c = _Caso(tmp_path, hace_dias=None, cliente=cliente)
    assert c.juzga() is False and not c.db.is_banned(UID) and c.bot.orden == []


def test_si_escribia_hace_poco_segun_telegram_no_es_robada(tmp_path):
    c = _Caso(tmp_path, hace_dias=None, cliente=_Cliente([(12, None)]))
    assert c.juzga() is False and c.bot.orden == []


def test_si_saluda_antes_de_mandar_la_foto_sigue_siendo_la_vuelta(tmp_path):
    """Sin recordar la vuelta, el saludo pondría la fecha al día y la foto no se miraría.
    Y a Telegram se le pregunta por lo anterior al saludo, no a la foto."""
    cliente = _Cliente([(520, None)])
    c = _Caso(tmp_path, hace_dias=None, cliente=cliente, saluda_antes=True)
    assert c.vuelta["msg_id"] == MSG - 1 and c.vuelta["escritos"] == 2
    assert c.juzga() is True and cliente.pedidos == [(CHAT, UID, MSG - 1)]
    assert "Escribió 58 mensajes" in c.al_dueno[0]["text"]


def test_la_vuelta_dura_un_dia_y_no_crece_sin_tope():
    memoria: dict = {}
    vieja = {"msg_count": 9, "last_msg_ts": 1000.0}
    al_dia = {"msg_count": 10, "last_msg_ts": 5e8}
    assert cr.vuelta(memoria, CHAT, UID, vieja, 1, 5e8)["previo_ts"] == 1000.0
    assert cr.vuelta(memoria, CHAT, UID, al_dia, 2, 5e8 + 3600)["escritos"] == 2
    assert cr.vuelta(memoria, CHAT, UID, al_dia, 3, 5e8 + cr.VUELTA_S + 1) is None
    assert memoria == {}
    assert cr.vuelta(memoria, CHAT, UID, None, 4, 5e8) is None       # no consta: no vuelve
    for i in range(cr._VUELTAS_MAX + 50):
        cr.vuelta(memoria, CHAT, 1000 + i, vieja, 1, 6e8 + i * cr.VUELTA_S)
    assert len(memoria) <= cr._VUELTAS_MAX


def test_una_edicion_no_es_volver():
    fuente = _cuerpo("on_message")
    i = fuente.index("cuenta_robada.vuelta(")
    assert "None if update.edited_message is not None else" in fuente[i - 80:i]


def test_quien_apenas_habia_escrito_no_es_un_veterano(tmp_path):
    c = _Caso(tmp_path, msgs=2)
    assert c.juzga() is False and c.bot.orden == []


def test_con_un_warn_no_es_cuenta_robada(tmp_path):
    c = _Caso(tmp_path)
    c.db.add_warn(UID, CHAT, DUENO, "spam")
    assert c.juzga() is False and c.bot.orden == []


def test_a_un_admin_del_grupo_no_se_le_toca(tmp_path):
    c = _Caso(tmp_path, uid=501)
    assert c.juzga() is False and c.bot.orden == []


def test_la_imagen_sola_tiene_que_llegar_a_ban(tmp_path):
    """90 de la imagen y 40 de otra regla suman para ban, pero no por lo que dice la foto."""
    c = _Caso(tmp_path)
    otra = Hit(rule="external_mention_or_link", score=40, reason="mención")
    assert c.juzga([_imagen(90), otra]) is False and c.bot.orden == []
    sin_marca = Hit(rule="investment_scam", score=120, reason="texto escrito")
    assert c.juzga([sin_marca]) is False


def test_en_modo_shadow_no_copia_ni_banea_ni_borra(tmp_path):
    c = _Caso(tmp_path, cfg=NS(**{**vars(CFG), "shadow": True, "mode": "shadow"}))
    assert c.juzga() is True
    assert c.bot.orden == [] and c.al_grupo == []


# ------------------------------------------------------------------ dónde se mira

def _cuerpo(nombre: str) -> str:
    fuente = Path("src/handlers.py").read_text()
    i = fuente.index(f"async def {nombre}(")
    return fuente[i:fuente.index("\nasync def ", i + 10)]


def test_en_la_ruta_se_mira_antes_que_la_confianza():
    """Con confianza 90, llegar primero a la confianza es no mirarlo nunca."""
    cuerpo = _cuerpo("on_message")
    i = cuerpo.index("await _robada_por_imagen(")
    assert 'decision.action == "ban" and vuelve_callado' in cuerpo[i - 200:i]
    assert i < cuerpo.index("trust = _trust_score_cached(")
    assert i < cuerpo.index("_perdon_por_contenido_limpio(")


def test_el_reintento_de_la_imagen_tambien_lo_mira():
    cuerpo = _cuerpo("_reintentar_imagen_aparte")
    i = cuerpo.index("await _robada_por_imagen(")
    assert i < cuerpo.index("await _apply_action(") and "vuelta is not None" in cuerpo[i - 120:i]


def test_el_reintento_trata_igual_al_veterano_callado(tmp_path, monkeypatch):
    c = _Caso(tmp_path)
    _ocr_falso(monkeypatch, {False: TAL_CUAL, True: PREPARADA})
    monkeypatch.setattr(handlers, "_ocr_activo", lambda db, chat: True)
    handlers._IMAGENES_LEIDAS.clear()
    cfg = NS(**vars(CFG), url_blocklist=[], ban_score=100, kick_score=70, mute_score=40,
             first_msg_attack_action="ban", soft_ban=False, llm_veto=False)
    asyncio.run(handlers._reintentar_imagen_aparte(
        c.context, c.db, cfg, c.msg, c.user, b"img", False, c.vuelta))
    assert c.db.is_banned(UID) and c.db.recent_actions(1)[0]["rule"] == "cuenta_robada"
