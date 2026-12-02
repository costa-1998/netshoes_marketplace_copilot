"""Tabela de mapeamento schema → domínio (task 5.1)."""

from __future__ import annotations

import pytest

from kam_agent.adapters.schema_mapping import (
    MAPEAMENTO,
    campos_sem_origem,
    converter_registro,
    entradas_por_origem,
)


def test_toda_entrada_tem_origem_valida() -> None:
    for entrada in MAPEAMENTO:
        assert entrada.origem in {"fixture", "bigquery", "view"}


def test_toda_entrada_tem_coluna_ou_derivacao() -> None:
    for entrada in MAPEAMENTO:
        assert entrada.coluna is not None or entrada.derivacao is not None, entrada


def test_dois_vocabularios_cobertos() -> None:
    colunas_fixture = {e.coluna for e in entradas_por_origem("fixture")}
    colunas_view = {e.coluna for e in entradas_por_origem("view")}
    assert "preco_por" in colunas_fixture
    assert "tem_1p" in colunas_fixture
    assert "preco_por_fim_dia" in colunas_view
    assert "flag_1p_ativo_sku" in colunas_view


def test_derivacao_de_winner_avg_price_na_view() -> None:
    convertidos = converter_registro({"menor_preco_por_sku_dia": "349.9"}, "view")
    assert convertidos["winner_avg_price"] == pytest.approx(349.9)


def test_campo_sem_origem_permanece_ausente() -> None:
    # curva_abc não existe na view; categoria_curva não é mapeada para view.
    convertidos = converter_registro({"preco_por_fim_dia": "10"}, "view")
    assert "categoria_curva" not in convertidos
    assert "categoria_curva" in campos_sem_origem("view")


def test_campos_sem_origem_fixture_nao_incluem_metricas_conhecidas() -> None:
    sem_origem = campos_sem_origem("fixture")
    for campo in ("preco_por", "delta_preco", "tem_1p", "buybox_win_rate"):
        assert campo not in sem_origem


def test_conversao_fixture_traduz_linha_completa() -> None:
    linha = {
        "data": "2026-11-14",
        "id_seller": "10024",
        "sku_pai": "P1",
        "sku_filho": "F1",
        "preco_por": "349.9",
        "tem_1p": "false",
        "buybox_win_rate": "0.88",
    }
    convertidos = converter_registro(linha, "fixture")
    assert convertidos["preco_por"] == pytest.approx(349.9)
    assert convertidos["tem_1p"] is False
    assert convertidos["buybox_win_rate"] == pytest.approx(0.88)
    assert convertidos["sku_filho"] == "F1"


# --- Origem bigquery (change 004, design D1) --------------------------------


def test_bigquery_cobre_os_mesmos_campos_que_a_fixture() -> None:
    """A V1 serve todo campo que a fixture serve (change 017).

    Igualdade de campos, continência de colunas: a V1 renomeia duas colunas de
    percentual, então o vocabulário da origem é maior — o do domínio não muda.
    """
    campos_fixture = {e.campo for e in entradas_por_origem("fixture")}
    campos_bigquery = {e.campo for e in entradas_por_origem("bigquery")}
    assert campos_bigquery == campos_fixture


#: As duas colunas que a ``_V1`` renomeia (change 017). O campo do domínio é o
#: mesmo; o nome na origem muda.
_RENOMEADAS_NA_V1 = {
    "prazo_medio_envio": "prazo_medio_de_envio",
    "taxa_conversao": "taxa_de_conversao",
}


def test_bigquery_usa_as_mesmas_colunas_da_fixture_trocando_as_renomeadas() -> None:
    """A V1 difere da fixture exatamente nas duas colunas que ela renomeia."""
    colunas_fixture = {e.coluna for e in entradas_por_origem("fixture")}
    colunas_bigquery = {e.coluna for e in entradas_por_origem("bigquery")}
    esperado = (colunas_fixture - set(_RENOMEADAS_NA_V1)) | set(_RENOMEADAS_NA_V1.values())
    assert colunas_bigquery == esperado


@pytest.mark.parametrize(("antiga", "nova"), sorted(_RENOMEADAS_NA_V1.items()))
def test_coluna_renomeada_na_v1_alimenta_o_campo_da_fixture(antiga: str, nova: str) -> None:
    """A linha da V1 preenche o campo do domínio que a fixture preenche."""
    assert antiga in converter_registro({nova: "7.5"}, "bigquery")


def test_bigquery_nao_carrega_derivacao_da_view() -> None:
    """``winner_avg_price`` vem da coluna na fixture; a derivação é só da view."""
    for entrada in entradas_por_origem("bigquery"):
        if entrada.campo == "winner_avg_price":
            assert entrada.coluna == "winner_avg_price"
            assert entrada.derivacao is None


def test_conversao_bigquery_igual_a_da_fixture() -> None:
    linha = {
        "data": "2026-11-14",
        "id_seller": "10024",
        "sku_pai": "C79-1588-010",
        "sku_filho": "C79-1588-010-38",
        "nome_produto": "Tênis MJ2000",
        "categoria_curva": "A",
        "receita_faturada": "2099.4",
        "preco_1p": "",
        "tem_1p": "false",
        "cobertura": "0.6",
    }
    assert converter_registro(linha, "bigquery") == converter_registro(linha, "fixture")


def test_bigquery_preserva_semantica_de_zero_por_coluna() -> None:
    """Zero com significado de valor continua zero; vazio vira ausência."""
    convertidos = converter_registro({"receita_faturada": "0", "preco_1p": ""}, "bigquery")
    assert convertidos["receita_faturada"] == 0.0
    assert convertidos["preco_1p"] is None


# --- Equivalência de zero como ausência entre origens (change 014) ----------


#: A mesma linha lógica escrita nos dois vocabulários: preço, prazo e cobertura
#: zerados; estoque, cancelamento e etapa do funil zerados.
_LINHA_ZERADA = {
    "fixture": {
        "preco_por": "0",
        "prazo_medio_envio": "0",
        "cobertura": "0",
        "winner_avg_price": "0",
        "winner_avg_prazo": "0",
        "estoque": "0",
        "cancelamentos": "0",
        "adicao_ao_carrinho": "0",
    },
    "view": {
        "preco_por_fim_dia": "0",
        "prazo_visto_pond_fim_dia": "0",
        "faixa_de_cobertura_fim_dia": "0",
        "menor_preco_por_sku_dia": "0",
        "menor_prazo_visto_sku_dia": "0",
        "qtd_estoque_total_fim_dia": "0",
        "cancelamentos": "0",
        "adicao_ao_carrinho": "0",
    },
}


@pytest.mark.parametrize(
    "campo",
    ["preco_por", "prazo_medio_envio", "cobertura", "winner_avg_price", "winner_avg_prazo"],
)
def test_zero_vira_ausencia_em_preco_prazo_cobertura_nas_tres_origens(campo: str) -> None:
    """A mesma linha lógica zerada produz o mesmo campo ausente em fixture e view."""
    for origem in ("fixture", "bigquery", "view"):
        colunas = _LINHA_ZERADA["fixture" if origem != "view" else "view"]
        assert converter_registro(colunas, origem)[campo] is None, (origem, campo)


@pytest.mark.parametrize("origem", ["fixture", "bigquery", "view"])
def test_zero_de_contagem_permanece_zero_nas_tres_origens(origem: str) -> None:
    """Contagem zerada é informação: não pode virar ausência em nenhuma origem."""
    colunas = _LINHA_ZERADA["fixture" if origem != "view" else "view"]
    assert converter_registro(colunas, origem)["estoque"] == 0.0


@pytest.mark.parametrize("campo", ["cancelamentos", "adicao_ao_carrinho"])
@pytest.mark.parametrize("origem", ["fixture", "bigquery"])
def test_zero_de_etapa_e_cancelamento_permanece_zero(campo: str, origem: str) -> None:
    """Cancelamento e etapa do funil só existem na fixture; zero continua zero."""
    assert converter_registro(_LINHA_ZERADA["fixture"], origem)[campo] == 0.0


def test_derivacao_da_view_aplica_zero_como_ausencia() -> None:
    """O preço vencedor derivado da view herda a regra de zero."""
    assert converter_registro({"menor_preco_por_sku_dia": "0"}, "view")["winner_avg_price"] is None
    assert converter_registro({"menor_preco_por_sku_dia": "349.9"}, "view")[
        "winner_avg_price"
    ] == pytest.approx(349.9)


def test_bigquery_herda_zero_e_ausencia_da_fixture() -> None:
    """A tabela de bigquery é derivada da fixture: a flag não pode divergir."""
    por_campo = {
        e.campo: e.zero_e_ausencia for e in entradas_por_origem("bigquery") if e.coluna is not None
    }
    fixture = {e.campo: e.zero_e_ausencia for e in entradas_por_origem("fixture")}
    for campo, flag in fixture.items():
        assert por_campo[campo] == flag, campo
