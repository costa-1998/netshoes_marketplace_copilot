"""Factory de portas a partir de ``Settings`` (D10).

As rotas nunca instanciam adapter diretamente.
"""

from __future__ import annotations

from kam_agent.adapters.bigquery_adapter import BigQuerySellerAdapter
from kam_agent.adapters.card_renderer import MockRenderer, PlaywrightCardRenderer
from kam_agent.adapters.firestore_session import FirestoreSessionStore
from kam_agent.adapters.memory_session_store import MemorySessionStore
from kam_agent.adapters.mock_seller_data import CsvMockSellerAdapter
from kam_agent.adapters.vertex_ai_adapter import MockLLMAdapter, VertexAIAdapter
from kam_agent.config import Settings
from kam_agent.ports.llm_port import LLMPort
from kam_agent.ports.renderer_port import RendererPort
from kam_agent.ports.seller_data import SellerDataPort
from kam_agent.ports.session_store import SessionStorePort


def build_seller_data_port(settings: Settings) -> SellerDataPort:
    """Resolve a porta de dados conforme ``DW_BACKEND``."""
    if settings.dw_backend == "mock":
        return CsvMockSellerAdapter(
            caminho_dados=settings.mock_data_path,
            caminho_master=settings.mock_seller_master_path,
        )
    if settings.dw_backend == "bigquery":
        return BigQuerySellerAdapter(
            project_id=settings.gcp_project_id,
            dataset=settings.bq_dataset,
            tabela_master=settings.bq_table_master,
            tabela_sales=settings.bq_table_sales,
            localizacao=settings.bq_location,
        )
    raise ValueError(
        f"DW_BACKEND inválido: {settings.dw_backend!r}. Valores aceitos: 'mock', 'bigquery'."
    )


def build_session_store_port(settings: Settings) -> SessionStorePort:
    """Resolve a porta de sessão conforme ``MEMORY_BACKEND``."""
    if settings.memory_backend == "memory":
        return MemorySessionStore(ttl_segundos=settings.session_ttl_seconds)
    if settings.memory_backend == "firestore":
        return FirestoreSessionStore(
            project_id=settings.gcp_project_id,
            colecao=settings.firestore_collection,
            ttl_segundos=settings.session_ttl_seconds,
        )
    raise ValueError(
        f"MEMORY_BACKEND inválido: {settings.memory_backend!r}. "
        "Valores aceitos: 'memory', 'firestore'."
    )


def build_llm_port(settings: Settings) -> LLMPort:
    """Resolve a porta de LLM conforme ``LLM_BACKEND``."""
    if settings.llm_backend == "mock":
        return MockLLMAdapter()
    if settings.llm_backend == "vertexai":
        return VertexAIAdapter(
            projeto=settings.google_cloud_project,
            localizacao=settings.gcp_location,
            modelo_orquestrador=settings.llm_model_orchestrator,
            modelo_especialista=settings.llm_model_specialists,
        )
    raise ValueError(
        f"LLM_BACKEND inválido: {settings.llm_backend!r}. Valores aceitos: 'mock', 'vertexai'."
    )


def build_renderer_port(settings: Settings) -> RendererPort:
    """Resolve a porta de renderização conforme ``RENDERER_BACKEND``."""
    if settings.renderer_backend == "mock":
        return MockRenderer()
    if settings.renderer_backend == "playwright":
        return PlaywrightCardRenderer()
    raise ValueError(
        f"RENDERER_BACKEND inválido: {settings.renderer_backend!r}. "
        "Valores aceitos: 'mock', 'playwright'."
    )
