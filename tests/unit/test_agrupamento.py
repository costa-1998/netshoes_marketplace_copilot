"""Agrupamento de recomendações de ação idêntica (change 015, design D3).

O que estes testes travam: três SKUs com a mesma ação viram **uma** ação com
impacto combinado — mas o limite de três SKUs do guardrail continua de pé, e
impacto não medido não vira zero na soma.
"""

from __future__ import annotations

import pytest

from kam_agent.domain.agrupamento import (
    AcaoAgrupada,
    agrupar_recomendacoes,
    severidade_do_grupo,
)
from kam_agent.domain.enums import Severidade, TipoGargalo, TipoRecomendacao
from kam_agent.domain.models import Recomendacao


def _rec(
    sku: str,
    impacto: float | None,
    tipo: TipoRecomendacao = TipoRecomendacao.AJUSTE_FRETE_PRAZO,
    gargalo: TipoGargalo = TipoGargalo.LOGISTICA_PRAZO_FRETE,
    sku_pai: str = "P1",
) -> Recomendacao:
    return Recomendacao(
        tipo=tipo,
        impacto_financeiro_estimado=impacto,
        justificativa="teste",
        sku_pai=sku_pai,
        sku_filho=sku,
        gargalo=gargalo,
    )


# --- Agrupamento -----------------------------------------------------------


def test_tres_skus_com_a_mesma_acao_viram_uma() -> None:
    acoes = agrupar_recomendacoes([_rec("F1", 100.0), _rec("F2", 200.0), _rec("F3", 300.0)])
    assert len(acoes) == 1
    assert acoes[0].tipo is TipoRecomendacao.AJUSTE_FRETE_PRAZO
    assert acoes[0].quantidade == 3
    assert acoes[0].impacto_combinado == pytest.approx(600.0)


def test_acoes_distintas_nao_sao_agrupadas() -> None:
    acoes = agrupar_recomendacoes(
        [
            _rec("F1", 100.0),
            _rec(
                "F2",
                200.0,
                tipo=TipoRecomendacao.REPOSICAO_ESTOQUE,
                gargalo=TipoGargalo.RUPTURA_CURVA_A,
            ),
        ]
    )
    assert len(acoes) == 2
    assert {a.tipo for a in acoes} == {
        TipoRecomendacao.AJUSTE_FRETE_PRAZO,
        TipoRecomendacao.REPOSICAO_ESTOQUE,
    }


def test_chave_e_o_tipo_de_acao_e_nao_o_gargalo() -> None:
    """Logística e atrito rebaixado pedem a mesma ação: vão juntos."""
    acoes = agrupar_recomendacoes(
        [
            _rec("F1", 100.0, gargalo=TipoGargalo.LOGISTICA_PRAZO_FRETE),
            _rec("F2", 100.0, gargalo=TipoGargalo.ATRITO_CHECKOUT),
        ]
    )
    assert len(acoes) == 1
    assert acoes[0].quantidade == 2


def test_impacto_individual_preservado_no_grupo() -> None:
    acoes = agrupar_recomendacoes([_rec("F1", 100.0), _rec("F2", 250.0)])
    individuais = {item.identidade: item.impacto for item in acoes[0].itens}
    assert individuais == {"F1": 100.0, "F2": 250.0}


def test_impacto_combinado_ausente_quando_um_item_nao_foi_medido() -> None:
    """Somar ``None`` como zero repetiria o defeito da 014 numa camada nova."""
    acoes = agrupar_recomendacoes([_rec("F1", 100.0), _rec("F2", None)])
    assert acoes[0].quantidade == 2
    assert acoes[0].impacto_combinado is None
    individuais = {item.identidade: item.impacto for item in acoes[0].itens}
    assert individuais["F2"] is None


def test_ordem_por_impacto_combinado_decrescente() -> None:
    acoes = agrupar_recomendacoes(
        [
            _rec("F1", 10.0),
            _rec(
                "F2",
                900.0,
                tipo=TipoRecomendacao.REPOSICAO_ESTOQUE,
                gargalo=TipoGargalo.RUPTURA_CURVA_A,
            ),
            _rec("F3", 20.0),
        ]
    )
    assert [a.tipo for a in acoes] == [
        TipoRecomendacao.REPOSICAO_ESTOQUE,
        TipoRecomendacao.AJUSTE_FRETE_PRAZO,
    ]


def test_ordem_estavel_entre_execucoes() -> None:
    entrada = [_rec("F1", 100.0), _rec("F2", 100.0), _rec("F3", 100.0)]
    primeira = agrupar_recomendacoes(entrada)
    segunda = agrupar_recomendacoes(list(reversed(entrada)))
    assert primeira[0].identidades == segunda[0].identidades


def test_grupo_sem_impacto_fica_por_ultimo() -> None:
    acoes = agrupar_recomendacoes(
        [
            _rec("F1", None),
            _rec(
                "F2",
                50.0,
                tipo=TipoRecomendacao.REPOSICAO_ESTOQUE,
                gargalo=TipoGargalo.RUPTURA_CURVA_A,
            ),
        ]
    )
    assert acoes[-1].tipo is TipoRecomendacao.AJUSTE_FRETE_PRAZO
    assert acoes[-1].impacto_combinado is None


def test_lista_vazia_nao_produz_acao() -> None:
    assert agrupar_recomendacoes([]) == ()


def test_agrupamento_nao_acrescenta_sku() -> None:
    """Agrupar é apresentação: três entradas, três itens, nunca quatro."""
    acoes = agrupar_recomendacoes([_rec("F1", 1.0), _rec("F2", 2.0), _rec("F3", 3.0)])
    assert sum(a.quantidade for a in acoes) == 3


# --- Gargalo principal e severidade ---------------------------------------


def test_gargalo_principal_e_o_mais_grave() -> None:
    acoes = agrupar_recomendacoes(
        [
            _rec(
                "F1",
                100.0,
                tipo=TipoRecomendacao.AJUSTE_FRETE_PRAZO,
                gargalo=TipoGargalo.ATRITO_CHECKOUT,
            ),
            _rec(
                "F2",
                100.0,
                tipo=TipoRecomendacao.AJUSTE_FRETE_PRAZO,
                gargalo=TipoGargalo.LOGISTICA_PRAZO_FRETE,
            ),
        ]
    )
    assert acoes[0].gargalo_principal is TipoGargalo.LOGISTICA_PRAZO_FRETE


def test_severidade_do_grupo_e_a_mais_grave() -> None:
    acao: AcaoAgrupada = agrupar_recomendacoes([_rec("F1", 1.0), _rec("F2", 2.0)])[0]
    severidades = {"F1": Severidade.BAIXA, "F2": Severidade.CRITICA}
    assert severidade_do_grupo(acao, severidades) is Severidade.CRITICA


def test_severidade_do_grupo_sem_diagnostico() -> None:
    acao = agrupar_recomendacoes([_rec("F1", 1.0)])[0]
    assert severidade_do_grupo(acao, {}) is Severidade.NAO_AVALIAVEL
