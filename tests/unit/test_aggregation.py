"""Consolidação temporal da janela (tasks 2.1–2.6)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from kam_agent.domain.aggregation import (
    CAMPOS_ESTADO,
    CAMPOS_FLUXO,
    consolidar_grupo,
    consolidar_janela,
)
from kam_agent.domain.enums import Granularidade
from kam_agent.domain.models import PerformanceSKU

BASE = date(2026, 11, 14)


def _registro(dia: int, **extra: object) -> PerformanceSKU:
    dados: dict[str, object] = {
        "data": BASE + timedelta(days=dia),
        "id_seller": "10024",
        "sku_pai": "P1",
        "sku_filho": "F1",
    }
    dados.update(extra)
    return PerformanceSKU(**dados)


# --- 2.1 agrupamento -------------------------------------------------------


def test_sku_filho_em_varios_dias_gera_um_consolidado() -> None:
    registros = [_registro(i) for i in range(3)]
    resultado = consolidar_janela(registros)
    assert len(resultado) == 1
    assert resultado[0].sku_filho == "F1"
    assert resultado[0].id_seller == "10024"


def test_skus_filho_distintos_geram_consolidados_distintos() -> None:
    registros = [_registro(0, sku_filho="F1"), _registro(0, sku_filho="F2")]
    resultado = consolidar_janela(registros)
    assert {c.sku_filho for c in resultado} == {"F1", "F2"}


# --- 2.2 soma de fluxo -----------------------------------------------------


def test_fluxo_e_somado() -> None:
    registros = [
        _registro(0, receita_faturada=100.0, unidades_vendidas=1.0),
        _registro(1, receita_faturada=200.0, unidades_vendidas=2.0),
        _registro(2, receita_faturada=300.0, unidades_vendidas=3.0),
    ]
    consolidado = consolidar_janela(registros)[0]
    assert consolidado.receita_faturada == 600.0
    assert consolidado.unidades_vendidas == 6.0


def test_fluxo_ausente_em_um_dia_nao_vira_zero() -> None:
    registros = [_registro(0, receita_faturada=100.0), _registro(1)]
    consolidado = consolidar_janela(registros)[0]
    assert consolidado.receita_faturada == 100.0


def test_fluxo_ausente_em_todos_os_dias_e_none() -> None:
    consolidado = consolidar_janela([_registro(0), _registro(1)])[0]
    assert consolidado.receita_faturada is None


def test_todas_as_metricas_de_fluxo_sao_somadas() -> None:
    registros = [
        _registro(0, **{campo: 1.0 for campo in CAMPOS_FLUXO}),
        _registro(1, **{campo: 2.0 for campo in CAMPOS_FLUXO}),
    ]
    consolidado = consolidar_janela(registros)[0]
    for campo in CAMPOS_FLUXO:
        assert getattr(consolidado, campo) == 3.0, campo


# --- 2.3 estado do último snapshot -----------------------------------------


def test_estado_vem_do_ultimo_snapshot() -> None:
    registros = [_registro(0, estoque=100.0), _registro(2, estoque=3.0)]
    consolidado = consolidar_janela(registros)[0]
    assert consolidado.estoque == 3.0
    assert consolidado.data_ultimo_snapshot == BASE + timedelta(days=2)


def test_todas_as_metricas_de_estado_vem_do_ultimo_snapshot() -> None:
    numericos = [c for c in CAMPOS_ESTADO if c not in {"tem_1p", "categoria_curva"}]
    registros = [
        _registro(0, tem_1p=False, categoria_curva="A", **{c: 111.0 for c in numericos}),
        _registro(1, tem_1p=True, categoria_curva="B", **{c: 222.0 for c in numericos}),
    ]
    consolidado = consolidar_janela(registros)[0]
    for campo in numericos:
        assert getattr(consolidado, campo) == 222.0, campo
    assert consolidado.tem_1p is True
    assert consolidado.categoria_curva == "B"


def test_ordem_de_entrada_nao_altera_resultado() -> None:
    registros = [
        _registro(0, estoque=100.0, receita_faturada=10.0),
        _registro(1, estoque=50.0, receita_faturada=20.0),
        _registro(2, estoque=3.0, receita_faturada=30.0),
    ]
    direta = consolidar_janela(registros)[0]
    inversa = consolidar_janela(list(reversed(registros)))[0]
    assert direta == inversa


def test_empate_de_data_e_deterministico() -> None:
    a = _registro(1, estoque=1.0)
    b = _registro(1, estoque=2.0)
    assert consolidar_janela([a, b])[0].estoque == consolidar_janela([b, a])[0].estoque


# --- 2.4 taxas -------------------------------------------------------------


def test_taxa_conversao_sobre_o_total() -> None:
    registros = [_registro(0, cliques=400.0, compras_faturadas=8.0)]
    registros.append(_registro(1, cliques=600.0, compras_faturadas=12.0))
    assert consolidar_janela(registros)[0].taxa_conversao == pytest.approx(0.02)


def test_rentabilidade_com_receita_zero_usa_ultimo_snapshot() -> None:
    registros = [
        _registro(0, receita_faturada=0.0, margem=0.0, rentabilidade=0.0),
        _registro(1, receita_faturada=0.0, margem=0.0, rentabilidade=0.28),
    ]
    consolidado = consolidar_janela(registros)[0]
    assert consolidado.rentabilidade == pytest.approx(0.28)


def test_taxa_cancelamento_com_faturadas_zero_e_none() -> None:
    registros = [_registro(0, compras_faturadas=0.0, cancelamentos=0.0)]
    consolidado = consolidar_janela(registros)[0]
    assert consolidado.taxa_cancelamento is None


def test_taxa_cancelamento_sobre_o_total() -> None:
    registros = [
        _registro(0, compras_faturadas=10.0, cancelamentos=1.0),
        _registro(1, compras_faturadas=10.0, cancelamentos=3.0),
    ]
    assert consolidar_janela(registros)[0].taxa_cancelamento == pytest.approx(0.2)


def test_rentabilidade_sobre_o_total() -> None:
    registros = [
        _registro(0, receita_faturada=100.0, margem=20.0),
        _registro(1, receita_faturada=100.0, margem=40.0),
    ]
    assert consolidar_janela(registros)[0].rentabilidade == pytest.approx(0.30)


# --- 2.5 granularidade -----------------------------------------------------


def test_janela_so_com_sku_pai() -> None:
    registro = _registro(0, granularidade="sku_pai", sku_filho=None)
    consolidado = consolidar_janela([registro])[0]
    assert consolidado.granularidade is Granularidade.SKU_PAI
    assert consolidado.sku_filho is None


def test_janela_mista_separa_granularidades() -> None:
    registros = [
        _registro(0, sku_filho="F1"),
        _registro(0, granularidade="sku_pai", sku_filho=None),
    ]
    resultado = consolidar_janela(registros)
    assert len(resultado) == 2
    assert {c.granularidade for c in resultado} == {
        Granularidade.SKU_FILHO,
        Granularidade.SKU_PAI,
    }


# --- 2.6 janela vazia e guardas -------------------------------------------


def test_janela_vazia_devolve_tupla_vazia() -> None:
    assert consolidar_janela(()) == ()


def test_janela_dias_invalida_e_rejeitada() -> None:
    with pytest.raises(ValueError):
        consolidar_janela((), janela_dias=0)


def test_grupo_vazio_e_rejeitado() -> None:
    with pytest.raises(ValueError):
        consolidar_grupo([])


def test_dias_na_janela_conta_datas_distintas() -> None:
    registros = [_registro(0), _registro(1), _registro(1), _registro(2)]
    assert consolidar_janela(registros)[0].dias_na_janela == 3
