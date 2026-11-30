"""Validação numérica da redação do LLM (task 2.4, design D1)."""

from __future__ import annotations

from kam_agent.adapters.llm_validation import (
    extrair_numeros,
    validar_numeros_da_redacao,
)


def test_numero_auditado_e_aceito() -> None:
    valido, inventados = validar_numeros_da_redacao(
        "O impacto estimado é R$ 7.862,75 por mês.", [7862.75]
    )
    assert valido is True
    assert inventados == ()


def test_numero_inventado_e_reprovado() -> None:
    valido, inventados = validar_numeros_da_redacao(
        "O impacto estimado é R$ 9.999,99 por mês.", [7862.75]
    )
    assert valido is False
    assert 9999.99 in inventados


def test_contagens_estruturais_sao_aceitas() -> None:
    valido, _ = validar_numeros_da_redacao(
        "Estas são as 3 recomendações prioritárias para o seu catálogo.", []
    )
    assert valido is True


def test_percentual_formatado_com_virgula() -> None:
    assert extrair_numeros("rentabilidade de 5,5%") == [5.5]


def test_extrai_formato_pt_br_com_milhar() -> None:
    assert extrair_numeros("R$ 1.234,56") == [1234.56]


def test_extrai_formato_en_us() -> None:
    assert extrair_numeros("impacto de 1234.56 reais") == [1234.56]


def test_texto_sem_numero_e_valido() -> None:
    valido, inventados = validar_numeros_da_redacao("Nenhuma recomendação elegível.", [])
    assert valido is True
    assert inventados == ()


def test_tolerancia_absorve_arredondamento_de_exibicao() -> None:
    # 7862.752857 exibido como 7.862,75 deve passar.
    valido, _ = validar_numeros_da_redacao("R$ 7.862,75", [7862.752857142858])
    assert valido is True


def test_codigo_de_sku_nao_conta_como_numero() -> None:
    """Códigos alfanuméricos são identificadores auditados, não valores."""
    texto = "Reponha o SKU C79-1588-010-38: impacto de R$ 1.234,56/mês."
    valido, inventados = validar_numeros_da_redacao(texto, [1234.56])
    assert valido, inventados


def test_numero_inventado_ao_lado_de_sku_ainda_reprova() -> None:
    texto = "Reponha o SKU C79-1588-010-38: impacto de R$ 9.999,99/mês."
    valido, inventados = validar_numeros_da_redacao(texto, [1234.56])
    assert not valido
    assert 9999.99 in inventados
