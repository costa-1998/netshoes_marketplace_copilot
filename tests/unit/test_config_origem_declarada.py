"""Configuração da origem analítica declarada em três lugares (017, D1).

``config.py``, ``.env.example`` e o manifesto de deploy dizem o mesmo par
dataset/tabela. Enquanto não havia teste, a divergência só aparecia na demo —
com o serviço apontando para uma tabela que não é a que o código espera.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from kam_agent.config import Settings

RAIZ = Path(__file__).resolve().parents[2]


def _valor(texto: str, chave: str) -> str | None:
    """Valor de ``CHAVE=valor`` (env) ou ``CHAVE: valor`` (yaml)."""
    achado = re.search(rf"^\s*{chave}\s*[:=]\s*([^\s,]+)", texto, re.MULTILINE)
    return achado.group(1).strip().strip('"') if achado else None


@pytest.mark.parametrize(
    ("arquivo", "chave"),
    (
        (".env.example", "BQ_DATASET"),
        (".env.example", "BQ_TABLE_MASTER"),
        (".env.example", "BQ_TABLE_SALES"),
        ("deploy/cloudrun.yaml", "BQ_DATASET"),
        ("deploy/cloudrun.yaml", "BQ_TABLE_MASTER"),
        ("deploy/cloudrun.yaml", "BQ_TABLE_SALES"),
        ("deploy/deploy.sh", "BQ_DATASET"),
        ("deploy/deploy.sh", "BQ_TABLE_MASTER"),
        ("deploy/deploy.sh", "BQ_TABLE_SALES"),
    ),
)
def test_origem_declarada_igual_ao_default_do_codigo(arquivo: str, chave: str) -> None:
    settings = Settings()
    esperado = {
        "BQ_DATASET": settings.bq_dataset,
        "BQ_TABLE_MASTER": settings.bq_table_master,
        "BQ_TABLE_SALES": settings.bq_table_sales,
    }[chave]
    texto = (RAIZ / arquivo).read_text(encoding="utf-8")
    assert _valor(texto, chave) == esperado, f"{arquivo}: {chave} divergente"


def test_origem_aponta_para_as_tabelas_publicadas() -> None:
    """A migração da 017 é o ponto: a origem é a ``_V1``, não o protótipo."""
    settings = Settings()
    assert settings.bq_table_master == "seller_master_V1"
    assert settings.bq_table_sales == "seller_sku_sales_V1"
    assert settings.bq_dataset == "netshoes_marketplace_copiloto"
