"""Testes de configuração tipada (task 1.2)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from kam_agent.config import Settings


def test_backends_validos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DW_BACKEND", "mock")
    monkeypatch.setenv("MEMORY_BACKEND", "memory")
    settings = Settings()
    assert settings.dw_backend == "mock"
    assert settings.memory_backend == "memory"


def test_dw_backend_invalido_lista_aceitos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DW_BACKEND", "postgres")
    with pytest.raises(ValidationError) as exc:
        Settings()
    mensagem = str(exc.value)
    assert "mock" in mensagem
    assert "bigquery" in mensagem


def test_memory_backend_invalido_lista_aceitos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEMORY_BACKEND", "redis")
    with pytest.raises(ValidationError) as exc:
        Settings()
    assert "memory" in str(exc.value)


def test_defaults_sem_variaveis_de_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MOCK_DATA_PATH", raising=False)
    monkeypatch.delenv("MOCK_SELLER_MASTER_PATH", raising=False)
    settings = Settings()
    assert settings.mock_data_path.name == "seller_sku_sales.csv"
    assert settings.mock_seller_master_path.name == "seller_master.csv"


def test_ttl_deve_ser_positivo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SESSION_TTL_SECONDS", "0")
    with pytest.raises(ValidationError):
        Settings()


def test_llm_e_renderer_default_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_BACKEND", raising=False)
    monkeypatch.delenv("RENDERER_BACKEND", raising=False)
    settings = Settings()
    assert settings.llm_backend == "mock"
    assert settings.renderer_backend == "mock"


def test_llm_backend_aceita_valores_validos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_BACKEND", "vertexai")
    monkeypatch.setenv("RENDERER_BACKEND", "playwright")
    settings = Settings()
    assert settings.llm_backend == "vertexai"
    assert settings.renderer_backend == "playwright"


def test_llm_backend_invalido_lista_aceitos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_BACKEND", "openai")
    with pytest.raises(ValidationError) as exc:
        Settings()
    mensagem = str(exc.value)
    assert "mock" in mensagem and "vertexai" in mensagem


def test_renderer_backend_invalido_lista_aceitos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RENDERER_BACKEND", "wkhtmltopdf")
    with pytest.raises(ValidationError) as exc:
        Settings()
    mensagem = str(exc.value)
    assert "mock" in mensagem and "playwright" in mensagem


def test_defaults_do_bigquery_apontam_para_ambiente_provisionado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    variaveis = (
        "GCP_PROJECT_ID",
        "BQ_PROJECT_ID",
        "BQ_DATASET",
        "BQ_TABLE_MASTER",
        "BQ_TABLE_SALES",
    )
    for var in variaveis:
        monkeypatch.delenv(var, raising=False)
    settings = Settings()
    assert settings.gcp_project_id == "pdia0024"
    assert settings.bq_dataset == "netshoes_marketplace_copiloto"
    # Change 017: a origem é a tabela publicada, não o conjunto de protótipo.
    assert settings.bq_table_master == "seller_master_V1"
    assert settings.bq_table_sales == "seller_sku_sales_V1"


def test_gcp_project_id_aceita_nome_novo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GCP_PROJECT_ID", "projeto-novo")
    monkeypatch.delenv("BQ_PROJECT_ID", raising=False)
    assert Settings().gcp_project_id == "projeto-novo"


def test_gcp_project_id_aceita_alias_legado(monkeypatch: pytest.MonkeyPatch) -> None:
    """``.env`` existentes usam BQ_PROJECT_ID; o alias evita quebra (design D2)."""
    monkeypatch.delenv("GCP_PROJECT_ID", raising=False)
    monkeypatch.setenv("BQ_PROJECT_ID", "projeto-legado")
    assert Settings().gcp_project_id == "projeto-legado"


def test_bq_view_child_sku_nao_existe_mais(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BQ_VIEW_CHILD_SKU", raising=False)
    assert not hasattr(Settings(), "bq_view_child_sku")


def test_dw_backend_default_seguro_para_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DW_BACKEND", raising=False)
    assert Settings().dw_backend == "bigquery"


def test_orquestrador_default_e_modelo_disponivel(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regressão da 005: o default era ``gemini-2.5-pro``, que responde 404.

    Um default indisponível faz o modo ``vertexai`` degradar em silêncio para o
    roteador determinístico — o modo generativo nunca chega a executar.
    """
    monkeypatch.delenv("LLM_MODEL_ORCHESTRATOR", raising=False)
    settings = Settings()
    assert settings.llm_model_orchestrator == "gemini-2.5-flash"
    assert settings.llm_model_orchestrator != "gemini-2.5-pro"


def test_orquestrador_configuravel_por_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    """O tier Pro continua possível onde estiver habilitado."""
    monkeypatch.setenv("LLM_MODEL_ORCHESTRATOR", "gemini-2.5-pro")
    assert Settings().llm_model_orchestrator == "gemini-2.5-pro"


def test_memory_backend_aceita_firestore(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEMORY_BACKEND", "firestore")
    assert Settings().memory_backend == "firestore"


def test_memory_backend_default_e_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MEMORY_BACKEND", raising=False)
    assert Settings().memory_backend == "memory"


def test_firestore_collection_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FIRESTORE_COLLECTION", raising=False)
    assert Settings().firestore_collection == "sessoes"


def test_memory_backend_invalido_lista_firestore(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEMORY_BACKEND", "redis")
    with pytest.raises(ValidationError) as exc:
        Settings()
    assert "firestore" in str(exc.value)
