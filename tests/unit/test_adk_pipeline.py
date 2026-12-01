"""Pipeline ADK: etapas, estado final e eventos (change 012, task 6.1).

O que estes testes protegem é o que a migração prometeu: o ``Workflow`` do ADK
executa as mesmas etapas, na mesma ordem, e devolve o mesmo estado que a
versão LangGraph devolvia. Não testam a fachada ``executar`` — testam o
``Workflow`` e o ``Runner`` diretamente.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from google.adk.runners import Runner
from google.genai import types

from kam_agent.adapters.adk_llm import MockKamLlm, preencher_mensagem
from kam_agent.adapters.adk_session import SessionStoreBridge
from kam_agent.adapters.memory_session_store import MemorySessionStore
from kam_agent.agents.adk_pipeline import (
    APP_ADK,
    NO_CONSOLIDAR,
    NO_MAPEAR,
    NO_REDIGIR,
    NO_RENDERIZAR,
    NO_ROTEAR,
    NO_VALIDAR,
    construir_pipeline,
)
from kam_agent.config import Settings
from kam_agent.domain.models import PerformanceSKU
from kam_agent.ports.seller_data import DadosSeller

BASE = date(2026, 11, 27)


class _PortaFalsa:
    def __init__(self, registros: tuple[PerformanceSKU, ...] = ()) -> None:
        self._registros = registros

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        return DadosSeller(seller=None, registros=self._registros)

    def ler_seller(self, id_seller: str):
        return None


class _RendererFalso:
    def __init__(self) -> None:
        self.chamadas = 0

    def renderizar(self, view_model):
        self.chamadas += 1
        return b"\x89PNG\r\n\x1a\nfake"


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


def _executar_pipeline(mensagem: str = "diagnostico", *, renderer=None, registros=None):
    """Roda o ``Runner`` real sobre o ``Workflow`` e devolve o estado final."""
    settings = Settings(llm_backend="mock")
    porta = _PortaFalsa(registros if registros is not None else (_registro(),))
    grafo, modelo = construir_pipeline(porta, BASE, settings, renderer)
    assert isinstance(modelo, MockKamLlm)
    preencher_mensagem(modelo, mensagem)

    store = MemorySessionStore()
    bridge = SessionStoreBridge(store, app_name=APP_ADK)
    store.gravar(
        "s1",
        "10024",
        {"id_seller": "10024", "mensagem": mensagem, "correlation_id": "c1", "renderer": renderer},
    )
    runner = Runner(app_name=APP_ADK, agent=grafo, session_service=bridge)
    eventos = list(
        runner.run(
            user_id="10024",
            session_id="s1",
            new_message=types.Content(role="user", parts=[types.Part(text=mensagem)]),
        )
    )
    import asyncio

    final = asyncio.run(bridge.get_session(app_name=APP_ADK, user_id="10024", session_id="s1"))
    assert final is not None
    return dict(final.state), eventos


def test_pipeline_devolve_resposta_e_especialista() -> None:
    estado, _ = _executar_pipeline("diagnostico")
    assert estado.get("erro") is None
    assert estado["resposta"]
    assert estado["especialista"] == "diagnostico"


def test_pipeline_grava_recomendacoes_e_diagnosticos() -> None:
    estado, _ = _executar_pipeline("diagnostico")
    assert estado["diagnosticos"]
    assert estado["recomendacoes"]


def test_pipeline_registra_a_interpretacao_do_roteador() -> None:
    """O ``output_key`` do agente de interpretação chega ao estado."""
    estado, _ = _executar_pipeline("meu preco esta alto")
    assert estado["especialista"] == "preco"
    assert estado["ferramenta"] == "simular_preco_sku"


def test_pipeline_registra_a_redacao_do_agente() -> None:
    estado, _ = _executar_pipeline("diagnostico")
    assert estado["redacao"]
    assert estado["redacao"]["texto"] == estado["resposta"]


def test_pipeline_prepara_o_contexto_de_redacao() -> None:
    estado, _ = _executar_pipeline("diagnostico")
    assert estado["contexto_redacao"]
    assert "id_seller" not in estado["contexto_redacao"]


def test_os_nos_do_workflow_tem_os_nomes_das_etapas() -> None:
    grafo, _ = construir_pipeline(_PortaFalsa(), BASE, Settings(llm_backend="mock"))
    nomes = {no.name for no in grafo.graph.nodes}
    assert {NO_VALIDAR, NO_ROTEAR, NO_MAPEAR, NO_CONSOLIDAR, NO_REDIGIR, NO_RENDERIZAR} <= nomes


def test_workflow_declara_as_duas_rotas_do_especialista() -> None:
    """A aresta de ``mapear`` tem rota específica e rota padrão (design D1)."""
    from google.adk.workflow import DEFAULT_ROUTE

    grafo, _ = construir_pipeline(_PortaFalsa(), BASE, Settings(llm_backend="mock"))
    rotas = {
        (aresta.from_node.name, aresta.route, aresta.to_node.name)
        for aresta in grafo.graph.edges
        if aresta.route is not None
    }
    assert (NO_MAPEAR, "preco", "simular_preco_sku") in rotas
    assert (NO_MAPEAR, DEFAULT_ROUTE, "diagnosticar_catalogo") in rotas


def test_runner_emite_eventos_das_etapas() -> None:
    """O ``Runner`` devolve eventos — a execução não é um chamado opaco."""
    _, eventos = _executar_pipeline("diagnostico")
    assert eventos
    autores = {evento.author for evento in eventos if evento.author}
    assert NO_ROTEAR in autores


@pytest.mark.parametrize(
    ("mensagem", "especialista"),
    [
        ("qual meu principal produto?", "catalogo_sku"),
        ("ficha técnica desse produto", "ficha_tecnica"),
        ("oi", "conversa"),
        ("quais são minhas maiores oportunidades hoje?", "diagnostico"),
    ],
)
def test_roteamento_por_intencao(mensagem: str, especialista: str) -> None:
    estado, _ = _executar_pipeline(mensagem)
    assert estado["especialista"] == especialista


def test_card_so_e_gerado_em_intencao_analitica() -> None:
    renderer = _RendererFalso()
    _executar_pipeline("qual meu principal produto?", renderer=renderer)
    assert renderer.chamadas == 0

    renderer = _RendererFalso()
    _executar_pipeline("diagnostico", renderer=renderer)
    assert renderer.chamadas == 1


def test_estado_invalido_nao_consulta_a_porta() -> None:
    """Sem ``id_seller``, o pipeline para na validação com erro nomeado."""
    settings = Settings(llm_backend="mock")
    porta = _PortaFalsa((_registro(),))
    grafo, modelo = construir_pipeline(porta, BASE, settings, None)
    preencher_mensagem(modelo, "diagnostico")

    store = MemorySessionStore()
    bridge = SessionStoreBridge(store, app_name=APP_ADK)
    store.gravar(
        "s1", "10024", {"id_seller": "", "mensagem": "diagnostico", "correlation_id": "c1"}
    )
    runner = Runner(app_name=APP_ADK, agent=grafo, session_service=bridge)
    list(
        runner.run(
            user_id="10024",
            session_id="s1",
            new_message=types.Content(role="user", parts=[types.Part(text="diagnostico")]),
        )
    )
    import asyncio

    final = asyncio.run(bridge.get_session(app_name=APP_ADK, user_id="10024", session_id="s1"))
    assert final is not None
    assert "seller" in (final.state.get("erro") or "").lower()
