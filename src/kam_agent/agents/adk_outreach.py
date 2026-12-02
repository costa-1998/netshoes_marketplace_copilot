"""Redação do contato proativo em ADK (change 013, design D3/D4).

O contato proativo é um `Workflow` mínimo — `START → redigir_proativo` — mas
roda pelo **mesmo** `Runner`, com a **mesma** ponte de sessão do pipeline de
chat. A diferença está no que se pede ao modelo e no que a auditoria aceita:
mensagem curta, com o nome fantasia e um gancho de escolha, e nenhum plano de
ação detalhado.

A auditoria vive aqui, e não no pipeline consultivo, porque as regras são
outras: comprimento e gancho não se aplicam à resposta reativa, e o conjunto
auditado é o do plano proativo, não o do turno de diagnóstico.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

from google.adk.agents import LlmAgent
from google.adk.models import BaseLlm, LlmResponse
from google.adk.workflow import START, Workflow
from google.genai import types
from pydantic import BaseModel

from kam_agent.adapters.llm_validation import (
    validar_numeros_da_redacao,
    validar_sem_vazamento,
    validar_tom_da_redacao,
)
from kam_agent.agents.contexto import ContextoRedacao, RedacaoResposta
from kam_agent.agents.proativo import (
    LIMITE_CARACTERES_PROATIVO,
    texto_proativo_deterministico,
    valores_auditados_do_plano,
)
from kam_agent.prompts import carregar

if TYPE_CHECKING:
    from google.adk.models.llm_request import LlmRequest

logger = logging.getLogger(__name__)

#: Instrução do contato proativo (change 013).
NOME_PROMPT_OUTREACH = "outreach_instructions.txt"

#: Nome do agente de redação proativa no grafo.
NO_REDIGIR_PROATIVO = "redigir_proativo"

#: Nome da aplicação no ADK — o mesmo do pipeline consultivo, para a ponte de
#: sessão ser a mesma.
APP_ADK = "kam_copiloto"

#: Texto devolvido quando não há plano nem contexto para redigir.
SEM_CONTEXTO = "Não encontrei gargalos acionáveis para a sua loja agora."


def _estado(ctx: Any) -> dict[str, Any]:
    bruto = ctx.state.to_dict() if hasattr(ctx.state, "to_dict") else dict(ctx.state)
    return dict(bruto)


def _como_dict(valor: Any) -> dict[str, Any]:
    """Normaliza a saída do modelo (``dict``, ``BaseModel`` ou JSON)."""
    if isinstance(valor, dict):
        return valor
    if isinstance(valor, BaseModel):
        return valor.model_dump()
    if isinstance(valor, str):
        try:
            carregado = json.loads(valor)
        except json.JSONDecodeError:
            return {}
        return carregado if isinstance(carregado, dict) else {}
    return {}


def _texto_da_resposta(resposta: LlmResponse) -> str | None:
    conteudo = resposta.content
    if conteudo is None or not conteudo.parts:
        return None
    bruto = "".join(p.text for p in conteudo.parts if p.text)
    if not bruto:
        return None
    texto = _como_dict(bruto).get("texto")
    return texto if isinstance(texto, str) and texto.strip() else bruto


def _substituir(texto: str) -> LlmResponse:
    return LlmResponse(
        content=types.Content(
            role="model",
            parts=[types.Part(text=RedacaoResposta(texto=texto).model_dump_json())],
        )
    )


# --- Instrução --------------------------------------------------------------


def instrucao_proativo(ctx: Any) -> str:
    """Instrução do contato proativo, com o plano já serializado.

    Callable, e não template: o ADK interpola ``{...}`` contra o estado, e o
    contexto do plano é JSON — as chaves colidiriam com variáveis de template.
    """
    estado = _estado(ctx)
    plano = estado.get("proativo") or {}
    contexto = estado.get("contexto_redacao")
    gargalos = _resumo_gargalos(plano)
    return carregar(NOME_PROMPT_OUTREACH).format(
        nome_fantasia=str(plano.get("nome_exibicao") or "sua loja"),
        gargalos=gargalos,
        contexto=(
            contexto
            if isinstance(contexto, str)
            else ContextoRedacao(modo="proativo").model_dump_json()
        ),
    )


def _resumo_gargalos(plano: dict[str, Any]) -> str:
    """Lista textual dos gargalos, para a instrução do modelo.

    O produto vem como ``Nome (SKU)`` (D1/015): a instrução já mostra a forma
    que a redação deve usar, e o modelo tende a copiar o que lê.
    """
    from kam_agent.apresentacao import identidade_produto

    linhas: list[str] = []
    for gargalo in plano.get("gargalos") or ():
        produto = identidade_produto(
            gargalo.get("nome_produto"),
            gargalo.get("sku_filho") or gargalo.get("sku_pai"),
        )
        impacto = gargalo.get("impacto_mensal_estimado")
        linhas.append(
            f"- [{gargalo.get('ordem')}] {gargalo.get('gargalo')} em {produto} "
            f"(impacto mensal estimado: {impacto})"
        )
    return "\n".join(linhas) if linhas else "(nenhum gargalo acionável no período)"


# --- Auditoria --------------------------------------------------------------


def _termina_com_gancho(texto: str) -> bool:
    """True quando o texto fecha com pergunta — o gancho de escolha."""
    final = (texto or "").strip().rstrip("\"')]").strip()
    return final.endswith("?")


def auditar_contato_proativo(ctx: Any, resposta: LlmResponse) -> LlmResponse | None:
    """Valida a abertura proativa e substitui a resposta reprovada (design D4).

    Quatro reprovações: texto longo demais, sem gancho final, com termo interno
    ou com número fora do auditado. A substituição acontece **dentro do
    evento**, então o texto reprovado não chega nem ao ``output_key`` nem ao
    seller.
    """
    texto = _texto_da_resposta(resposta)
    if texto is None:
        return None

    estado = _estado(ctx)
    plano = estado.get("proativo") or {}
    fallback = texto_proativo_deterministico(plano)

    if len(texto) > LIMITE_CARACTERES_PROATIVO:
        logger.warning(
            "Redação proativa com %d caracteres; usando fallback (correlation_id=%s)",
            len(texto),
            estado.get("correlation_id"),
        )
        return _substituir(fallback)

    if not _termina_com_gancho(texto):
        logger.warning(
            "Redação proativa sem gancho final; usando fallback (correlation_id=%s)",
            estado.get("correlation_id"),
        )
        return _substituir(fallback)

    sem_vazamento, termos = validar_sem_vazamento(texto)
    if not sem_vazamento:
        logger.warning(
            "Redação proativa expôs termo interno %s; usando fallback (correlation_id=%s)",
            termos,
            estado.get("correlation_id"),
        )
        return _substituir(fallback)

    tom_valido, fora_de_tom = validar_tom_da_redacao(texto)
    if not tom_valido:
        logger.warning(
            "Redação proativa fora das diretrizes de tom %s; usando fallback (correlation_id=%s)",
            fora_de_tom,
            estado.get("correlation_id"),
        )
        return _substituir(fallback)

    valido, inventados = validar_numeros_da_redacao(
        texto,
        valores_auditados_do_plano(plano),
        skus_auditados=frozenset(_skus_do_plano(plano)),
    )
    if not valido:
        logger.warning(
            "Redação proativa citou números fora do auditado %s; usando fallback "
            "(correlation_id=%s)",
            inventados,
            estado.get("correlation_id"),
        )
        return _substituir(fallback)

    return None


def _skus_do_plano(plano: dict[str, Any]) -> set[str]:
    skus: set[str] = set()
    for gargalo in plano.get("gargalos") or ():
        for chave in ("sku_filho", "sku_pai"):
            valor = gargalo.get(chave)
            if valor:
                skus.add(str(valor))
    return skus


def ao_falhar_modelo_proativo(ctx: Any, request: LlmRequest, exc: Exception) -> LlmResponse:
    """Fallback determinístico quando o provedor remoto falha."""
    logger.warning(
        "Redação proativa falhou; usando texto determinístico (correlation_id=%s)",
        _estado(ctx).get("correlation_id"),
        exc_info=exc,
    )
    plano = _estado(ctx).get("proativo") or {}
    return _substituir(texto_proativo_deterministico(plano))


# --- Montagem ---------------------------------------------------------------


def construir_workflow_proativo(modelo: BaseLlm) -> Workflow:
    """Monta o ``Workflow`` mínimo do contato proativo.

    O modelo é injetado (local ou remoto) pelo chamador — o caminho é o mesmo
    nos dois casos, como no pipeline consultivo.
    """
    redator = LlmAgent(
        name=NO_REDIGIR_PROATIVO,
        model=modelo,
        instruction=instrucao_proativo,
        output_schema=RedacaoResposta,
        output_key="redacao",
        after_model_callback=auditar_contato_proativo,
        on_model_error_callback=ao_falhar_modelo_proativo,
    )
    return Workflow(name=APP_ADK, edges=[(START, redator)])


__all__ = [
    "APP_ADK",
    "NOME_PROMPT_OUTREACH",
    "NO_REDIGIR_PROATIVO",
    "auditar_contato_proativo",
    "construir_workflow_proativo",
    "instrucao_proativo",
]
