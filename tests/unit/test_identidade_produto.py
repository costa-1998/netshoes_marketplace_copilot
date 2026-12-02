"""Identificação de produto como ``Nome (SKU)`` (change 015, design D1).

O defeito que estes testes fecham: três sítios escreviam o identificador de
três maneiras — o texto dizia "SKU D41-0914-060-UN", o card mostrava só o
código, e a ficha abria com o código nu. O seller reconhece o nome do produto;
o código ao lado serve para ele achar o item no painel.
"""

from __future__ import annotations

from datetime import date

import pytest

from kam_agent.adapters.card_renderer import montar_view_model
from kam_agent.agents.contexto import SkuNoContexto
from kam_agent.apresentacao import ficha_tecnica, identidade_produto
from kam_agent.domain.diagnostic_engine import DiagnosticoSKU
from kam_agent.domain.enums import Severidade, TipoGargalo, TipoRecomendacao
from kam_agent.domain.models import Recomendacao, SellerMaster, SkuFilhoConsolidado

NOME = "Caneca Térmica Inox Palmeiras 1200ml"
SKU = "0914-060-UN"


def test_nome_e_sku() -> None:
    assert identidade_produto(NOME, SKU) == f"{NOME} ({SKU})"


def test_sem_nome_usa_o_sku_entre_parenteses() -> None:
    """Nunca o código nu: era exatamente o que o seller não reconhecia."""
    assert identidade_produto(None, SKU) == f"({SKU})"


def test_sem_sku_usa_o_nome() -> None:
    assert identidade_produto(NOME, None) == NOME


def test_sem_nome_nem_sku_nao_inventa() -> None:
    assert identidade_produto(None, None) == "seu produto"


@pytest.mark.parametrize("nome", ["", "   ", None])
def test_nome_em_branco_conta_como_ausente(nome: str | None) -> None:
    assert identidade_produto(nome, SKU) == f"({SKU})"


def test_nome_e_sku_com_espacos_sao_aparados() -> None:
    assert identidade_produto(f"  {NOME}  ", f"  {SKU} ") == f"{NOME} ({SKU})"


def test_ficha_tecnica_identifica_por_nome_e_sku() -> None:
    sku = SkuNoContexto(sku=SKU, nome=NOME, preco=89.9, preco_formatado="R$ 89,90")
    ficha = ficha_tecnica(sku)
    titulo = ficha.splitlines()[0]
    assert titulo == f"Ficha técnica — {NOME} ({SKU})"
    # O código continua como linha de dado, para copiar sem o nome.
    assert f"SKU: {SKU}" in ficha


def test_ficha_tecnica_sem_nome_nao_inventa() -> None:
    sku = SkuNoContexto(sku=SKU)
    assert ficha_tecnica(sku).splitlines()[0] == f"Ficha técnica — ({SKU})"


def test_card_usa_a_mesma_identidade_da_ficha() -> None:
    """Mesma identidade nos três canais (cenário "Mesma identidade")."""
    consolidado = SkuFilhoConsolidado(
        id_seller="10026",
        sku_pai="0914-060",
        sku_filho=SKU,
        data_ultimo_snapshot=date(2026, 11, 27),
        dias_na_janela=14,
        nome_produto=NOME,
        receita_faturada=1200.0,
    )
    recomendacao = Recomendacao(
        tipo=TipoRecomendacao.REPOSICAO_ESTOQUE,
        impacto_financeiro_estimado=300.0,
        justificativa="teste",
        sku_pai="0914-060",
        sku_filho=SKU,
        gargalo=TipoGargalo.RUPTURA_CURVA_A,
        guardrails=(),
    )
    estado = {
        "seller": SellerMaster(id_seller="10026", nome_seller="Loja"),
        "recomendacoes": (recomendacao,),
        "diagnosticos": (
            DiagnosticoSKU(
                sku_pai="0914-060",
                sku_filho=SKU,
                gargalo=TipoGargalo.RUPTURA_CURVA_A,
                severidade=Severidade.CRITICA,
                acao_recomendada=TipoRecomendacao.REPOSICAO_ESTOQUE,
                impacto_mensal_estimado=300.0,
                motivo="m",
            ),
        ),
        "consolidados": (consolidado,),
    }
    vm = montar_view_model(estado)
    assert vm is not None
    assert vm.acoes[0].itens[0].produto == f"{NOME} ({SKU})"
    assert identidade_produto(NOME, SKU) == vm.acoes[0].itens[0].produto
