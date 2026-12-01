"""Auditoria da redação proativa (change 013, design D4).

O que se verifica aqui é a fronteira: redação longa, sem gancho, com termo
interno ou com número inventado **não chega ao seller**. O texto reprovado é
substituído dentro do evento do modelo, e o substituto é o fallback do plano.
"""

from __future__ import annotations

from google.adk.models import LlmResponse
from google.genai import types

from kam_agent.agents.adk_outreach import (
    NOME_PROMPT_OUTREACH,
    auditar_contato_proativo,
    construir_workflow_proativo,
    instrucao_proativo,
)
from kam_agent.agents.contexto import RedacaoResposta
from kam_agent.agents.proativo import GANCHO_FINAL
from kam_agent.prompts import carregar


def _plano() -> dict:
    return {
        "nome_exibicao": "Futebol Shop",
        "mensagem_fallback": f"Oi, Futebol Shop! Tudo bem? {GANCHO_FINAL}",
        "valores_auditados": [6309.2],
        "kpis": {"gmv": 12345.0},
        "gargalos": [
            {
                "ordem": 1,
                "gargalo": "ruptura_curva_a",
                "sku_filho": "D41-0914-060-UN",
                "sku_pai": "D41-0914-060",
                "nome_produto": "Caneca Térmica Inox",
                "impacto_mensal_estimado": 6309.2,
                "estrategia": ["Reponha o estoque."],
            }
        ],
    }


class _Ctx:
    def __init__(self, estado: dict) -> None:
        self.state = estado


def _resposta(texto: str) -> LlmResponse:
    return LlmResponse(
        content=types.Content(
            role="model",
            parts=[types.Part(text=RedacaoResposta(texto=texto).model_dump_json())],
        )
    )


def _texto(resposta: LlmResponse) -> str:
    bruto = "".join(p.text for p in resposta.content.parts if p.text)
    return RedacaoResposta.model_validate_json(bruto).texto


def _ctx() -> _Ctx:
    return _Ctx({"proativo": _plano(), "correlation_id": "c1"})


# --- Aprovação --------------------------------------------------------------


def test_redacao_valida_passa_intacta() -> None:
    texto = "Oi, Futebol Shop! A Caneca Térmica Inox está em ruptura. Quer focar nela?"
    assert auditar_contato_proativo(_ctx(), _resposta(texto)) is None


# --- Reprovações ------------------------------------------------------------


def test_redacao_longa_e_substituida() -> None:
    texto = "Oi! " + ("muito texto " * 100) + "Qual você quer?"
    substituto = auditar_contato_proativo(_ctx(), _resposta(texto))
    assert substituto is not None
    assert _texto(substituto).endswith(GANCHO_FINAL)


def test_redacao_sem_gancho_e_substituida() -> None:
    texto = "Oi, Futebol Shop! A Caneca Térmica Inox está em ruptura."
    substituto = auditar_contato_proativo(_ctx(), _resposta(texto))
    assert substituto is not None
    assert _texto(substituto).endswith(GANCHO_FINAL)


def test_termo_interno_e_substituido() -> None:
    texto = "Oi! Consultei o bigquery e vi ruptura. Quer focar nela?"
    substituto = auditar_contato_proativo(_ctx(), _resposta(texto))
    assert substituto is not None
    assert "bigquery" not in _texto(substituto).lower()


def test_numero_inventado_e_substituido() -> None:
    texto = "Oi! Você está perdendo R$ 987.654,32 por mês. Quer focar nisso?"
    substituto = auditar_contato_proativo(_ctx(), _resposta(texto))
    assert substituto is not None
    assert "987.654,32" not in _texto(substituto)


def test_numero_auditado_e_aceito() -> None:
    texto = "Oi! Você está perdendo R$ 6.309,20 por mês na Caneca. Quer focar nisso?"
    assert auditar_contato_proativo(_ctx(), _resposta(texto)) is None


# --- Instrução e montagem ---------------------------------------------------


def test_instrucao_preenche_nome_e_gargalos() -> None:
    prompt = instrucao_proativo(_ctx())
    assert "Futebol Shop" in prompt
    assert "Caneca Térmica Inox" in prompt
    assert "{nome_fantasia}" not in prompt
    assert "{gargalos}" not in prompt


def test_prompt_de_outreach_vem_do_pacote() -> None:
    assert carregar(NOME_PROMPT_OUTREACH).strip()


def test_workflow_proativo_tem_um_no() -> None:
    from kam_agent.adapters.adk_llm import MockKamLlm

    grafo = construir_workflow_proativo(MockKamLlm())
    nomes = {no.name for no in grafo.graph.nodes}
    assert "redigir_proativo" in nomes
