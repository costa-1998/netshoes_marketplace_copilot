"""Configuração tipada da aplicação, espelhando ``.env.example``."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BackendDados = Literal["mock", "bigquery"]
BackendMemoria = Literal["memory", "firestore"]
BackendLLM = Literal["mock", "vertexai"]
BackendRenderer = Literal["mock", "playwright"]


class Settings(BaseSettings):
    """Configuração resolvida de variáveis de ambiente.

    Backends são validados de forma fechada: um valor fora do conjunto aceito
    derruba a inicialização com mensagem que lista as opções válidas.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    llm_backend: BackendLLM = "mock"
    llm_provider: str = "vertexai"
    google_genai_use_vertexai: int = 1
    google_cloud_project: str = "pdia0024"
    gcp_location: str = "us-central1"
    #: Modelo de orquestração (interpretação da mensagem). O default é o modelo
    #: disponível no ambiente provisionado: ``gemini-2.5-pro`` responde 404 em
    #: ``us-central1`` no projeto ``pdia0024``, e um default que não responde
    #: faz o modo ``vertexai`` degradar em silêncio para o roteador
    #: determinístico (design D3 da change 005). Ambientes com o tier Pro
    #: habilitado sobrescrevem por ``LLM_MODEL_ORCHESTRATOR``.
    llm_model_orchestrator: str = "gemini-2.5-flash"
    llm_model_specialists: str = "gemini-2.5-flash"

    renderer_backend: BackendRenderer = "mock"

    dw_backend: BackendDados = "bigquery"
    #: Projeto do GCP. Aceita o nome antigo ``BQ_PROJECT_ID`` no ambiente para
    #: não quebrar ``.env`` existentes (design D2).
    gcp_project_id: str = Field(
        default="pdia0024",
        validation_alias=AliasChoices("GCP_PROJECT_ID", "BQ_PROJECT_ID"),
    )
    bq_dataset: str = "netshoes_marketplace_copiloto"
    #: Tabelas oficiais em uso (change 017). As ``_V1`` são as tabelas
    #: publicadas: 4.060 sellers e 107.159 linhas de performance, contra os 5
    #: sellers do conjunto de protótipo. As versões sem sufixo continuam
    #: existindo no dataset, mas deixaram de ser a origem do copiloto.
    bq_table_master: str = "seller_master_V1"
    bq_table_sales: str = "seller_sku_sales_V1"
    bq_location: str = "US"

    memory_backend: BackendMemoria = "memory"
    session_ttl_seconds: int = Field(default=86400, gt=0)
    #: Coleção do Firestore para o modo ``MEMORY_BACKEND=firestore``.
    firestore_collection: str = "sessoes"

    mock_data_path: Path = Path("tests/fixtures/seller_sku_sales.csv")
    mock_seller_master_path: Path = Path("tests/fixtures/seller_master.csv")


def carregar_settings() -> Settings:
    """Constrói ``Settings`` a partir do ambiente, falhando alto se inválido."""
    return Settings()
