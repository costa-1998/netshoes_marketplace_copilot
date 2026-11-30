"""Ferramenta de simulação de preço por SKU (task 3.4)."""

from __future__ import annotations

import inspect
from datetime import date

import pytest

from kam_agent.domain.enums import ResultadoGuardrail
from kam_agent.domain.models import PerformanceSKU
from kam_agent.ports.seller_data import DadosSeller
from kam_agent.tools.seller_performance import SellerAusenteNoEstado
from kam_agent.tools.simulador import simular_preco_sku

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


def _registro(sku_filho: str = "F1", **extra: object) -> PerformanceSKU:
    dados: dict[str, object] = {
        "data": BASE,
        "id_seller": "10024",
        "sku_pai": "P1",
        "sku_filho": sku_filho,
        "preco_por": 100.0,
        "winner_avg_price": 90.0,
        "percentual_de_comissao": 0.2,
        "unidades_vendidas": 10.0,
        "margem": 300.0,
        "receita_faturada": 1000.0,
        "tem_1p": False,
        "categoria_curva": "B",
        "cobertura": 30.0,
    }
    dados.update(extra)
    return PerformanceSKU(**dados)


def test_assinatura_nao_expoe_id_seller() -> None:
    parametros = inspect.signature(simular_preco_sku).parameters
    assert "id_seller" not in parametros
    assert "estado" in parametros


def test_usa_o_seller_do_estado() -> None:
    porta = _PortaFalsa((_registro(),))
    simular_preco_sku(porta, {"id_seller": "10024"}, "F1", BASE)
    assert porta.chamadas[0][0] == "10024"


def test_estado_sem_seller_e_rejeitado() -> None:
    with pytest.raises(SellerAusenteNoEstado):
        simular_preco_sku(_PortaFalsa(), {}, "F1", BASE)


def test_simula_o_sku_pedido() -> None:
    resultado = simular_preco_sku(_PortaFalsa((_registro(),)), {"id_seller": "1"}, "F1", BASE)
    assert resultado.resultado is ResultadoGuardrail.APROVADO


def test_sku_inexistente_nao_avaliavel() -> None:
    resultado = simular_preco_sku(_PortaFalsa((_registro(),)), {"id_seller": "1"}, "F9", BASE)
    assert resultado.resultado is ResultadoGuardrail.NAO_AVALIAVEL
    assert "F9" in resultado.motivo


def test_sku_com_1p_bloqueia() -> None:
    resultado = simular_preco_sku(
        _PortaFalsa((_registro(tem_1p=True),)), {"id_seller": "1"}, "F1", BASE
    )
    assert resultado.resultado is ResultadoGuardrail.BLOQUEADO
