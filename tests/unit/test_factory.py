"""Factory de portas por configuração (task 6.3)."""

from __future__ import annotations

import pytest

from kam_agent.adapters.adk_llm import MockKamLlm  # noqa: F401  (usado nos testes)
from kam_agent.adapters.bigquery_adapter import BigQuerySellerAdapter
from kam_agent.adapters.card_renderer import MockRenderer, PlaywrightCardRenderer
from kam_agent.adapters.factory import (
    build_llm_model,
    build_renderer_port,
    build_seller_data_port,
    build_session_store_port,
)
from kam_agent.adapters.memory_session_store import MemorySessionStore
from kam_agent.adapters.mock_seller_data import CsvMockSellerAdapter
from kam_agent.config import Settings


def test_mock_resolve_adapter_mock() -> None:
    porta = build_seller_data_port(Settings(dw_backend="mock"))
    assert isinstance(porta, CsvMockSellerAdapter)


def test_bigquery_resolve_adapter_bigquery() -> None:
    porta = build_seller_data_port(Settings(dw_backend="bigquery"))
    assert isinstance(porta, BigQuerySellerAdapter)


def test_memory_resolve_adapter_em_memoria() -> None:
    porta = build_session_store_port(Settings(memory_backend="memory"))
    assert isinstance(porta, MemorySessionStore)


def test_ttl_propagado_para_memoria() -> None:
    porta = build_session_store_port(Settings(session_ttl_seconds=123))
    assert isinstance(porta, MemorySessionStore)
    assert porta._ttl == 123


def test_backend_desconhecido_falha() -> None:
    settings = Settings.model_construct(dw_backend="postgres")
    with pytest.raises(ValueError) as exc:
        build_seller_data_port(settings)
    assert "mock" in str(exc.value) and "bigquery" in str(exc.value)


def test_memory_backend_desconhecido_falha() -> None:
    settings = Settings.model_construct(memory_backend="redis")
    with pytest.raises(ValueError):
        build_session_store_port(settings)


def test_llm_mock_resolve_modelo_local() -> None:
    assert isinstance(build_llm_model(Settings(llm_backend="mock")), MockKamLlm)


def test_llm_vertexai_resolve_modelo_do_framework() -> None:
    from google.adk.models import Gemini

    assert isinstance(build_llm_model(Settings(llm_backend="vertexai")), Gemini)


def test_llm_backend_desconhecido_falha() -> None:
    settings = Settings.model_construct(llm_backend="openai")
    with pytest.raises(ValueError) as exc:
        build_llm_model(settings)
    assert "vertexai" in str(exc.value)


def test_renderer_mock_resolve_adapter_mock() -> None:
    assert isinstance(build_renderer_port(Settings(renderer_backend="mock")), MockRenderer)


def test_renderer_playwright_resolve_adapter_playwright() -> None:
    assert isinstance(
        build_renderer_port(Settings(renderer_backend="playwright")), PlaywrightCardRenderer
    )


def test_renderer_backend_desconhecido_falha() -> None:
    settings = Settings.model_construct(renderer_backend="wkhtmltoimage")
    with pytest.raises(ValueError) as exc:
        build_renderer_port(settings)
    assert "playwright" in str(exc.value)


def test_firestore_resolve_adapter_remoto() -> None:
    from kam_agent.adapters.firestore_session import FirestoreSessionStore

    porta = build_session_store_port(Settings(memory_backend="firestore"))
    assert isinstance(porta, FirestoreSessionStore)


def test_firestore_recebe_colecao_e_ttl() -> None:
    porta = build_session_store_port(
        Settings(memory_backend="firestore", firestore_collection="minha", session_ttl_seconds=42)
    )
    assert porta._colecao == "minha"  # type: ignore[attr-defined]
    assert porta._ttl == 42  # type: ignore[attr-defined]


def test_memory_backend_invalido_lista_aceitos() -> None:
    settings = Settings.model_construct(memory_backend="redis")
    with pytest.raises(ValueError) as exc:
        build_session_store_port(settings)
    assert "memory" in str(exc.value) and "firestore" in str(exc.value)
