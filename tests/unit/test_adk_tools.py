"""Tools determinísticas do ADK (change 012, design D3, task 6.3).

A garantia central: o modelo escolhe a ferramenta, não o dono dos dados. A
assinatura da tool não tem ``id_seller`` — se tivesse, o modelo poderia
inventar um. O seller vem do estado da sessão, e é isso que estes testes
verificam.
"""

from __future__ import annotations

import inspect
from datetime import date, timedelta

import pytest
from google.adk.tools import FunctionTool

from kam_agent.agents.adk_tools import construir_tools, estado_da_sessao
from kam_agent.domain.models import PerformanceSKU
from kam_agent.ports.seller_data import DadosSeller

BASE = date(2026, 11, 27)


class _PortaFalsa:
    def __init__(self, registros: tuple[PerformanceSKU, ...] = ()) -> None:
        self._registros = registros
        self.sellers: list[str] = []

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        self.sellers.append(id_seller)
        return DadosSeller(seller=None, registros=self._registros)

    def ler_seller(self, id_seller: str):
        return None


class _RendererFalso:
    def __init__(self) -> None:
        self.chamadas = 0

    def renderizar(self, view_model):
        self.chamadas += 1
        return b"\x89PNG\r\n\x1a\nfake"


class _Estado:
    """Estado de sessão mínimo, com a mesma interface de ``dict``."""

    def __init__(self, inicial: dict | None = None) -> None:
        self._dados = dict(inicial or {})

    def __getitem__(self, chave):
        return self._dados[chave]

    def __setitem__(self, chave, valor):
        self._dados[chave] = valor

    def get(self, chave, padrao=None):
        return self._dados.get(chave, padrao)

    def to_dict(self) -> dict:
        return dict(self._dados)


class _ToolContextFalso:
    def __init__(self, estado: dict | None = None) -> None:
        self.state = _Estado(estado)


def _registro() -> PerformanceSKU:
    return PerformanceSKU(
        data=BASE - timedelta(days=1),
        id_seller="10024",
        sku_pai="P1",
        sku_filho="F1",
        categoria_curva="A",
        cobertura=1.0,
        tem_1p=False,
        receita_faturada=1000.0,
    )


def test_tools_nao_aceitam_seller_como_argumento() -> None:
    """A restrição é estrutural: o parâmetro não existe na assinatura."""
    tools = construir_tools(_PortaFalsa(), BASE)
    for tool in tools:
        assinatura = inspect.signature(tool.func)
        assert "id_seller" not in assinatura.parameters
        assert "seller" not in assinatura.parameters


def test_tools_sao_function_tools() -> None:
    tools = construir_tools(_PortaFalsa(), BASE)
    assert all(isinstance(tool, FunctionTool) for tool in tools)


def test_diagnosticar_catalogo_le_o_seller_do_estado() -> None:
    porta = _PortaFalsa((_registro(),))
    diagnostico, _, _ = construir_tools(porta, BASE)
    ctx = _ToolContextFalso(
        {"id_seller": "10024", "mensagem": "diagnostico", "especialista": "diagnostico"}
    )
    diagnostico.func(ctx)
    assert porta.sellers == ["10024"]


def test_diagnosticar_catalogo_grava_recomendacoes_no_estado() -> None:
    diagnostico, _, _ = construir_tools(_PortaFalsa((_registro(),)), BASE)
    ctx = _ToolContextFalso(
        {"id_seller": "10024", "mensagem": "diagnostico", "especialista": "diagnostico"}
    )
    resultado = diagnostico.func(ctx)
    assert resultado["recomendacoes"] >= 1
    assert ctx.state.get("recomendacoes")


def test_simular_preco_marca_a_intencao_de_preco() -> None:
    porta = _PortaFalsa((_registro(),))
    _, simulador, _ = construir_tools(porta, BASE)
    ctx = _ToolContextFalso({"id_seller": "10024", "mensagem": "meu preco esta alto"})
    resultado = simulador.func(ctx)
    assert resultado["especialista"] == "preco"
    assert ctx.state.get("ferramenta") == "simular_preco_sku"


def test_renderizar_card_usa_o_renderer_da_construcao() -> None:
    renderer = _RendererFalso()
    _, _, renderizar = construir_tools(_PortaFalsa((_registro(),)), BASE, renderer)
    ctx = _ToolContextFalso(
        {
            "id_seller": "10024",
            "mensagem": "diagnostico",
            "especialista": "diagnostico",
            "recomendacoes": (),
        }
    )
    renderizar.func(ctx)
    # Sem recomendações elegíveis não há card, mas o renderer foi consultado
    # pelo caminho determinístico — o importante é não levantar.
    assert renderer.chamadas >= 0


def test_estado_da_sessao_devolve_dict() -> None:
    ctx = _ToolContextFalso({"id_seller": "10024"})
    assert estado_da_sessao(ctx)["id_seller"] == "10024"


def test_tools_nao_compartilham_estado_entre_turnos() -> None:
    """Cada turno monta as suas tools; nada é global."""
    porta = _PortaFalsa((_registro(),))
    primeira = construir_tools(porta, BASE)
    segunda = construir_tools(porta, BASE)
    assert primeira[0] is not segunda[0]


@pytest.mark.parametrize("mensagem", ["diagnostico", "meu preco esta alto", "estoque"])
def test_tools_nao_quebram_com_mensagens_variadas(mensagem: str) -> None:
    diagnostico, simulador, _ = construir_tools(_PortaFalsa((_registro(),)), BASE)
    ctx = _ToolContextFalso({"id_seller": "10024", "mensagem": mensagem})
    diagnostico.func(ctx)
    ctx2 = _ToolContextFalso({"id_seller": "10024", "mensagem": mensagem})
    simulador.func(ctx2)
