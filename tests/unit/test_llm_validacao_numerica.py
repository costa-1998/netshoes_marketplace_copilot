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


# --- Regressão da change 005: formas numéricas que o contexto pode exibir ---


def test_float_de_alta_precisao_e_um_unico_valor() -> None:
    """Regressão: ``0.018377065422352904`` era lido como ``0.018`` + ``377...``.

    O fragmento de 15 dígitos não existia no conjunto auditado e reprovava
    redação legítima, derrubando toda resposta que citasse KPI fracionário.
    """
    assert extrair_numeros("conversão de 0.018377065422352904") == [0.018377065422352904]


def test_kpi_fracionario_auditado_e_aceito() -> None:
    texto = "A taxa de conversão é 0.018377065422352904 e a rentabilidade 0.29319502485240767."
    valido, inventados = validar_numeros_da_redacao(
        texto, [0.018377065422352904, 0.29319502485240767]
    )
    assert valido, inventados


def test_milhar_com_ponto_e_decimal_com_virgula() -> None:
    assert extrair_numeros("GMV de R$ 142.304,12") == [142304.12]


def test_milhar_com_virgula_e_decimal_com_ponto() -> None:
    """Formato en-US: o ramo de milhar tem de vencer o decimal simples."""
    assert extrair_numeros("GMV de 142,304.12") == [142304.12]


def test_milhar_pt_br_com_multiplos_grupos() -> None:
    assert extrair_numeros("R$ 1.234.567,89") == [1234567.89]


def test_notacao_cientifica() -> None:
    assert extrair_numeros("variação de 1.5e-7") == [1.5e-07]
    assert extrair_numeros("ordem de 2,5E+10") == [25000000000.0]


def test_sku_ao_lado_de_valor_continua_descartado() -> None:
    texto = "SKU C79-1588-010-38 e C79-1700-001-36: impacto de R$ 1.234,56/mês."
    assert extrair_numeros(texto) == [1234.56]
    valido, inventados = validar_numeros_da_redacao(texto, [1234.56])
    assert valido, inventados


def test_afrouxamento_da_forma_nao_afrouxa_o_guardrail() -> None:
    """Aceitar mais formatos não pode aceitar mais números."""
    texto = "A conversão é 0.018377065422352904 e o impacto R$ 9.999,99/mês."
    valido, inventados = validar_numeros_da_redacao(texto, [0.018377065422352904, 1234.56])
    assert not valido
    assert 9999.99 in inventados


# --- Change 009: SKU puramente numérico ----------------------------------


def test_sku_numerico_auditado_nao_conta_como_numero() -> None:
    """Regressão da 009: ``206-0246-068-6`` virava cinco números e reprovava."""
    texto = "O SKU 206-0246-068-6 faturou R$ 1.234,56 no período."
    valido, inventados = validar_numeros_da_redacao(
        texto, [1234.56], skus_auditados=frozenset({"206-0246-068-6"})
    )
    assert valido, inventados


def test_sem_conjunto_o_sku_numerico_ainda_vira_numero() -> None:
    """Sem o conjunto auditado, o comportamento antigo é preservado."""
    assert extrair_numeros("SKU 206-0246-068-6") == [206.0, 246.0, 68.0, 6.0]


def test_codigo_numerico_nao_auditado_reprova() -> None:
    """Código em formato de SKU que não é do catálogo não vira passe livre."""
    valido, inventados = validar_numeros_da_redacao(
        "SKU 999-888-777-6 faturou R$ 1.234,56", [1234.56]
    )
    assert not valido
    assert 999.0 in inventados
