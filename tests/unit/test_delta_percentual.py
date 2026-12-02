"""Deltas percentuais e participação na receita (change 014, design D4).

O seller não precisa da régua interna para decidir: precisa saber que o preço
está 8,5% acima do vencedor, que a navegação caiu 12% e que aquele item
responde por 14,5% da receita. Estes testes fixam as três grandezas e, tão
importante quanto, a regra de ausência: percentual sobre campo não medido não
é zero — é ausente.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from kam_agent.apresentacao import (
    participacao_na_receita,
    participacao_top3,
    variacao_de_navegacao,
)
from kam_agent.domain.aggregation import consolidar_janela
from kam_agent.domain.diagnostic_engine import diagnosticar_sku
from kam_agent.domain.enums import TipoGargalo, TipoRecomendacao
from kam_agent.domain.models import PerformanceSKU, Recomendacao, SkuFilhoConsolidado

BASE = date(2026, 11, 27)


def _consolidado(**extra: object) -> SkuFilhoConsolidado:
    dados: dict[str, object] = {
        "id_seller": "10024",
        "sku_pai": "P1",
        "sku_filho": "F1",
        "data_ultimo_snapshot": BASE,
        "dias_na_janela": 14,
        "tem_1p": False,
        "categoria_curva": "B",
        "cobertura": 30.0,
        "buybox_win_rate": 0.9,
        "delta_preco": 0.0,
        "delta_prazo": 0.0,
        "compras_faturadas": 75.0,
        "cancelamentos": 0.0,
        "adicao_ao_carrinho": 90.0,
        "adicao_de_informacoes_de_envio": 85.0,
        "adicao_de_pagamento": 80.0,
    }
    dados.update(extra)
    return SkuFilhoConsolidado(**dados)


# --- Delta percentual de preço e prazo -------------------------------------


def test_delta_percentual_de_preco_acima_do_vencedor() -> None:
    diagnostico = diagnosticar_sku(
        _consolidado(
            preco_por=100.0,
            winner_avg_price=90.0,
            delta_preco=10.0,
            percentual_de_comissao=0.2,
            unidades_vendidas=10.0,
            margem=300.0,
            receita_faturada=1000.0,
        )
    )
    assert diagnostico.gargalo is TipoGargalo.PRECO_ACIMA_CONCORRENTE
    assert diagnostico.delta_percentual_preco == pytest.approx(0.1111, rel=1e-3)


def test_delta_percentual_de_prazo_acima_do_vencedor() -> None:
    diagnostico = diagnosticar_sku(
        _consolidado(
            prazo_medio_envio=5.0,
            winner_avg_prazo=4.0,
            buybox_win_rate=0.2,
            delta_prazo=1.0,
            receita_faturada=1400.0,
        )
    )
    assert diagnostico.gargalo is TipoGargalo.LOGISTICA_PRAZO_FRETE
    assert diagnostico.delta_percentual_prazo == pytest.approx(0.25)


def test_delta_percentual_ausente_sem_prazo_vencedor() -> None:
    diagnostico = diagnosticar_sku(_consolidado(prazo_medio_envio=5.0, winner_avg_prazo=None))
    assert diagnostico.delta_percentual_prazo is None


def test_severidade_de_preco_usa_delta_percentual() -> None:
    """A unidade do delta bruto muda com a origem; o percentual não."""
    critica = diagnosticar_sku(
        _consolidado(
            preco_por=130.0,
            winner_avg_price=100.0,
            delta_preco=30.0,
            percentual_de_comissao=0.2,
            unidades_vendidas=10.0,
            margem=300.0,
            receita_faturada=1000.0,
        )
    )
    media = diagnosticar_sku(
        _consolidado(
            preco_por=105.0,
            winner_avg_price=100.0,
            delta_preco=5.0,
            percentual_de_comissao=0.2,
            unidades_vendidas=10.0,
            margem=300.0,
            receita_faturada=1000.0,
        )
    )
    assert critica.severidade.ordem < media.severidade.ordem


# --- Participação na receita ------------------------------------------------


def test_participacao_do_sku_na_receita() -> None:
    assert participacao_na_receita(1450.0, 10000.0) == pytest.approx(0.145)


@pytest.mark.parametrize("total", [None, 0.0, -1.0])
def test_participacao_ausente_sem_receita_total(total: float | None) -> None:
    assert participacao_na_receita(1450.0, total) is None


def test_diagnostico_carrega_participacao_do_catalogo() -> None:
    """A participação vem do total da janela, não do próprio SKU."""
    consolidado = _consolidado(categoria_curva="A", cobertura=1.0, receita_faturada=1450.0)
    diagnostico = diagnosticar_sku(consolidado, receita_total=10000.0)
    assert diagnostico.participacao_receita == pytest.approx(0.145)


def test_participacao_top3_sobre_a_receita_da_janela() -> None:
    consolidados = (
        _consolidado(sku_filho="F1", receita_faturada=1200.0),
        _consolidado(sku_filho="F2", receita_faturada=2000.0),
        _consolidado(sku_filho="F3", receita_faturada=6800.0),
    )
    top3 = tuple(
        Recomendacao(
            tipo=TipoRecomendacao.REPOSICAO_ESTOQUE,
            impacto_financeiro_estimado=100.0,
            justificativa="teste",
            sku_pai="P1",
            sku_filho=sku,
        )
        for sku in ("F1", "F2")
    )
    assert participacao_top3(consolidados, top3) == pytest.approx(0.32)


def test_participacao_top3_ausente_sem_receita() -> None:
    assert participacao_top3((), ()) is None


# --- Variação de navegação --------------------------------------------------


def _registro(data: date, sessoes: float | None) -> PerformanceSKU:
    return PerformanceSKU(
        data=data,
        id_seller="10024",
        sku_pai="P1",
        sku_filho="F1",
        sessoes=sessoes,
    )


def test_variacao_de_navegacao_compara_as_duas_metades() -> None:
    registros = (
        _registro(BASE - timedelta(days=3), 100.0),
        _registro(BASE - timedelta(days=2), 100.0),
        _registro(BASE - timedelta(days=1), 88.0),
        _registro(BASE, 88.0),
    )
    # 176 recentes contra 200 anteriores: -12%.
    assert variacao_de_navegacao(registros) == pytest.approx(-0.12)


def test_variacao_de_navegacao_ausente_com_um_dia_so() -> None:
    assert variacao_de_navegacao((_registro(BASE, 100.0),)) is None


def test_variacao_de_navegacao_ausente_sem_sessao_medida() -> None:
    registros = (
        _registro(BASE - timedelta(days=1), None),
        _registro(BASE, 88.0),
    )
    assert variacao_de_navegacao(registros) is None


def test_variacao_de_navegacao_nao_expoe_numero_absoluto() -> None:
    """A saída é uma fração; a contagem absoluta fica no dado interno."""
    registros = (
        _registro(BASE - timedelta(days=1), 100.0),
        _registro(BASE, 50.0),
    )
    variacao = variacao_de_navegacao(registros)
    assert variacao == pytest.approx(-0.5)
    assert variacao is not None and abs(variacao) <= 1.0


# --- Percentual não vira reais ---------------------------------------------


def test_percentual_nao_e_convertido_em_reais_no_contexto() -> None:
    """O delta percentual é exposto como fração — não há valor em reais dele."""
    diagnostico = diagnosticar_sku(
        _consolidado(
            preco_por=100.0,
            winner_avg_price=90.0,
            delta_preco=10.0,
            percentual_de_comissao=0.2,
            unidades_vendidas=10.0,
            margem=300.0,
            receita_faturada=1000.0,
        )
    )
    assert diagnostico.delta_percentual_preco is not None
    assert diagnostico.delta_percentual_preco < 1.0
    # O impacto é a única grandeza em reais do diagnóstico.
    assert diagnostico.impacto_mensal_estimado is not None


def test_consolidacao_preserva_zero_de_contagem() -> None:
    """Receita zero é ausência para impacto, mas a contagem não é inventada."""
    consolidado = consolidar_janela((_registro(BASE, None),))[0]
    assert consolidado.sessoes is None
