"""Contrato da porta de LLM (task 2.1)."""

from __future__ import annotations

from kam_agent.ports.llm_port import (
    ContextoRedacao,
    InterpretacaoMensagem,
    LLMPort,
    RedacaoResposta,
)


class _StubValido:
    def interpretar(self, mensagem: str) -> InterpretacaoMensagem:
        return InterpretacaoMensagem(intencao="preco", ferramenta="simular_preco_sku")

    def redigir(self, contexto: ContextoRedacao) -> RedacaoResposta:
        return RedacaoResposta(texto="ok")


class _StubIncompleto:
    def interpretar(self, mensagem: str) -> InterpretacaoMensagem:
        return InterpretacaoMensagem(intencao="x", ferramenta="y")


def test_stub_completo_satisfaz_protocolo() -> None:
    assert isinstance(_StubValido(), LLMPort)


def test_stub_incompleto_nao_satisfaz_protocolo() -> None:
    assert not isinstance(_StubIncompleto(), LLMPort)


def test_interpretacao_rejeita_campo_extra() -> None:
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        InterpretacaoMensagem(intencao="x", ferramenta="y", id_seller="10024")


def test_interpretacao_exige_campos() -> None:
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        InterpretacaoMensagem(intencao="", ferramenta="y")


def test_contexto_nao_carrega_id_seller() -> None:
    """O contexto de redação não expõe o identificador do seller (design D9)."""
    campos = set(ContextoRedacao.model_fields)
    assert "id_seller" not in campos
    assert "registros" not in campos
