"""Factory de portas a partir de ``Settings`` (D10).

As rotas nunca instanciam adapter diretamente.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from kam_agent.adapters.adk_llm import build_llm_model as _build_llm_model
from kam_agent.adapters.bigquery_adapter import BigQuerySellerAdapter
from kam_agent.adapters.card_renderer import MockRenderer, PlaywrightCardRenderer
from kam_agent.adapters.firestore_session import FirestoreSessionStore
from kam_agent.adapters.memory_session_store import MemorySessionStore
from kam_agent.adapters.mock_seller_data import CsvMockSellerAdapter
from kam_agent.config import Settings
from kam_agent.ports.renderer_port import RendererPort
from kam_agent.ports.seller_data import SellerDataPort
from kam_agent.ports.session_store import SessionStorePort

if TYPE_CHECKING:
    from google.adk.models import BaseLlm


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


def build_llm_model(settings: Settings) -> BaseLlm:
    """Resolve o modelo do framework conforme ``LLM_BACKEND`` (change 012, D6).

    Reexportado de ``adapters.adk_llm``: a factory continua sendo o ponto único
    onde a configuração vira implementação, e o pipeline recebe o ``BaseLlm``.
    """
    return _build_llm_model(settings)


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
