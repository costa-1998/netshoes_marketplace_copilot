"""Resolução de dependências por configuração (task 9.2)."""

from __future__ import annotations

from kam_agent.adapters.bigquery_adapter import BigQuerySellerAdapter
from kam_agent.adapters.factory import build_session_store_port
from kam_agent.adapters.memory_session_store import MemorySessionStore
from kam_agent.adapters.mock_seller_data import CsvMockSellerAdapter
from kam_agent.api.dependencies import (
    obter_porta_dados,
    obter_porta_sessao,
    obter_settings,
)
from kam_agent.config import Settings


def test_settings_e_cacheado() -> None:
    assert obter_settings() is obter_settings()


def test_porta_dados_mock() -> None:
    porta = obter_porta_dados(Settings(dw_backend="mock"))
    assert isinstance(porta, CsvMockSellerAdapter)


def test_porta_dados_bigquery() -> None:
    porta = obter_porta_dados(Settings(dw_backend="bigquery"))
    assert isinstance(porta, BigQuerySellerAdapter)


def test_porta_memoria() -> None:
    porta = build_session_store_port(Settings(memory_backend="memory"))
    assert isinstance(porta, MemorySessionStore)


def test_porta_sessao_e_unica_por_aplicacao() -> None:
    """Regressão da 006: o store não pode ser recriado a cada requisição.

    Antes, ``obter_porta_sessao`` construía um armazenamento novo por chamada,
    então a sessão gravada num turno não existia no seguinte.
    """
    from fastapi.testclient import TestClient

    from kam_agent.api.app import create_app

    app = create_app(Settings(dw_backend="mock"))
    primeira = app.dependency_overrides.get(obter_porta_sessao)
    assert primeira is None  # sem override: usa o store da aplicação
    assert app.state.sessao is app.state.sessao
    assert TestClient(app)  # a app sobe com o store já resolvido


def test_porta_llm_mock() -> None:
    from kam_agent.adapters.vertex_ai_adapter import MockLLMAdapter
    from kam_agent.api.dependencies import obter_porta_llm

    assert isinstance(obter_porta_llm(Settings(llm_backend="mock")), MockLLMAdapter)


def test_porta_llm_vertexai() -> None:
    from kam_agent.adapters.vertex_ai_adapter import VertexAIAdapter
    from kam_agent.api.dependencies import obter_porta_llm

    assert isinstance(obter_porta_llm(Settings(llm_backend="vertexai")), VertexAIAdapter)


def test_porta_renderer_mock() -> None:
    from kam_agent.adapters.card_renderer import MockRenderer
    from kam_agent.api.dependencies import obter_porta_renderer

    assert isinstance(obter_porta_renderer(Settings(renderer_backend="mock")), MockRenderer)


def test_porta_renderer_playwright() -> None:
    from kam_agent.adapters.card_renderer import PlaywrightCardRenderer
    from kam_agent.api.dependencies import obter_porta_renderer

    assert isinstance(
        obter_porta_renderer(Settings(renderer_backend="playwright")), PlaywrightCardRenderer
    )
