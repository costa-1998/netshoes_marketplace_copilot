"""Página do simulador servida pela API (change 008).

Os testes verificam o contrato da rota — status, tipo de conteúdo, âncoras
estruturais — e que as rotas existentes não foram afetadas. Não engessam CSS
nem layout: o que se afirma é o que, se sumir, quebra a demonstração.
"""

from __future__ import annotations

import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from kam_agent.adapters.memory_session_store import MemorySessionStore
from kam_agent.api.app import create_app
from kam_agent.api.dependencies import obter_porta_dados, obter_porta_sessao, obter_settings
from kam_agent.config import Settings
from kam_agent.ports.seller_data import DadosSeller

#: Ids dos atalhos da página. Desde a 017 eles apontam para sellers com volume
#: real na ``seller_sku_sales_V1``: 11562 e 14861 saíram por não terem nenhuma
#: linha na tabela oficial, e os quatro novos têm centenas de SKUs com gargalo.
#: Literais, sem tocar as fixtures em disco (ver test_unit_tests_sem_fixtures.py).
PRESETS = ("10024", "7863", "1202", "14272", "17036")


class _PortaFalsa:
    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        return DadosSeller(seller=None, registros=())

    def ler_seller(self, id_seller: str):
        return None


@pytest.fixture()
def cliente() -> TestClient:
    app = create_app(Settings(dw_backend="mock"))
    app.dependency_overrides[obter_porta_dados] = _PortaFalsa
    app.dependency_overrides[obter_porta_sessao] = lambda: MemorySessionStore(ttl_segundos=600)
    app.dependency_overrides[obter_settings] = lambda: Settings(dw_backend="mock")
    return TestClient(app)


def test_simulador_responde_html(cliente: TestClient) -> None:
    resposta = cliente.get("/simulador")
    assert resposta.status_code == 200
    assert resposta.headers["content-type"].startswith("text/html")


def test_simulador_tem_os_elementos_principais(cliente: TestClient) -> None:
    html = cliente.get("/simulador").text
    # Configuração do seller: presets, input livre, sessão e reinício.
    assert 'id="presets"' in html
    assert 'id="seller-livre"' in html
    assert 'id="sessao-id"' in html
    assert 'id="nova-conversa"' in html
    for seller in PRESETS:
        assert f'data-seller="{seller}"' in html, f"preset {seller} ausente"
    # Conversa e compositor.
    assert 'id="conversa"' in html
    assert 'id="mensagem"' in html
    assert "KAM Virtual Netshoes" in html
    # Card e lightbox.
    assert 'id="lightbox"' in html
    # Sugestões rápidas.
    assert "data-sugestao=" in html


def test_simulador_nao_carrega_recurso_externo(cliente: TestClient) -> None:
    """Sem CDN nem build: a página precisa funcionar offline (design D2)."""
    html = cliente.get("/simulador").text
    assert not re.search(r'(?:src|href)\s*=\s*["\']https?://', html, re.IGNORECASE)


def test_simulador_reenvia_a_sessao_e_aceita_seller_livre(cliente: TestClient) -> None:
    """O cliente precisa reenviar ``X-Sessao`` no turno seguinte (design D3).

    Sem o reenvio, cada mensagem abriria uma sessão nova e o painel mostraria
    um id diferente a cada turno. A asserção é sobre o código servido: o
    navegador não roda no teste, mas a única forma de manter a sessão é ler
    ``sessao_id`` da resposta e mandá-lo de volta como ``X-Sessao``.
    """
    html = cliente.get("/simulador").text
    assert "X-Sessao" in html
    assert "sessao_id" in html
    # Input livre: o valor digitado precisa virar o header de seller.
    assert '"X-Seller-Id"' in html


def test_raiz_redireciona_para_simulador(cliente: TestClient) -> None:
    resposta = cliente.get("/", follow_redirects=False)
    assert resposta.status_code == 307
    assert resposta.headers["location"] == "/simulador"


def test_health_continua_respondendo(cliente: TestClient) -> None:
    resposta = cliente.get("/health")
    assert resposta.status_code == 200
    assert resposta.json()["dw_backend"] == "mock"


def test_chat_continua_respondendo(cliente: TestClient) -> None:
    resposta = cliente.post(
        "/chat", json={"mensagem": "diagnostico"}, headers={"X-Seller-Id": "10024"}
    )
    assert resposta.status_code == 200
    assert resposta.json()["id_seller"] == "10024"


def test_docs_continua_respondendo(cliente: TestClient) -> None:
    assert cliente.get("/docs").status_code == 200
