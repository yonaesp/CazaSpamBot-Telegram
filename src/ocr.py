"""Leer el texto que va DENTRO de una imagen.

Un cartel publicitario es, para el bot, un mensaje vacío: ningún detector de
contenido tiene nada que mirar. Caso que lo motivó (6-sep-2026, Windows 11): una
imagen ofreciendo «INSTALACIÓN Y ACTIVACIÓN DE SOFTWARE — Windows, Office,
Photoshop, AutoCAD (todas las versiones) — ESCRÍBEME POR INTERNO», sin una sola
letra en el mensaje. Con el texto extraído puntúa 105 y cae; sin él, nada.

## Por qué Tesseract y no otra cosa

Medido sobre esa imagen (168 KB): **0,61 s** y sin GPU. EasyOCR y PaddleOCR son
más precisos con fotos difíciles, pero arrastran PyTorch u ONNX, cientos de megas
y mucha más RAM, y aquí el texto es grande y con contraste: el caso más fácil que
existe para un OCR.

El volumen tampoco lo justifica: en este despliegue hay **2 primeros mensajes al
día**, así que aunque todos llevaran foto serían **~1 segundo de CPU diario**.

## Lo que hace que sea seguro tenerlo en producción

- **No decide nada.** Solo aporta texto; los detectores de siempre lo juzgan con
  sus mismos umbrales. Una foto de un ordenador sin letras da texto vacío o ruido
  y puntúa 0, exactamente igual que antes.
- **Corre en un hilo aparte** (`run_in_executor`). PTB procesa los updates de uno
  en uno: 0,61 s bloqueando el bucle son 0,61 s sin moderar nada más.
- **Tope duro de tiempo.** Una imagen enorme o retorcida no puede colgar el bot.
- **Sin Tesseract instalado, el bot funciona igual**: se registra una vez y no se
  vuelve a intentar. Es una mejora opcional, no una dependencia dura.
- **Solo donde importa**: primeros mensajes con imagen, que es donde llega este
  spam. No se pasa OCR a cada foto del grupo.

## La foto de una pantalla (L68)

Una foto hecha con el móvil a una pantalla sale torcida y, si la web está en modo
oscuro, con letra clara sobre fondo negro: lo peor para Tesseract. Caso real
(27-nov-2026): el timo del «casino de MrBeast», torcido 5°; de 9 frases clave se
leían 3. `leer(..., preparar=True)` la pasa a grises, la invierte si es oscura, la
agranda si es pequeña y la endereza antes de leer: 9 de 9. Con los modelos precisos
de Tesseract (`tessdata_best`) no se ganaba nada. Hace falta Pillow; sin él, la
segunda lectura no se hace y todo sigue como antes.
"""
from __future__ import annotations

import asyncio
import io
import logging
import os
import shutil
import subprocess
import tempfile

log = logging.getLogger(__name__)

# Tope por imagen. Medido: 0,61 s en el caso real; con 8 s cabe una imagen mucho
# mayor sin que un caso patológico llegue a notarse.
TIMEOUT_S = 8.0

# Tope del reintento que va fuera de la ruta del update (L73): ahí no se frena a
# nadie, así que puede esperar a que la máquina respire.
TIMEOUT_REINTENTO_S = 60.0

# Hilos de Tesseract (L73). Con los 4 que abre por defecto, cuando la CPU está
# disputada los hilos se pasan el tiempo esperándose: medido con la misma imagen y un
# solo núcleo, 10,1 s con 4 hilos y 1,1 s con uno; con tres procesos compitiendo, más
# de 60 s (no acabó) frente a 12 s. Sin carga tarda lo mismo de las dos formas. Así se
# perdió una lectura el 8-dic-2026. `OMP_THREAD_LIMIT` en el entorno lo cambia.
HILOS = "1"


class Agotada(Exception):
    """Tesseract no acabó a tiempo: no se sabe qué pone la imagen (no es «sin texto»)."""

# Imágenes más grandes que esto no se leen: una foto de móvil normal no llega, y
# descargar y procesar algo enorme en la ruta de moderación no compensa.
MAX_BYTES = 5 * 1024 * 1024

# Códigos de idioma de Tesseract, que NO son los de dos letras del bot.
_TESS = {
    "es": "spa", "en": "eng", "pt": "por", "fr": "fra", "de": "deu", "it": "ita",
    "ru": "rus", "uk": "ukr", "ar": "ara", "zh": "chi_sim", "ja": "jpn",
    "ko": "kor", "tr": "tur", "pl": "pol", "nl": "nld", "ro": "ron",
}


def idiomas() -> str:
    """Idiomas del OCR, derivados de los que ya usa el bot para sus listas.

    Se reutiliza `wordlists.active_langs()` (idioma activo + inglés, o lo que diga
    `BLACKLIST_LANGS`) en vez de tener una lista aparte: si alguien modera una
    comunidad en portugués y añade `pt` a sus listas negras, no tiene sentido que
    el OCR siga leyendo solo en español.

    Se filtran los que Tesseract no tenga instalados: pedirle un idioma que le
    falta hace que falle la llamada ENTERA y no lea nada, ni siquiera en los
    idiomas que sí tiene. `OCR_LANGS` lo sustituye por completo para quien quiera
    fijarlo a mano (formato de Tesseract: `spa+eng`).
    """
    fijado = (os.getenv("OCR_LANGS") or "").strip()
    if fijado:
        return fijado
    try:
        from .wordlists import active_langs
        quiere = [_TESS.get(c) for c in active_langs()]
    except Exception:  # noqa: BLE001
        quiere = ["spa", "eng"]
    hay = _instalados()
    usables = [c for c in quiere if c and (not hay or c in hay)]
    return "+".join(dict.fromkeys(usables)) or "eng"


def _instalados() -> set:
    """Idiomas que Tesseract tiene de verdad. Vacío si no se puede saber."""
    global _IDIOMAS_INSTALADOS
    if _IDIOMAS_INSTALADOS is None:
        try:
            r = subprocess.run(["tesseract", "--list-langs"],
                               capture_output=True, timeout=10, text=True)
            _IDIOMAS_INSTALADOS = {
                ln.strip() for ln in r.stdout.splitlines()[1:] if ln.strip()}
        except (OSError, subprocess.SubprocessError):
            _IDIOMAS_INSTALADOS = set()
    return _IDIOMAS_INSTALADOS


_IDIOMAS_INSTALADOS: set | None = None

# Menos de esto es ruido de bordes y logos, no un texto que juzgar.
MIN_CARACTERES = 12

_disponible: bool | None = None


def disponible() -> bool:
    """¿Está Tesseract en el sistema? Se comprueba una vez y se recuerda."""
    global _disponible
    if _disponible is None:
        _disponible = shutil.which("tesseract") is not None
        if not _disponible:
            log.info("OCR: tesseract no está instalado; las imágenes no se leen")
    return _disponible


def _leer_sincrono(datos: bytes, tope: float | None = None) -> str:
    """Ejecuta Tesseract sobre los bytes de la imagen. Corre en un hilo.

    Lanza `Agotada` si no acaba a tiempo: eso no es una imagen sin texto, y quien
    llama tiene que poder distinguirlo (L73).
    """
    entorno = dict(os.environ)
    entorno.setdefault("OMP_THREAD_LIMIT", HILOS)
    with tempfile.TemporaryDirectory() as tmp:
        entrada = os.path.join(tmp, "img")
        with open(entrada, "wb") as f:
            f.write(datos)
        salida = os.path.join(tmp, "out")
        try:
            r = subprocess.run(
                ["tesseract", entrada, salida, "-l", idiomas(), "--psm", "6"],
                capture_output=True, timeout=tope or TIMEOUT_S, check=False, env=entorno,
            )
        except subprocess.TimeoutExpired as exc:
            raise Agotada(f"Tesseract no acabó en {exc.timeout:.0f} s") from exc
        except OSError as exc:
            log.warning("OCR: no se pudo ejecutar Tesseract (%s)", exc)
            return ""
        try:
            with open(salida + ".txt", encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            # Tesseract no dejó salida: un formato que no entiende o un idioma que falta.
            error = (r.stderr or b"").decode("utf-8", "replace").strip().splitlines()
            log.warning("OCR: Tesseract no leyó la imagen (rc=%s): %s",
                        r.returncode, error[-1][:200] if error else "sin mensaje")
            return ""


# Preparar la imagen (L68). Un ancho menor que este se agranda: Tesseract lee mejor
# letras de unos 30 píxeles de alto, y una captura de móvil comprimida no llega.
ANCHO_MIN = 1400
# Más oscura que esto (0 negro, 255 blanco) = modo oscuro: se invierte.
OSCURA = 110
# Inclinación que se busca, en grados, y el paso. Una foto a una pantalla no pasa
# de unos 10°; lo que esté más torcido es otra cosa y se deja como está.
GIRO_MAX = 12.0
GIRO_PASO = 0.5
# Por debajo de esto no se endereza: el giro emborrona más de lo que arregla.
GIRO_MIN = 1.0


def _inclinacion(gris) -> float:
    """Grados que hay que girar la imagen para que las líneas queden horizontales.

    Perfil de proyección: con las líneas rectas, la media de cada fila alterna entre
    filas de letra (oscuras) y huecos (claros), y la varianza entre filas es máxima.
    La media por fila sale de reducir la imagen a 1 píxel de ancho (en C, rápido).
    """
    from PIL import Image
    peque = gris.copy()
    peque.thumbnail((700, 700))
    mejor, mejor_var = 0.0, -1.0
    var_recta = None
    pasos = int(GIRO_MAX / GIRO_PASO)
    for i in range(-pasos, pasos + 1):
        angulo = i * GIRO_PASO
        girada = peque.rotate(angulo, resample=Image.BILINEAR, fillcolor=255)
        # `tobytes` y no `getdata`, que Pillow quita en la 14: en grises, un byte por fila.
        filas = list(girada.resize((1, girada.height), Image.BOX).tobytes())
        media = sum(filas) / len(filas)
        var = sum((f - media) ** 2 for f in filas)
        if angulo == 0:
            var_recta = var
        if var > mejor_var:
            mejor, mejor_var = angulo, var
    # Si girar apenas mejora sobre dejarla recta, es ruido: no se toca.
    if var_recta and mejor_var < var_recta * 1.05:
        return 0.0
    return mejor


def _preparar_sincrono(datos: bytes) -> bytes | None:
    """La imagen en grises, invertida si es oscura, agrandada y enderezada.

    None si no hay nada que cambiar o no se puede (sin Pillow, formato raro): la
    segunda lectura solo vale la pena si la imagen es distinta de la primera.
    """
    try:
        from PIL import Image, ImageOps, ImageStat
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(datos)) as im:
            if im.width * im.height > 40_000_000:
                return None
            im = im.convert("RGBA")
            fondo = Image.new("RGBA", im.size, (255, 255, 255, 255))
            gris = ImageOps.grayscale(Image.alpha_composite(fondo, im))
        cambios = []
        if ImageStat.Stat(gris).mean[0] < OSCURA:
            gris = ImageOps.invert(gris)
            cambios.append("invertida")
        angulo = _inclinacion(gris)
        if abs(angulo) < GIRO_MIN:
            angulo = 0.0
        # Solo agrandar no cambia nada (medido: 3 de 9 frases, igual que sin tocarla),
        # y una segunda lectura cuesta un segundo: sin inversión ni giro, no se hace.
        if not cambios and not angulo:
            return None
        if gris.width < ANCHO_MIN:
            factor = min(3.0, ANCHO_MIN / gris.width)
            gris = gris.resize((round(gris.width * factor), round(gris.height * factor)),
                               Image.LANCZOS)
            cambios.append(f"x{factor:.1f}")
        if angulo:
            gris = gris.rotate(angulo, resample=Image.BICUBIC, expand=True, fillcolor=255)
            cambios.append(f"{angulo:+.1f}°")
        log.info("OCR: imagen preparada (%s)", ", ".join(cambios))
        salida = io.BytesIO()
        gris.save(salida, "PNG")
        return salida.getvalue()
    except Exception as exc:  # noqa: BLE001 — una imagen rara no puede tumbar nada
        log.info("OCR: no se pudo preparar la imagen (%s)", exc)
        return None


def _leer_preparada_sincrono(datos: bytes, tope: float | None = None) -> str:
    preparada = _preparar_sincrono(datos)
    if not preparada:
        return ""
    return _leer_sincrono(preparada, tope) if tope else _leer_sincrono(preparada)


# Stickers (L84). El modelo chino «ve» letras chinas en cualquier dibujo (65 de 98 stickers
# normales), pero casi nunca seguro de ellas: con confianza >= 70, un anuncio da 19 y los
# normales, 2 como mucho. Solo chino: el modelo ruso leería «COCHE» en cirílico.
STICKER_IDIOMA = "chi_sim"
STICKER_CONFIANZA = 70.0


def _aplanar_sincrono(datos: bytes, escala: float = 1.0) -> bytes:
    """El sticker en grises sobre fondo blanco: lo transparente se leería como negro."""
    import io

    from PIL import Image
    with Image.open(io.BytesIO(datos)) as original:
        if original.width * original.height > 4_000_000:
            return b""
        im = original.convert("RGBA")
    fondo = Image.new("RGB", im.size, "white")
    fondo.paste(im, mask=im.getchannel("A"))
    gris = fondo.convert("L")
    if escala != 1.0:
        gris = gris.resize((max(1, int(gris.width * escala)), max(1, int(gris.height * escala))),
                           Image.Resampling.LANCZOS)
    salida = io.BytesIO()
    gris.save(salida, "PNG")
    return salida.getvalue()


def _palabras_seguras(tsv: str) -> str:
    """El texto del TSV de Tesseract del que está seguro (`STICKER_CONFIANZA`)."""
    seguras = []
    for linea in tsv.splitlines()[1:]:
        campos = linea.split("\t")
        try:
            if len(campos) == 12 and float(campos[10]) >= STICKER_CONFIANZA:
                seguras.append(campos[11])
        except ValueError:
            continue
    return "".join(seguras).strip()


def _leer_sticker_sincrono(datos: bytes) -> str:
    # A mitad de tamaño lee mejor las letras gigantes de un sticker (19 frente a 16).
    plana = _aplanar_sincrono(datos, 0.5)
    if not plana:
        return ""
    entorno = dict(os.environ)
    entorno.setdefault("OMP_THREAD_LIMIT", HILOS)
    try:
        r = subprocess.run(["tesseract", "-", "-", "-l", STICKER_IDIOMA, "--psm", "6", "tsv"],
                           input=plana, capture_output=True, timeout=TIMEOUT_S, check=False,
                           env=entorno)
    except subprocess.TimeoutExpired as exc:
        raise Agotada(f"Tesseract no acabó en {exc.timeout:.0f} s") from exc
    if r.returncode != 0:
        log.warning("OCR: Tesseract no leyó el sticker (rc=%s)", r.returncode)
        return ""
    return _palabras_seguras(r.stdout.decode("utf-8", "replace"))


async def leer_sticker(datos: bytes) -> tuple[str, bool]:
    """`(texto en chino que se lee con seguridad, agotada)`. Nunca lanza (L84)."""
    if (not datos or len(datos) > MAX_BYTES or not disponible()
            or STICKER_IDIOMA not in _instalados()):
        return "", False
    try:
        return await asyncio.wait_for(asyncio.get_running_loop().run_in_executor(
            None, _leer_sticker_sincrono, datos), TIMEOUT_S + 2), False
    except (asyncio.TimeoutError, Agotada) as exc:
        log.warning("OCR: se agotó el tiempo leyendo un sticker (%s)", exc)
        return "", True
    except Exception as exc:  # noqa: BLE001 — jamás puede tumbar la moderación
        log.warning("OCR: fallo inesperado leyendo un sticker (%s)", exc)
        return "", False


async def aplanar(datos: bytes) -> bytes:
    """El sticker listo para la lectura normal; tal cual si no se puede preparar."""
    try:
        return await asyncio.get_running_loop().run_in_executor(
            None, _aplanar_sincrono, datos) or datos
    except Exception as exc:  # noqa: BLE001
        log.debug("OCR: no se pudo aplanar el sticker: %s", exc)
        return datos


async def leer(datos: bytes, *, preparar: bool = False) -> str:
    """Texto de la imagen, o cadena vacía. Nunca lanza.

    Vacío significa «no hay texto que juzgar», y quien llama debe tratarlo como
    ausencia de información: jamás como «la imagen está limpia».

    Con `preparar=True` la lee enderezada e invertida si hace falta (L68), y da
    vacío si la imagen no necesitaba nada: esa lectura sería la misma que la normal.
    """
    return (await leer_con_estado(datos, preparar=preparar))[0]


async def leer_con_estado(datos: bytes, *, preparar: bool = False,
                          tope: float | None = None) -> tuple[str, bool]:
    """`(texto, agotada)`. Nunca lanza.

    `agotada` es True si Tesseract no acabó a tiempo: el texto vacío NO quiere decir
    entonces que la imagen no tenga letras, sino que no se sabe (L73). `tope` cambia
    los segundos que se le dan a Tesseract (por defecto, `TIMEOUT_S`).
    """
    if not datos or len(datos) > MAX_BYTES or not disponible():
        return "", False
    trabajo = _leer_preparada_sincrono if preparar else _leer_sincrono
    argumentos = (datos, tope) if tope else (datos,)
    # Preparar la imagen cuesta menos de un segundo, pero va fuera del tope de Tesseract.
    espera = (tope or TIMEOUT_S) + (4 if preparar else 2)
    try:
        bucle = asyncio.get_running_loop()
        texto = await asyncio.wait_for(
            bucle.run_in_executor(None, trabajo, *argumentos), espera)
    except (asyncio.TimeoutError, Agotada) as exc:
        log.warning("OCR: se agotó el tiempo leyendo una imagen (%s)",
                    exc or f"{espera:.0f} s")
        return "", True
    except Exception as exc:  # noqa: BLE001 — jamás puede tumbar la moderación
        log.warning("OCR: fallo inesperado (%s)", exc)
        return "", False
    limpio = " ".join(texto.split())
    return (limpio if len(limpio) >= MIN_CARACTERES else ""), False
