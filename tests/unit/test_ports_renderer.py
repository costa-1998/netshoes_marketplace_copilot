"""Contrato da porta de renderização (task 3.1)."""

from __future__ import annotations

from kam_agent.ports.renderer_port import AcaoCard, CardViewModel, ItemAcaoCard, RendererPort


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


def test_acao_card_e_frozen() -> None:
    import pytest
    from pydantic import ValidationError

    card = AcaoCard(
        severidade="ALTA",
        cor_severidade="#dc6803",
        gargalo="Ruptura",
        acao="Repor",
        itens=(ItemAcaoCard(produto="Caneca (F1)", sku="F1", impacto_formatado="R$ 100,00"),),
    )
    with pytest.raises(ValidationError):
        card.acao = "Outra"  # type: ignore[misc]


def test_item_acao_card_e_frozen() -> None:
    import pytest
    from pydantic import ValidationError

    item = ItemAcaoCard(produto="Caneca (F1)", sku="F1", impacto_formatado="R$ 100,00")
    with pytest.raises(ValidationError):
        item.sku = "F2"  # type: ignore[misc]
