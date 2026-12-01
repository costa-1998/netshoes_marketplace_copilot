"""MockKamLlm: determinístico e idêntico ao roteador (change 012, design D6).

O mock deixou de ser um adapter de porta e virou ``BaseLlm``. O que ele
continua garantindo: interpretação igual ao roteador por palavra-chave e
redação que é literalmente o template determinístico — sem rede.
"""

from __future__ import annotations

import asyncio

from google.adk.models.llm_request import LlmRequest
from google.genai import types

from kam_agent.adapters.adk_llm import (
    MockKamLlm,
    interpretacao_deterministica,
    preencher_contexto,
    preencher_mensagem,
)
from kam_agent.agents.contexto import ContextoRedacao, InterpretacaoMensagem, RedacaoResposta
from kam_agent.agents.router import rotear


def _requisicao(schema: type) -> LlmRequest:
    requisicao = LlmRequest()
    requisicao.set_output_schema(schema)
    return requisicao


def _resposta(modelo: MockKamLlm, schema: type) -> str:
    async def _coletar() -> str:
        partes: list[str] = []
        async for evento in modelo.generate_content_async(_requisicao(schema)):
            partes.extend(p.text for p in (evento.content.parts or ()) if p.text)
        return "".join(partes)

    return asyncio.run(_coletar())


def test_interpretacao_igual_ao_roteador() -> None:
    for mensagem in ("diagnostico", "preço do concorrente", "estoque", "funil", "oi"):
        modelo = MockKamLlm()
        preencher_mensagem(modelo, mensagem)
        payload = _resposta(modelo, InterpretacaoMensagem)
        assert InterpretacaoMensagem.model_validate_json(payload).intencao == rotear(mensagem)


def test_interpretacao_e_deterministica() -> None:
    primeira = interpretacao_deterministica("quero ver meu diagnostico")
    segunda = interpretacao_deterministica("quero ver meu diagnostico")
    assert primeira == segunda


def test_intencao_preco_escolhe_simulador() -> None:
    assert interpretacao_deterministica("meu preco esta alto").ferramenta == "simular_preco_sku"


def test_intencao_diagnostico_escolhe_catalogo() -> None:
    assert (
        interpretacao_deterministica("quero ver meu diagnostico").ferramenta
        == "diagnosticar_catalogo"
    )


def test_redacao_segue_o_contexto_auditado() -> None:
    """O mock redige pelo template, sobre o mesmo contexto que o real recebe."""
    modelo = MockKamLlm()
    preencher_contexto(
        modelo,
        ContextoRedacao(
            nome_seller="Mary Jane Calçados",
            intencao="diagnostico",
            recomendacoes=("Repor estoque do SKU F1",),
        ),
    )
    payload = _resposta(modelo, RedacaoResposta)
    texto = RedacaoResposta.model_validate_json(payload).texto
    assert "Mary Jane Calçados" in texto
    assert "Repor estoque do SKU F1" in texto


def test_redacao_sem_contexto_explica_ausencia() -> None:
    """Sem recomendações, o mock diz isso — não inventa dado."""
    modelo = MockKamLlm()
    payload = _resposta(modelo, RedacaoResposta)
    texto = RedacaoResposta.model_validate_json(payload).texto
    assert "Nenhuma recomendação" in texto


def test_schema_de_redacao_nao_recebe_interpretacao() -> None:
    """O contrato pedido na requisição decide a saída, não o estado do mock."""
    modelo = MockKamLlm()
    preencher_mensagem(modelo, "diagnostico")
    preencher_contexto(
        modelo,
        ContextoRedacao(intencao="conversa", nome_seller="Ana"),
    )
    payload = _resposta(modelo, RedacaoResposta)
    texto = RedacaoResposta.model_validate_json(payload).texto
    assert texto.startswith("Olá, Ana!")


def test_requisicao_sem_schema_conhecido_nao_quebra() -> None:
    modelo = MockKamLlm()
    requisicao = LlmRequest()
    requisicao.config.response_mime_type = "text/plain"
    assert modelo._payload(requisicao)


def test_conteudo_da_resposta_e_role_model() -> None:
    modelo = MockKamLlm()

    async def _primeiro():
        async for evento in modelo.generate_content_async(_requisicao(InterpretacaoMensagem)):
            return evento

    evento = asyncio.run(_primeiro())
    assert evento.content.role == "model"
    assert isinstance(evento.content.parts[0], types.Part)
