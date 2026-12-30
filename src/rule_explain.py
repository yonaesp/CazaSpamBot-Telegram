"""Traduce los identificadores técnicos de regla (p.ej. `inline_buttons_from_user`)
a una explicación breve y comprensible para los avisos al admin.

El TEXTO vive en los paquetes de idioma (`src/locales/*.json`) bajo la clave
`rule.<id_de_regla>`. Aquí solo queda el inventario de reglas que tienen explicación.
"""
from __future__ import annotations

from . import orden
from .i18n import t

# Inventario canónico de reglas con explicación. Se mantiene aquí (y no derivado de
# los JSON) a propósito: es la lista que audita el meta-test de tests/, y así añadir
# un detector obliga a pasar por este archivo aunque el texto esté en otro sitio.
KNOWN_RULES: frozenset[str] = frozenset({
    # --- Perfil / cuenta ---
    "obvious_spam_profile",
    "bio_spam",
    "cuenta_robada",
    "photos_batch_upload",
    "personal_channel_spam",
    "posts_spam",
    "perfil_anuncio",
    "bot_invitado",
    "bot_no_autorizado",
    "bot_fichado",
    "llama_bot_de_spam",
    "bot_de_spam_preventivo",
    "premium_new_link",
    "story_share",
    "han_pending_review",
    "manual_admin_unban",
    "admin_trust_notice",
    "dormant_bot_mention",
    # --- Contenido del mensaje ---
    "commercial_ad",
    "investment_scam",
    "inline_buttons_from_user",
    "external_mention_or_link",
    "url_blocklist",
    "tg_deeplink",
    "link_target_spam",
    "adult_link",
    "web_spam",
    "non_allowed_script",
    "contact_spam",
    "offplatform_contact",
    "cross_post",
    "oleada",
    "calentamiento",
    "external_quote_channel",
    "emoji_only_first_msg",
    "forward_first_msg",
    "first_msg_media",
    "via_bot_spam",
    "via_bot_referral",
    "learned_similarity",
    # --- Comportamiento ---
    "jfm_fast",
    "jfm_too_fast",
    "jfm_cron",
    "reaction_farming",
    "antiflood",
    "flood_confirmed_bot",
    # --- Listas negras externas ---
    "cas_match",
    "cas_low_offense",
    "cas_match_trusted_review",
    "lols_match",
    "lols_match_trusted_review",
    # --- Federación / verificación / moderación ---
    "federation_known_ban",
    "verification_suspicious_timeout",
    "verification_reminder_timeout",
    "warns_limit",
    "manual_warn",
    "bio_enlace_privado",
    "manual_admin_ban",
    "manual_review_ban",
})


def _text(rule: str) -> str:
    """Explicación traducida de UNA regla; '' si no hay ninguna disponible.

    Doble guarda deliberada, porque quien llama encadena
    `explain(...) or decision.reason or <genérico>` y necesita un valor FALSY:

    1. La regla debe estar en `KNOWN_RULES` (inventario de este módulo).
    2. `t()` devuelve LA PROPIA CLAVE cuando falta en los paquetes de idioma, y
       «rule.loquesea» es una cadena no vacía → truthy → el admin vería el
       identificador crudo en pantalla en vez del motivo de respaldo. Por eso se
       compara el resultado con la clave pedida y se descarta si coinciden.
    """
    if rule not in KNOWN_RULES:
        return ""
    key = f"rule.{rule}"
    txt = t(key)
    return "" if txt == key else txt


def _con_datos(clave: str, **fmt) -> str:
    txt = t(clave, **fmt)
    return "" if txt == clave else txt


def _variante(rule: str, datos) -> str:
    """Explicación más precisa cuando una regla cubre casos distintos, o ''.

    `investment_scam` nació para el testimonio («le di X y me devolvió más») y hoy
    caza también el sorteo de criptomonedas y el bono de casino con código. Con una
    sola frase para los tres, el aviso del casino hablaba de un testimonio que no
    estaba en el mensaje (9-dic-2026, L73), y ese texto es lo que lee el admin.
    """
    if not isinstance(datos, dict):
        return ""
    n = datos.get("n_mensaje")
    if isinstance(n, int) and not isinstance(n, bool):
        # Las reglas de los primeros mensajes miran los 3 primeros y decían «su primer
        # mensaje» en los tres: el 21-dic-2026 llamó así a un sticker que era el
        # segundo (L80). Con el número en el payload, la variante `.n` dice cuál era.
        base = (f"rule.{rule}.normal" if rule == "first_msg_media"
                and datos.get("is_suspicious") is False else f"rule.{rule}")
        exp = _con_datos(f"{base}.n", cual=orden.cual_mensaje(n))
        if exp:
            return exp
    if rule == "first_msg_media" and datos.get("is_suspicious") is False:
        # La frase de siempre dice «con un perfil sospechoso». El 17-dic-2026 salió con
        # un perfil normal, y lo contrario estaba escrito en este mismo payload (L79).
        return _con_datos("rule.first_msg_media.normal")
    if rule in ("jfm_fast", "jfm_too_fast") and isinstance(datos.get("delta_s"), (int, float)):
        return _con_datos(f"rule.{rule}.segundos", n=int(datos["delta_s"]))
    if rule == "web_spam" and datos.get("familia"):
        return _con_datos("rule.web_spam.familia", familia=t(f"web_spam.{datos['familia']}"),
                          hosts=", ".join(datos.get("hosts") or [])[:120])
    if rule != "investment_scam":
        return ""
    if datos.get("multiplier") or datos.get("skeptic_flip"):
        return ""                       # es el testimonio: vale la frase de siempre
    if datos.get("casino_bonus"):
        clave = "rule.investment_scam.casino"
    elif datos.get("crypto_giveaway"):
        clave = "rule.investment_scam.sorteo"
    else:
        return ""
    return _con_datos(clave)


def explain(rule: str, payload: dict | None = None) -> str:
    """Explicación comprensible de una regla (o combinación `a+b`). '' si no se conoce.

    Con `payload` (el de la decisión: `{regla: datos del detector}`) elige la variante
    que describe lo que pasó y dice si el texto se leyó en una imagen.
    """
    if not rule:
        return ""
    por_regla = payload if isinstance(payload, dict) else {}
    seen: list[str] = []
    de_imagen = False
    for part in rule.split("+"):
        part = part.strip()
        datos = por_regla.get(part)
        exp = _variante(part, datos) or _text(part)
        if exp and exp not in seen:
            seen.append(exp)
            de_imagen = de_imagen or (isinstance(datos, dict) and bool(datos.get("de_imagen")))
    if not seen:
        return ""
    texto = seen[0] if len(seen) == 1 else " · ".join(seen)
    if de_imagen:
        sufijo = t("rule.sufijo_imagen")
        if sufijo != "rule.sufijo_imagen":
            texto += " " + sufijo
    return texto
