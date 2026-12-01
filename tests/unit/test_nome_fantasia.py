"""Nome fantasia com fallback (change 013, design D1).

O campo não existe na origem real do BigQuery: a leitura tem de degradar para
``nome_seller`` sem falhar, e o identificador do seller nunca vira nome de
loja na exibição.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from kam_agent.adapters.mock_seller_data import CsvMockSellerAdapter
from kam_agent.apresentacao import NOME_NEUTRO, nome_exibicao
from kam_agent.domain.models import SellerMaster

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
MASTER = FIXTURES / "seller_master.csv"


def test_seller_master_aceita_nome_fantasia() -> None:
    seller = SellerMaster(id_seller="1", nome_seller="Loja", nome_fantasia="Fantasia")
    assert seller.nome_fantasia == "Fantasia"


def test_seller_master_sem_nome_fantasia_e_valido() -> None:
    seller = SellerMaster(id_seller="1", nome_seller="Loja")
    assert seller.nome_fantasia is None


def test_exibicao_prefere_nome_fantasia() -> None:
    seller = SellerMaster(id_seller="1", nome_seller="Loja", nome_fantasia="Fantasia")
    assert nome_exibicao(seller) == "Fantasia"


def test_exibicao_recai_no_nome_seller() -> None:
    seller = SellerMaster(id_seller="1", nome_seller="Loja")
    assert nome_exibicao(seller) == "Loja"


def test_exibicao_nunca_usa_id_seller() -> None:
    seller = SellerMaster(id_seller="10026", nome_seller="")
    assert nome_exibicao(seller) == NOME_NEUTRO
    assert "10026" not in nome_exibicao(seller)


def test_exibicao_sem_seller() -> None:
    assert nome_exibicao(None) == NOME_NEUTRO


@pytest.mark.skipif(not MASTER.exists(), reason="fixtures locais ausentes")
def test_fixture_traz_nome_fantasia() -> None:
    porta = CsvMockSellerAdapter(
        caminho_dados=FIXTURES / "seller_sku_sales.csv", caminho_master=MASTER
    )
    seller = porta.ler_seller("10026")
    assert seller is not None
    assert seller.nome_fantasia == "Futebol Shop Oficial"


def test_cadastro_sem_coluna_nao_falha(tmp_path) -> None:
    """Origem sem a coluna: o campo vem ausente e a leitura conclui."""
    master = tmp_path / "master.csv"
    master.write_text(
        "id_seller,nome_seller,nota_reputacao\n10026,Futebol Shop Oficial,4.2\n",
        encoding="utf-8",
    )
    porta = CsvMockSellerAdapter(caminho_dados=tmp_path / "vazio.csv", caminho_master=master)
    seller = porta.ler_seller("10026")
    assert seller is not None
    assert seller.nome_fantasia is None
    assert nome_exibicao(seller) == "Futebol Shop Oficial"
