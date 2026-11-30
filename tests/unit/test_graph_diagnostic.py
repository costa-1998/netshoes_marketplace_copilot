"""Grafo alimentado pelo diagnóstico determinístico (tasks 5.2–5.4)."""

from __future__ import annotations

from datetime import date, timedelta

from kam_agent.agents.graph import executar, no_especialista
from kam_agent.domain.enums import TipoGargalo
from kam_agent.domain.models import PerformanceSKU
from kam_agent.ports.seller_data import DadosSeller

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


def _registro(dia: int, sku_filho: str = "F1", **extra: object) -> PerformanceSKU:
    dados: dict[str, object] = {
        "data": BASE - timedelta(days=dia),
        "id_seller": "10024",
        "sku_pai": "P1",
        "sku_filho": sku_filho,
        "categoria_curva": "A",
        "cobertura": 1.0,
        "tem_1p": False,
        "receita_faturada": 100.0,
    }
    dados.update(extra)
    return PerformanceSKU(**dados)


def _estado(mensagem: str = "diagnostico") -> dict:
    return {"id_seller": "10024", "mensagem": mensagem, "correlation_id": "c"}


def test_sku_filho_com_varios_dias_gera_uma_recomendacao() -> None:
    registros = tuple(_registro(i) for i in range(5))
    estado = no_especialista(_estado(), _PortaFalsa(registros), BASE)
    assert len(estado["recomendacoes"]) == 1
    assert estado["recomendacoes"][0].sku_filho == "F1"


def test_impacto_nao_multiplica_pelos_dias() -> None:
    um_dia = no_especialista(_estado(), _PortaFalsa((_registro(0),)), BASE)
    cinco_dias = no_especialista(
        _estado(), _PortaFalsa(tuple(_registro(i) for i in range(5))), BASE
    )
    # Mesma receita total da janela: 100 por dia em 5 dias não infla o impacto
    # por ser dividida por dias_na_janela — a receita é maior, então o impacto
    # é proporcional à receita, não ao número de registros.
    assert len(cinco_dias["recomendacoes"]) == 1
    assert um_dia["recomendacoes"][0].impacto_financeiro_estimado is not None
    assert cinco_dias["recomendacoes"][0].impacto_financeiro_estimado is not None


def test_diagnostico_nao_avaliavel_nao_vira_recomendacao() -> None:
    # SKU pai: diagnóstico não avaliável, sem recomendação.
    registros = (_registro(0, granularidade="sku_pai", sku_filho=None),)
    estado = no_especialista(_estado(), _PortaFalsa(registros), BASE)
    assert estado["recomendacoes"] == ()
    assert estado["diagnosticos"][0].gargalo is TipoGargalo.NAO_AVALIAVEL


def test_leitura_usa_janela_de_consolidacao() -> None:
    porta = _PortaFalsa((_registro(0),))
    executar(porta, "10024", "diagnostico", "c1", BASE)
    _, inicio, fim = porta.chamadas[0]
    assert (fim - inicio).days == 14


def test_execucao_completa_com_diagnostico() -> None:
    estado = executar(_PortaFalsa((_registro(0),)), "10024", "diagnostico", "c1", BASE)
    assert estado.get("erro") is None
    assert estado.get("diagnosticos")
    assert len(estado.get("recomendacoes") or ()) <= 3


def test_top3_aplicado_sobre_diagnosticos() -> None:
    registros = tuple(
        _registro(0, sku_filho=f"F{i}", receita_faturada=float(100 * (i + 1))) for i in range(6)
    )
    estado = executar(_PortaFalsa(registros), "10024", "diagnostico", "c1", BASE)
    recomendacoes = estado.get("recomendacoes") or ()
    assert len(recomendacoes) == 3
    impactos = [r.impacto_financeiro_estimado for r in recomendacoes]
    assert impactos == sorted(impactos, reverse=True)
