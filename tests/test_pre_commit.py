"""El pre-commit comprueba la carpeta de trabajo: tiene que ser lo mismo que se va a guardar."""
import shutil
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / ".githooks" / "pre-commit"


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, capture_output=True, text=True)

    git("init", "-q")
    git("config", "user.email", "t@t")
    git("config", "user.name", "t")
    git("config", "core.hooksPath", ".githooks")
    for d in (".githooks", "scripts", "src", "docs"):
        (tmp_path / d).mkdir()
    shutil.copy(HOOK, tmp_path / ".githooks" / "pre-commit")
    verificar = tmp_path / "scripts" / "verificar.sh"
    verificar.write_text("#!/bin/bash\necho pasada >> pasadas.txt\n")
    verificar.chmod(0o755)
    (tmp_path / "src" / "a.py").write_text("a = 1\n")
    git("add", ".githooks", "scripts", "src")
    assert git("commit", "-qm", "uno").returncode == 0
    (tmp_path / "src" / "a.py").write_text("a = 2\n")
    return tmp_path, git


def _pasadas(ruta):
    return len((ruta / "pasadas.txt").read_text().splitlines())


def test_un_fichero_olvidado_no_pasa_por_bueno(repo):
    """Sin esto la suite salía en verde aquí y en rojo para quien clonara."""
    ruta, git = repo
    (ruta / "src" / "nuevo.py").write_text("b = 1\n")
    git("add", "src/a.py")
    r = git("commit", "-m", "dos")
    assert r.returncode == 1 and "src/nuevo.py" in r.stderr + r.stdout
    assert _pasadas(ruta) == 1
    git("add", "src/nuevo.py")
    assert git("commit", "-m", "dos").returncode == 0
    assert _pasadas(ruta) == 2


def test_un_cambio_a_medias_tampoco(repo):
    ruta, git = repo
    git("add", "src/a.py")
    (ruta / "src" / "a.py").write_text("a = 3\n")
    r = git("commit", "-m", "dos")
    assert r.returncode == 1 and "src/a.py" in r.stderr + r.stdout


def test_lo_de_fuera_del_codigo_no_molesta(repo):
    ruta, git = repo
    (ruta / "notas.txt").write_text("x")
    assert git("commit", "-am", "dos").returncode == 0


def test_un_documento_con_cifras_tambien_se_comprueba(repo):
    """`test_docs_al_dia` compara los documentos con el código: un commit solo de docs
    con el número mal dejaba `main` en rojo."""
    ruta, git = repo
    git("commit", "-qam", "dos")
    antes = _pasadas(ruta)
    (ruta / "docs" / "ROADMAP.md").write_text("1 tests\n")
    git("add", "docs/ROADMAP.md")
    assert git("commit", "-m", "docs").returncode == 0
    assert _pasadas(ruta) == antes + 1
