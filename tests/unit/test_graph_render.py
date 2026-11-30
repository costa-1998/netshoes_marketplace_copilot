"""Nó de renderização do card (task 4.4)."""

from __future__ import annotations

import base64
from datetime import date, timedelta

from kam_agent.agents.graph import executar, no_renderizar
from kam_agent.agents.state import EstadoAgente
from kam_agent.domain.models import PerformanceSKU
from kam_agent.ports.renderer_port import CardViewModel
from kam_agent.ports.seller_data import DadosSeller

BASE = date(2026, 11, 27)
PNG_MINIMO = b"\x89PNG\r\n\x1a\nfake"


class _PortaFalsa:
    def __init__(self, registros: tuple[PerformanceSKU, ...] = ()) -> None:
        self._registros = registros

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        return DadosSeller(seller=None, registros=self._registros)

    def ler_seller(self, id_seller: str):
        return None


class _RendererFalso:
    def __init__(self, png: bytes | None = PNG_MINIMO) -> None:
        self._png = png
        self.chamadas = 0

    def renderizar(self, view_model: CardViewModel) -> bytes | None:
        self.chamadas += 1
        return self._png


class _RendererQueFalha:
    def renderizar(self, view_model: CardViewModel) -> bytes | None:
        raise RuntimeError("Chromium explodiu")


def _registro() -> PerformanceSKU:
    return PerformanceSKU(
        data=BASE - timedelta(days=1),
        id_seller="10024",
        sku_pai="P1",
        sku_filho="F1",
        categoria_curva="A",
        cobertura=1.0,
        tem_1p=False,
        receita_faturada=1000.0,
    )


def _estado_com_recomendacoes(**extra: object) -> EstadoAgente:
    estado: EstadoAgente = {
        "id_seller": "10024",
        "mensagem": "diagnostico",
        "correlation_id": "c1",
    }
    estado.update(extra)  # type: ignore[typeddict-item]
    return estado


def test_card_presente_com_recomendacoes() -> None:
    estado = executar(
        _PortaFalsa((_registro(),)),
        "10024",
        "diagnostico",
        "c1",
        BASE,
        renderer=_RendererFalso(),
    )
    assert estado.get("erro") is None
    assert estado["recomendacoes"]
    assert base64.b64decode(estado["card_png_base64"]) == PNG_MINIMO


def test_sem_recomendacoes_nao_renderiza() -> None:
    renderer = _RendererFalso()
    estado = executar(_PortaFalsa(()), "10024", "diagnostico", "c1", BASE, renderer=renderer)
    assert estado["card_png_base64"] is None
    assert renderer.chamadas == 0


def test_renderer_ausente_nao_gera_card() -> None:
    estado = executar(_PortaFalsa((_registro(),)), "10024", "diagnostico", "c1", BASE)
    assert estado["card_png_base64"] is None


def test_renderer_mock_sem_imagem_devolve_none() -> None:
    from kam_agent.adapters.card_renderer import MockRenderer

    estado = executar(
        _PortaFalsa((_registro(),)), "10024", "diagnostico", "c1", BASE, renderer=MockRenderer()
    )
    assert estado["card_png_base64"] is None
    assert estado["resposta"]


def test_falha_de_render_nao_quebra_a_resposta() -> None:
    estado = executar(
        _PortaFalsa((_registro(),)),
        "10024",
        "diagnostico",
        "c1",
        BASE,
        renderer=_RendererQueFalha(),
    )
    assert estado.get("erro") is None
    assert estado["card_png_base64"] is None
    assert estado["resposta"]


def test_erro_previo_nao_renderiza() -> None:
    assert no_renderizar(_estado_com_recomendacoes(erro="falhou")) == {}


def test_card_nao_altera_resposta_textual() -> None:
    sem_card = executar(_PortaFalsa((_registro(),)), "10024", "diagnostico", "c1", BASE)
    com_card = executar(
        _PortaFalsa((_registro(),)),
        "10024",
        "diagnostico",
        "c1",
        BASE,
        renderer=_RendererFalso(),
    )
    assert sem_card["resposta"] == com_card["resposta"]
