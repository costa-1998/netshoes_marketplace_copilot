"""Ausência de LangGraph/LangChain no projeto (change 012, task 6.6).

A migração só está completa se o framework antigo não voltar por dependência
transitiva nem por import esquecido. Um ``import langgraph`` num módulo que os
testes não cobrem continuaria funcionando aqui e quebraria a imagem sem
`langgraph` instalado — este teste fecha essa porta.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PACOTES_PROIBIDOS = ("langgraph", "langchain")

DIRETORIOS = ("src", "tests", "scripts")


def _arquivos_python() -> list[Path]:
    arquivos: list[Path] = []
    for nome in DIRETORIOS:
        base = RAIZ / nome
        if base.exists():
            arquivos.extend(base.rglob("*.py"))
    return arquivos


def _imports(caminho: Path) -> set[str]:
    """Nomes de módulo importados no arquivo, via AST (não por regex)."""
    arvore = ast.parse(caminho.read_text(encoding="utf-8"), filename=str(caminho))
    modulos: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            modulos.update(alias.name for alias in no.names)
        elif isinstance(no, ast.ImportFrom) and no.module:
            modulos.add(no.module)
    return modulos


def _eh_proibido(modulo: str) -> bool:
    return any(modulo == p or modulo.startswith(p + ".") for p in PACOTES_PROIBIDOS)


def test_nenhum_modulo_importa_langgraph_ou_langchain() -> None:
    infratores = [
        f"{caminho.relative_to(RAIZ)}: {modulo}"
        for caminho in _arquivos_python()
        for modulo in _imports(caminho)
        if _eh_proibido(modulo)
    ]
    assert infratores == [], f"imports de framework antigo: {infratores}"


def test_pyproject_nao_declara_langgraph_ou_langchain() -> None:
    texto = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    for pacote in PACOTES_PROIBIDOS:
        # A menção em comentário é legítima (documenta a substituição); a
        # declaração como dependência, não.
        assert f'"{pacote}' not in texto, f"pyproject declara {pacote} como dependência"


def test_pyproject_declara_google_adk() -> None:
    texto = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '"google-adk' in texto


def test_google_adk_e_importavel_no_ambiente() -> None:
    """A declaração só vale se o pacote estiver instalado de fato."""
    resultado = subprocess.run(
        [sys.executable, "-c", "import google.adk; print(google.adk.__name__)"],
        capture_output=True,
        text=True,
    )
    assert resultado.returncode == 0, resultado.stderr
