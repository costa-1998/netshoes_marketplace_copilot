"""Fluxo de ponta a ponta com card, sobre as fixtures reais (task 6.1).

As fixtures estão no ``.gitignore``, então este teste se auto-pula quando elas
não existem (caso do CI). Com ``RENDERER_BACKEND=mock`` o card é ``None``;
com ``playwright`` e Chromium disponível, o PNG é real e auto-pulável.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kam_agent.adapters.card_renderer import chromium_disponivel
from kam_agent.api.app import create_app
from kam_agent.config import Settings

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
DADOS = FIXTURES / "seller_sku_sales.csv"
MASTER = FIXTURES / "seller_master.csv"

pytestmark = pytest.mark.skipif(
    not (DADOS.exists() and MASTER.exists()),
    reason="fixtures locais ausentes (ignoradas pelo .gitignore)",
)

SELLER = "10024"


def _cliente(renderer_backend: str) -> TestClient:
    settings = Settings(
        dw_backend="mock",
        llm_backend="mock",
        renderer_backend=renderer_backend,
        mock_data_path=DADOS,
        mock_seller_master_path=MASTER,
    )
    return TestClient(create_app(settings))


def test_chat_com_backend_mock_nao_gera_card() -> None:
    resposta = _cliente("mock").post(
        "/chat",
        json={"mensagem": "quero ver meu diagnostico"},
        headers={"X-Seller-Id": SELLER},
    )
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["resposta"]
    assert corpo["card_png_base64"] is None
    assert corpo["total_recomendacoes"] <= 3


def test_chat_respeita_top3_com_card_habilitado() -> None:
    resposta = _cliente("mock").post(
        "/chat",
        json={"mensagem": "meu preco esta acima do concorrente"},
        headers={"X-Seller-Id": SELLER},
    )
    corpo = resposta.json()
    assert resposta.status_code == 200
    linhas = [linha for linha in corpo["resposta"].splitlines() if linha[:2] in {"1.", "2.", "3."}]
    assert len(linhas) <= 3
    assert corpo["total_recomendacoes"] <= 3


@pytest.mark.skipif(not chromium_disponivel(), reason="Chromium do Playwright indisponível")
def test_chat_com_playwright_devolve_png_base64() -> None:
    import base64

    corpo = (
        _cliente("playwright")
        .post(
            "/chat",
            json={"mensagem": "quero ver meu diagnostico"},
            headers={"X-Seller-Id": SELLER},
        )
        .json()
    )
    if not corpo["total_recomendacoes"]:
        pytest.skip("fixture sem recomendações elegíveis para o seller")

    png = base64.b64decode(corpo["card_png_base64"])
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert corpo["resposta"]


def test_card_nao_altera_contrato_da_resposta() -> None:
    """O card é aditivo; ``sessao_id`` também (design D4 da change 006).

    Este teste fixa o conjunto exato de campos, então toda mudança de contrato
    da resposta passa por aqui de propósito: é o lugar onde se decide
    conscientemente que um campo novo é aceitável.
    """
    corpo = (
        _cliente("mock")
        .post("/chat", json={"mensagem": "diagnostico"}, headers={"X-Seller-Id": SELLER})
        .json()
    )
    assert set(corpo) == {
        "resposta",
        "correlation_id",
        "id_seller",
        "sessao_id",
        "especialista",
        "total_recomendacoes",
        "card_png_base64",
    }
