"""Equivalência BigQuery ↔ fixtures para o seller 10024 (task 6.1).

O teste compara as duas origens **campo a campo** em vez de fixar constantes:
provar que ``154841.96`` não mudou não prova que as fontes concordam (design
D7). Auto-pula quando:

- ``DW_BACKEND`` não é ``bigquery``;
- as fixtures locais não existem;
- não há Application Default Credentials.
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pytest

from kam_agent.adapters.bigquery_adapter import BigQuerySellerAdapter
from kam_agent.adapters.mock_seller_data import CsvMockSellerAdapter
from kam_agent.domain.aggregation import JANELA_PADRAO_DIAS, consolidar_janela
from kam_agent.tools.diagnostico import diagnosticar_catalogo_do_seller

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
DADOS = FIXTURES / "seller_sku_sales.csv"
MASTER = FIXTURES / "seller_master.csv"

SELLER = "10024"
DATA_FIM = date(2026, 11, 27)
DATA_INICIO = DATA_FIM.replace(day=DATA_FIM.day - JANELA_PADRAO_DIAS)


def _adc_disponivel() -> bool:
    try:
        import google.auth
    except ImportError:  # pragma: no cover - depende do ambiente
        return False
    try:
        google.auth.default()
    except Exception:  # noqa: BLE001 - ausência de credencial é esperada
        return False
    return True


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("DW_BACKEND") != "bigquery",
        reason="defina DW_BACKEND=bigquery para exercitar a origem real",
    ),
    pytest.mark.skipif(
        not (DADOS.exists() and MASTER.exists()),
        reason="fixtures locais ausentes (ignoradas pelo .gitignore)",
    ),
    pytest.mark.skipif(not _adc_disponivel(), reason="Application Default Credentials ausente"),
]


@pytest.fixture(scope="module")
def adapter_bq() -> BigQuerySellerAdapter:
    return BigQuerySellerAdapter(
        project_id="pdia0024",
        dataset="netshoes_marketplace_copiloto",
        tabela_master="seller_master",
        tabela_sales="seller_sku_sales",
    )


@pytest.fixture(scope="module")
def adapter_csv() -> CsvMockSellerAdapter:
    return CsvMockSellerAdapter(caminho_dados=DADOS, caminho_master=MASTER)


def test_registros_equivalentes_campo_a_campo(
    adapter_bq: BigQuerySellerAdapter, adapter_csv: CsvMockSellerAdapter
) -> None:
    bq = adapter_bq.ler_performance(SELLER, DATA_INICIO, DATA_FIM)
    csv = adapter_csv.ler_performance(SELLER, DATA_INICIO, DATA_FIM)

    assert len(bq.registros) == len(csv.registros) > 0

    chave = lambda r: (r.data, r.sku_filho)  # noqa: E731
    mapa_bq = {chave(r): r for r in bq.registros}
    mapa_csv = {chave(r): r for r in csv.registros}
    assert set(mapa_bq) == set(mapa_csv)

    for k, registro_csv in mapa_csv.items():
        registro_bq = mapa_bq[k]
        for campo in ("sku_pai", "receita_faturada", "margem", "cobertura", "tem_1p"):
            valor_bq = getattr(registro_bq, campo)
            valor_csv = getattr(registro_csv, campo)
            if isinstance(valor_csv, float):
                assert valor_bq == pytest.approx(valor_csv), f"{campo} em {k}"
            else:
                assert valor_bq == valor_csv, f"{campo} em {k}"


def test_seller_master_equivalente(
    adapter_bq: BigQuerySellerAdapter, adapter_csv: CsvMockSellerAdapter
) -> None:
    bq = adapter_bq.ler_seller(SELLER)
    csv = adapter_csv.ler_seller(SELLER)
    assert bq is not None and csv is not None
    assert bq.id_seller == csv.id_seller
    assert bq.nome_seller == csv.nome_seller
    assert bq.nota_reputacao == pytest.approx(csv.nota_reputacao or 0.0)
    assert bq.contato_telefone == csv.contato_telefone


def test_diagnostico_consolidado_equivalente(
    adapter_bq: BigQuerySellerAdapter, adapter_csv: CsvMockSellerAdapter
) -> None:
    diag_bq = diagnosticar_catalogo_do_seller(adapter_bq, {"id_seller": SELLER}, DATA_FIM)
    diag_csv = diagnosticar_catalogo_do_seller(adapter_csv, {"id_seller": SELLER}, DATA_FIM)

    assert len(diag_bq) == len(diag_csv) > 0

    por_sku_bq = {(d.sku_pai, d.sku_filho): d for d in diag_bq}
    por_sku_csv = {(d.sku_pai, d.sku_filho): d for d in diag_csv}
    assert set(por_sku_bq) == set(por_sku_csv)

    for k, d_csv in por_sku_csv.items():
        d_bq = por_sku_bq[k]
        assert d_bq.gargalo == d_csv.gargalo
        assert d_bq.severidade == d_csv.severidade
        assert d_bq.acao_recomendada == d_csv.acao_recomendada
        # ``None`` é um valor legítimo (impacto não avaliável): comparar
        # diretamente, sem coagir para zero.
        if d_csv.impacto_mensal_estimado is None:
            assert d_bq.impacto_mensal_estimado is None, f"{k}: esperava None"
        else:
            assert d_bq.impacto_mensal_estimado == pytest.approx(d_csv.impacto_mensal_estimado)


def test_gmv_e_top3_equivalentes(
    adapter_bq: BigQuerySellerAdapter, adapter_csv: CsvMockSellerAdapter
) -> None:
    from kam_agent.agents.graph import _recomendar_do_diagnostico
    from kam_agent.domain.guardrails import consolidar_top3

    def _top3(adapter) -> tuple:
        diags = diagnosticar_catalogo_do_seller(adapter, {"id_seller": SELLER}, DATA_FIM)
        recs = [r for d in diags if (r := _recomendar_do_diagnostico(d)) is not None]
        return consolidar_top3(recs)

    top3_bq = _top3(adapter_bq)
    top3_csv = _top3(adapter_csv)

    assert len(top3_bq) == len(top3_csv)
    for r_bq, r_csv in zip(top3_bq, top3_csv, strict=True):
        assert r_bq.sku_filho == r_csv.sku_filho
        assert r_bq.tipo == r_csv.tipo
        assert r_bq.impacto_financeiro_estimado == pytest.approx(r_csv.impacto_financeiro_estimado)

    # GMV consolidado da janela, pelas duas origens.
    consolidados_bq = consolidar_janela(
        adapter_bq.ler_performance(SELLER, DATA_INICIO, DATA_FIM).registros,
        janela_dias=JANELA_PADRAO_DIAS,
    )
    consolidados_csv = consolidar_janela(
        adapter_csv.ler_performance(SELLER, DATA_INICIO, DATA_FIM).registros,
        janela_dias=JANELA_PADRAO_DIAS,
    )
    gmv_bq = sum(c.receita_faturada or 0.0 for c in consolidados_bq)
    gmv_csv = sum(c.receita_faturada or 0.0 for c in consolidados_csv)
    assert gmv_bq == pytest.approx(gmv_csv)


def test_nenhum_registro_de_outro_seller(
    adapter_bq: BigQuerySellerAdapter,
) -> None:
    dados = adapter_bq.ler_performance(SELLER, DATA_INICIO, DATA_FIM)
    assert {r.id_seller for r in dados.registros} == {SELLER}
    assert adapter_bq.inconsistencias == []


def test_diagnosticos_nao_vazios(
    adapter_bq: BigQuerySellerAdapter,
) -> None:
    """Se a fixture real produz diagnósticos, o BigQuery também precisa produzir."""
    assert diagnosticar_catalogo_do_seller(adapter_bq, {"id_seller": SELLER}, DATA_FIM)
