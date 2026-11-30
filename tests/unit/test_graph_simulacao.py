"""Acionamento do simulador de preço pela intenção roteada (task 4.3b)."""

from __future__ import annotations

from datetime import date, timedelta

from kam_agent.agents.graph import no_especialista
from kam_agent.agents.state import EstadoAgente
from kam_agent.domain.models import PerformanceSKU
from kam_agent.ports.seller_data import DadosSeller

BASE = date(2026, 11, 27)


class _PortaFalsa:
    def __init__(self, registros: tuple[PerformanceSKU, ...] = ()) -> None:
        self._registros = registros

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        return DadosSeller(seller=None, registros=self._registros)

    def ler_seller(self, id_seller: str):
        return None


def _registro_preco(sku_filho: str, **extra: object) -> PerformanceSKU:
    """Registro com preço acima do vencedor e margem que sustenta a redução."""
    dados: dict[str, object] = {
        "data": BASE - timedelta(days=1),
        "id_seller": "10024",
        "sku_pai": f"P-{sku_filho}",
        "sku_filho": sku_filho,
        "categoria_curva": "B",
        "tem_1p": False,
        "cobertura": 10.0,
        "buybox_win_rate": 0.3,
        "preco_por": 100.0,
        "winner_avg_price": 90.0,
        "delta_preco": 10.0,
        "percentual_de_comissao": 0.2,
        "unidades_vendidas": 10.0,
        "margem": 300.0,
        "receita_faturada": 1000.0,
    }
    dados.update(extra)
    return PerformanceSKU(**dados)


def _estado(mensagem: str, especialista: str, ferramenta: str | None = None) -> EstadoAgente:
    return {
        "id_seller": "10024",
        "mensagem": mensagem,
        "correlation_id": "c1",
        "especialista": especialista,
        "ferramenta": ferramenta,
    }


def test_sku_mencionado_na_mensagem_e_simulado() -> None:
    registros = (_registro_preco("F1"), _registro_preco("F2"))
    estado = no_especialista(
        _estado("simule o preco do SKU F2", "preco"), _PortaFalsa(registros), BASE
    )
    assert estado["simulacao_preco"] is not None
    assert estado["simulacao_preco"].preco_projetado == 90.0


def test_sku_ausente_usa_o_de_maior_impacto_de_preco() -> None:
    # F1 tem receita maior: maior impacto de preço. Preços vencedores distintos
    # revelam qual SKU foi simulado.
    registros = (
        _registro_preco("F1", receita_faturada=5000.0, winner_avg_price=90.0, delta_preco=10.0),
        _registro_preco("F2", receita_faturada=100.0, winner_avg_price=80.0, delta_preco=20.0),
    )
    estado = no_especialista(
        _estado("meu preco esta acima do concorrente", "preco"), _PortaFalsa(registros), BASE
    )
    assert estado["simulacao_preco"] is not None
    assert estado["simulacao_preco"].preco_projetado == 90.0


def test_intencao_diferente_de_preco_nao_aciona_simulador() -> None:
    porta = _PortaFalsa((_registro_preco("F1"),))
    estado = no_especialista(_estado("quero ver meu diagnostico", "diagnostico"), porta, BASE)
    assert estado["simulacao_preco"] is None


def test_ferramenta_escolhida_pelo_llm_aciona_simulador() -> None:
    estado = no_especialista(
        _estado("e o preco?", "padrao", ferramenta="simular_preco_sku"),
        _PortaFalsa((_registro_preco("F1"),)),
        BASE,
    )
    assert estado["simulacao_preco"] is not None


def test_catalogo_sem_gargalo_de_preco_nao_simula() -> None:
    registro = _registro_preco("F1", preco_por=90.0, winner_avg_price=90.0, delta_preco=0.0)
    estado = no_especialista(_estado("preco", "preco"), _PortaFalsa((registro,)), BASE)
    assert estado["simulacao_preco"] is None


def test_detalhe_de_preco_entra_na_resposta() -> None:
    from kam_agent.agents.graph import executar

    estado = executar(
        _PortaFalsa((_registro_preco("F1"),)),
        "10024",
        "meu preco esta acima do concorrente",
        "c1",
        BASE,
    )
    assert "Não desça abaixo de" in (estado.get("resposta") or "")
