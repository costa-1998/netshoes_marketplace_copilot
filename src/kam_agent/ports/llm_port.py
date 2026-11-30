"""Porta de modelo de linguagem (design D1/D2).

O contrato separa **interpretação** (intenção e ferramenta) de **redação**
(texto consultivo). Nenhuma das duas recebe ou devolve ``id_seller``: o seller
vem sempre do estado da execução.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field


class InterpretacaoMensagem(BaseModel):
    """Saída estruturada da interpretação da mensagem do seller."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    intencao: str = Field(min_length=1)
    ferramenta: str = Field(min_length=1)
    justificativa: str = ""


class RedacaoResposta(BaseModel):
    """Saída estruturada da redação consultiva."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    texto: str = Field(min_length=1)


class ContextoRedacao(BaseModel):
    """Contexto auditado entregue ao modelo para redigir.

    Só o que a resposta precisa: identificação do seller, KPIs agregados e as
    recomendações já consolidadas. Registros diários brutos e ``id_seller``
    ficam de fora (design D9).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    nome_seller: str | None = None
    kpis: dict[str, float] = Field(default_factory=dict)
    recomendacoes: tuple[str, ...] = ()
    detalhe_preco: str | None = None


@runtime_checkable
class LLMPort(Protocol):
    """Contrato de interpretação e redação por modelo de linguagem."""

    def interpretar(self, mensagem: str) -> InterpretacaoMensagem: ...

    def redigir(self, contexto: ContextoRedacao) -> RedacaoResposta: ...
