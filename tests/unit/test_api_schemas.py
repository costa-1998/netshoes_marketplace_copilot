"""Modelos de requisição e resposta do chat (task 9.1)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from kam_agent.api.schemas import RequisicaoChat


def test_mensagem_valida_aceita() -> None:
    assert RequisicaoChat(mensagem="oi").mensagem == "oi"


def test_mensagem_vazia_rejeitada() -> None:
    with pytest.raises(ValidationError):
        RequisicaoChat(mensagem="")


def test_mensagem_so_espacos_rejeitada() -> None:
    with pytest.raises(ValidationError):
        RequisicaoChat(mensagem="   ")


def test_mensagem_normalizada() -> None:
    assert RequisicaoChat(mensagem="  oi  ").mensagem == "oi"


def test_id_seller_no_corpo_nao_e_propagado() -> None:
    requisicao = RequisicaoChat.model_validate({"mensagem": "oi", "id_seller": "99999"})
    assert not hasattr(requisicao, "id_seller")
    assert "id_seller" not in requisicao.model_dump()


def test_card_png_e_opcional_e_default_none() -> None:
    from kam_agent.api.schemas import RespostaChat

    resposta = RespostaChat(resposta="ok", correlation_id="c", id_seller="10024")
    assert resposta.card_png_base64 is None
    assert resposta.model_dump()["card_png_base64"] is None


def test_card_png_nao_altera_campos_existentes() -> None:
    from kam_agent.api.schemas import RespostaChat

    resposta = RespostaChat(
        resposta="ok",
        correlation_id="c",
        id_seller="10024",
        especialista="preco",
        total_recomendacoes=3,
        card_png_base64="aGk=",
    )
    assert resposta.especialista == "preco"
    assert resposta.total_recomendacoes == 3
    assert resposta.card_png_base64 == "aGk="
