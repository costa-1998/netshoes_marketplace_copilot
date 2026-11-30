"""Piso de rentabilidade na simulação de preço (task 3.6).

Os registros são construídos a partir de um custo unitário conhecido:
``custo = preco_por * (1 - comissao) - margem / unidades``.
"""

from __future__ import annotations

from datetime import date

import pytest

from kam_agent.domain.enums import ResultadoGuardrail
from kam_agent.domain.models import PerformanceSKU
from kam_agent.domain.price_simulation import (
    calcular_preco_piso,
    custo_unitario_implicito,
    simular_reducao_para_vencedor,
)


def _registro(
    preco_por: float,
    winner: float,
    custo_unitario: float,
    comissao: float = 0.2,
    unidades: float = 10.0,
) -> PerformanceSKU:
    margem = (preco_por * (1 - comissao) - custo_unitario) * unidades
    return PerformanceSKU(
        data=date(2026, 11, 14),
        id_seller="10024",
        sku_pai="P1",
        sku_filho="F1",
        preco_por=preco_por,
        winner_avg_price=winner,
        percentual_de_comissao=comissao,
        unidades_vendidas=unidades,
        margem=margem,
        receita_faturada=preco_por * unidades,
        rentabilidade=margem / (preco_por * unidades),
    )


def test_reducao_mantem_rentabilidade_aceita() -> None:
    # Custo 50: a 90, margem = 90*0.8-50 = 22 -> 24,4% de rentabilidade.
    resultado = simular_reducao_para_vencedor(_registro(100.0, 90.0, 50.0))
    assert resultado.resultado is ResultadoGuardrail.APROVADO
    assert resultado.rentabilidade_projetada is not None
    assert resultado.rentabilidade_projetada > 0.05


def test_reducao_viola_piso_rejeita() -> None:
    # Custo 70: a 90, margem = 72-70 = 2 -> 2,2% < 5%.
    resultado = simular_reducao_para_vencedor(_registro(100.0, 90.0, 70.0))
    assert resultado.resultado is ResultadoGuardrail.BLOQUEADO
    assert "piso" in resultado.motivo


def test_piso_exato_rejeita() -> None:
    # Custo 68,4: a 90, margem = 72-68,4 = 3,6 -> exatamente 4% ... usar 72-4.5
    # Para 5% exato: custo = 90*0.8 - 0.05*90 = 72 - 4.5 = 67.5
    resultado = simular_reducao_para_vencedor(_registro(100.0, 90.0, 67.5))
    assert resultado.resultado is ResultadoGuardrail.BLOQUEADO


def test_comissao_ausente_nao_avaliavel() -> None:
    registro = _registro(100.0, 90.0, 50.0).model_copy(update={"percentual_de_comissao": None})
    resultado = simular_reducao_para_vencedor(registro)
    assert resultado.resultado is ResultadoGuardrail.NAO_AVALIAVEL


def test_margem_ausente_nao_avaliavel() -> None:
    registro = _registro(100.0, 90.0, 50.0).model_copy(update={"margem": None})
    resultado = simular_reducao_para_vencedor(registro)
    assert resultado.resultado is ResultadoGuardrail.NAO_AVALIAVEL


def test_preco_vencedor_ausente_nao_avaliavel() -> None:
    registro = _registro(100.0, 90.0, 50.0).model_copy(update={"winner_avg_price": None})
    resultado = simular_reducao_para_vencedor(registro)
    assert resultado.resultado is ResultadoGuardrail.NAO_AVALIAVEL


def test_preco_ja_competitivo_sem_reducao() -> None:
    resultado = simular_reducao_para_vencedor(_registro(90.0, 95.0, 50.0))
    assert resultado.resultado is ResultadoGuardrail.APROVADO
    assert resultado.preco_projetado == 90.0


# --- 3.1 custo unitário implícito ------------------------------------------


def test_custo_unitario_derivado_do_estado() -> None:
    # custo = 100*0.8 - 300/10 = 80 - 30 = 50
    assert custo_unitario_implicito(_registro(100.0, 90.0, 50.0)) == pytest.approx(50.0)


def test_custo_unitario_ausente_quando_unidades_zero() -> None:
    registro = _registro(100.0, 90.0, 50.0).model_copy(update={"unidades_vendidas": 0.0})
    assert custo_unitario_implicito(registro) is None


# --- 3.2 preço-piso --------------------------------------------------------


def test_preco_piso_formula_fechada() -> None:
    # custo=50, comissao=0.2, piso=0.05 -> 50 / (0.8 - 0.05) = 66.666...
    assert calcular_preco_piso(50.0, 0.2) == pytest.approx(50.0 / 0.75)


def test_preco_piso_maior_que_vencedor_quando_reducao_viola_piso() -> None:
    # Custo 70: reduzir a 90 dá 2,2% < 5%. Piso = 70/0.75 = 93,33 > 90.
    resultado = simular_reducao_para_vencedor(_registro(100.0, 90.0, 70.0))
    assert resultado.resultado is ResultadoGuardrail.BLOQUEADO
    assert resultado.preco_piso is not None
    assert resultado.preco_piso > 90.0


def test_preco_piso_menor_que_vencedor_quando_reducao_aprovada() -> None:
    # Custo 50: reduzir a 90 dá 24,4% > 5%. Piso = 66,67 < 90.
    resultado = simular_reducao_para_vencedor(_registro(100.0, 90.0, 50.0))
    assert resultado.resultado is ResultadoGuardrail.APROVADO
    assert resultado.preco_piso is not None
    assert resultado.preco_piso <= 90.0


def test_preco_piso_inatingivel_quando_comissao_alta() -> None:
    assert calcular_preco_piso(50.0, 0.96) is None


# --- 3.3 bloqueio por 1P e Curva A -----------------------------------------


def test_1p_ativo_bloqueia_reducao() -> None:
    registro = _registro(100.0, 90.0, 50.0).model_copy(update={"tem_1p": True})
    resultado = simular_reducao_para_vencedor(registro)
    assert resultado.resultado is ResultadoGuardrail.BLOQUEADO
    assert "1P" in resultado.motivo


def test_curva_a_em_ruptura_bloqueia_reducao() -> None:
    registro = _registro(100.0, 90.0, 50.0).model_copy(
        update={"categoria_curva": "A", "cobertura": 1.0}
    )
    resultado = simular_reducao_para_vencedor(registro)
    assert resultado.resultado is ResultadoGuardrail.BLOQUEADO
    assert "Curva A" in resultado.motivo


def test_curva_a_com_cobertura_suficiente_nao_bloqueia() -> None:
    registro = _registro(100.0, 90.0, 50.0).model_copy(
        update={"categoria_curva": "A", "cobertura": 30.0}
    )
    assert simular_reducao_para_vencedor(registro).resultado is ResultadoGuardrail.APROVADO


def test_sem_1p_e_fora_de_ruptura_nao_bloqueia() -> None:
    registro = _registro(100.0, 90.0, 50.0).model_copy(
        update={"tem_1p": False, "categoria_curva": "B", "cobertura": 1.0}
    )
    assert simular_reducao_para_vencedor(registro).resultado is ResultadoGuardrail.APROVADO
