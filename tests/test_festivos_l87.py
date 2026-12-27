"""Bienvenidas según la fecha, también las fiestas que cambian de día cada año (L87)."""
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from src import festivos
from src import verification as v

CID = -100200


@pytest.fixture
def poner(tmp_path, monkeypatch):
    """Crea los ficheros de temporada y dice qué frase sale un día."""
    d = tmp_path / "welcomes"
    d.mkdir()
    monkeypatch.setattr(v, "_WELCOMES_DIR", d)
    (d / f"{CID}.txt").write_text("normal {name}\n", encoding="utf-8")

    def _poner(*tramos):
        for tramo in tramos:
            (d / f"{CID}.{tramo}.txt").write_text(tramo + "\n", encoding="utf-8")

        def sale(dia):
            monkeypatch.setattr(v, "_hoy", lambda: dia)
            return v._load_welcome_pack(CID)[0]
        return sale
    return _poner


# ------------------------------------------------------------------ las fechas

@pytest.mark.parametrize("nombre,dias", [
    # Fechas publicadas, no calculadas con este código.
    ("pascua", [date(2024, 3, 31), date(2025, 4, 20), date(2026, 4, 5), date(2027, 3, 28), date(2028, 4, 16),
                date(2038, 4, 25), date(2049, 4, 18)]),
    ("anochino", [date(2026, 2, 17), date(2027, 2, 6), date(2028, 1, 26), date(2029, 2, 13), date(2030, 2, 3)]),
    ("madre", [date(2026, 5, 3), date(2027, 5, 2), date(2028, 5, 7), date(2033, 5, 1)]),
    ("blackfriday", [date(2024, 11, 29), date(2025, 11, 28), date(2026, 11, 27), date(2027, 11, 26)])])
def test_las_fiestas_que_se_mueven(nombre, dias):
    assert [festivos.MOVILES[nombre](d.year) for d in dias] == dias


def test_la_tabla_china_no_tiene_erratas():
    """Entre dos años nuevos hay 12 o 13 lunas: una cifra bailada da otra cuenta."""
    dias = [festivos.MOVILES["anochino"](a) for a in sorted(festivos._ANO_NUEVO_CHINO)]
    assert all(date(d.year, 1, 21) <= d <= date(d.year, 2, 20) for d in dias)
    assert {(b - a).days for a, b in zip(dias, dias[1:], strict=False)} <= {353, 354, 355, 383, 384, 385}


def test_un_ano_fuera_de_la_tabla_no_rompe_la_bienvenida(poner):
    assert poner("anochino_anochino+1")(date(2060, 2, 2)) == "normal {name}"


@pytest.mark.parametrize("tramo,dentro,fuera", [
    ("pascua-7_pascua", [date(2027, 3, 21), date(2027, 3, 28)], [date(2027, 3, 20), date(2027, 3, 29)]),
    ("pascua-50_pascua-47", [date(2027, 2, 6), date(2027, 2, 9)], [date(2027, 2, 5), date(2027, 2, 10)]),
    ("blackfriday_blackfriday+3", [date(2026, 11, 27), date(2026, 11, 30)], [date(2026, 11, 26), date(2026, 12, 1)]),
    ("12-01_01-06", [date(2026, 12, 1), date(2027, 1, 6)], [date(2026, 11, 30), date(2027, 1, 7)]),
    ("02-20_02-29", [date(2027, 2, 28), date(2028, 2, 29)], [date(2027, 3, 1), date(2028, 3, 1)])])
def test_los_dos_extremos_entran(poner, tramo, dentro, fuera):
    sale = poner(tramo)
    assert [sale(d) for d in dentro] == [tramo] * len(dentro)
    assert [sale(d) for d in fuera] == ["normal {name}"] * len(fuera)


# --------------------------------------------------------- cuando valen varias

def test_dentro_de_la_navidad_cada_fiesta_tiene_su_dia(poner):
    sale = poner("12-01_01-06", "12-28_12-28", "12-31_12-31", "01-01_01-04", "01-06_01-06")
    esperado = {date(2026, 12, 27): "12-01_01-06", date(2026, 12, 28): "12-28_12-28", date(2026, 12, 29): "12-01_01-06",
                date(2026, 12, 31): "12-31_12-31", date(2027, 1, 1): "01-01_01-04", date(2027, 1, 4): "01-01_01-04",
                date(2027, 1, 5): "12-01_01-06", date(2027, 1, 6): "01-06_01-06", date(2027, 1, 7): "normal {name}"}
    assert {d: sale(d) for d in esperado} == esperado


def test_a_igual_duracion_gana_la_que_se_mueve(poner):
    # En 2033 el Día de la Madre cae en 1 de mayo: ese año solo tiene ese día.
    sale = poner("05-01_05-01", "madre_madre")
    assert sale(date(2033, 5, 1)) == "madre_madre"
    assert sale(date(2032, 5, 1)) == "05-01_05-01"


@pytest.mark.parametrize("malo", ["13-45_13-46", "pascuas_pascuas", "navidad_12-25", "12-1_12-6", "pascua7_pascua", "_"])
def test_un_nombre_que_no_se_entiende_se_dice_y_no_estorba(poner, caplog, malo):
    sale = poner(malo, "12-24_12-25")
    assert sale(date(2026, 12, 25)) == "12-24_12-25"
    assert f"{CID}.{malo}.txt" in caplog.text


def test_la_plantilla_y_las_frases_de_siempre_no_son_fechas(poner, caplog):
    sale = poner("plantilla")
    assert sale(date(2026, 12, 25)) == "normal {name}"
    assert not caplog.text


# --------------------------------------------------------- lo que hay puesto aquí

def test_los_ficheros_de_esta_instalacion_se_entienden():
    """En un clon limpio no hay ninguno: los de cada grupo no se suben."""
    for ruta in (Path(__file__).parent.parent / "config" / "welcomes").glob("*.*_*.txt"):
        tramo = re.sub(r"^-?\w+\.|\.txt$", "", ruta.name)
        hoy = date(2027, 1, 1)
        assert any(festivos.duracion_si_toca(tramo, hoy + timedelta(days=n)) for n in range(366)), ruta.name
        for frase in v._read_phrase_file(ruta):
            assert frase.count("{name}") == 1, f"{ruta.name}: {frase}"
