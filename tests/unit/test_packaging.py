"""O template do card está no pacote por declaração (change 007, design D4).

Este teste existe porque o `recommendation_card.html` já entrava no wheel — mas
por consequência do hatchling varrer o pacote, não por declaração. Enquanto
nada excluísse o arquivo, a diferença era invisível.

O caso que separa "funciona" de "está garantido" é o de exclusão por VCS: com
uma regra que ignora `*.html`, o hatchling deixa o arquivo de fora — a menos
que ele esteja declarado em `artifacts`. É esse cenário que o teste reproduz,
porque é o único em que a declaração tem efeito observável.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
TEMPLATE = "kam_agent/templates/recommendation_card.html"
#: Página do simulador (change 008). Entra no wheel pela mesma declaração
#: `artifacts`, e o caso abaixo garante que não ficou de fora.
TEMPLATE_SIMULADOR = "kam_agent/templates/whatsapp_simulator.html"
#: Instruções do modelo (change 011). Mesmo risco, mesmo mecanismo: sem a
#: declaração, um `.gitignore` com `*.txt` as tira do wheel e o adapter falha
#: só na imagem publicada.
PROMPTS = (
    "kam_agent/prompts/router_instructions.txt",
    "kam_agent/prompts/kam_consultative_instructions.txt",
)


def _construir_wheel(origem: Path, destino: Path) -> Path:
    """Constrói o wheel sem resolver dependências nem isolar o build (rápido)."""
    resultado = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            "--no-deps",
            "--no-build-isolation",
            "-w",
            str(destino),
            ".",
        ],
        cwd=origem,
        capture_output=True,
        text=True,
        timeout=180,
    )
    if resultado.returncode != 0:
        raise AssertionError(
            f"falha ao construir o wheel:\nstdout:\n{resultado.stdout}\nstderr:\n{resultado.stderr}"
        )
    wheels = list(destino.glob("*.whl"))
    assert wheels, "nenhum wheel foi produzido"
    return wheels[0]


def _projeto_com_exclusao_de_html(destino: Path) -> Path:
    """Cópia mínima do projeto cujo VCS ignora ``*.html``.

    Reproduz o cenário em que a inclusão depende da declaração: sem ela, o
    hatchling respeita a exclusão e o template fica fora do wheel.
    """
    return _projeto_com_exclusao(destino, "*.html\n")


def _projeto_com_exclusao(destino: Path, regra: str) -> Path:
    """Cópia mínima do projeto cujo VCS ignora ``regra``."""
    copia = destino / "projeto"
    copia.mkdir()
    for nome in ("pyproject.toml", "README.md"):
        shutil.copy(RAIZ / nome, copia / nome)
    shutil.copytree(RAIZ / "src", copia / "src")
    subprocess.run(["git", "init", "-q"], cwd=copia, check=True)
    (copia / ".gitignore").write_text(regra, encoding="utf-8")
    return copia


def test_wheel_inclui_template_do_card(tmp_path: Path) -> None:
    wheel = _construir_wheel(RAIZ, tmp_path)
    assert TEMPLATE in zipfile.ZipFile(wheel).namelist(), (
        f"{TEMPLATE} não está no wheel. Verifique `artifacts` em "
        "[tool.hatch.build.targets.wheel] do pyproject.toml."
    )


def test_declaracao_vence_exclusao_por_vcs(tmp_path: Path) -> None:
    """A garantia tem de vir da declaração, não do comportamento do backend.

    Sem `artifacts`, uma regra de VCS que ignora ``*.html`` remove o template
    do pacote — e a aplicação continuaria respondendo texto, com o card
    sumindo em silêncio.
    """
    if shutil.which("git") is None:  # pragma: no cover - depende do ambiente
        import pytest

        pytest.skip("git ausente; o cenário depende de regra de VCS")

    copia = _projeto_com_exclusao_de_html(tmp_path)
    wheel = _construir_wheel(copia, tmp_path / "saida")
    assert TEMPLATE in zipfile.ZipFile(wheel).namelist(), (
        "o template sumiu do wheel quando o VCS o ignora: a declaração "
        "`artifacts` em [tool.hatch.build.targets.wheel] não está valendo"
    )


def test_declaracao_de_templates_esta_no_pyproject() -> None:
    pyproject = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "artifacts" in pyproject
    assert "templates" in pyproject


def test_template_existe_no_repositorio() -> None:
    assert (RAIZ / "src" / "kam_agent" / "templates" / "recommendation_card.html").is_file()


def test_wheel_inclui_template_do_simulador(tmp_path: Path) -> None:
    """A página do simulador precisa viajar no pacote para ser servida.

    `GET /simulador` lê o arquivo do pacote instalado; se ele ficar fora do
    wheel, a rota responde 500 na imagem publicada mesmo funcionando no
    checkout.
    """
    wheel = _construir_wheel(RAIZ, tmp_path)
    assert TEMPLATE_SIMULADOR in zipfile.ZipFile(wheel).namelist(), (
        f"{TEMPLATE_SIMULADOR} não está no wheel. Verifique `artifacts` em "
        "[tool.hatch.build.targets.wheel] do pyproject.toml."
    )


def test_template_do_simulador_existe_no_repositorio() -> None:
    assert (RAIZ / "src" / "kam_agent" / "templates" / "whatsapp_simulator.html").is_file()


def test_wheel_inclui_prompts(tmp_path: Path) -> None:
    """As instruções viajam no wheel: é de lá que o adapter as lê."""
    wheel = _construir_wheel(RAIZ, tmp_path)
    nomes = zipfile.ZipFile(wheel).namelist()
    for prompt in PROMPTS:
        assert prompt in nomes, (
            f"{prompt} não está no wheel. Verifique `artifacts` em "
            "[tool.hatch.build.targets.wheel] do pyproject.toml."
        )


def test_prompts_vencem_exclusao_de_txt_por_vcs(tmp_path: Path) -> None:
    """Com ``*.txt`` ignorado, só a declaração mantém os prompts no pacote."""
    if shutil.which("git") is None:  # pragma: no cover - depende do ambiente
        import pytest

        pytest.skip("git ausente; o cenário depende de regra de VCS")

    copia = _projeto_com_exclusao(tmp_path, "*.txt\n")
    wheel = _construir_wheel(copia, tmp_path / "saida")
    nomes = zipfile.ZipFile(wheel).namelist()
    for prompt in PROMPTS:
        assert prompt in nomes, (
            f"{prompt} sumiu do wheel quando o VCS ignora `*.txt`: a declaração "
            "`artifacts` em [tool.hatch.build.targets.wheel] não está valendo"
        )


def test_declaracao_de_prompts_esta_no_pyproject() -> None:
    pyproject = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "src/kam_agent/prompts/*.txt" in pyproject


def test_prompts_existem_no_repositorio() -> None:
    for prompt in PROMPTS:
        assert (RAIZ / "src" / prompt).is_file()
