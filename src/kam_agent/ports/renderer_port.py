"""Porta de renderização do card de recomendações (design D4/D5)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field


class RecomendacaoCard(BaseModel):
    """Uma recomendação já formatada para exibição."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    severidade: str
    cor_severidade: str
    sku_filho: str
    gargalo: str
    acao: str
    impacto_formatado: str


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
    recomendacoes: tuple[RecomendacaoCard, ...] = Field(default_factory=tuple)


@runtime_checkable
class RendererPort(Protocol):
    """Contrato de geração do card PNG a partir do view model."""

    def renderizar(self, view_model: CardViewModel) -> bytes | None: ...
