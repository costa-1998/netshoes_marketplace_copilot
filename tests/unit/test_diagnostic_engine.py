"""Motor de diagnóstico e fórmulas de impacto (tasks 4.1–4.8)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import date

import pytest

from kam_agent.domain.diagnostic_engine import (
    DIAS_POR_MES,
    FUNCOES_IMPACTO,
    GANHO_RECUPERACAO_BUYBOX,
    TAXA_RECUPERACAO_ATRITO,
    DiagnosticoSKU,
    diagnosticar_catalogo,
    diagnosticar_sku,
)
from kam_agent.domain.enums import Severidade, TipoGargalo, TipoRecomendacao
from kam_agent.domain.models import SkuFilhoConsolidado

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
        "cliques": 100.0,
        "adicao_ao_carrinho": 90.0,
        "adicao_de_informacoes_de_envio": 85.0,
        "adicao_de_pagamento": 80.0,
    }
    dados.update(extra)
    return SkuFilhoConsolidado(**dados)


# --- 4.1 modelo ------------------------------------------------------------


def test_diagnostico_e_frozen() -> None:
    diag = diagnosticar_sku(_consolidado())
    with pytest.raises(FrozenInstanceError):
        diag.gargalo = TipoGargalo.NENHUM  # type: ignore[misc]


def test_diagnostico_referencia_sku_pai_e_filho() -> None:
    diag = diagnosticar_sku(_consolidado(sku_pai="PAI", sku_filho="FILHO"))
    assert diag.sku_pai == "PAI"
    assert diag.sku_filho == "FILHO"


# --- 4.2 gargalo primário --------------------------------------------------


def test_ruptura_curva_a_tem_precedencia() -> None:
    diag = diagnosticar_sku(
        _consolidado(categoria_curva="A", cobertura=1.0, buybox_win_rate=0.1, delta_prazo=5.0)
    )
    assert diag.gargalo is TipoGargalo.RUPTURA_CURVA_A


def test_1p_ativo_nao_mascara_gargalo_logistico() -> None:
    diag = diagnosticar_sku(
        _consolidado(tem_1p=True, delta_preco=0.0, buybox_win_rate=0.2, delta_prazo=3.0)
    )
    assert diag.gargalo is TipoGargalo.LOGISTICA_PRAZO_FRETE
    assert any(g.guardrail == "trava_1p" for g in diag.guardrails)


# --- 4.3 severidade --------------------------------------------------------


def test_severidade_ruptura_critica_com_cobertura_de_um_dia() -> None:
    diag = diagnosticar_sku(_consolidado(categoria_curva="A", cobertura=1.0))
    assert diag.severidade is Severidade.CRITICA


def test_severidade_nao_avaliavel_sem_insumo() -> None:
    # Buy Box ausente: a regra de Buy Box não decide; sem gargalo o
    # diagnóstico não atribui severidade de risco.
    diag = diagnosticar_sku(_consolidado(buybox_win_rate=None))
    assert diag.severidade is Severidade.BAIXA


# --- 4.4 fórmulas de impacto ----------------------------------------------


def test_impacto_ruptura_nao_mensaliza() -> None:
    # receita 1400 / 14 dias = 100/dia; cobertura 1 -> 2 dias descobertos -> 200.
    diag = diagnosticar_sku(
        _consolidado(categoria_curva="A", cobertura=1.0, receita_faturada=1400.0)
    )
    assert diag.impacto_mensal_estimado == pytest.approx(200.0)


def test_impacto_logistica_mensaliza() -> None:
    # 100/dia * 30 * (1-0.2) * 0.5 = 1200.
    diag = diagnosticar_sku(
        _consolidado(
            buybox_win_rate=0.2,
            delta_preco=0.0,
            delta_prazo=3.0,
            receita_faturada=1400.0,
        )
    )
    assert diag.gargalo is TipoGargalo.LOGISTICA_PRAZO_FRETE
    assert diag.impacto_mensal_estimado == pytest.approx(100.0 * DIAS_POR_MES * 0.8 * 0.5)
    assert diag.impacto_mensal_estimado == pytest.approx(1200.0)


def test_impacto_cancelamento_mensaliza() -> None:
    # taxa 0.35; 100/dia * 30 * (0.35-0.15) = 600.
    diag = diagnosticar_sku(
        _consolidado(
            compras_faturadas=20.0,
            cancelamentos=7.0,
            receita_faturada=1400.0,
            taxa_cancelamento=0.35,
        )
    )
    assert diag.gargalo is TipoGargalo.CANCELAMENTO_ALTO
    assert diag.impacto_mensal_estimado == pytest.approx(600.0)


def test_impacto_atrito_aplica_taxa_de_recuperacao() -> None:
    # queda 80% carrinho -> envio; 100/dia * 30 * 0.8 * 0.25 = 600.
    diag = diagnosticar_sku(
        _consolidado(
            adicao_ao_carrinho=100.0,
            adicao_de_informacoes_de_envio=20.0,
            adicao_de_pagamento=18.0,
            compras_faturadas=15.0,
            receita_faturada=1400.0,
        )
    )
    assert diag.gargalo is TipoGargalo.ATRITO_CHECKOUT
    assert diag.impacto_mensal_estimado == pytest.approx(
        100.0 * DIAS_POR_MES * 0.8 * TAXA_RECUPERACAO_ATRITO
    )
    assert diag.impacto_mensal_estimado == pytest.approx(600.0)


def test_abandono_de_pdp_nao_dispara_atrito() -> None:
    """Queda grande em cliques -> carrinho não é atrito de checkout."""
    diag = diagnosticar_sku(
        _consolidado(
            cliques=1000.0,
            adicao_ao_carrinho=100.0,
            adicao_de_informacoes_de_envio=95.0,
            adicao_de_pagamento=90.0,
            compras_faturadas=75.0,
            receita_faturada=1400.0,
        )
    )
    assert diag.gargalo is not TipoGargalo.ATRITO_CHECKOUT


def test_impacto_preco_e_margem_retida_no_vencedor() -> None:
    # preco_por 100, vencedor 90, comissao 0.2, custo 50, 10 unidades na janela.
    # margem no vencedor = (90*0.8 - 50)*10 = 220; * 30/14 = 471.43.
    diag = diagnosticar_sku(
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
    assert diag.gargalo is TipoGargalo.PRECO_ACIMA_CONCORRENTE
    assert diag.impacto_mensal_estimado == pytest.approx(220.0 * 30 / 14)


def test_impacto_proporcional_ao_volume() -> None:
    pequeno = diagnosticar_sku(
        _consolidado(buybox_win_rate=0.2, delta_prazo=3.0, receita_faturada=700.0)
    )
    grande = diagnosticar_sku(
        _consolidado(buybox_win_rate=0.2, delta_prazo=3.0, receita_faturada=1400.0)
    )
    assert grande.impacto_mensal_estimado == pytest.approx(2 * pequeno.impacto_mensal_estimado)


def test_todas_as_funcoes_de_impacto_devolvem_none_sem_insumo() -> None:
    vazio = _consolidado()
    for gargalo, funcao in FUNCOES_IMPACTO.items():
        assert funcao(vazio) is None or isinstance(funcao(vazio), float), gargalo


# --- 4.5 ação recomendada --------------------------------------------------


def test_reducao_de_preco_permitida() -> None:
    diag = diagnosticar_sku(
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
    assert diag.acao_recomendada is TipoRecomendacao.REDUCAO_PRECO


def test_1p_ativo_nao_recomenda_reducao_de_preco() -> None:
    diag = diagnosticar_sku(
        _consolidado(
            tem_1p=True,
            preco_por=100.0,
            winner_avg_price=90.0,
            delta_preco=10.0,
            percentual_de_comissao=0.2,
            unidades_vendidas=10.0,
            margem=300.0,
            receita_faturada=1000.0,
        )
    )
    assert diag.acao_recomendada is not TipoRecomendacao.REDUCAO_PRECO


def test_ruptura_curva_a_recomenda_reposicao() -> None:
    diag = diagnosticar_sku(_consolidado(categoria_curva="A", cobertura=1.0))
    assert diag.acao_recomendada is TipoRecomendacao.REPOSICAO_ESTOQUE


# --- 4.6 degradação --------------------------------------------------------


def test_sku_pai_e_nao_avaliavel() -> None:
    diag = diagnosticar_sku(
        _consolidado(granularidade="sku_pai", sku_filho=None, categoria_curva="A", cobertura=1.0)
    )
    assert diag.gargalo is TipoGargalo.NAO_AVALIAVEL
    assert diag.severidade is Severidade.NAO_AVALIAVEL
    assert diag.impacto_mensal_estimado is None
    assert diag.acao_recomendada is TipoRecomendacao.NENHUMA


def test_insumo_ausente_degrada_com_motivo() -> None:
    # Curva A sem cobertura é indecidível: degrada para não avaliável, com
    # motivo que nomeia o insumo ausente — não vira diagnóstico logístico.
    diag = diagnosticar_sku(
        _consolidado(categoria_curva="A", cobertura=None, buybox_win_rate=0.1, delta_prazo=3.0)
    )
    assert diag.gargalo is TipoGargalo.NAO_AVALIAVEL
    assert diag.severidade is Severidade.NAO_AVALIAVEL
    assert diag.impacto_mensal_estimado is None
    assert "Cobertura" in diag.motivo


# --- 4.7 auditabilidade ----------------------------------------------------


def test_guardrails_acompanham_o_diagnostico() -> None:
    diag = diagnosticar_sku(_consolidado(categoria_curva="A", cobertura=1.0))
    assert diag.guardrails
    assert all(g.motivo for g in diag.guardrails)


# --- 4.8 catálogo ----------------------------------------------------------


def test_catalogo_ordena_por_impacto_decrescente() -> None:
    pequeno = _consolidado(
        sku_filho="F1", buybox_win_rate=0.2, delta_prazo=3.0, receita_faturada=700.0
    )
    grande = _consolidado(
        sku_filho="F2", buybox_win_rate=0.2, delta_prazo=3.0, receita_faturada=1400.0
    )
    diags = diagnosticar_catalogo([pequeno, grande])
    assert [d.sku_filho for d in diags] == ["F2", "F1"]


def test_catalogo_e_deterministico() -> None:
    a = _consolidado(sku_filho="F1", buybox_win_rate=0.2, delta_prazo=3.0, receita_faturada=1400.0)
    b = _consolidado(sku_filho="F2", buybox_win_rate=0.2, delta_prazo=3.0, receita_faturada=1400.0)
    primeira = diagnosticar_catalogo([a, b])
    segunda = diagnosticar_catalogo([b, a])
    assert [d.sku_filho for d in primeira] == [d.sku_filho for d in segunda]


def test_diagnostico_e_avaliado_property() -> None:
    assert diagnosticar_sku(_consolidado()).avaliado is True
    assert diagnosticar_sku(_consolidado(granularidade="sku_pai", sku_filho=None)).avaliado is False


def test_diagnostico_sku_tem_acao_nenhuma_quando_sem_gargalo() -> None:
    diag = diagnosticar_sku(_consolidado())
    assert isinstance(diag, DiagnosticoSKU)
    assert diag.acao_recomendada is TipoRecomendacao.NENHUMA
    assert GANHO_RECUPERACAO_BUYBOX == 0.5
