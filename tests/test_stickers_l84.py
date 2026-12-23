"""Un anuncio en chino dibujado en un sticker cae como si estuviera escrito (L84)."""
import asyncio
import io
from types import SimpleNamespace as NS

import pytest
from PIL import Image

from src import handlers, ocr
from src.detectors import Hit

ANUNCIO = "足球红单百家乐稳台进群免费领,点击包进群"
CFG = NS(non_latin_ratio_threshold=0.3, ban_score=100, kick_score=70, mute_score=40, url_blocklist=[])


def _sticker(animado=False, video=False):
    return NS(photo=None, document=None, text=None, caption=None, chat_id=-1, message_id=5, chat=NS(id=-1),
              sticker=NS(file_id="s", file_size=40230, is_animated=animado, is_video=video))


def _webp(color=(0, 0, 0, 0)):
    b = io.BytesIO()
    Image.new("RGBA", (512, 504), color).save(b, "WEBP")
    return b.getvalue()


@pytest.fixture
def caso(monkeypatch):
    estado = NS(chino=ANUNCIO, agotada=False, normal="", permitidos=["latin"])

    async def leer_sticker(datos):
        return estado.chino, estado.agotada

    async def normal(datos, *, preparar=False, tope=None):
        return estado.normal, False
    monkeypatch.setattr(ocr, "leer_sticker", leer_sticker)
    monkeypatch.setattr(ocr, "leer_con_estado", normal)
    monkeypatch.setattr(handlers, "_chat_allowed_scripts", lambda db, c, cfg: estado.permitidos)
    monkeypatch.setattr(handlers, "_juzgar_texto_de_imagen", lambda *a, **k: [])
    estado.juzgar = lambda msg=None, primero=True: asyncio.run(
        handlers._leer_y_juzgar(None, CFG, msg or _sticker(), NS(id=8), _webp(), primero=primero))
    return estado


def test_el_anuncio_en_chino_es_ban(caso):
    _texto, hits, agotada = caso.juzgar()
    (hit,) = hits
    assert hit.rule == "non_allowed_script" and hit.score >= CFG.ban_score and not agotada
    assert hit.payload["de_imagen"] and hit.payload["texto_imagen"] == ANUNCIO


@pytest.mark.parametrize("chino", ["", "击", "一一", "大人天一二三四"])      # lo que da un dibujo normal: 2 como mucho
def test_un_sticker_normal_no_cae(caso, chino):
    caso.chino = chino
    assert caso.juzgar()[1] == []


def test_si_el_grupo_permite_el_chino_no_cae(caso):
    caso.permitidos = ["latin", "han"]
    assert caso.juzgar()[1] == []


def test_sin_tiempo_no_es_que_este_limpio(caso):
    caso.chino, caso.agotada = "", True
    assert caso.juzgar()[1:] == ([], True)


def test_lo_que_pone_en_espanol_tambien_se_juzga(caso, monkeypatch):
    caso.chino, caso.normal = "", "vendo cuentas hackeadas"
    hit = Hit(rule="commercial_ad", score=100, reason="x", payload={})
    monkeypatch.setattr(handlers, "_juzgar_texto_de_imagen", lambda *a, **k: [hit])
    assert caso.juzgar()[1] == [hit]


@pytest.mark.parametrize("msg", [_sticker(animado=True), _sticker(video=True)])
def test_los_que_se_mueven_no_se_leen(msg):
    assert handlers._sticker_fijo(msg) is None


def test_una_foto_no_pasa_por_la_lectura_en_chino():
    """La etiqueta en chino de un aparato es una foto normal en un grupo de domótica."""
    msg = _sticker()
    msg.photo = [object()]
    assert handlers._sticker_fijo(msg) is None


def test_solo_cuenta_lo_que_se_lee_con_seguridad():
    def fila(conf, texto):
        return "\t".join(["5", "1", "1", "1", "1", "1", "0", "0", "9", "9", conf, texto])
    tsv = "\n".join(["cabecera", fila("96.1", "足球"), fila("41", "红单"), fila("-1", ""), "rota", fila("70", "进群")])
    assert ocr._palabras_seguras(tsv) == "足球进群"


def test_lo_transparente_queda_en_blanco():
    im = Image.open(io.BytesIO(ocr._aplanar_sincrono(_webp(), 0.5)))
    assert im.size == (256, 252) and im.mode == "L" and im.getpixel((0, 0)) == 255


def test_sin_el_idioma_chino_no_se_lee_y_no_falla(monkeypatch):
    monkeypatch.setattr(ocr, "disponible", lambda: True)
    monkeypatch.setattr(ocr, "_instalados", lambda: {"spa", "eng"})
    assert asyncio.run(ocr.leer_sticker(_webp())) == ("", False)


def test_un_fichero_roto_no_tumba_nada(monkeypatch):
    monkeypatch.setattr(ocr, "disponible", lambda: True)
    monkeypatch.setattr(ocr, "_instalados", lambda: {"chi_sim"})
    assert asyncio.run(ocr.leer_sticker(b"no es una imagen")) == ("", False)
    assert asyncio.run(ocr.aplanar(b"no es una imagen")) == b"no es una imagen"
