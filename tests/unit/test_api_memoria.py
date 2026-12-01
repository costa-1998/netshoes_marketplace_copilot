"""Memória de turnos persistida na sessão (change 009, design D5).

O que se verifica aqui é o que a rota grava e lê: sem isso, "e o estoque dele?"
não tem referente, porque o grafo não guarda nada por conta própria.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from kam_agent.adapters.memory_session_store import MemorySessionStore
from kam_agent.api.app import create_app
from kam_agent.api.dependencies import obter_porta_dados, obter_porta_sessao, obter_settings
from kam_agent.api.routes import CHAVE_TURNOS, MAX_TURNOS_MEMORIA
from kam_agent.config import Settings
from kam_agent.domain.models import PerformanceSKU
from kam_agent.ports.seller_data import DadosSeller

BASE = date.today()


class _PortaFalsa:
    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        registro = PerformanceSKU(
            data=BASE - timedelta(days=1),
            id_seller=id_seller,
            sku_pai="206-0358-026",
            sku_filho="206-0358-026-P",
            nome_produto="Conjunto Santos Infantil 3 Peças - P",
            categoria_curva="A",
            cobertura=5.0,
            tem_1p=False,
            estoque=28.0,
            preco_por=199.0,
            receita_faturada=597.0,
            unidades_vendidas=3.0,
            margem=180.0,
            cliques=184.0,
            compras_faturadas=3.0,
            cancelamentos=0.0,
            prazo_medio_envio=3.0,
            winner_avg_prazo=3.0,
            preco_de=219.9,
            delta_preco=0.0,
            delta_prazo=0.0,
            custo_frete=12.9,
            buybox_win_rate=0.07,
            winner_avg_price=199.0,
        )
        return DadosSeller(seller=None, registros=(registro,))

    def ler_seller(self, id_seller: str):
        return None


@pytest.fixture()
def memoria() -> MemorySessionStore:
    return MemorySessionStore(ttl_segundos=600)


@pytest.fixture()
def cliente(memoria: MemorySessionStore) -> TestClient:
    app = create_app(Settings(dw_backend="mock", llm_backend="mock", renderer_backend="mock"))
    app.dependency_overrides[obter_porta_dados] = _PortaFalsa
    app.dependency_overrides[obter_porta_sessao] = lambda: memoria
    app.dependency_overrides[obter_settings] = lambda: Settings(
        dw_backend="mock", llm_backend="mock", renderer_backend="mock"
    )
    return TestClient(app)


def _enviar(cliente: TestClient, mensagem: str, sessao: str | None = None) -> dict:
    headers = {"X-Seller-Id": "10026"}
    if sessao:
        headers["X-Sessao"] = sessao
    resposta = cliente.post("/chat", json={"mensagem": mensagem}, headers=headers)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def test_turno_e_gravado_na_sessao(cliente, memoria) -> None:
    corpo = _enviar(cliente, "qual meu principal produto?")
    estado = memoria.ler(corpo["sessao_id"], "10026")
    assert estado is not None
    turnos = estado[CHAVE_TURNOS]
    assert turnos[0] == {"papel": "seller", "texto": "qual meu principal produto?"}
    assert turnos[1]["papel"] == "agente"
    assert turnos[1]["texto"] == corpo["resposta"]


def test_segundo_turno_enxerga_o_primeiro(cliente, memoria) -> None:
    """O turno seguinte recebe o anterior como contexto (memória de sessão)."""
    primeiro = _enviar(cliente, "qual o nome do SKU 206-0358-026-P?")
    _enviar(cliente, "e quanto tenho em estoque dele?", sessao=primeiro["sessao_id"])

    estado = memoria.ler(primeiro["sessao_id"], "10026")
    turnos = estado[CHAVE_TURNOS]
    # Dois turnos completos: pergunta/resposta do primeiro, pergunta/resposta do segundo.
    assert len(turnos) == 4
    assert turnos[0]["texto"] == "qual o nome do SKU 206-0358-026-P?"
    assert turnos[2]["texto"] == "e quanto tenho em estoque dele?"


def test_limite_de_turnos_descarta_os_antigos(cliente, memoria) -> None:
    sessao = None
    for indice in range(MAX_TURNOS_MEMORIA + 3):
        corpo = _enviar(cliente, f"pergunta {indice}", sessao=sessao)
        sessao = corpo["sessao_id"]

    estado = memoria.ler(sessao, "10026")
    turnos = estado[CHAVE_TURNOS]
    assert len(turnos) == MAX_TURNOS_MEMORIA * 2
    # A última pergunta permanece; a primeira já saiu.
    assert turnos[-2]["texto"] == f"pergunta {MAX_TURNOS_MEMORIA + 2}"
    assert all(t["texto"] != "pergunta 0" for t in turnos)


def test_sessao_de_outro_seller_nao_e_lida(cliente, memoria) -> None:
    """O isolamento por seller da sessão se mantém com a memória."""
    memoria.gravar(
        "sessao-alheia",
        "10024",
        {
            "id_seller": "10024",
            CHAVE_TURNOS: [{"papel": "seller", "texto": "segredo do outro seller"}],
        },
    )
    _enviar(cliente, "qual meu principal produto?", sessao="sessao-alheia")
    estado = memoria.ler("sessao-alheia", "10026")
    assert estado is not None
    assert all("segredo" not in t["texto"] for t in estado[CHAVE_TURNOS])


def test_consulta_de_catalogo_nao_gera_card(cliente) -> None:
    corpo = _enviar(cliente, "qual o nome do SKU 206-0358-026-P?")
    assert corpo["card_png_base64"] is None
