"""Estado tipado do grafo de orquestração."""

from __future__ import annotations

from typing import NotRequired, TypedDict

from kam_agent.domain.diagnostic_engine import DiagnosticoSKU
from kam_agent.domain.models import (
    PerformanceSKU,
    Recomendacao,
    ResultadoGuardrailDetalhado,
    SellerMaster,
    SkuFilhoConsolidado,
)
from kam_agent.domain.price_simulation import ResultadoSimulacaoPreco
from kam_agent.ports.llm_port import LLMPort, TurnoConversa
from kam_agent.ports.renderer_port import RendererPort


class EstadoAgente(TypedDict):
    """Estado transportado entre nós do grafo.

    ``id_seller`` é obrigatório: sem ele o fluxo não consulta dados. As portas
    de LLM e de renderização viajam no estado porque a execução é instanciada
    por requisição (design D4); quando ausentes, o fluxo é o determinístico.
    """

    id_seller: str
    mensagem: str
    correlation_id: str
    llm: NotRequired[LLMPort | None]
    renderer: NotRequired[RendererPort | None]
    seller: NotRequired[SellerMaster | None]
    especialista: NotRequired[str | None]
    ferramenta: NotRequired[str | None]
    registros: NotRequired[tuple[PerformanceSKU, ...]]
    consolidados: NotRequired[tuple[SkuFilhoConsolidado, ...]]
    diagnosticos: NotRequired[tuple[DiagnosticoSKU, ...]]
    recomendacoes: NotRequired[tuple[Recomendacao, ...]]
    guardrails: NotRequired[tuple[ResultadoGuardrailDetalhado, ...]]
    simulacao_preco: NotRequired[ResultadoSimulacaoPreco | None]
    resposta: NotRequired[str | None]
    card_png_base64: NotRequired[str | None]
    degradacao_llm: NotRequired[str | None]
    erro: NotRequired[str | None]
    #: Turnos anteriores da mesma sessão, como referência de assunto (D5 da 009).
    turnos: NotRequired[tuple[TurnoConversa, ...]]


CAMPOS_OBRIGATORIOS: tuple[str, ...] = ("id_seller", "mensagem", "correlation_id")


def validar_estado(estado: EstadoAgente) -> list[str]:
    """Lista os campos obrigatórios ausentes no estado."""
    ausentes: list[str] = []
    for campo in CAMPOS_OBRIGATORIOS:
        if not estado.get(campo):
            ausentes.append(campo)
    return ausentes
