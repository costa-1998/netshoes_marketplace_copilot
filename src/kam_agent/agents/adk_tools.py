"""Ferramentas determinísticas expostas ao ADK (change 012, design D3).

Cada tool recebe o ``ToolContext`` do framework e lê o seller do **estado da
sessão**, nunca de argumento do modelo. É a mesma garantia da spec
``agent-orchestration``: o modelo escolhe a ferramenta, não o dono dos dados.

As tools não calculam nada por conta própria: delegam aos motores de
``domain/`` pelos mesmos caminhos usados antes da migração, e gravam no estado
o resultado auditado que o redator vai citar.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Any

from google.adk.tools import FunctionTool
from google.adk.tools.tool_context import ToolContext

from kam_agent.agents.graph import (
    INTENCAO_PRECO,
    no_especialista,
    no_renderizar,
)
from kam_agent.agents.state import EstadoAgente
from kam_agent.ports.renderer_port import RendererPort
from kam_agent.ports.seller_data import SellerDataPort

if TYPE_CHECKING:
    pass


def estado_da_sessao(ctx: ToolContext) -> EstadoAgente:
    """Vista em ``dict`` do estado da sessão do ADK.

    As funções determinísticas recebem ``EstadoAgente``; o ADK entrega um
    ``State``. A conversão é rasa de propósito: os valores continuam os mesmos
    objetos, só o contêiner muda.
    """
    bruto = ctx.state.to_dict() if hasattr(ctx.state, "to_dict") else dict(ctx.state)
    return dict(bruto)  # type: ignore[return-value]


def _gravar(ctx: ToolContext, atualizacao: dict[str, Any]) -> None:
    """Persiste no estado da sessão o que a etapa produziu."""
    for chave, valor in atualizacao.items():
        ctx.state[chave] = valor


def construir_tools(
    porta: SellerDataPort,
    data_referencia: date,
    renderer: RendererPort | None = None,
) -> tuple[FunctionTool, FunctionTool]:
    """Monta as tools do turno, já ligadas à porta de dados e à data.

    A porta e a data são capturadas na construção: elas não podem vir do
    modelo, e o turno tem uma janela de referência fixa.
    """

    def diagnosticar_catalogo(ctx: ToolContext) -> dict[str, Any]:
        """Analisa o catálogo do seller e devolve os gargalos acionáveis.

        Lê o seller do estado da execução. Não aceita identificador de seller
        como argumento: o modelo não escolhe de quem são os dados.
        """
        estado = estado_da_sessao(ctx)
        atualizacao = no_especialista(estado, porta, data_referencia)
        _gravar(ctx, atualizacao)
        return {
            "recomendacoes": len(atualizacao.get("recomendacoes") or ()),
            "especialista": estado.get("especialista"),
        }

    def simular_preco_sku(ctx: ToolContext) -> dict[str, Any]:
        """Simula o impacto de ajuste de preço com o piso de rentabilidade.

        Reusa o mesmo especialista: a diferença é a intenção ``preco``, que
        aciona o simulador dentro dele (design D10 da 005).
        """
        estado = estado_da_sessao(ctx)
        estado["especialista"] = INTENCAO_PRECO
        estado["ferramenta"] = "simular_preco_sku"
        # A intenção escolhida pela tool precisa sobreviver ao turno: sem isso
        # a consolidação não veria a simulação que acabou de rodar.
        ctx.state["especialista"] = INTENCAO_PRECO
        ctx.state["ferramenta"] = "simular_preco_sku"
        atualizacao = no_especialista(estado, porta, data_referencia)
        _gravar(ctx, atualizacao)
        return {
            "recomendacoes": len(atualizacao.get("recomendacoes") or ()),
            "especialista": INTENCAO_PRECO,
        }

    def renderizar_card(ctx: ToolContext) -> dict[str, Any]:
        """Gera o card PNG do estado consolidado, quando a intenção o permite."""
        estado = estado_da_sessao(ctx)
        atualizacao = no_renderizar({**estado, "renderer": renderer})
        _gravar(ctx, atualizacao)
        return {"tem_card": bool(atualizacao.get("card_png_base64"))}

    return (
        FunctionTool(diagnosticar_catalogo),
        FunctionTool(simular_preco_sku),
        FunctionTool(renderizar_card),
    )


__all__ = ["construir_tools", "estado_da_sessao"]
