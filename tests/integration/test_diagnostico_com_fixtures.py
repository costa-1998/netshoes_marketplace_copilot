"""Diagnóstico e simulação sobre as fixtures reais (task 6.1).

As fixtures estão no ``.gitignore``, então este teste se auto-pula quando elas
não existem (caso do CI).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from kam_agent.adapters.mock_seller_data import CsvMockSellerAdapter
from kam_agent.domain.enums import ResultadoGuardrail, TipoRecomendacao
from kam_agent.domain.guardrails import consolidar_top3
from kam_agent.tools.diagnostico import diagnosticar_catalogo_do_seller
from kam_agent.tools.simulador import simular_preco_sku

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
DADOS = FIXTURES / "seller_sku_sales.csv"
MASTER = FIXTURES / "seller_master.csv"

pytestmark = pytest.mark.skipif(
    not (DADOS.exists() and MASTER.exists()),
    reason="fixtures locais ausentes (ignoradas pelo .gitignore)",
)

SELLER = "10024"
DATA_FIM = date(2026, 11, 27)


@pytest.fixture()
def porta() -> CsvMockSellerAdapter:
    return CsvMockSellerAdapter(caminho_dados=DADOS, caminho_master=MASTER)


def test_produz_diagnosticos_para_o_seller(porta: CsvMockSellerAdapter) -> None:
    diags = diagnosticar_catalogo_do_seller(porta, {"id_seller": SELLER}, DATA_FIM)
    assert diags, "esperava diagnósticos com a fixture real"
    assert all(d.sku_pai for d in diags)


def test_nenhuma_reducao_de_preco_com_1p_ativo(porta: CsvMockSellerAdapter) -> None:
    diags = diagnosticar_catalogo_do_seller(porta, {"id_seller": SELLER}, DATA_FIM)
    registros = porta.ler_performance(SELLER, date(2026, 11, 1), DATA_FIM).registros
    skus_1p = {r.sku_filho for r in registros if r.tem_1p}
    violacoes = [
        d
        for d in diags
        if d.sku_filho in skus_1p and d.acao_recomendada is TipoRecomendacao.REDUCAO_PRECO
    ]
    assert violacoes == []


def test_top3_respeita_limite(porta: CsvMockSellerAdapter) -> None:
    diags = diagnosticar_catalogo_do_seller(porta, {"id_seller": SELLER}, DATA_FIM)
    from kam_agent.agents.graph import _recomendar_do_diagnostico

    recomendacoes = [r for d in diags if (r := _recomendar_do_diagnostico(d)) is not None]
    assert len(consolidar_top3(recomendacoes)) <= 3


def test_simulacao_de_preco_do_primeiro_sku(porta: CsvMockSellerAdapter) -> None:
    diags = diagnosticar_catalogo_do_seller(porta, {"id_seller": SELLER}, DATA_FIM)
    alvo = next((d for d in diags if d.sku_filho), None)
    assert alvo is not None
    resultado = simular_preco_sku(porta, {"id_seller": SELLER}, alvo.sku_filho, DATA_FIM)
    assert resultado.resultado in {
        ResultadoGuardrail.APROVADO,
        ResultadoGuardrail.BLOQUEADO,
        ResultadoGuardrail.NAO_AVALIAVEL,
    }


def test_isolamento_entre_sellers(porta: CsvMockSellerAdapter) -> None:
    diags = diagnosticar_catalogo_do_seller(porta, {"id_seller": "00000"}, DATA_FIM)
    assert diags == ()
