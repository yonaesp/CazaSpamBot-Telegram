"""Histórico del tráfico del repo y estimación de copias en marcha (L70)."""
from __future__ import annotations

import json

import pytest

from scripts import traffic_log as tl
from src import actualizaciones as act


def test_el_contador_se_llama_igual_en_el_bot_y_en_el_registro():
    assert tl._CONTADOR == act.FICHERO_CONTADOR


def test_foto_solo_mira_el_contador():
    f = tl._foto({"stargazers_count": 3, "forks_count": 1}, [
        {"tag_name": "v1.7.0", "assets": [{"name": "update-check.json", "download_count": 9},
                                          {"name": "otro.zip", "download_count": 500}]},
        {"tag_name": "v1.6.0", "assets": []}])
    assert f == {"stars": 3, "forks": 1, "checks": {"v1.7.0": 9}}


@pytest.mark.parametrize("fotos,esperado", [
    # 14 descargas más en 7 días: unas 2 copias.
    ({"2026-12-14": {"checks": {"v1.7.0": 7}}, "2026-12-21": {"checks": {"v1.7.0": 21}}},
     [("2026-12-21", 2.0)]),
    # A mitad de semana sale otra versión: se suman las dos.
    ({"2026-12-14": {"checks": {"v1.7.0": 7}},
      "2026-12-21": {"checks": {"v1.7.0": 10, "v1.8.0": 4}}}, [("2026-12-21", 1.0)]),
    # Una versión borrada no resta.
    ({"2026-12-14": {"checks": {"v1.7.0": 70}}, "2026-12-21": {"checks": {"v1.8.0": 7}}},
     [("2026-12-21", 1.0)]),
    # Sin contador publicado no se dice «0 copias»: no se sabe.
    ({"2026-12-07": {"checks": {}}, "2026-12-14": {"checks": {}}}, []),
    ({"2026-12-07": {"checks": {}}}, []),
])
def test_copias(fotos, esperado):
    assert tl._copias(fotos) == esperado


def test_un_historico_corrupto_se_aparta_y_no_se_pisa(tmp_path, monkeypatch, capsys):
    ruta = tmp_path / "history.json"
    ruta.write_text('{"views": {"2026-07-08"')
    monkeypatch.setattr(tl, "_HIST", ruta)
    assert tl._load() == {"views": {}, "clones": {}}
    (aparte,) = tmp_path.glob("history.corrupto-*.json")
    assert aparte.read_text() == '{"views": {"2026-07-08"' and not ruta.exists()
    assert "AVISO" in capsys.readouterr().err


def test_main_guarda_trafico_y_totales(tmp_path, monkeypatch):
    ruta = tmp_path / "traffic" / "history.json"
    monkeypatch.setattr(tl, "_HIST", ruta)
    monkeypatch.setattr(tl, "_repo_slug", lambda: "x/y")
    monkeypatch.setattr(tl.sys, "argv", ["traffic_log"])
    dia = {"timestamp": "2026-12-07T00:00:00Z", "count": 4, "uniques": 2}
    respuestas = {
        "repos/x/y/traffic/views": {"views": [dia]}, "repos/x/y/traffic/clones": {"clones": [dia]},
        "repos/x/y": {"stargazers_count": 1, "forks_count": 0},
        "repos/x/y/releases?per_page=100": []}
    monkeypatch.setattr(tl, "_gh", respuestas.__getitem__)
    tl.main()
    h = json.loads(ruta.read_text())
    assert h["views"] == h["clones"] == {"2026-12-07": {"count": 4, "uniques": 2}}
    assert list(h["totals"].values()) == [{"stars": 1, "forks": 0, "checks": {}}]
    assert not list(ruta.parent.glob("*.tmp"))
