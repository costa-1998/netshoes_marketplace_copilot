"""Renderizadores do card (task 3.4)."""

from __future__ import annotations

import pytest

from kam_agent.adapters.card_renderer import (
    JinjaCardRenderer,
    MockRenderer,
    PlaywrightCardRenderer,
    chromium_disponivel,
)
from kam_agent.ports.renderer_port import AcaoCard, CardViewModel, ItemAcaoCard


def _view_model() -> CardViewModel:
    return CardViewModel(
        nome_seller="Mary Jane Calçados",
        reputacao="4.8",
        gmv_formatado="R$ 12.345,67",
        unidades_formatadas="1.204",
        participacao_top3_formatada="32,00%",
        acoes=(
            AcaoCard(
                severidade="CRITICA",
                cor_severidade="#d92d20",
                acao="Repor estoque",
                gargalo="Ruptura de estoque (Curva A)",
                itens=(
                    ItemAcaoCard(
                        produto="Caneca Térmica (F1)",
                        sku="F1",
                        impacto_formatado="R$ 1.000,00",
                    ),
                ),
                impacto_combinado_formatado="R$ 1.000,00",
            ),
        ),
    )


def test_jinja_renderer_devolve_html_utf8() -> None:
    saida = JinjaCardRenderer().renderizar(_view_model())
    assert saida is not None
    assert b"Mary Jane" in saida


def test_mock_renderer_devolve_none() -> None:
    assert MockRenderer().renderizar(_view_model()) is None


@pytest.mark.skipif(not chromium_disponivel(), reason="Chromium do Playwright indisponível")
def test_playwright_renderer_gera_png() -> None:
    png = PlaywrightCardRenderer().renderizar(_view_model())
    assert png is not None
    assert png.startswith(b"\x89PNG\r\n\x1a\n")


def test_playwright_renderer_nao_levanta_quando_falha(monkeypatch: pytest.MonkeyPatch) -> None:
    def _falha(*args: object, **kwargs: object):
        raise RuntimeError("sem navegador")

    monkeypatch.setattr("kam_agent.adapters.card_renderer.renderizar_html", _falha)
    assert PlaywrightCardRenderer().renderizar(_view_model()) is None


@pytest.mark.skipif(not chromium_disponivel(), reason="Chromium do Playwright indisponível")
def test_png_nao_tem_faixa_vazia_no_rodape() -> None:
    """O PNG deve ter a altura do conteúdo, não do viewport (faixa vazia)."""
    import struct

    png = PlaywrightCardRenderer().renderizar(_view_model())
    assert png is not None

    # Cabeçalho IHDR: 8 bytes de assinatura + 4 de tamanho + 4 de tipo,
    # depois largura e altura (big-endian, 4 bytes cada).
    largura, altura = struct.unpack(">II", png[16:24])
    assert largura == 600 * 2  # device_scale_factor=2
    # Card com 1 recomendação fica bem abaixo dos 900px do viewport antigo.
    assert altura < 900 * 2
