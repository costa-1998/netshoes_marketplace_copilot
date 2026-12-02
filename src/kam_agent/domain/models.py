"""Contratos Pydantic v2 do domínio do copiloto KAM.

Registros declaram a própria granularidade (D1): um registro ``sku_filho``
exige ``sku_filho`` preenchido; um registro ``sku_pai`` o dispensa.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, model_validator

from kam_agent.domain.enums import (
    Granularidade,
    ResultadoGuardrail,
    TipoGargalo,
    TipoRecomendacao,
)


class _ModeloBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SellerMaster(_ModeloBase):
    """Cadastro do seller (``seller_master.csv``)."""

    id_seller: str
    nome_seller: str
    #: Nome comercial da loja, quando a origem o fornece (change 013). É
    #: opcional porque a tabela ``seller_master`` real não tem a coluna: sem o
    #: campo a exibição recai em ``nome_seller``, e a leitura não falha.
    nome_fantasia: str | None = None
    nota_reputacao: float | None = None
    contato_nome: str | None = None
    contato_telefone: str | None = None
    contato_email: str | None = None
    rentabilidade: float | None = None
    taxa_conversao: float | None = None
    percentual_de_comissao: float | None = None


class PerformanceSKU(_ModeloBase):
    """Registro diário de performance no grão de SKU filho.

    Métricas são ``Optional`` porque a origem pode não as fornecer; ausência
    nunca é convertida em zero silencioso (D3).
    """

    data: date
    id_seller: str
    sku_pai: str
    sku_filho: str | None = None
    granularidade: Granularidade = Granularidade.SKU_FILHO

    nome_produto: str | None = None
    categoria_do_produto: str | None = None
    categoria_curva: str | None = None

    vmd: float | None = None
    unidades_vendidas: float | None = None
    receita_captada: float | None = None
    receita_faturada: float | None = None
    percentual_de_comissao: float | None = None
    valor_de_comissao: float | None = None
    margem: float | None = None
    rentabilidade: float | None = None

    preco_de: float | None = None
    preco_por: float | None = None
    preco_1p: float | None = None
    delta_preco: float | None = None
    prazo_medio_envio: float | None = None
    delta_prazo: float | None = None
    custo_frete: float | None = None
    tem_1p: bool | None = None
    buybox_win_rate: float | None = None
    winner_avg_price: float | None = None
    winner_avg_prazo: float | None = None

    estoque: float | None = None
    cobertura: float | None = None

    sessoes: float | None = None
    cliques: float | None = None
    adicao_ao_carrinho: float | None = None
    adicao_de_informacoes_de_envio: float | None = None
    adicao_de_pagamento: float | None = None
    compras_faturadas: float | None = None
    cancelamentos: float | None = None
    taxa_conversao: float | None = None

    @model_validator(mode="after")
    def _validar_granularidade(self) -> PerformanceSKU:
        if self.granularidade is Granularidade.SKU_FILHO and not self.sku_filho:
            raise ValueError("granularidade='sku_filho' exige 'sku_filho' preenchido")
        return self

    @property
    def exige_sku_filho(self) -> bool:
        """True quando a análise pode operar no nível de SKU filho."""
        return self.granularidade is Granularidade.SKU_FILHO and bool(self.sku_filho)

    @classmethod
    def de_consolidado(cls, consolidado: SkuFilhoConsolidado) -> PerformanceSKU:
        """Sintetiza o registro que as regras de guardrail consomem (design D3).

        A ``data`` vem do último snapshot, e todo campo compartilhado é copiado
        1:1. A síntese existe para reutilizar as regras da 001 sem reescrevê-las.
        """
        return cls(
            data=consolidado.data_ultimo_snapshot,
            **{nome: getattr(consolidado, nome) for nome in CAMPOS_COMPARTILHADOS},
        )


class SkuFilhoConsolidado(_ModeloBase):
    """Janela histórica de um SKU consolidada em um único registro.

    Métricas de fluxo são somadas; métricas de estado vêm do último snapshot
    (design D2). ``data_ultimo_snapshot`` registra qual registro forneceu o
    estado e ``dias_na_janela`` quantas datas distintas entraram na soma.
    """

    id_seller: str
    sku_pai: str
    sku_filho: str | None = None
    granularidade: Granularidade = Granularidade.SKU_FILHO
    data_ultimo_snapshot: date
    dias_na_janela: int

    nome_produto: str | None = None
    categoria_do_produto: str | None = None
    categoria_curva: str | None = None

    # Métricas de estado — do último snapshot.
    vmd: float | None = None
    estoque: float | None = None
    cobertura: float | None = None
    preco_de: float | None = None
    preco_por: float | None = None
    preco_1p: float | None = None
    delta_preco: float | None = None
    prazo_medio_envio: float | None = None
    delta_prazo: float | None = None
    custo_frete: float | None = None
    tem_1p: bool | None = None
    buybox_win_rate: float | None = None
    winner_avg_price: float | None = None
    winner_avg_prazo: float | None = None

    # Métricas de fluxo — somadas na janela.
    unidades_vendidas: float | None = None
    receita_captada: float | None = None
    receita_faturada: float | None = None
    percentual_de_comissao: float | None = None
    valor_de_comissao: float | None = None
    margem: float | None = None
    sessoes: float | None = None
    cliques: float | None = None
    adicao_ao_carrinho: float | None = None
    adicao_de_informacoes_de_envio: float | None = None
    adicao_de_pagamento: float | None = None
    compras_faturadas: float | None = None
    cancelamentos: float | None = None

    # Taxas recalculadas sobre os totais da janela.
    taxa_conversao: float | None = None
    rentabilidade: float | None = None
    taxa_cancelamento: float | None = None

    @model_validator(mode="after")
    def _validar_granularidade(self) -> SkuFilhoConsolidado:
        if self.granularidade is Granularidade.SKU_FILHO and not self.sku_filho:
            raise ValueError("granularidade='sku_filho' exige 'sku_filho' preenchido")
        return self

    @property
    def exige_sku_filho(self) -> bool:
        return self.granularidade is Granularidade.SKU_FILHO and bool(self.sku_filho)


#: Campos do consolidado que o ``PerformanceSKU`` sintetizado recebe, 1:1.
CAMPOS_COMPARTILHADOS: tuple[str, ...] = tuple(
    nome for nome in SkuFilhoConsolidado.model_fields if nome in PerformanceSKU.model_fields
)


class ResultadoGuardrailDetalhado(_ModeloBase):
    """Resultado auditável de um guardrail: estado + identificador + motivo."""

    guardrail: str
    resultado: ResultadoGuardrail
    motivo: str

    @property
    def aprovado(self) -> bool:
        return self.resultado is ResultadoGuardrail.APROVADO


class Recomendacao(_ModeloBase):
    """Recomendação acionável, candidata ao Top 3.

    ``impacto_financeiro_estimado`` é opcional (change 015): o diagnóstico já
    devolve impacto ausente quando o insumo não foi medido, e converter essa
    ausência em ``0.0`` faria o card exibir ``R$ 0,00`` como se fosse uma
    estimativa — exatamente o defeito que a 014 corrigiu no motor.
    """

    tipo: TipoRecomendacao
    impacto_financeiro_estimado: float | None = None
    justificativa: str
    sku_pai: str
    sku_filho: str | None = None
    gargalo: TipoGargalo = TipoGargalo.NENHUM
    guardrails: tuple[ResultadoGuardrailDetalhado, ...] = Field(default_factory=tuple)

    @property
    def bloqueada(self) -> bool:
        """True se qualquer guardrail aplicável não aprovou a recomendação."""
        return any(g.resultado is not ResultadoGuardrail.APROVADO for g in self.guardrails)
