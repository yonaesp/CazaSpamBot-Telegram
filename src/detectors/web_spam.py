"""Detector: una web de una familia que solo se anuncia en el spam (`web_spam`, L89).

Lo pidió el admin (30-dic-2026): «revisa que más webs suelen ser spam para así ampliar el
conocimiento del bot». En siete meses, entre todos los baneados solo hubo una docena de
webs distintas: una lista enorme de dominios no serviría de nada, porque cada campaña
estrena el suyo. Lo que se repite es la FAMILIA, y se lee en el nombre: `1xbet-team.vip`,
`keno.great-site.net`, `binance-capital.com`, `link.nudify.systems`.

- Se mira solo el nombre de la web, nunca el texto ni la ruta: hablar de casinos o de
  criptomonedas es normal, enlazar `megapari-casino.net` nada más entrar, no.
- Cada patrón se midió contra el millón de webs más visitadas (Tranco): ver la lista.
- En los primeros mensajes, ban y reporte a Telegram (150, `_REPORT_MIN_SCORE`; decisión del
  admin). Después, 60. NO es regla dura: a quien tiene historial le protege su confianza.
- Preguntar cómo bloquearla, o si es fiable, no es anunciarla (L24).
"""
from __future__ import annotations

import logging
import re
from urllib.parse import urlparse

from .. import wordlists
from ..i18n import t
from . import Hit
from .url_blocklist import _iter_urls

log = logging.getLogger("antispam")

REGLA = "web_spam"
FICHERO = "spam_websites.txt"
SCORE_PRIMEROS = 150
SCORE = 60

NUDIFY, CASINO, CRIPTO, SUPLANTACION, ADULTO = "nudify", "casino", "cripto", "suplantacion", "adulto"
OTRA = "otra"          # sin familia delante: lo que añade el admin a mano
FAMILIAS = (NUDIFY, CASINO, CRIPTO, SUPLANTACION, ADULTO, OTRA)
# En la descripción de un canal enlazado (`link_target`, regla dura: cae hasta un
# veterano) no entra casino: muchos canales de fútbol llevan el de su patrocinador.
FAMILIAS_DESTINO = frozenset({NUDIFY, CRIPTO, SUPLANTACION, OTRA})
# En la bio, o en el destino de una bio con solo un enlace privado, sí. El porno, no:
# tener OnlyFans no es ser spam, y `bio_spam` ya lo cuenta con sus 30 puntos.
FAMILIAS_PERFIL = FAMILIAS_DESTINO | {CASINO}

# Webs de verdad que algún patrón podría rozar.
OFICIALES = frozenset({
    "telegram.org", "telegram.me", "telegram.dog", "t.me", "steamcommunity.com", "steampowered.com",
    "discord.com", "discord.gift", "discord.gg", "discordapp.com", "discordapp.net", "binance.com",
    "coinbase.com", "ledger.com", "kraken.com", "metamask.io", "revengepornhelpline.org.uk",
})

_DEFAULTS = [
    r"nudify: nudif(?:y|ier|ies)|(?<![a-z])deep-?nudes?|clothoff|draw-?nudes?",
    r"nudify: ai-?undress|undress(?:er|ing)?-?(?:ai|app|her|him|any|baby|bot|photo|online|love)",
    r"nudify: (?<![a-z-])undress(?:er|ing)?\.(?!ru$|com$)[a-z]+$|(?<![a-z])ai-?nudes?(?![a-z])",
    r"casino: casino",
    r"casino: 1x-?bet|(?<![a-z0-9])1win(?!d|ter)|mostbet|melbet|888starz|parimatch|betwinner|megapari|1xslots?",
    r"casino: (?<![a-z])pin-?up[-.]?(?:bet|kz|az)|roobet|rollbit|bitstarz|(?<!\d)22bet|(?<![a-z0-9])stake\d+\.",
    r"casino: vulkan-?(?:vegas|bet|club)|(?<![a-z])leonbets?(?![a-z])|(?<![a-z])bc-?game(?![a-z])",
    (r"casino: ^(?:keno|baccarat|roulette|slots?)\.(?:great-site\.net|rf\.gd|42web\.io|pages\.dev|vercel\.a"
     r"pp|netlify\.app|web\.app)$"),
    (r"cripto: (?:binance|coinbase|bybit|okx|metamask|trust-?wallet|ledger|kraken|bitget|kucoin|uniswap|pan"
     r"cakeswap)-?(?:capital|invest\w*|profits?|bonus|claims?|airdrops?|rewards?|gifts?|promo|verif\w*|trad"
     r"e|connect|earn|vip)(?![a-z])"),
    r"cripto: (?:claim|free|get|token|crypto)-?airdrops?|(?<!p)airdrops?-?(?:claim|token|crypto|free|bonus)",
    (r"cripto: (?:crypto|btc|bitcoin|eth|usdt|token|coin)-?(?:giveaway|doubler?|claims?|gifts?)(?![a-z])|(?"
     r"<![a-z])claim-?(?:crypto|token|btc|eth|usdt)"),
    (r"cripto: (?:fx|forex|crypto|btc|bitcoin|usdt|invest(?:ment)?s?|binary)-?(?:profits?|earnings?|miners?"
     r"|mining|options?)(?![a-z])|cloud-?min(?:ing|er)"),
    (r"suplantacion: (?:0auth|oauth|premium|gifts?|stars|login|verify|auth)-telegram|telegram-?(?:premium|g"
     r"ifts?|login|auth|verif\w*|stars?|nitro|bonus|free)(?![a-z])"),
    r"suplantacion: telegrarn|teiegram|te1egram|telegramn",
    (r"suplantacion: disc0rd|dlscord|d1scord|discorcl|discord(?:app)?-?(?:nitro|gifts?|free|verif\w*|login|"
     r"promo|airdrop)(?![a-z])"),
    (r"suplantacion: stearn(?:com|pow)|steamcorn|steamcomm?un+(?!ity)|steamcomun|steamcommunity[a-z-]|steam"
     r"-?(?:nitro|promo|gift)(?![a-z])"),
    (r"suplantacion: (?:^|[-.])(?:reclam(?:ar|e|a)|bonos?|subsidios?)[-.\d][a-z0-9.-]*(?:railway\.app|pages"
     r"\.dev|vercel\.app|netlify\.app|web\.app|firebaseapp\.com|onrender\.com|great-site\.net)$"),
    (r"adulto: (?<!revenge)(?<!od)porn(?!ic(?![a-z]))|(?<![a-z])xvideos?(?![a-z])|xnxx|xhamster|(?<![a-z])h"
     r"entai|(?<![a-z])nsfw"),
    (r"adulto: (?<![a-z])erome(?![a-z])|fapello|chaturbate|stripchat|bongacams|livesex|(?<![a-z])sexc(?:ams"
     r"?|hat)(?![a-z])|camgirl|onlyfans"),
]

_LINEA_RE = re.compile(r"([a-z]+):\s+(.+)")
_HABLA_DE_ELLA_RE = re.compile(
    r"\bbloque\w+|\bblock(?:ing|ed)?\b|\bad-?guard|\bpi-?hole|\bad-?block|control\s+parental|parental\s+control"
    r"|\bfirewall|\bcortafuegos|\bvirus\b|\bmalware|\bphishing|\bpop-?ups?\b|\bcuidado\s+con"
    r"|\bno\s+(?:entr[eé]is|entres|abr[aá]is|abras|piqu[eé]is)\b"
    r"|\bme\s+(?:sale|aparece|salta|redirige|abre|manda|lleva|llega|ha\s+(?:llegado|salido|aparecido))n?\b"
    r"|\b(?:es|son|ser[aá]|sea)\s+(?:fiable|confiable|segur[ao]|leg[ií]tim[ao]|legal|de\s+fiar)s?\b[^.\n]{0,40}\?"
    r"|(?<!no\s)\b(?:es|parece|son)\s+(?:una?\s+)?(?:estafa|timo|fraude|scam)"
    r"|\bis\s+(?:it|this)\s+(?:safe|legit|a\s+scam)",
    re.IGNORECASE,
)

_cache: dict[tuple, dict[str, re.Pattern]] = {}


def _patrones() -> dict[str, re.Pattern]:
    """Un patrón por familia. Se recalcula si cambia lo que añade el admin."""
    clave = (str(wordlists._BLACKLIST_DIR), tuple(wordlists.active_langs()),
             wordlists._custom_stamp(FICHERO))
    if clave not in _cache:
        por_familia: dict[str, list[str]] = {}
        for linea in wordlists.load_terms(FICHERO, _DEFAULTS):
            m = _LINEA_RE.fullmatch(linea)
            familia, patron = (m.group(1), m.group(2)) if m and m.group(1) in FAMILIAS else (OTRA, linea)
            por_familia.setdefault(familia, []).append(patron)
        _cache.clear()
        _cache[clave] = {f: wordlists.compile_alternation(p, boundaries=False)
                         for f, p in por_familia.items()}
    return _cache[clave]


def _host(url: str) -> str:
    try:
        host = urlparse(url if "://" in url else "https://" + url).hostname or ""
    except ValueError:
        return ""
    return host.lower().rstrip(".").removeprefix("www.")


def familia_de(host: str) -> str | None:
    """La familia de spam a la que pertenece el nombre de una web, o None."""
    host = host.lower().removeprefix("www.")
    if "." not in host or any(host == o or host.endswith("." + o) for o in OFICIALES):
        return None
    for familia, rx in _patrones().items():
        if rx.search(host):
            return familia
    return None


def hosts_de(texto: str | None) -> list[str]:
    """Las webs que nombra un texto sin entidades (una bio, la descripción de un canal)."""
    from ..destinos import _URL_RE
    vistos: list[str] = []
    for m in _URL_RE.finditer(texto or ""):
        host = m.group("host").lower()
        if not (m.group("esq") or m.group("www") or m.group("ruta")):
            # Suelta, la terminación no cuenta: «me gusta el poker.Casino no» no es una web.
            nombre, _, final = host.rpartition(".")
            if familia_de(final + ".x") and not familia_de(nombre + ".x"):
                continue
        host = host.removeprefix("www.")
        if host not in vistos:
            vistos.append(host)
    return vistos


def en_texto(texto: str | None, familias: frozenset[str]) -> tuple[str, str] | None:
    """(web, familia) de la primera web del texto que sea de una de esas familias."""
    for host in hosts_de(texto):
        familia = familia_de(host)
        if familia in familias:
            return host, familia
    return None


def nombre_familia(familia: str) -> str:
    return t(f"web_spam.{familia}")


def pregunta_o_avisa(texto: str | None) -> bool:
    """¿El texto pregunta por una web (cómo bloquearla, si es fiable) o avisa de ella?"""
    return bool(_HABLA_DE_ELLA_RE.search(texto or ""))


def check(msg, is_first_msg: bool, n_mensaje: int | None = None) -> Hit:
    """Una web de esas familias enlazada en el mensaje."""
    malas: list[str] = []
    familia = None
    for url in _iter_urls(msg):
        host = _host(url)
        f = familia_de(host) if host else None
        if f and host not in malas:
            malas.append(host)
            familia = familia or f
    if not malas or familia is None:
        return Hit.none()
    texto = getattr(msg, "text", None) or getattr(msg, "caption", None) or ""
    if pregunta_o_avisa(texto):
        log.info("web_spam: %s, pero pregunta o avisa de ella: no puntúa", ", ".join(malas[:3]))
        return Hit.none()
    return Hit(
        rule=REGLA,
        score=SCORE_PRIMEROS if is_first_msg else SCORE,
        reason=t("reason.web_spam", hosts=", ".join(malas[:3]), familia=nombre_familia(familia)),
        payload={"hosts": malas[:5], "familia": familia, "first_msg": is_first_msg},
    )
