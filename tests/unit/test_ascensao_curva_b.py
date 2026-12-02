"""Oportunidade de ascensão em SKU de Curva B (change 015, design D5).

O motor sempre soube apontar defeito. Estes testes travam a outra metade: um
SKU de Curva B **saudável** que reúne sinais medidos vira alavanca de
crescimento — e, tão importante quanto, que ela não invente impacto em reais
nem conte sinal que ninguém mediu.
"""

from __future__ import annotations

from datetime import date

import pytest

from kam_agent.domain.ascensao import (
    ASCENSAO_CRESCIMENTO_MINIMO,
    ASCENSAO_GAP_MAXIMO,
    ASCENSAO_PARTICIPACAO_MINIMA,
    SINAL_CRESCIMENTO,
    SINAL_GAP_PRECO,
    SINAL_PARTICIPACAO,
    avaliar_ascensao,
    avaliar_ascensoes,
)
from kam_agent.domain.diagnostic_engine import DiagnosticoSKU
from kam_agent.domain.enums import Severidade, TipoGargalo, TipoRecomendacao
from kam_agent.domain.models import SkuFilhoConsolidado

BASE = date(2026, 11, 27)


def _consolidado(**extra: object) -> SkuFilhoConsolidado:
    dados: dict[str, object] = {
        "id_seller": "10026",
        "sku_pai": "P1",
        "sku_filho": "F1",
        "data_ultimo_snapshot": BASE,
        "dias_na_janela": 14,
        "categoria_curva": "B",
        "nome_produto": "Camiseta Elite",
        "categoria_do_produto": "Roupas",
        "receita_faturada": 1000.0,
        "cobertura": 30.0,
        "estoque": 40.0,
        "buybox_win_rate": 0.9,
        "preco_por": 100.0,
        "winner_avg_price": 100.0,
    }
    dados.update(extra)
    return SkuFilhoConsolidado(**dados)


def _diagnostico(sku: str, gargalo: TipoGargalo) -> DiagnosticoSKU:
    return DiagnosticoSKU(
        sku_pai="P1",
        sku_filho=sku,
        gargalo=gargalo,
        severidade=Severidade.BAIXA,
        acao_recomendada=TipoRecomendacao.NENHUMA,
        impacto_mensal_estimado=None,
        motivo="m",
    )


# --- A regra dos dois de três ---------------------------------------------


def test_crescimento_e_peso_na_receita_bastam() -> None:
    oportunidade = avaliar_ascensao(
        _consolidado(),
        participacao_receita=0.20,
        variacao_navegacao=0.25,
    )
    assert oportunidade is not None
    assert set(oportunidade.nomes_dos_sinais) == {SINAL_CRESCIMENTO, SINAL_PARTICIPACAO}


def test_peso_e_gap_pequeno_bastam() -> None:
    oportunidade = avaliar_ascensao(
        _consolidado(preco_por=103.0, winner_avg_price=100.0),
        participacao_receita=0.20,
    )
    assert oportunidade is not None
    assert set(oportunidade.nomes_dos_sinais) == {SINAL_PARTICIPACAO, SINAL_GAP_PRECO}


def test_crescimento_e_gap_pequeno_bastam() -> None:
    oportunidade = avaliar_ascensao(
        _consolidado(preco_por=102.0, winner_avg_price=100.0),
        variacao_navegacao=0.30,
    )
    assert oportunidade is not None
    assert set(oportunidade.nomes_dos_sinais) == {SINAL_CRESCIMENTO, SINAL_GAP_PRECO}


def test_um_sinal_so_nao_basta() -> None:
    """Um sinal transformaria qualquer SKU B saudável em "oportunidade"."""
    assert avaliar_ascensao(_consolidado(), participacao_receita=0.50) is None
    assert avaliar_ascensao(_consolidado(), variacao_navegacao=0.90) is None
    assert avaliar_ascensao(_consolidado(preco_por=101.0, winner_avg_price=100.0)) is None


# --- Limites de cada sinal -------------------------------------------------


@pytest.mark.parametrize("variacao", [None, 0.0, ASCENSAO_CRESCIMENTO_MINIMO, -0.3])
def test_crescimento_no_limite_ou_ausente_nao_conta(variacao: float | None) -> None:
    assert avaliar_ascensao(_consolidado(), variacao_navegacao=variacao) is None


@pytest.mark.parametrize("participacao", [None, 0.0, -0.1, ASCENSAO_PARTICIPACAO_MINIMA - 0.01])
def test_participacao_abaixo_do_minimo_nao_conta(participacao: float | None) -> None:
    assert avaliar_ascensao(_consolidado(), participacao_receita=participacao) is None


def test_gap_acima_do_maximo_nao_conta() -> None:
    acima = 100.0 * (1 + ASCENSAO_GAP_MAXIMO + 0.01)
    assert avaliar_ascensao(_consolidado(preco_por=acima, winner_avg_price=100.0)) is None


def test_gap_zero_nao_e_oportunidade_de_preco() -> None:
    """Preço já alinhado não vira sinal: "subir" não vem de mexer no preço."""
    assert avaliar_ascensao(_consolidado(preco_por=100.0, winner_avg_price=100.0)) is None


def test_preco_abaixo_do_vencedor_nao_e_gap() -> None:
    assert avaliar_ascensao(_consolidado(preco_por=95.0, winner_avg_price=100.0)) is None


def test_preco_vencedor_zerado_nao_mede_gap() -> None:
    """Zero não é medição (014): sem referência, não há gap."""
    assert avaliar_ascensao(_consolidado(preco_por=100.0, winner_avg_price=0.0)) is None


# --- Quem não concorre -----------------------------------------------------


def test_curva_a_nao_concorre() -> None:
    assert (
        avaliar_ascensao(
            _consolidado(categoria_curva="A"),
            participacao_receita=0.5,
            variacao_navegacao=0.5,
        )
        is None
    )


def test_curva_c_nao_concorre() -> None:
    assert (
        avaliar_ascensao(
            _consolidado(categoria_curva="C"),
            participacao_receita=0.5,
            variacao_navegacao=0.5,
        )
        is None
    )


def test_curva_ausente_nao_concorre() -> None:
    assert (
        avaliar_ascensao(
            _consolidado(categoria_curva=None),
            participacao_receita=0.5,
            variacao_navegacao=0.5,
        )
        is None
    )


def test_sku_com_gargalo_nao_vira_oportunidade() -> None:
    """Quem está sendo corrigido não está sendo promovido."""
    oportunidades = avaliar_ascensoes(
        (_consolidado(),),
        diagnosticos=(_diagnostico("F1", TipoGargalo.RUPTURA_CURVA_A),),
        variacoes_navegacao={"F1": 0.5},
        receita_total=1000.0,
    )
    assert oportunidades == ()


def test_sku_sem_gargalo_concorre() -> None:
    oportunidades = avaliar_ascensoes(
        (_consolidado(),),
        diagnosticos=(_diagnostico("F1", TipoGargalo.NENHUM),),
        variacoes_navegacao={"F1": 0.5},
        receita_total=1000.0,
    )
    assert len(oportunidades) == 1


def test_sku_nao_avaliavel_concorre() -> None:
    """``NAO_AVALIAVEL`` não é gargalo: não há defeito a corrigir."""
    oportunidades = avaliar_ascensoes(
        (_consolidado(),),
        diagnosticos=(_diagnostico("F1", TipoGargalo.NAO_AVALIAVEL),),
        variacoes_navegacao={"F1": 0.5},
        receita_total=1000.0,
    )
    assert len(oportunidades) == 1


# --- Forma da oportunidade -------------------------------------------------


def test_oportunidade_nao_tem_impacto_em_reais() -> None:
    """Não existe fórmula para "quanto se ganha subindo de curva"."""
    oportunidade = avaliar_ascensao(
        _consolidado(), participacao_receita=0.2, variacao_navegacao=0.3
    )
    assert oportunidade is not None
    assert not hasattr(oportunidade, "impacto_mensal_estimado")
    assert not hasattr(oportunidade, "impacto_financeiro_estimado")


def test_sinais_carregam_valor_medido() -> None:
    oportunidade = avaliar_ascensao(
        _consolidado(), participacao_receita=0.2, variacao_navegacao=0.3
    )
    assert oportunidade is not None
    valores = {sinal.nome: sinal.valor for sinal in oportunidade.sinais}
    assert valores[SINAL_PARTICIPACAO] == pytest.approx(0.2)
    assert valores[SINAL_CRESCIMENTO] == pytest.approx(0.3)


def test_identidade_usa_sku_filho() -> None:
    oportunidade = avaliar_ascensao(
        _consolidado(), participacao_receita=0.2, variacao_navegacao=0.3
    )
    assert oportunidade is not None
    assert oportunidade.identidade == "F1"


# --- Catálogo --------------------------------------------------------------


def test_ascensoes_ordenadas_por_receita() -> None:
    oportunidades = avaliar_ascensoes(
        (
            _consolidado(sku_filho="F1", receita_faturada=100.0),
            _consolidado(sku_filho="F2", receita_faturada=900.0),
        ),
        variacoes_navegacao={"F1": 0.5, "F2": 0.5},
        receita_total=1000.0,
    )
    assert [o.identidade for o in oportunidades] == ["F2", "F1"]


def test_ascensoes_respeitam_limite() -> None:
    consolidados = tuple(
        _consolidado(sku_filho=f"F{i}", receita_faturada=100.0) for i in range(1, 6)
    )
    variacoes = {f"F{i}": 0.5 for i in range(1, 6)}
    oportunidades = avaliar_ascensoes(
        consolidados,
        variacoes_navegacao=variacoes,
        receita_total=500.0,
        limite=2,
    )
    assert len(oportunidades) == 2


def test_receita_total_zerada_nao_gera_participacao() -> None:
    """Sem receita não há peso: só o sinal de crescimento sobra, e um não basta."""
    oportunidades = avaliar_ascensoes(
        (_consolidado(),),
        variacoes_navegacao={"F1": 0.5},
        receita_total=0.0,
    )
    assert oportunidades == ()
