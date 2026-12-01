"""Estado tipado do grafo de orquestração."""

from __future__ import annotations

from typing import Any, NotRequired, TypedDict

from kam_agent.agents.contexto import TurnoConversa
from kam_agent.domain.diagnostic_engine import DiagnosticoSKU
from kam_agent.domain.models import (
    PerformanceSKU,
    Recomendacao,
    ResultadoGuardrailDetalhado,
    SellerMaster,
    SkuFilhoConsolidado,
)
from kam_agent.domain.price_simulation import ResultadoSimulacaoPreco
from kam_agent.ports.renderer_port import RendererPort


class EstadoAgente(TypedDict):
    """Estado transportado entre nós do grafo.

    ``id_seller`` é obrigatório: sem ele o fluxo não consulta dados. A porta de
    renderização viaja no estado porque a execução é instanciada por requisição
    (design D4); quando ausente, o card não é gerado. O modelo não viaja mais
    aqui: quem o resolve é ``LLM_BACKEND``, dentro do pipeline (design D6 da
    change 012).
    """

    id_seller: str
    mensagem: str
    correlation_id: str
    #: Legado da fachada ``executar``: aceito e ignorado, não usado pelo ADK.
    llm: NotRequired[Any]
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
    #: Plano do contato proativo gravado na sessão (change 013). Presente nos
    #: turnos seguintes ao disparo; ausente no fluxo puramente reativo.
    proativo: NotRequired[dict[str, Any] | None]
    #: Posição do gargalo escolhido pelo seller no plano proativo (change 013).
    gargalo_foco: NotRequired[int | None]
    #: Modo da redação: ``consultivo`` (padrão) ou ``proativo``.
    modo: NotRequired[str | None]


CAMPOS_OBRIGATORIOS: tuple[str, ...] = ("id_seller", "mensagem", "correlation_id")


def validar_estado(estado: EstadoAgente) -> list[str]:
    """Lista os campos obrigatórios ausentes no estado."""
    ausentes: list[str] = []
    for campo in CAMPOS_OBRIGATORIOS:
        if not estado.get(campo):
            ausentes.append(campo)
    return ausentes
