"""Guarda: testes unitários não podem depender das fixtures em disco.

As fixtures CSV estão no ``.gitignore`` e não existem no CI. Um teste unitário
que construa o adapter CSV com os caminhos default passa localmente e falha no
ambiente limpo com ``FileNotFoundError`` — exatamente o que derrubou o PR #3.
Testes que precisam de CSV devem construir o arquivo em ``tmp_path`` ou injetar
uma porta em memória.
"""

from __future__ import annotations

from pathlib import Path

DIRETORIO_UNIT = Path(__file__).resolve().parent

#: Caminho default das fixtures, que só existe na máquina de quem as gerou.
_REFERENCIA_PROIBIDA = "tests/fixtures"


def test_nenhum_teste_unitario_referencia_as_fixtures() -> None:
    infratores: list[str] = []
    for arquivo in sorted(DIRETORIO_UNIT.glob("test_*.py")):
        if arquivo.name == Path(__file__).name:
            continue
        texto = arquivo.read_text(encoding="utf-8")
        if _REFERENCIA_PROIBIDA in texto:
            infratores.append(arquivo.name)
    assert infratores == [], (
        "testes unitários não podem usar as fixtures gitignoradas; "
        f"use tmp_path ou uma porta em memória: {infratores}"
    )


def test_settings_default_aponta_para_fixtures_ausentes_no_ci() -> None:
    """Documenta o motivo da guarda: o default é justamente o caminho proibido."""
    from kam_agent.config import Settings

    settings = Settings()
    assert str(settings.mock_data_path).startswith(_REFERENCIA_PROIBIDA)
