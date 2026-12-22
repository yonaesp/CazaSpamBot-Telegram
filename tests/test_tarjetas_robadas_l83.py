"""Anuncios de tarjetas robadas: los delata lo que venden, no el idioma ni la mención (L83)."""
from types import SimpleNamespace

import pytest

from src.detectors import commercial_ad

CASO = ("Daily restocks of 50,000+ high-validity premium cards (75%-95% success rate), featuring built-in smart "
        "checking and precision BIN filtering. Automated validity check at checkout — instant automatic refund for "
        "invalid cards.\xa0 @AuRecc03bot")


def _check(texto, primero=True):
    return commercial_ad.check(SimpleNamespace(text=texto, caption=None), is_first_msg=primero)


@pytest.mark.parametrize("texto", [
    CASO,
    CASO.replace("@AuRecc03bot", ""),
    ("Reposición diaria de más de 50.000 tarjetas premium de alta validez (75%-95% de éxito), con filtrado por BIN. "
     "Comprobación al pagar y reembolso automático de las tarjetas inválidas."),
])
def test_el_anuncio_cae_por_lo_que_vende(texto):
    assert _check(texto).score >= 70


def test_con_su_contacto_es_ban():
    assert _check("Vendo tarjetas con CVV de alta calidad, filtrado por BIN y reembolso de las tarjetas "
                  "inválidas. Mira t.me/loquesea").score >= 100


@pytest.mark.parametrize("texto", [
    "Me han rechazado la tarjeta en la tienda de Microsoft y no me llega el reembolso, ¿a alguien más le pasa?",
    "Pedí el reembolso porque decía que era una tarjeta inválida y el banco me dice que está todo bien",
    "¿Cómo puedo filtrar por bin en el explorador? Tengo la ISO en .bin y .cue y no me la monta Windows",
    "Me clonaron la tarjeta la semana pasada, cuidado con las webs de tarjetas robadas y con los correos raros",
    "Buscando tarjetas gráficas premium de alta gama para jugar en 4K, ¿qué me recomendáis por menos de 500€?",
    "I asked for a refund because the store said invalid card, but my bank says everything is fine with it",
])
@pytest.mark.parametrize("primero", [True, False])
def test_hablar_de_tarjetas_no_es_venderlas(texto, primero):
    assert _check(texto, primero).score == 0
