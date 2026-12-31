"""La prueba del OCR nuevo guarda fotos sin decidir nada ni estorbar (L91)."""
import ast
import json
from pathlib import Path

from src import ocr_prueba
from src.detectors import Hit


def _cola(tmp_path, monkeypatch, crear=True):
    cola = tmp_path / "cola"
    if crear:
        cola.mkdir()
    monkeypatch.setattr(ocr_prueba, "COLA", cola)
    return cola


def test_sin_la_carpeta_no_hace_nada(tmp_path, monkeypatch):
    cola = _cola(tmp_path, monkeypatch, crear=False)
    assert not ocr_prueba.guardar(-1, 2, 3, b"x", "", [], False) and not cola.exists()


def test_guarda_la_foto_y_lo_que_leyo_tesseract_solo_para_el_bot(tmp_path, monkeypatch):
    cola = _cola(tmp_path, monkeypatch)
    hit = Hit(rule="investment_scam", score=80, reason="r", payload={})
    assert ocr_prueba.guardar(-1, 2, 3, b"foto", "bono", [hit, Hit.none()], False)
    foto, ficha = cola / "-1_2.jpg", json.loads((cola / "-1_2.json").read_text())
    assert foto.read_bytes() == b"foto" and foto.stat().st_mode & 0o777 == 0o600
    assert ficha["user_id"] == 3 and ficha["tesseract"] == {
        "texto": "bono", "agotada": False, "hits": [["investment_scam", 80]]}


def test_la_cola_tiene_tope_y_un_fallo_no_sale(tmp_path, monkeypatch):
    cola = _cola(tmp_path, monkeypatch)
    monkeypatch.setattr(ocr_prueba, "MAX_FOTOS", 1)
    assert ocr_prueba.guardar(-1, 1, 3, b"a", "", [], False)
    assert not ocr_prueba.guardar(-1, 2, 3, b"b", "", [], False)
    assert ocr_prueba.guardar(-1, 1, 3, b"c", "", [], False)        # la relectura de la misma, sí
    assert [p.name for p in cola.glob("*.jpg")] == ["-1_1.jpg"]
    assert not ocr_prueba.guardar(-1, 1, 3, None, "", [], False)    # type: ignore[arg-type]


def test_el_bot_no_carga_el_lector_nuevo_ni_decide_con_el():
    """Condición del admin: nada de memoria permanente. Y la prueba no cambia ninguna decisión."""
    for ruta in Path("src").rglob("*.py"):
        for n in ast.walk(ast.parse(ruta.read_text())):
            nombres = [a.name for a in n.names] if isinstance(n, ast.Import) else (
                [n.module or ""] if isinstance(n, ast.ImportFrom) else [])
            assert not any(x.split(".")[0] in ("rapidocr", "onnxruntime", "cv2") for x in nombres), ruta
    fn = next(n for n in ast.walk(ast.parse(Path("src/handlers.py").read_text()))
              if isinstance(n, ast.AsyncFunctionDef) and n.name == "_leer_y_juzgar")
    llamadas = [n for n in ast.walk(fn) if isinstance(n, ast.Expr) and "ocr_prueba.guardar" in ast.unparse(n)]
    assert len(llamadas) == 1       # se llama a secas: lo que devuelve no lo usa nadie
