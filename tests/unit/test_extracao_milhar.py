"""Separação entre milhar e decimal na extração numérica (change 017).

Dois defeitos latentes apareceram com o catálogo real, ambos na mesma função:

1. ``1.429`` (mil quatrocentos e vinte e nove, em pt-BR) era lido como ``1.429``
   decimal, e a redação que citava "1.429 unidades" caía no fallback por
   "número inventado".
2. ``1.234.567`` não casava em nenhum ramo do padrão e era **descartado em
   silêncio** — pior caso, porque número não auditado passava sem ser visto.

As fixtures sintéticas nunca produziram volume de quatro dígitos nem redação com
separador de milhar, então a suíte passava com os dois.
"""

from __future__ import annotations

import pytest

from kam_agent.adapters.llm_validation import extrair_numeros, validar_numeros_da_redacao

# --- Milhar pt-BR ----------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    (
        ("1.429 unidades", 1429.0),
        ("2.000", 2000.0),
        ("R$ 1.429,00", 1429.0),
        ("1,429", 1429.0),
        ("R$ 52.631,72", 52631.72),
        ("1.234.567", 1234567.0),
    ),
)
def test_milhar_e_lido_como_milhar(texto: str, esperado: float) -> None:
    assert extrair_numeros(texto) == pytest.approx([esperado])


def test_numero_longo_nao_e_descartado_em_silencio() -> None:
    """``1.234.567`` sumia da extração — número inventado passava sem auditoria."""
    assert extrair_numeros("faturou 1.234.567 no mês") == pytest.approx([1234567.0])


# --- Fração preservada -----------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    (
        ("0.125", 0.125),
        ("0,64%", 0.64),
        ("12,5%", 12.5),
        ("0.018377065422352904", 0.018377065422352904),
        ("1.5e-7", 1.5e-07),
    ),
)
def test_decimal_e_fracao_continuam_decimais(texto: str, esperado: float) -> None:
    """A regra de milhar não pode transformar fração de percentual em inteiro."""
    assert extrair_numeros(texto) == pytest.approx([esperado])


def test_zero_na_parte_inteira_nunca_e_milhar() -> None:
    """``0.125`` tem três casas depois do ponto, e ainda assim é fração."""
    assert extrair_numeros("0.125") == pytest.approx([0.125])
    assert extrair_numeros("0,125") == pytest.approx([0.125])


# --- Consequência na auditoria --------------------------------------------


def test_redacao_citando_volume_de_quatro_digitos_e_aprovada() -> None:
    """O caso real: "1.429 unidades" com 1.429 no conjunto auditado."""
    texto = "A loja vendeu **1.429 unidades** no período e faturou **R$ 405.749,69**."
    valido, inventados = validar_numeros_da_redacao(texto, (1429.0, 405749.69))
    assert valido, f"reprovado indevidamente: {inventados}"


def test_numero_inventado_de_sete_digitos_e_reprovado() -> None:
    """A correção do descarte silencioso precisa barrar valor que não é auditado."""
    texto = "A loja faturou **R$ 9.999.999,00** no período."
    valido, inventados = validar_numeros_da_redacao(texto, (1429.0,))
    assert not valido
    assert inventados
