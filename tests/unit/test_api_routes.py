"""Rotas /health e /chat (task 9.3)."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from kam_agent.adapters.memory_session_store import MemorySessionStore
from kam_agent.api.app import create_app
from kam_agent.api.dependencies import obter_porta_dados, obter_porta_sessao, obter_settings
from kam_agent.config import Settings
from kam_agent.ports.seller_data import DadosSeller


class _PortaFalsa:
    def __init__(self) -> None:
        self.sellers: list[str] = []

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        self.sellers.append(id_seller)
        return DadosSeller(seller=None, registros=())

    def ler_seller(self, id_seller: str):
        return None


@pytest.fixture()
def cliente() -> TestClient:
    app = create_app(Settings(dw_backend="mock"))
    porta = _PortaFalsa()
    memoria = MemorySessionStore(ttl_segundos=600)
    app.dependency_overrides[obter_porta_dados] = lambda: porta
    app.dependency_overrides[obter_porta_sessao] = lambda: memoria
    app.dependency_overrides[obter_settings] = lambda: Settings(dw_backend="mock")
    return TestClient(app)


def test_mensagem_valida_retorna_200(cliente: TestClient) -> None:
    resposta = cliente.post(
        "/chat", json={"mensagem": "diagnostico"}, headers={"X-Seller-Id": "10024"}
    )
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["id_seller"] == "10024"
    assert corpo["total_recomendacoes"] <= 3


def test_mensagem_vazia_retorna_422(cliente: TestClient) -> None:
    resposta = cliente.post("/chat", json={"mensagem": ""}, headers={"X-Seller-Id": "10024"})
    assert resposta.status_code == 422


def test_sem_sessao_nem_seller_erro_controlado(cliente: TestClient) -> None:
    resposta = cliente.post("/chat", json={"mensagem": "diagnostico"})
    assert resposta.status_code == 422
    assert "correlation_id" in resposta.json()


def test_id_seller_do_corpo_e_ignorado(cliente: TestClient) -> None:
    resposta = cliente.post(
        "/chat",
        json={"mensagem": "diagnostico", "id_seller": "99999"},
        headers={"X-Seller-Id": "10024"},
    )
    assert resposta.status_code == 200
    assert resposta.json()["id_seller"] == "10024"


def test_sessao_reaproveita_seller(cliente: TestClient) -> None:
    headers = {"X-Seller-Id": "10024", "X-Sessao": "s1"}
    primeira = cliente.post("/chat", json={"mensagem": "diagnostico"}, headers=headers)
    segunda = cliente.post("/chat", json={"mensagem": "diagnostico"}, headers={"X-Sessao": "s1"})
    assert primeira.json()["id_seller"] == segunda.json()["id_seller"] == "10024"


# --- 5.3: card no /chat ----------------------------------------------------

PNG_FALSO = b"\x89PNG\r\n\x1a\nfake"


class _PortaComRuptura(_PortaFalsa):
    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        from kam_agent.domain.models import PerformanceSKU

        self.sellers.append(id_seller)
        registro = PerformanceSKU(
            data=data_fim,
            id_seller=id_seller,
            sku_pai="P1",
            sku_filho="F1",
            categoria_curva="A",
            cobertura=1.0,
            tem_1p=False,
            receita_faturada=1000.0,
        )
        return DadosSeller(seller=None, registros=(registro,))


class _RendererFalso:
    def __init__(self, png: bytes | None) -> None:
        self._png = png

    def renderizar(self, view_model):
        return self._png


def _cliente(porta, renderer) -> TestClient:
    from kam_agent.api.dependencies import obter_porta_renderer

    app = create_app(Settings(dw_backend="mock"))
    app.dependency_overrides[obter_porta_dados] = lambda: porta
    app.dependency_overrides[obter_porta_sessao] = lambda: MemorySessionStore(ttl_segundos=600)
    app.dependency_overrides[obter_porta_renderer] = lambda: renderer
    app.dependency_overrides[obter_settings] = lambda: Settings(dw_backend="mock")
    return TestClient(app)


def test_resposta_inclui_card_quando_renderer_gera_imagem() -> None:
    import base64

    cliente = _cliente(_PortaComRuptura(), _RendererFalso(PNG_FALSO))
    corpo = cliente.post(
        "/chat", json={"mensagem": "diagnostico"}, headers={"X-Seller-Id": "10024"}
    ).json()
    assert base64.b64decode(corpo["card_png_base64"]) == PNG_FALSO


def test_resposta_sem_card_mantem_campos_da_001_002() -> None:
    cliente = _cliente(_PortaComRuptura(), _RendererFalso(None))
    corpo = cliente.post(
        "/chat", json={"mensagem": "diagnostico"}, headers={"X-Seller-Id": "10024"}
    ).json()
    assert corpo["card_png_base64"] is None
    assert corpo["resposta"]
    assert corpo["id_seller"] == "10024"
    assert corpo["especialista"] == "diagnostico"
    assert corpo["total_recomendacoes"] <= 3
    assert corpo["correlation_id"]


def test_backend_mock_devolve_card_nulo() -> None:
    cliente = _cliente(_PortaComRuptura(), _RendererFalso(None))
    corpo = cliente.post(
        "/chat", json={"mensagem": "diagnostico"}, headers={"X-Seller-Id": "10024"}
    ).json()
    assert corpo["card_png_base64"] is None


# --- change 006: identificador de sessão na resposta (design D4) -----------


def test_resposta_traz_sessao_id(cliente: TestClient) -> None:
    corpo = cliente.post(
        "/chat", json={"mensagem": "diagnostico"}, headers={"X-Seller-Id": "10024"}
    ).json()
    assert corpo["sessao_id"]


def test_sessao_gerada_permite_continuar_sem_seller(cliente: TestClient) -> None:
    """Regressão do problema que motivou a 006.

    Sem ``X-Sessao`` no primeiro turno o servidor gerava um UUID que o cliente
    nunca via; o turno 2 não tinha como referenciar a sessão. Agora o valor
    devolvido serve para retomar o histórico sem reenviar ``X-Seller-Id``.
    """
    primeira = cliente.post(
        "/chat", json={"mensagem": "diagnostico"}, headers={"X-Seller-Id": "10024"}
    ).json()
    segunda = cliente.post(
        "/chat",
        json={"mensagem": "e agora?"},
        headers={"X-Sessao": primeira["sessao_id"]},
    )
    assert segunda.status_code == 200
    assert segunda.json()["id_seller"] == "10024"
    assert segunda.json()["sessao_id"] == primeira["sessao_id"]


def test_sessao_enviada_e_ecoada(cliente: TestClient) -> None:
    corpo = cliente.post(
        "/chat",
        json={"mensagem": "diagnostico"},
        headers={"X-Seller-Id": "10024", "X-Sessao": "minha-sessao"},
    ).json()
    assert corpo["sessao_id"] == "minha-sessao"


def test_header_x_sessao_igual_ao_corpo(cliente: TestClient) -> None:
    resposta = cliente.post(
        "/chat", json={"mensagem": "diagnostico"}, headers={"X-Seller-Id": "10024"}
    )
    assert resposta.headers["X-Sessao"] == resposta.json()["sessao_id"]


def test_sessao_desconhecida_sem_seller_ainda_erra(cliente: TestClient) -> None:
    """Criar sessão não inventa seller: o contrato da 001 é preservado."""
    resposta = cliente.post(
        "/chat", json={"mensagem": "diagnostico"}, headers={"X-Sessao": "nunca-vista"}
    )
    assert resposta.status_code == 422
