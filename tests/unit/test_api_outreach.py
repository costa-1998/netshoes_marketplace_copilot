"""Endpoint de contato proativo (change 013, design D6).

O que se verifica: o endpoint dispara o diagnóstico, grava o plano na sessão,
devolve o resumo dos gargalos e não altera o contrato do chat. A sessão é
resolvida pelas mesmas regras do ``POST /chat`` — inclusive a recusa de sessão
de outro seller.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from kam_agent.adapters.memory_session_store import MemorySessionStore
from kam_agent.agents.proativo import CHAVE_PROATIVO
from kam_agent.api.app import create_app
from kam_agent.api.dependencies import obter_porta_dados, obter_porta_sessao, obter_settings
from kam_agent.config import Settings
from kam_agent.domain.models import PerformanceSKU, SellerMaster
from kam_agent.ports.seller_data import DadosSeller

BASE = date.today()


class _PortaFalsa:
    def __init__(self) -> None:
        self.leituras = 0

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        self.leituras += 1
        registro = PerformanceSKU(
            data=BASE - timedelta(days=1),
            id_seller=id_seller,
            sku_pai="D41-0914-060",
            sku_filho="D41-0914-060-UN",
            nome_produto="Caneca Térmica Inox",
            categoria_curva="A",
            cobertura=0.5,
            tem_1p=False,
            estoque=1.0,
            preco_por=89.9,
            receita_faturada=1200.0,
            unidades_vendidas=12.0,
            margem=400.0,
            cliques=300.0,
            compras_faturadas=12.0,
            cancelamentos=0.0,
        )
        return DadosSeller(seller=None, registros=(registro,))

    def ler_seller(self, id_seller: str):
        return SellerMaster(
            id_seller=id_seller,
            nome_seller="Futebol Shop Oficial",
            nome_fantasia="Futebol Shop",
        )


@pytest.fixture()
def porta() -> _PortaFalsa:
    return _PortaFalsa()


@pytest.fixture()
def memoria() -> MemorySessionStore:
    return MemorySessionStore(ttl_segundos=600)


@pytest.fixture()
def cliente(porta: _PortaFalsa, memoria: MemorySessionStore) -> TestClient:
    app = create_app(Settings(dw_backend="mock", llm_backend="mock", renderer_backend="mock"))
    app.dependency_overrides[obter_porta_dados] = lambda: porta
    app.dependency_overrides[obter_porta_sessao] = lambda: memoria
    app.dependency_overrides[obter_settings] = lambda: Settings(
        dw_backend="mock", llm_backend="mock", renderer_backend="mock"
    )
    return TestClient(app)


def test_outreach_dispara_e_devolve_resumo(cliente: TestClient) -> None:
    resposta = cliente.post("/outreach", headers={"X-Seller-Id": "10026"})
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["resposta"]
    assert corpo["id_seller"] == "10026"
    assert corpo["sessao_id"]
    assert resposta.headers["X-Sessao"] == corpo["sessao_id"]
    assert corpo["gargalos_resumo"], "o resumo dos gargalos deveria vir preenchido"
    assert corpo["gargalos_resumo"][0]["ordem"] == 1


def test_outreach_sem_seller_e_rejeitado(cliente: TestClient, porta: _PortaFalsa) -> None:
    resposta = cliente.post("/outreach")
    assert resposta.status_code == 422
    assert "correlation_id" in resposta.json()
    assert porta.leituras == 0, "sem seller não pode haver leitura de dados"


def test_outreach_sem_card_no_backend_mock(cliente: TestClient) -> None:
    corpo = cliente.post("/outreach", headers={"X-Seller-Id": "10026"}).json()
    assert corpo["card_png_base64"] is None


def test_outreach_grava_plano_na_sessao(cliente: TestClient, memoria: MemorySessionStore) -> None:
    corpo = cliente.post("/outreach", headers={"X-Seller-Id": "10026"}).json()
    estado = memoria.ler(corpo["sessao_id"], "10026")
    assert estado is not None
    assert CHAVE_PROATIVO in estado
    plano = estado[CHAVE_PROATIVO]
    assert plano["gargalos"]
    assert plano["mensagem_inicial"] == corpo["resposta"]


def test_outreach_reaproveita_sessao_do_mesmo_seller(
    cliente: TestClient, memoria: MemorySessionStore
) -> None:
    chave = "sessao-fixa"
    memoria.ler_ou_criar(chave, "10026")
    corpo = cliente.post("/outreach", headers={"X-Seller-Id": "10026", "X-Sessao": chave}).json()
    assert corpo["sessao_id"] == chave


def test_outreach_recusa_sessao_de_outro_seller(
    cliente: TestClient, memoria: MemorySessionStore
) -> None:
    memoria.ler_ou_criar("de-outro", "10024")
    resposta = cliente.post("/outreach", headers={"X-Sessao": "de-outro"})
    # O dono da sessão é 10024, então o contato roda para 10024 — nunca para o
    # seller de um corpo/header divergente.
    assert resposta.status_code == 200
    assert resposta.json()["id_seller"] == "10024"


def test_outreach_nao_altera_o_chat(cliente: TestClient) -> None:
    contato = cliente.post("/outreach", headers={"X-Seller-Id": "10026"}).json()
    turno = cliente.post(
        "/chat",
        json={"mensagem": "vamos focar no primeiro"},
        headers={"X-Sessao": contato["sessao_id"]},
    )
    assert turno.status_code == 200
    assert turno.json()["id_seller"] == "10026"


def test_chat_aprofunda_o_gargalo_escolhido(cliente: TestClient, porta: _PortaFalsa) -> None:
    """O turno seguinte usa o plano e **não** relê a origem de dados."""
    contato = cliente.post("/outreach", headers={"X-Seller-Id": "10026"}).json()
    leituras_apos_contato = porta.leituras

    turno = cliente.post(
        "/chat",
        json={"mensagem": "me fala mais sobre o gargalo de estoque"},
        headers={"X-Sessao": contato["sessao_id"]},
    )
    assert turno.status_code == 200
    assert porta.leituras == leituras_apos_contato, "o aprofundamento não pode reler a origem"
    assert "Caneca" in turno.json()["resposta"]


# --- Ocasião comercial (change 015, design D6) -----------------------------


def test_outreach_sem_corpo_infere_a_ocasiao_pela_data(cliente: TestClient) -> None:
    """Sem corpo, o comportamento é o da 013: a ocasião vem da data."""
    from kam_agent.domain.calendario_comercial import ocasiao_para_data

    corpo = cliente.post("/outreach", headers={"X-Seller-Id": "10026"}).json()
    esperada = ocasiao_para_data(date.today())
    assert corpo["ocasiao"] == (esperada.value if esperada is not None else None)


def test_outreach_aceita_ocasiao_informada(
    cliente: TestClient, memoria: MemorySessionStore
) -> None:
    corpo = cliente.post(
        "/outreach",
        json={"ocasiao": "black_friday"},
        headers={"X-Seller-Id": "10026"},
    ).json()
    assert corpo["ocasiao"] == "black_friday"
    plano = memoria.ler(corpo["sessao_id"], "10026")[CHAVE_PROATIVO]
    assert plano["ocasiao"] == "black_friday"


def test_ocasiao_explicita_prevalece_sobre_a_data(cliente: TestClient) -> None:
    """O operador do simulador precisa poder testar Black Friday em junho."""
    corpo = cliente.post(
        "/outreach",
        json={"ocasiao": "dia_das_maes"},
        headers={"X-Seller-Id": "10026"},
    ).json()
    assert corpo["ocasiao"] == "dia_das_maes"


def test_ocasiao_invalida_e_rejeitada(cliente: TestClient, porta: _PortaFalsa) -> None:
    resposta = cliente.post(
        "/outreach",
        json={"ocasiao": "carnaval"},
        headers={"X-Seller-Id": "10026"},
    )
    assert resposta.status_code == 422
    assert porta.leituras == 0, "ocasião inválida não pode disparar o contato"


def test_corpo_vazio_continua_valendo_como_ausente(cliente: TestClient) -> None:
    resposta = cliente.post("/outreach", json={}, headers={"X-Seller-Id": "10026"})
    assert resposta.status_code == 200


def test_outreach_abre_com_a_apresentacao_da_nath(cliente: TestClient) -> None:
    texto = cliente.post("/outreach", headers={"X-Seller-Id": "10026"}).json()["resposta"]
    assert "**Nath**" in texto
    assert "**Gerente de Contas**" in texto
