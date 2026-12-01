"""Contato proativo e aprofundamento com as fixtures reais (change 013).

O que se verifica de ponta a ponta: a Nath abre a conversa citando o nome da
loja e os gargalos reais, termina no gancho, e a resposta do seller no turno
seguinte aprofunda o gargalo escolhido — com os mesmos números da abertura.

As fixtures estão no ``.gitignore``: o teste se auto-pula quando elas faltam.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kam_agent.agents.proativo import GANCHO_FINAL, MAX_GARGALOS_ABERTURA
from kam_agent.api.app import create_app
from kam_agent.config import Settings

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
DADOS = FIXTURES / "seller_sku_sales.csv"
MASTER = FIXTURES / "seller_master.csv"

pytestmark = pytest.mark.skipif(
    not (DADOS.exists() and MASTER.exists()),
    reason="fixtures locais ausentes (ignoradas pelo .gitignore)",
)

SELLER = "10026"


@pytest.fixture()
def cliente() -> TestClient:
    return TestClient(
        create_app(
            Settings(
                dw_backend="mock",
                llm_backend="mock",
                renderer_backend="mock",
                mock_data_path=DADOS,
                mock_seller_master_path=MASTER,
            )
        )
    )


def test_contato_proativo_cita_nome_fantasia_e_gancho(cliente: TestClient) -> None:
    corpo = cliente.post("/outreach", headers={"X-Seller-Id": SELLER}).json()
    assert corpo["resposta"].strip().endswith(GANCHO_FINAL)
    assert "Futebol Shop Oficial" in corpo["resposta"]
    assert corpo["gargalos_resumo"], "esperava gargalos na fixture do seller"
    assert len(corpo["gargalos_resumo"]) <= MAX_GARGALOS_ABERTURA


def test_contato_proativo_nao_despeja_plano_detalhado(cliente: TestClient) -> None:
    texto = cliente.post("/outreach", headers={"X-Seller-Id": SELLER}).json()["resposta"]
    # O plano tem passo a passo; a abertura não pode trazê-lo.
    assert "Impacto estimado:" not in texto
    assert "Não desça abaixo de" not in texto


def test_aprofundamento_reusa_os_numeros_da_abertura(cliente: TestClient) -> None:
    contato = cliente.post("/outreach", headers={"X-Seller-Id": SELLER}).json()
    primeiro = contato["gargalos_resumo"][0]

    turno = cliente.post(
        "/chat",
        json={"mensagem": "vamos focar no primeiro"},
        headers={"X-Sessao": contato["sessao_id"]},
    )
    assert turno.status_code == 200
    texto = turno.json()["resposta"]
    assert primeiro["nome_produto"] in texto
    assert primeiro["impacto_formatado"] in texto


def test_escolha_por_tipo_aprofunda_o_gargalo_certo(cliente: TestClient) -> None:
    contato = cliente.post("/outreach", headers={"X-Seller-Id": SELLER}).json()
    de_estoque = next(
        (g for g in contato["gargalos_resumo"] if g["gargalo"] == "ruptura_curva_a"), None
    )
    if de_estoque is None:
        pytest.skip("a fixture deste seller não tem ruptura de Curva A na abertura")

    turno = cliente.post(
        "/chat",
        json={"mensagem": "me fala mais sobre o gargalo de estoque"},
        headers={"X-Sessao": contato["sessao_id"]},
    ).json()
    assert de_estoque["nome_produto"] in turno["resposta"]


def test_conversa_sem_escolha_segue_o_fluxo_normal(cliente: TestClient) -> None:
    contato = cliente.post("/outreach", headers={"X-Seller-Id": SELLER}).json()
    turno = cliente.post(
        "/chat",
        json={"mensagem": "bom dia, tudo bem?"},
        headers={"X-Sessao": contato["sessao_id"]},
    )
    assert turno.status_code == 200
    assert turno.json()["resposta"]


def test_seller_sem_gargalos_nao_inventa(cliente: TestClient) -> None:
    corpo = cliente.post("/outreach", headers={"X-Seller-Id": "00000"}).json()
    assert corpo["resposta"]
    assert corpo["gargalos_resumo"] == []
