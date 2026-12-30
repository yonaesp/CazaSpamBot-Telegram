"""L89: familias de webs que solo se anuncian en el spam (`web_spam`).

Pedido del admin (30-dic-2026): «revisa que más webs suelen ser spam para así ampliar el
conocimiento del bot» y «además del ban directo reporte de spam automático». Los casos
marcados como reales salieron de la base; las webs normales, de medir cada patrón contra
el millón de webs más visitadas: las que lo rozaban están aquí para que no vuelvan.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from telegram import MessageEntity

from src import autoaprendizaje, handlers, rule_explain, wordlists
from src.detectors import bio_spam, link_target, url_blocklist, web_spam
from src.link_reader import Destino
from src.scoring import decide


def _msg(texto: str, url: str):
    i = texto.index(url)
    ent = MessageEntity(type=MessageEntity.URL, offset=len(texto[:i].encode("utf-16-le")) // 2, length=len(url))
    return NS(text=texto, caption=None, entities=[ent], caption_entities=[])


def _decidir(hit):
    return decide([hit], 100, 70, 40, "ban", is_first_msg_attack=False)


@pytest.mark.parametrize("host, familia", [
    # Reales, de la base del bot
    ("1xbet-team.vip", "casino"), ("keno.great-site.net", "casino"), ("baccarat.great-site.net", "casino"),
    ("stake1036.com", "casino"), ("binance-capital.com", "cripto"), ("link.nudify.systems", "nudify"),
    ("miesec2026-reclamar.up.railway.app", "suplantacion"),
    # De informes y demandas públicas
    ("clothoff.net", "nudify"), ("undress.app", "nudify"), ("undressai.com", "nudify"),
    ("deep-nude.ai", "nudify"), ("drawnudes.io", "nudify"), ("ai-nudes.app", "nudify"),
    ("1win.pro", "casino"), ("melbet-77465.pro", "casino"), ("pin-up.bet", "casino"), ("ice-casinos.org", "casino"),
    ("metamask-airdrop.xyz", "cripto"), ("btc-doubler.com", "cripto"), ("claim-token.net", "cripto"),
    ("telegram-gift.xyz", "suplantacion"), ("premium-telegram.net", "suplantacion"),
    ("telegramn-download.com", "suplantacion"), ("telegrarn.bid", "suplantacion"),
    ("disc0rd.xyz", "suplantacion"), ("dlscord.com", "suplantacion"), ("discord-nitro.com", "suplantacion"),
    ("steamcommunty.com", "suplantacion"), ("steamcommunitty.com", "suplantacion"),
    ("steamcornmunity.com", "suplantacion"), ("es.pornhub.com", "adulto"), ("stripchat.com", "adulto"),
])
def test_familias(host, familia):
    assert web_spam.familia_de(host) == familia


@pytest.mark.parametrize("host", [
    # Rozaban un patrón al medirlos
    "pairdrop.net", "thelaundress.com", "undress.ru", "dress2undress.com", "jeuxvideo.com", "nflxvideo.net",
    "plexvideos.com", "aeromexico.com", "win11windows.com", "revengepornhelpline.org.uk", "odpornosc.org.pl",
    "fromewessexcameraclub.co.uk", "steamgifts.com", "stearnsbank.com", "letelegramme.fr", "ledgerwallet.com",
    "onlinebettingacademy.com", "infotel-group.fr", "pornic.fr",
    # Oficiales y de casa
    "telegram.org", "web.telegram.org", "t.me", "telegra.ph", "steamcommunity.com", "store.steampowered.com",
    "discord.gift", "discord.com", "binance.com", "accounts.binance.com", "coinbase.com", "github.com",
    "massgrave.dev", "elhacker.net", "home-assistant.io", "zigbee2mqtt.io", "aliexpress.com", "amzn.to",
    "mosquitto.org", "bitwarden.com", "stake.org", "mistake.com", "alphabet.com", "bettercap.org",
    "micasa.duckdns.org", "ha.trycloudflare.com", "bonobus.vercel.app", "elpais.com",
])
def test_webs_normales(host):
    assert web_spam.familia_de(host) is None


def test_los_defaults_del_codigo_son_la_lista():
    assert wordlists._read_terms_file(wordlists._BLACKLIST_DIR / web_spam.FICHERO) == web_spam._DEFAULTS


def test_en_los_primeros_mensajes_es_ban_y_reporte():
    hit = web_spam.check(_msg("Entra ya https://1xbet-team.vip", "https://1xbet-team.vip"), is_first_msg=True)
    d = _decidir(hit)
    assert d.action == "ban" and handlers._is_reportable(d)


def test_despues_suma_pero_no_banea_ni_reporta():
    hit = web_spam.check(_msg("Mirad https://1xbet-team.vip", "https://1xbet-team.vip"), is_first_msg=False)
    d = _decidir(hit)
    assert d.action == "mute" and not handlers._is_reportable(d)


def test_no_es_regla_dura():
    """Decisión del admin: a los veteranos los protege su confianza."""
    assert web_spam.REGLA not in handlers.HARD_RULES_BAN
    assert web_spam.REGLA in autoaprendizaje._REGLAS_DE_CONTENIDO


@pytest.mark.parametrize("texto", [
    "¿Cómo bloqueo {} en Adguard? Me sale todo el rato",
    "Hola, al abrir el navegador me aparece {} y no sé quitarlo",
    "¿{} es fiable?",
    "Cuidado con {}, es una estafa",
    "Is this safe? {}",
    "Creo que tengo un virus, se abre {} solo",
])
def test_preguntar_o_avisar_no_es_anunciar(texto):
    url = "https://megapari-casino.net"
    assert not web_spam.check(_msg(texto.format(url), url), is_first_msg=True)


def test_preguntar_por_una_web_ya_fichada_tampoco():
    """El ban del que la anuncia la ficha, y el que preguntaba después acababa silenciado."""
    fichados = frozenset({"1xbet-team.vip", "t.me/canalspam"})
    def puntos(texto, url):
        return url_blocklist.check(_msg(texto, url), [], is_first_msg=True, fichados=fichados).score
    casino, canal = "https://1xbet-team.vip", "https://t.me/canalspam"
    assert puntos(f"Me sale {casino} todo el rato, ¿cómo lo quito?", casino) == 0
    assert puntos(f"Entrad en {casino}", casino) == 60
    assert puntos(f"Me sale genial con {canal}", canal) == 60


@pytest.mark.parametrize("texto", [
    "Gana 200€ hoy {}", "No es una estafa, yo ya cobré {}", "Join now: {}", "Casino seguro y con bono {}",
])
def test_el_anuncio_no_se_libra_por_parecerlo(texto):
    url = "https://megapari-casino.net"
    assert web_spam.check(_msg(texto.format(url), url), is_first_msg=True)


def test_hablar_del_tema_sin_enlace_no_cuenta():
    msg = NS(text="Ayer fui al casino y perdí 20 euros en bitcoin", caption=None, entities=[], caption_entities=[])
    assert not web_spam.check(msg, is_first_msg=True)


def test_la_ruta_no_cuenta():
    url = "https://github.com/user/casino-simulator"
    assert not web_spam.check(_msg(f"Mi proyecto {url}", url), is_first_msg=True)


def test_la_bio():
    assert bio_spam.check("Gana conmigo https://1xbet-team.vip")
    assert bio_spam.check("https://binance-capital.com")
    # Tener OnlyFans no se convierte en ban, y una web normal tampoco.
    assert not bio_spam.check("Mis fotos https://onlyfans.com/ana")
    assert not bio_spam.check("Mi blog https://home-assistant.io/blog")
    assert not bio_spam.check("Fui crupier. Casino, poker y domótica")


def test_el_canal_enlazado():
    def d(desc):
        return Destino(titulo="Canal", descripcion=desc, url="https://t.me/+x")
    assert link_target.check(d("https://binance-capital.com"))
    # Regla dura: un canal de fútbol con su patrocinador no puede costarle el ban a un veterano.
    assert not link_target.check(d("Fútbol en directo. Patrocina https://1xbet-team.vip"))


@pytest.mark.parametrize("url", ["https://t.ly/abc", "https://clck.ru/x", "https://n9.cl/oferta"])
def test_acortadores_nuevos(url):
    assert url_blocklist.check(_msg(f"Mira {url}", url), ["bit.ly"], is_first_msg=True)


@pytest.mark.parametrize("url", ["https://amzn.to/x", "https://linktr.ee/ana", "https://s.click.aliexpress.com/e/x",
                                 "https://support.ly.com/x"])
def test_acortadores_de_uso_normal_no(url):
    assert not url_blocklist.check(_msg(f"Mira {url}", url), ["bit.ly"], is_first_msg=True)


def test_el_aviso_dice_que_web_y_de_que_familia():
    for familia in web_spam.FAMILIAS:
        assert web_spam.nombre_familia(familia) != f"web_spam.{familia}"
    texto = rule_explain.explain("web_spam", {"web_spam": {"hosts": ["1xbet-team.vip"], "familia": "casino"}})
    assert "1xbet-team.vip" in texto and "casino o apuestas" in texto
    es = json.loads(Path("src/locales/es.json").read_text(encoding="utf-8"))
    assert not any("casino" in v or "lista" in v for k, v in es.items() if k.startswith("quip.web_spam."))


def test_lo_que_anade_el_admin_tambien_cuenta(tmp_path, monkeypatch):
    (tmp_path / "custom").mkdir()
    (tmp_path / "custom" / web_spam.FICHERO).write_text("timo-nuevo.example\n", encoding="utf-8")
    monkeypatch.setattr(wordlists, "_BLACKLIST_DIR", tmp_path)
    assert web_spam.familia_de("timo-nuevo.example") == "otra"
    assert web_spam.familia_de("1xbet.com") == "casino"      # sin el fichero, los del código
