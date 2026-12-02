"""Contrato da porta de renderização (task 3.1)."""

from __future__ import annotations

from kam_agent.ports.renderer_port import CardViewModel, RecomendacaoCard, RendererPort


class _StubValido:
    def renderizar(self, view_model: CardViewModel) -> bytes | None:
        return b"png"


class _StubIncompleto:
    def nada(self) -> None:
        return None


def test_stub_completo_satisfaz_protocolo() -> None:
    assert isinstance(_StubValido(), RendererPort)


def test_stub_incompleto_nao_satisfaz_protocolo() -> None:
    assert not isinstance(_StubIncompleto(), RendererPort)


def test_view_model_rejeita_campo_extra() -> None:
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        CardViewModel(
            nome_seller="X",
            gmv_formatado="R$ 0,00",
            unidades_formatadas="—",
            participacao_top3_formatada="—",
            campo_extra=1,
        )


def test_recomendacao_card_e_frozen() -> None:
    import pytest
    from pydantic import ValidationError

    card = RecomendacaoCard(
        severidade="ALTA",
        cor_severidade="#dc6803",
        sku_filho="F1",
        gargalo="Ruptura",
        acao="Repor",
        impacto_formatado="R$ 100,00",
    )
    with pytest.raises(ValidationError):
        card.sku_filho = "F2"  # type: ignore[misc]
