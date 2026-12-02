"""Zero, nulo e negativo como dado não preenchido (change 014, design D1).

O defeito que estes testes travam: ``0.0`` era medição válida em campo de
preço, duração e receita. Um preço vencedor zerado fazia o guardrail comparar
preço com zero; uma cobertura zerada acusava ruptura de Curva A imediata. Em
ambos os casos o copiloto acusava gargalo a partir de campo que ninguém mediu.

O contraexemplo importa tanto quanto: em **contagem** (estoque, cancelamentos,
etapas do funil) e em **diferença** (desvio de preço e de prazo), zero é
informação — e tratá-lo como ausência silenciaria gargalo real.
"""

from __future__ import annotations

from datetime import date

import pytest

from kam_agent.domain.aggregation import consolidar_janela
from kam_agent.domain.diagnostic_engine import diagnosticar_sku
from kam_agent.domain.enums import ResultadoGuardrail, Severidade, TipoGargalo
from kam_agent.domain.guardrails import (
    avaliar_buybox_preco_vs_logistica,
    avaliar_ruptura_curva_a,
    calcular_queda_maxima_checkout,
    classificar_gargalo,
    delta_percentual,
    medido,
    valor_medido,
)
from kam_agent.domain.models import PerformanceSKU, SkuFilhoConsolidado
from kam_agent.domain.price_simulation import (
    custo_unitario_implicito,
    simular_reducao_para_vencedor,
)

BASE = date(2026, 11, 14)


def _registro(**extra: object) -> PerformanceSKU:
    base: dict[str, object] = {
        "data": BASE,
        "id_seller": "10024",
        "sku_pai": "P1",
        "sku_filho": "F1",
    }
    base.update(extra)
    return PerformanceSKU(**base)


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


# --- A regra de medição -----------------------------------------------------


@pytest.mark.parametrize("valor", [None, 0.0, 0, -1.0])
def test_valor_nao_positivo_nao_e_medicao(valor: float | None) -> None:
    assert not medido(valor)
    assert valor_medido(valor) is None


@pytest.mark.parametrize("valor", [0.01, 1.0, 349.9])
def test_valor_positivo_e_medicao(valor: float) -> None:
    assert medido(valor)
    assert valor_medido(valor) == valor


def test_contagem_aceita_zero_quando_o_minimo_e_zero() -> None:
    """Estoque zero é medição: ``medido(0, minimo=-1)`` libera a contagem."""
    assert medido(0.0, minimo=-1.0)


# --- Preço ------------------------------------------------------------------


def test_preco_vencedor_zerado_nao_produz_gargalo_de_preco() -> None:
    resultado = avaliar_buybox_preco_vs_logistica(
        _registro(preco_por=100.0, winner_avg_price=0.0, delta_preco=0.0, buybox_win_rate=0.3)
    )
    assert resultado.resultado is ResultadoGuardrail.NAO_AVALIAVEL
    assert "vencedor" in resultado.motivo


def test_preco_praticado_zerado_nao_produz_gargalo_de_preco() -> None:
    resultado = avaliar_buybox_preco_vs_logistica(
        _registro(preco_por=0.0, winner_avg_price=90.0, delta_preco=0.0, buybox_win_rate=0.3)
    )
    assert resultado.resultado is ResultadoGuardrail.NAO_AVALIAVEL
    assert "praticado" in resultado.motivo


def test_preco_vencedor_nulo_nao_produz_gargalo_de_preco() -> None:
    resultado = avaliar_buybox_preco_vs_logistica(
        _registro(preco_por=100.0, winner_avg_price=None, delta_preco=0.0, buybox_win_rate=0.3)
    )
    assert resultado.resultado is ResultadoGuardrail.NAO_AVALIAVEL


def test_simulacao_com_preco_vencedor_zerado_nao_avaliavel() -> None:
    resultado = simular_reducao_para_vencedor(
        _registro(
            preco_por=100.0,
            winner_avg_price=0.0,
            percentual_de_comissao=0.2,
            margem=300.0,
            unidades_vendidas=10.0,
        )
    )
    assert resultado.resultado is ResultadoGuardrail.NAO_AVALIAVEL
    assert resultado.preco_piso is None


def test_classificar_gargalo_com_preco_vencedor_zerado_nao_acusa_preco() -> None:
    gargalo = classificar_gargalo(
        _registro(
            preco_por=100.0,
            winner_avg_price=0.0,
            delta_preco=0.0,
            buybox_win_rate=0.9,
            categoria_curva="B",
            cobertura=30.0,
            compras_faturadas=0.0,
            cancelamentos=0.0,
        )
    )
    assert gargalo is not TipoGargalo.PRECO_ACIMA_CONCORRENTE


# --- Prazo ------------------------------------------------------------------


def test_desvio_de_prazo_nulo_com_preco_competitivo_nao_acusa_logistica() -> None:
    """Antes, ``delta_prazo or 0.0`` transformava ausência em "sem desvio"."""
    resultado = avaliar_buybox_preco_vs_logistica(
        _registro(preco_por=90.0, winner_avg_price=90.0, delta_preco=0.0, buybox_win_rate=0.3)
    )
    assert resultado.resultado is ResultadoGuardrail.NAO_AVALIAVEL
    assert "prazo" in resultado.motivo


def test_desvio_de_prazo_zerado_continua_sendo_medicao() -> None:
    """Zero em diferença é igualdade com o vencedor, não ausência."""
    resultado = avaliar_buybox_preco_vs_logistica(
        _registro(
            preco_por=90.0,
            winner_avg_price=90.0,
            delta_preco=0.0,
            delta_prazo=0.0,
            buybox_win_rate=0.3,
        )
    )
    assert resultado.resultado is ResultadoGuardrail.BLOQUEADO


# --- Cobertura --------------------------------------------------------------


@pytest.mark.parametrize("cobertura", [0.0, None, -1.0])
def test_cobertura_nao_medida_nao_avaliavel_na_curva_a(cobertura: float | None) -> None:
    resultado = avaliar_ruptura_curva_a(_registro(categoria_curva="A", cobertura=cobertura))
    assert resultado.resultado is ResultadoGuardrail.NAO_AVALIAVEL


def test_cobertura_zerada_em_curva_a_nao_acusa_ruptura() -> None:
    """Cobertura zero não é "ruptura medida": é campo que a origem não preencheu."""
    diagnostico = diagnosticar_sku(_consolidado(categoria_curva="A", cobertura=0.0))
    assert diagnostico.gargalo is TipoGargalo.NAO_AVALIAVEL
    assert "cobertura" in diagnostico.motivo.lower()


# --- Receita ----------------------------------------------------------------


def test_receita_zerada_nao_produz_impacto_de_valor_zero() -> None:
    """Impacto ``R$ 0,00`` apresentado como estimativa é pior que ausente."""
    diagnostico = diagnosticar_sku(
        _consolidado(categoria_curva="A", cobertura=1.0, receita_faturada=0.0)
    )
    assert diagnostico.impacto_mensal_estimado is None


def test_receita_nula_nao_produz_impacto() -> None:
    diagnostico = diagnosticar_sku(
        _consolidado(categoria_curva="A", cobertura=1.0, receita_faturada=None)
    )
    assert diagnostico.impacto_mensal_estimado is None


# --- Comissão ---------------------------------------------------------------


def test_comissao_zerada_nao_sustenta_simulacao() -> None:
    resultado = simular_reducao_para_vencedor(
        _registro(
            preco_por=100.0,
            winner_avg_price=90.0,
            percentual_de_comissao=0.0,
            margem=300.0,
            unidades_vendidas=10.0,
        )
    )
    assert resultado.resultado is ResultadoGuardrail.NAO_AVALIAVEL
    assert "comissão" in resultado.motivo


def test_custo_nao_derivado_com_comissao_zerada() -> None:
    assert (
        custo_unitario_implicito(
            _registro(
                preco_por=100.0,
                percentual_de_comissao=0.0,
                margem=300.0,
                unidades_vendidas=10.0,
            )
        )
        is None
    )


# --- Severidade -------------------------------------------------------------


def test_severidade_de_preco_ausente_sem_preco_vencedor() -> None:
    diagnostico = diagnosticar_sku(
        _consolidado(
            preco_por=100.0,
            winner_avg_price=0.0,
            delta_preco=10.0,
            percentual_de_comissao=0.2,
            unidades_vendidas=10.0,
            margem=300.0,
            receita_faturada=1000.0,
        )
    )
    # Sem referência medida não há delta percentual, e sem delta não há severidade.
    assert diagnostico.delta_percentual_preco is None
    assert diagnostico.severidade is not Severidade.CRITICA


# --- Contraexemplos: zero que é medição ------------------------------------


def test_estoque_zero_continua_sendo_ruptura() -> None:
    """Estoque é contagem: zero é o gargalo mais grave que existe."""
    consolidado = consolidar_janela(
        (_registro(categoria_curva="A", cobertura=1.0, estoque=0.0, receita_faturada=1400.0),)
    )[0]
    assert consolidado.estoque == 0.0
    assert diagnosticar_sku(consolidado).gargalo is TipoGargalo.RUPTURA_CURVA_A


def test_cancelamentos_zerados_nao_geram_alerta() -> None:
    diagnostico = diagnosticar_sku(
        _consolidado(compras_faturadas=75.0, cancelamentos=0.0, taxa_cancelamento=0.0)
    )
    assert diagnostico.gargalo is not TipoGargalo.CANCELAMENTO_ALTO


def test_etapa_de_destino_zerada_mede_queda_de_cem_por_cento() -> None:
    """Etapa de destino zero é queda total, não etapa ausente."""
    queda, etapa = calcular_queda_maxima_checkout(
        _registro(
            adicao_ao_carrinho=100.0,
            adicao_de_informacoes_de_envio=0.0,
            adicao_de_pagamento=0.0,
        )
    )
    assert queda == pytest.approx(1.0)
    assert etapa == "adicao_de_informacoes_de_envio"


def test_etapa_de_destino_negativa_nao_avaliavel() -> None:
    with pytest.raises(ValueError):
        calcular_queda_maxima_checkout(
            _registro(
                adicao_ao_carrinho=100.0,
                adicao_de_informacoes_de_envio=-5.0,
                adicao_de_pagamento=10.0,
            )
        )


# --- Delta percentual -------------------------------------------------------


def test_delta_percentual_acima_do_vencedor() -> None:
    assert delta_percentual(100.0, 90.0) == pytest.approx(0.1111, rel=1e-3)


def test_delta_percentual_igual_ao_vencedor_e_zero() -> None:
    """Igualdade é informação: ``0.0``, não ``None``."""
    assert delta_percentual(90.0, 90.0) == 0.0


@pytest.mark.parametrize("referencia", [None, 0.0, -1.0])
def test_delta_percentual_ausente_sem_referencia_medida(referencia: float | None) -> None:
    assert delta_percentual(100.0, referencia) is None


def test_delta_percentual_ausente_sem_valor_praticado() -> None:
    assert delta_percentual(None, 90.0) is None
