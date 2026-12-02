"""Percentual exato de ajuste para igualar o vencedor (change 015, design D4).

A frase diz o **tamanho** do ajuste — "reduza 7,5% para igualar a oferta
vencedora". Quem autoriza o corte continua sendo o guardrail: por isso a frase
some quando a simulação não aprova, e por isso ela nunca aparece quando o delta
não foi medido. Nenhum cálculo novo: o percentual é o ``delta_percentual`` que
o diagnóstico já expõe.
"""

from __future__ import annotations

import pytest

from kam_agent.apresentacao import (
    enfatizar,
    formatar_percentual_curto,
    frase_ajuste_percentual,
)


def test_delta_positivo_autorizado_emite_a_reducao() -> None:
    frase = frase_ajuste_percentual(0.075)
    assert frase == ("Reduza o preço em **7,5%** para igualar a oferta vencedora.")


def test_percentual_vai_em_negrito() -> None:
    assert enfatizar("7,5%") in frase_ajuste_percentual(0.075)


def test_delta_zero_e_alinhamento_nao_reducao_de_zero() -> None:
    """ "Reduza 0,0%" soaria a erro de cálculo."""
    frase = frase_ajuste_percentual(0.0)
    assert frase == "Seu preço já está alinhado com o vencedor."
    assert "Reduza" not in frase


def test_delta_irrelevante_conta_como_alinhado() -> None:
    assert frase_ajuste_percentual(0.0001) == "Seu preço já está alinhado com o vencedor."


def test_delta_negativo_nao_gera_reducao() -> None:
    """Preço abaixo do vencedor: não há o que reduzir."""
    assert frase_ajuste_percentual(-0.05) is None


def test_delta_ausente_nao_emite_frase() -> None:
    assert frase_ajuste_percentual(None) is None


def test_simulacao_nao_aprovada_suprime_a_reducao() -> None:
    """A frase descreve o tamanho; a autorização continua sendo do guardrail."""
    assert frase_ajuste_percentual(0.075, autorizado=False) is None


def test_nao_aprovado_mas_alinhado_continua_informando_alinhamento() -> None:
    """Alinhamento não é recomendação de corte: não depende de autorização."""
    assert frase_ajuste_percentual(0.0, autorizado=False) == (
        "Seu preço já está alinhado com o vencedor."
    )


@pytest.mark.parametrize(
    ("delta", "esperado"),
    [(0.075, "7,5%"), (0.12, "12,0%"), (0.0005, "0,1%"), (1.0, "100,0%")],
)
def test_formato_ptbr_com_uma_casa(delta: float, esperado: str) -> None:
    assert formatar_percentual_curto(delta) == esperado


def test_formatar_percentual_curto_sem_valor() -> None:
    assert formatar_percentual_curto(None) == "—"


def test_frase_nao_vaza_metrica_interna() -> None:
    """014 continua valendo: nenhum termo de régua interna na frase."""
    frase = frase_ajuste_percentual(0.075) or ""
    for proibido in ("rentabilidade", "margem", "comissão", "conversão", "1P"):
        assert proibido not in frase
