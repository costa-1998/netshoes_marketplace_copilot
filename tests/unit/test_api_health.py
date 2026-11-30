"""/health nomeia dependência indisponível (task 9.6)."""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from kam_agent.api.app import create_app
from kam_agent.api.dependencies import obter_porta_dados
from kam_agent.config import Settings
from kam_agent.ports.seller_data import DadosSeller


class _PortaVazia:
    """Porta em memória: o teste de health não depende das fixtures do disco.

    As fixtures CSV estão no ``.gitignore`` e não existem no CI; usar o adapter
    CSV aqui faria o ``/chat`` falhar por arquivo ausente, não pelo que o teste
    quer provar.
    """

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date) -> DadosSeller:
        return DadosSeller(seller=None, registros=())

    def ler_seller(self, id_seller: str):
        return None


def _app(*, porta_em_memoria: bool = True, **overrides: object) -> TestClient:
    """App de teste; por padrão, porta em memória para não depender de fixtures.

    O ``/health`` identifica o BigQuery por ``isinstance`` da porta resolvida,
    então o teste daquele backend precisa da porta real (que só é construída,
    nunca lida) — daí ``porta_em_memoria=False``.
    """
    app = create_app(Settings(**overrides))  # type: ignore[arg-type]
    if porta_em_memoria:
        app.dependency_overrides[obter_porta_dados] = lambda: _PortaVazia()
    return TestClient(app)


def test_bigquery_indisponivel_e_nomeado(monkeypatch) -> None:
    """Falha do backend remoto degrada o health, sem derrubar o serviço (D6)."""
    monkeypatch.setattr(
        "kam_agent.api.routes.bigquery_disponivel", lambda _s: (False, "credencial inválida")
    )
    cliente = _app(dw_backend="bigquery")
    resposta = cliente.get("/health")
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["status"] == "degradado"
    assert any("bigquery" in dep.lower() for dep in corpo["dependencias_indisponiveis"])
    assert any("credencial inválida" in dep for dep in corpo["dependencias_indisponiveis"])


def test_bigquery_disponivel_nao_degrada(monkeypatch) -> None:
    monkeypatch.setattr("kam_agent.api.routes.bigquery_disponivel", lambda _s: (True, None))
    corpo = _app(dw_backend="bigquery").get("/health").json()
    assert corpo["status"] == "ok"
    assert corpo["dependencias_indisponiveis"] == []


def test_mock_reportado_como_saudavel() -> None:
    cliente = _app(dw_backend="mock")
    corpo = cliente.get("/health").json()
    assert corpo["status"] == "ok"
    assert corpo["dependencias_indisponiveis"] == []


def test_health_reporta_os_quatro_backends() -> None:
    cliente = _app(dw_backend="mock")
    corpo = cliente.get("/health").json()
    assert corpo["dw_backend"] == "mock"
    assert corpo["memory_backend"] == "memory"
    assert corpo["llm_backend"] == "mock"
    assert corpo["renderer_backend"] == "mock"


def test_health_nomeia_chromium_ausente(monkeypatch) -> None:
    monkeypatch.setattr("kam_agent.api.routes.chromium_disponivel", lambda: False)
    cliente = _app(dw_backend="mock", renderer_backend="playwright")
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
    cliente = _app(dw_backend="mock", renderer_backend="playwright")
    corpo = cliente.get("/health").json()
    assert corpo["status"] == "ok"


def test_health_nomeia_credencial_vertex_ausente(monkeypatch) -> None:
    monkeypatch.setattr("kam_agent.api.routes.vertex_ai_disponivel", lambda: False)
    cliente = _app(dw_backend="mock", llm_backend="vertexai")
    corpo = cliente.get("/health").json()
    assert corpo["status"] == "degradado"
    assert any("vertexai" in dep.lower() for dep in corpo["dependencias_indisponiveis"])


def test_health_vertex_com_credencial_e_saudavel(monkeypatch) -> None:
    monkeypatch.setattr("kam_agent.api.routes.vertex_ai_disponivel", lambda: True)
    cliente = _app(dw_backend="mock", llm_backend="vertexai")
    assert cliente.get("/health").json()["status"] == "ok"


def test_bigquery_indisponivel_nao_derruba_o_chat(monkeypatch) -> None:
    """O health degrada, mas o /chat com DW_BACKEND=mock continua operante."""
    monkeypatch.setattr(
        "kam_agent.api.routes.bigquery_disponivel", lambda _s: (False, "sem credencial")
    )
    cliente = _app(dw_backend="mock")
    assert cliente.get("/health").json()["status"] == "ok"
    resposta = cliente.post(
        "/chat", json={"mensagem": "diagnostico"}, headers={"X-Seller-Id": "10024"}
    )
    assert resposta.status_code == 200


# --- change 006: health do armazenamento de sessão remoto ------------------


def test_firestore_indisponivel_e_nomeado(monkeypatch) -> None:
    monkeypatch.setattr(
        "kam_agent.api.routes.firestore_disponivel", lambda _s: (False, "permissão negada")
    )
    corpo = _app(dw_backend="mock", memory_backend="firestore").get("/health").json()
    assert corpo["status"] == "degradado"
    assert any("firestore" in dep.lower() for dep in corpo["dependencias_indisponiveis"])
    assert any("permissão negada" in dep for dep in corpo["dependencias_indisponiveis"])


def test_firestore_disponivel_nao_degrada(monkeypatch) -> None:
    monkeypatch.setattr("kam_agent.api.routes.firestore_disponivel", lambda _s: (True, None))
    corpo = _app(dw_backend="mock", memory_backend="firestore").get("/health").json()
    assert corpo["status"] == "ok"
    assert corpo["dependencias_indisponiveis"] == []


def test_memory_backend_nao_verifica_firestore(monkeypatch) -> None:
    """Com o backend em processo, nenhuma chamada ao Firestore é feita."""
    chamadas: list[object] = []
    monkeypatch.setattr(
        "kam_agent.api.routes.firestore_disponivel",
        lambda s: chamadas.append(s) or (True, None),
    )
    corpo = _app(dw_backend="mock", memory_backend="memory").get("/health").json()
    assert corpo["status"] == "ok"
    assert chamadas == []


def test_firestore_indisponivel_nao_derruba_o_chat(monkeypatch) -> None:
    """O health degrada, mas o /chat com sessão em processo continua operante."""
    from kam_agent.adapters.memory_session_store import MemorySessionStore
    from kam_agent.api.dependencies import obter_porta_sessao

    monkeypatch.setattr(
        "kam_agent.api.routes.firestore_disponivel", lambda _s: (False, "sem credencial")
    )
    app = create_app(Settings(dw_backend="mock", memory_backend="firestore"))
    app.dependency_overrides[obter_porta_dados] = lambda: _PortaVazia()
    app.dependency_overrides[obter_porta_sessao] = lambda: MemorySessionStore(ttl_segundos=600)
    cliente = TestClient(app)
    assert cliente.get("/health").json()["status"] == "degradado"
    resposta = cliente.post(
        "/chat", json={"mensagem": "diagnostico"}, headers={"X-Seller-Id": "10024"}
    )
    assert resposta.status_code == 200
