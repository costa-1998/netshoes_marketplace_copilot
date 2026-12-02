"""Porta de renderização do card de recomendações (design D4/D5)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field


class ItemAcaoCard(BaseModel):
    """Um produto dentro de uma ação do card (change 015, design D3)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    produto: str
    sku: str
    impacto_formatado: str


class AcaoCard(BaseModel):
    """Uma ação do card, com todos os SKUs que a compartilham (change 015).

    Antes havia uma entrada por SKU, e três itens com o mesmo ajuste viravam
    três blocos idênticos no card. Agora a ação aparece uma vez, com os
    produtos listados e o impacto combinado.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    severidade: str
    cor_severidade: str
    acao: str
    gargalo: str
    itens: tuple[ItemAcaoCard, ...] = Field(default_factory=tuple)
    impacto_combinado_formatado: str | None = None


class CardViewModel(BaseModel):
    """View model achatado entregue ao template (design D5).

    Contém apenas strings já formatadas — o template não calcula nada.

    Os indicadores são transparentes ao seller (design D5 da 014): receita,
    unidades vendidas e participação do Top 3 na receita. Conversão e
    rentabilidade saíram — são réguas internas da plataforma, e o card é a
    vitrine que o seller encaminha.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    nome_seller: str
    reputacao: str | None = None
    gmv_formatado: str
    unidades_formatadas: str
    participacao_top3_formatada: str
    acoes: tuple[AcaoCard, ...] = Field(default_factory=tuple)


@runtime_checkable
class RendererPort(Protocol):
    """Contrato de geração do card PNG a partir do view model."""

    def renderizar(self, view_model: CardViewModel) -> bytes | None: ...
