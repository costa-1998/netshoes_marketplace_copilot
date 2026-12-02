"""Nome de exibição do seller: marca, nunca razão social nem documento (017/D3).

O cadastro real da ``seller_master_V1`` tem ``nome_fantasia`` em 100% das linhas,
mas o conteúdo não é nome de loja: 2.435 de 4.060 são razão social e 408
carregam CPF. Exibir o valor cru faz a Nath cumprimentar o seller com
"Oi, SHOPTENNIS COMERCIO DE ARTIGOS ESPORTIVOS LTDA!" ou com o CPF dele.
"""

from __future__ import annotations

import pytest

from kam_agent.apresentacao import (
    NOME_NEUTRO,
    contem_documento_fiscal,
    formatar_caixa_amigavel,
    nome_de_marca,
    nome_exibicao,
)
from kam_agent.domain.models import SellerMaster


def _seller(fantasia: str | None, nome: str | None = "ATIVA ESPORTES") -> SellerMaster:
    return SellerMaster(
        id_seller="7863",
        nome_seller=nome or "",
        nome_fantasia=fantasia,
    )


# --- Aceitação do nome fantasia --------------------------------------------


def test_fantasia_de_marca_e_aceito() -> None:
    assert nome_de_marca("PUTZ") == "PUTZ"


def test_fantasia_razao_social_e_rejeitado() -> None:
    for valor in (
        "SHOPTENNIS COMERCIO DE ARTIGOS ESPORTIVOS LTDA",
        "SPORTLINS CALCADOS EIRELI",
        "AL RIBEIRO EIRELI ME",
        "ALINE L. DE SOUZA - EPP",
        "MUVIN ESPORTES S.A",
        "COMERCIAL LANDUCCI LIMITADA",
    ):
        assert nome_de_marca(valor) is None, valor


def test_fantasia_com_cpf_e_rejeitado() -> None:
    for valor in (
        "SARAH DOS SANTOS MENDES 07749944958",
        "JEAN LUIZ DE PAIVA RODRIGUES 15960462796",
        "DOUGLAS RAFAEL RIBEIRO 07830554633",
    ):
        assert nome_de_marca(valor) is None, valor


def test_fantasia_vazio_e_rejeitado() -> None:
    assert nome_de_marca(None) is None
    assert nome_de_marca("   ") is None


# --- Escolha do nome de exibição -------------------------------------------


def test_exibicao_cai_para_o_nome_do_seller_quando_fantasia_e_razao_social() -> None:
    assert nome_exibicao(_seller("SHOPTENNIS COMERCIO DE ARTIGOS ESPORTIVOS LTDA")) == (
        "Ativa Esportes"
    )


def test_exibicao_cai_para_o_nome_do_seller_quando_fantasia_tem_cpf() -> None:
    assert nome_exibicao(_seller("SARAH DOS SANTOS MENDES 07749944958", "FIRST DOWN")) == (
        "First Down"
    )


def test_exibicao_usa_o_fantasia_quando_e_marca() -> None:
    assert nome_exibicao(_seller("PUTZ", "OUTRA COISA")) == "Putz"


def test_exibicao_nunca_devolve_documento_mesmo_vindo_do_nome_do_seller() -> None:
    """Existe seller cujo ``nome_seller`` é ``53444522 GABRIEL ORTIZ TOLLER``."""
    exibido = nome_exibicao(_seller(None, "53444522 GABRIEL ORTIZ TOLLER"))
    assert not contem_documento_fiscal(exibido)
    assert exibido == NOME_NEUTRO


def test_exibicao_sem_nenhum_nome_usa_tratamento_neutro() -> None:
    assert nome_exibicao(_seller(None, None)) == NOME_NEUTRO


def test_exibicao_sem_seller() -> None:
    assert nome_exibicao(None) == NOME_NEUTRO


def test_id_do_seller_nunca_vira_nome() -> None:
    assert "7863" not in nome_exibicao(_seller(None, None))


# --- Caixa amigável --------------------------------------------------------


def test_caixa_alta_vira_caixa_amigavel() -> None:
    assert formatar_caixa_amigavel("ATIVA ESPORTES") == "Ativa Esportes"


def test_sigla_curta_e_preservada() -> None:
    assert formatar_caixa_amigavel("JK SHOES IMPORTADOS") == "JK Shoes Importados"


def test_token_com_digito_e_preservado() -> None:
    assert formatar_caixa_amigavel("10K SPORTS") == "10K Sports"


def test_conectivo_fica_em_minuscula() -> None:
    assert formatar_caixa_amigavel("JESSICA DE ALMEIDA MORAIS") == "Jessica de Almeida Morais"


def test_inicial_nao_e_tratada_como_conectivo() -> None:
    """``J A CAMISARIA`` tem iniciais, não preposições."""
    assert formatar_caixa_amigavel("J A CAMISARIA") == "J A Camisaria"


def test_caixa_mista_e_preservada() -> None:
    """Marca grafada em caixa mista é intencional; não se mexe."""
    assert formatar_caixa_amigavel("Lila Martore") == "Lila Martore"


# --- Guardrail de documento ------------------------------------------------


@pytest.mark.parametrize(
    "texto",
    ("07749944958", "CNPJ 12.345.678/0001-90", "Titular 15960462796"),
)
def test_documento_e_detectado(texto: str) -> None:
    assert contem_documento_fiscal(texto)


@pytest.mark.parametrize("texto", ("ATIVA ESPORTES", "10K SPORTS", "Putz", ""))
def test_texto_sem_documento(texto: str) -> None:
    assert not contem_documento_fiscal(texto)
