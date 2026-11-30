"""/health nomeia dependência indisponível (task 9.6)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from kam_agent.api.app import create_app
from kam_agent.config import Settings


def test_bigquery_reportado_como_indisponivel() -> None:
    cliente = TestClient(create_app(Settings(dw_backend="bigquery")))
    resposta = cliente.get("/health")
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["status"] == "degradado"
    assert any("bigquery" in dep.lower() for dep in corpo["dependencias_indisponiveis"])


def test_mock_reportado_como_saudavel() -> None:
    cliente = TestClient(create_app(Settings(dw_backend="mock")))
    corpo = cliente.get("/health").json()
    assert corpo["status"] == "ok"
    assert corpo["dependencias_indisponiveis"] == []


def test_health_reporta_os_quatro_backends() -> None:
    cliente = TestClient(create_app(Settings(dw_backend="mock")))
    corpo = cliente.get("/health").json()
    assert corpo["dw_backend"] == "mock"
    assert corpo["memory_backend"] == "memory"
    assert corpo["llm_backend"] == "mock"
    assert corpo["renderer_backend"] == "mock"


def test_health_nomeia_chromium_ausente(monkeypatch) -> None:
    monkeypatch.setattr("kam_agent.api.routes.chromium_disponivel", lambda: False)
    cliente = TestClient(create_app(Settings(dw_backend="mock", renderer_backend="playwright")))
    corpo = cliente.get("/health").json()
    assert corpo["status"] == "degradado"
    assert any("chromium" in dep.lower() for dep in corpo["dependencias_indisponiveis"])
    # O chat continua operante mesmo com a dependência de render indisponível.
    resposta = cliente.post(
        "/chat", json={"mensagem": "diagnostico"}, headers={"X-Seller-Id": "10024"}
    )
    assert resposta.status_code == 200
    assert resposta.json()["resposta"]


def test_health_playwright_com_chromium_e_saudavel(monkeypatch) -> None:
    monkeypatch.setattr("kam_agent.api.routes.chromium_disponivel", lambda: True)
    cliente = TestClient(create_app(Settings(dw_backend="mock", renderer_backend="playwright")))
    corpo = cliente.get("/health").json()
    assert corpo["status"] == "ok"


def test_health_nomeia_credencial_vertex_ausente(monkeypatch) -> None:
    monkeypatch.setattr("kam_agent.api.routes.vertex_ai_disponivel", lambda: False)
    cliente = TestClient(create_app(Settings(dw_backend="mock", llm_backend="vertexai")))
    corpo = cliente.get("/health").json()
    assert corpo["status"] == "degradado"
    assert any("vertexai" in dep.lower() for dep in corpo["dependencias_indisponiveis"])


def test_health_vertex_com_credencial_e_saudavel(monkeypatch) -> None:
    monkeypatch.setattr("kam_agent.api.routes.vertex_ai_disponivel", lambda: True)
    cliente = TestClient(create_app(Settings(dw_backend="mock", llm_backend="vertexai")))
    assert cliente.get("/health").json()["status"] == "ok"
