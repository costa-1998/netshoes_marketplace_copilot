"""Ferramenta de diagnóstico do catálogo (task 4.8)."""

from __future__ import annotations

import inspect
from datetime import date

import pytest

from kam_agent.domain.enums import TipoGargalo
from kam_agent.domain.models import PerformanceSKU
from kam_agent.ports.seller_data import DadosSeller
from kam_agent.tools.diagnostico import diagnosticar_catalogo_do_seller
from kam_agent.tools.seller_performance import SellerAusenteNoEstado

BASE = date(2026, 11, 27)


class _PortaFalsa:
    def __init__(self, registros: tuple[PerformanceSKU, ...] = ()) -> None:
        self._registros = registros
        self.chamadas: list[tuple[str, date, date]] = []

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        self.chamadas.append((id_seller, data_inicio, data_fim))
        return DadosSeller(seller=None, registros=self._registros)

    def ler_seller(self, id_seller: str):
        return None


def _ruptura(sku_filho: str = "F1") -> PerformanceSKU:
    return PerformanceSKU(
        data=BASE,
        id_seller="10024",
        sku_pai="P1",
        sku_filho=sku_filho,
        categoria_curva="A",
        cobertura=1.0,
        tem_1p=False,
        receita_faturada=1400.0,
    )


def test_assinatura_nao_expoe_id_seller() -> None:
    parametros = inspect.signature(diagnosticar_catalogo_do_seller).parameters
    assert "id_seller" not in parametros
    assert "estado" in parametros


def test_usa_o_seller_do_estado() -> None:
    porta = _PortaFalsa()
    diagnosticar_catalogo_do_seller(porta, {"id_seller": "10024"}, BASE)
    assert porta.chamadas[0][0] == "10024"


def test_estado_sem_seller_e_rejeitado() -> None:
    with pytest.raises(SellerAusenteNoEstado):
        diagnosticar_catalogo_do_seller(_PortaFalsa(), {}, BASE)


def test_janela_alinhada_a_consolidacao() -> None:
    porta = _PortaFalsa()
    diagnosticar_catalogo_do_seller(porta, {"id_seller": "10024"}, BASE, janela_dias=14)
    _, inicio, fim = porta.chamadas[0]
    assert (fim - inicio).days == 14


def test_produz_um_diagnostico_por_sku_filho() -> None:
    registros = (_ruptura("F1"), _ruptura("F2"))
    diags = diagnosticar_catalogo_do_seller(_PortaFalsa(registros), {"id_seller": "10024"}, BASE)
    assert {d.sku_filho for d in diags} == {"F1", "F2"}
    assert all(d.gargalo is TipoGargalo.RUPTURA_CURVA_A for d in diags)


def test_resultado_e_deterministico() -> None:
    registros = (_ruptura("F1"), _ruptura("F2"))
    primeira = diagnosticar_catalogo_do_seller(_PortaFalsa(registros), {"id_seller": "1"}, BASE)
    segunda = diagnosticar_catalogo_do_seller(_PortaFalsa(registros), {"id_seller": "1"}, BASE)
    assert [d.sku_filho for d in primeira] == [d.sku_filho for d in segunda]
