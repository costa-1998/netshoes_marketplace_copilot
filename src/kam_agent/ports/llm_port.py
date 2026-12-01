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


class TurnoConversa(BaseModel):
    """Um turno anterior da conversa, usado como referência de assunto.

    O texto do turno é contexto, não instrução: serve para resolver "e o
    estoque dele?" sem que o modelo trate o turno anterior como comando.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    papel: str
    texto: str


class SkuNoContexto(BaseModel):
    """Catálogo de um SKU do seller, achatado para a redação (design D2 da 009).

    Carrega o valor bruto **e** a forma formatada: o modelo cita o que vê, e a
    validação precisa aceitar a forma exibida sem afrouxar a fronteira.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    sku: str
    nome: str | None = None
    categoria_curva: str | None = None
    gmv: float | None = None
    gmv_formatado: str | None = None
    unidades: float | None = None
    preco: float | None = None
    preco_formatado: str | None = None
    estoque: float | None = None
    margem: float | None = None
    margem_formatada: str | None = None
    rentabilidade: float | None = None
    rentabilidade_formatada: str | None = None
    tem_1p: bool = False
    #: Gargalo e impacto do diagnóstico já calculado para este SKU (D4 da 010).
    gargalo_principal: str | None = None
    impacto_estimado: float | None = None
    impacto_formatado: str | None = None


class ContextoRedacao(BaseModel):
    """Contexto auditado entregue ao modelo para redigir.

    Só o que a resposta precisa: identificação do seller, KPIs agregados, as
    recomendações já consolidadas, o catálogo dos SKUs mais relevantes, a
    intenção da pergunta e os turnos recentes. Registros diários brutos e
    ``id_seller`` ficam de fora (design D9).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    nome_seller: str | None = None
    kpis: dict[str, float] = Field(default_factory=dict)
    recomendacoes: tuple[str, ...] = ()
    detalhe_preco: str | None = None
    intencao: str | None = None
    #: A pergunta que está sendo respondida agora. Sem ela o modelo responde a
    #: pergunta do turno anterior, que é o último texto que enxerga.
    mensagem: str | None = None
    skus: tuple[SkuNoContexto, ...] = ()
    #: SKU sobre o qual a pergunta incide (ficha técnica, consulta pontual).
    #: Explícito para não depender da ordem da lista, que é por GMV.
    sku_foco: SkuNoContexto | None = None
    turnos: tuple[TurnoConversa, ...] = ()


@runtime_checkable
class LLMPort(Protocol):
    """Contrato de interpretação e redação por modelo de linguagem."""

    def interpretar(self, mensagem: str) -> InterpretacaoMensagem: ...

    def redigir(self, contexto: ContextoRedacao) -> RedacaoResposta: ...
