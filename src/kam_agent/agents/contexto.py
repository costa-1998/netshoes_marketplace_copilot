"""DTOs do contexto auditado entregue ao modelo (change 012, design D9).

Estes modelos descrevem **o que o modelo enxerga**, não o framework que o
chama. Antes viviam junto da ``LLMPort``; com a migração para o Google ADK a
porta deixa de existir, mas o formato do contexto continua sendo o contrato
entre as ferramentas determinísticas e os agentes.
"""

from __future__ import annotations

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

    Só métrica transparente ao seller (design D3 da 014): margem, rentabilidade
    e a flag de estoque próprio saíram daqui. Enquanto o número estava no
    contexto, o modelo o repetia — instrução de prompt não é verificável,
    ausência de dado é.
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
    #: Participação do SKU na receita da janela (D4/014): ``0.145`` = 14,5%.
    participacao_receita: float | None = None
    participacao_receita_formatada: str | None = None
    #: Gargalo e impacto do diagnóstico já calculado para este SKU (D4 da 010).
    gargalo_principal: str | None = None
    impacto_estimado: float | None = None
    impacto_formatado: str | None = None


class ItemAcaoNoContexto(BaseModel):
    """Um SKU dentro de uma ação agrupada (change 015, design D3)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    produto: str
    sku: str
    impacto_estimado: float | None = None
    impacto_formatado: str | None = None


class AcaoNoContexto(BaseModel):
    """Uma ação do Top 3, com os SKUs que a compartilham (change 015).

    A redação recebe a ação pronta, e não a lista de recomendações soltas: é o
    que impede o modelo de repetir a mesma orientação uma vez por produto.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    acao: str
    gargalo: str
    quantidade: int
    itens: tuple[ItemAcaoNoContexto, ...] = ()
    impacto_combinado: float | None = None
    impacto_combinado_formatado: str | None = None


class AscensaoNoContexto(BaseModel):
    """Oportunidade de ascensão de Curva B (change 015, design D5).

    Sem impacto em reais de propósito: não existe fórmula para "quanto se ganha
    subindo de curva", e o modelo não pode inventar um valor que o domínio
    recusou a estimar.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    produto: str
    sku: str
    sinais: tuple[str, ...] = ()


class GargaloNoContexto(BaseModel):
    """Um gargalo do plano proativo, achatado para a redação (change 013).

    Carrega o produto, o impacto e a estratégia pré-computada: é o que a
    mensagem proativa resume e o que o aprofundamento entrega por inteiro.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    ordem: int
    gargalo: str
    produto: str | None = None
    sku: str | None = None
    severidade: str | None = None
    acao: str | None = None
    impacto_estimado: float | None = None
    impacto_formatado: str | None = None
    estrategia: tuple[str, ...] = ()


class ContextoRedacao(BaseModel):
    """Contexto auditado entregue ao modelo para redigir.

    Só o que a resposta precisa: identificação do seller, KPIs agregados, as
    recomendações já consolidadas, o catálogo dos SKUs mais relevantes, a
    intenção da pergunta e os turnos recentes. Registros diários brutos e
    ``id_seller`` ficam de fora (design D9).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    nome_seller: str | None = None
    #: Nome comercial da loja (change 013). Vazio quando a origem não o traz;
    #: o prompt recai em ``nome_seller``.
    nome_fantasia: str | None = None
    #: Indicadores transparentes da janela (D3/014): ``gmv``, ``unidades``,
    #: ``participacao_top3`` e ``variacao_navegacao``. Nenhuma métrica interna
    #: da plataforma entra aqui.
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
    #: Modo da redação (change 013): ``consultivo`` no turno reativo,
    #: ``proativo`` no contato que abre a conversa. O modelo local usa o modo
    #: para escolher o template, e o mesmo ``Workflow`` serve aos dois.
    modo: str = "consultivo"
    #: Gargalos do plano proativo, resumidos para a abertura.
    gargalos_proativos: tuple[GargaloNoContexto, ...] = ()
    #: O gargalo escolhido pelo seller, com a estratégia completa. Preenchido
    #: só no turno de aprofundamento.
    plano_gargalo: GargaloNoContexto | None = None
    #: Top 3 já agrupado por ação (change 015). Quando presente, a redação
    #: apresenta a ação uma vez, e não uma vez por SKU.
    acoes_agrupadas: tuple[AcaoNoContexto, ...] = ()
    #: Oportunidades de ascensão de Curva B (change 015). Crescimento, não
    #: gargalo — por isso campo próprio, e não mais uma entrada em
    #: ``recomendacoes``.
    ascensoes: tuple[AscensaoNoContexto, ...] = ()
    #: Ocasião comercial ativa no contato proativo (change 015).
    ocasiao_comercial: str | None = None
    #: Produtos do seller com aderência à ocasião, já identificados por
    #: ``Nome (SKU)`` (change 015). Só o que o cruzamento mediu: sem aderência,
    #: a lista é vazia e a abertura não anuncia a data.
    produtos_sazonais: tuple[str, ...] = ()


__all__ = [
    "AcaoNoContexto",
    "AscensaoNoContexto",
    "ContextoRedacao",
    "GargaloNoContexto",
    "InterpretacaoMensagem",
    "ItemAcaoNoContexto",
    "RedacaoResposta",
    "SkuNoContexto",
    "TurnoConversa",
]
