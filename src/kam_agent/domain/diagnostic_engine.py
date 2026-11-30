"""Motor de diagnóstico determinístico com impacto financeiro (design D3–D5).

Cada SKU filho consolidado vira um :class:`DiagnosticoSKU` com gargalo
primário, severidade, ação recomendada e impacto mensal estimado em R$/mês
(30 dias). O impacto é aritmética declarada sobre a janela — nunca um valor
constante por tipo de gargalo.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from kam_agent.domain.enums import (
    ResultadoGuardrail,
    Severidade,
    TipoGargalo,
    TipoRecomendacao,
)
from kam_agent.domain.guardrails import (
    COBERTURA_MINIMA_CURVA_A,
    QUEDA_FUNIL_ACENTUADA,
    TAXA_CANCELAMENTO_LIMITE,
    FunilNaoAvaliavel,
    avaliar_ruptura_curva_a,
    avaliar_trava_1p,
    calcular_queda_maxima_checkout,
    classificar_gargalo,
    guardrails_da_acao,
)
from kam_agent.domain.models import (
    PerformanceSKU,
    ResultadoGuardrailDetalhado,
    SkuFilhoConsolidado,
)

#: Fração do gap de Buy Box assumida como recuperável pela ação logística.
GANHO_RECUPERACAO_BUYBOX = 0.5
#: Fração da receita perdida no checkout assumida como recuperável pela ação.
TAXA_RECUPERACAO_ATRITO = 0.25
#: Dias por mês usados na mensalização.
DIAS_POR_MES = 30.0


@dataclass(frozen=True, slots=True)
class DiagnosticoSKU:
    """Diagnóstico acionável de um SKU filho consolidado."""

    sku_pai: str
    sku_filho: str | None
    gargalo: TipoGargalo
    severidade: Severidade
    acao_recomendada: TipoRecomendacao
    impacto_mensal_estimado: float | None
    motivo: str
    guardrails: tuple[ResultadoGuardrailDetalhado, ...] = ()

    @property
    def avaliado(self) -> bool:
        return self.gargalo is not TipoGargalo.NAO_AVALIAVEL


# --- Fórmulas de impacto (design D4) ---------------------------------------

_RECOMENDACAO_POR_GARGALO: dict[TipoGargalo, TipoRecomendacao] = {
    TipoGargalo.RUPTURA_CURVA_A: TipoRecomendacao.REPOSICAO_ESTOQUE,
    TipoGargalo.LOGISTICA_PRAZO_FRETE: TipoRecomendacao.AJUSTE_FRETE_PRAZO,
    TipoGargalo.PRECO_ACIMA_CONCORRENTE: TipoRecomendacao.REDUCAO_PRECO,
    TipoGargalo.CANCELAMENTO_ALTO: TipoRecomendacao.INVESTIGAR_CANCELAMENTO,
    TipoGargalo.ATRITO_CHECKOUT: TipoRecomendacao.AJUSTE_FUNIL,
}


def _receita_diaria_media(consolidado: SkuFilhoConsolidado) -> float | None:
    receita = consolidado.receita_faturada
    dias = consolidado.dias_na_janela
    if receita is None or dias <= 0:
        return None
    return receita / dias


def _impacto_ruptura(consolidado: SkuFilhoConsolidado) -> float | None:
    """Perda direta dos dias descobertos — sem mensalizar (D4)."""
    diaria = _receita_diaria_media(consolidado)
    if diaria is None or consolidado.cobertura is None:
        return None
    dias_descobertos = max(0.0, COBERTURA_MINIMA_CURVA_A - consolidado.cobertura)
    return diaria * dias_descobertos


def _impacto_logistica(consolidado: SkuFilhoConsolidado) -> float | None:
    diaria = _receita_diaria_media(consolidado)
    if diaria is None or consolidado.buybox_win_rate is None:
        return None
    gap = 1.0 - consolidado.buybox_win_rate
    return diaria * DIAS_POR_MES * gap * GANHO_RECUPERACAO_BUYBOX


def _impacto_cancelamento(consolidado: SkuFilhoConsolidado) -> float | None:
    diaria = _receita_diaria_media(consolidado)
    taxa = consolidado.taxa_cancelamento
    if diaria is None or taxa is None:
        return None
    return diaria * DIAS_POR_MES * (taxa - TAXA_CANCELAMENTO_LIMITE)


def _impacto_atrito(consolidado: SkuFilhoConsolidado) -> float | None:
    """Atrito de checkout: só transições pós-carrinho (design D4/D12)."""
    diaria = _receita_diaria_media(consolidado)
    if diaria is None:
        return None
    try:
        queda, _ = calcular_queda_maxima_checkout(PerformanceSKU.de_consolidado(consolidado))
    except FunilNaoAvaliavel:
        return None
    return diaria * DIAS_POR_MES * queda * TAXA_RECUPERACAO_ATRITO


def _impacto_preco(consolidado: SkuFilhoConsolidado) -> float | None:
    """Margem retida no preço vencedor, mensalizada (design D4)."""
    from kam_agent.domain.price_simulation import simular_reducao_para_vencedor

    simulacao = simular_reducao_para_vencedor(PerformanceSKU.de_consolidado(consolidado))
    if simulacao.resultado is not ResultadoGuardrail.APROVADO:
        return None
    if simulacao.margem_projetada is None or consolidado.dias_na_janela <= 0:
        return None
    return simulacao.margem_projetada * DIAS_POR_MES / consolidado.dias_na_janela


#: Fórmula de impacto por gargalo, em R$/mês.
FUNCOES_IMPACTO: dict[TipoGargalo, Callable[[SkuFilhoConsolidado], float | None]] = {
    TipoGargalo.RUPTURA_CURVA_A: _impacto_ruptura,
    TipoGargalo.LOGISTICA_PRAZO_FRETE: _impacto_logistica,
    TipoGargalo.PRECO_ACIMA_CONCORRENTE: _impacto_preco,
    TipoGargalo.CANCELAMENTO_ALTO: _impacto_cancelamento,
    TipoGargalo.ATRITO_CHECKOUT: _impacto_atrito,
}


# --- Severidade (design D5) ------------------------------------------------


def _severidade_ruptura(consolidado: SkuFilhoConsolidado) -> Severidade:
    cobertura = consolidado.cobertura
    if cobertura is None:
        return Severidade.NAO_AVALIAVEL
    if cobertura <= 1.0:
        return Severidade.CRITICA
    if cobertura <= 2.0:
        return Severidade.ALTA
    return Severidade.MEDIA


def _severidade_logistica(consolidado: SkuFilhoConsolidado) -> Severidade:
    win_rate = consolidado.buybox_win_rate
    if win_rate is None:
        return Severidade.NAO_AVALIAVEL
    if win_rate < 0.20:
        return Severidade.CRITICA
    if win_rate < 0.35:
        return Severidade.ALTA
    return Severidade.MEDIA


def _severidade_cancelamento(consolidado: SkuFilhoConsolidado) -> Severidade:
    taxa = consolidado.taxa_cancelamento
    if taxa is None:
        return Severidade.NAO_AVALIAVEL
    if taxa > 0.30:
        return Severidade.CRITICA
    if taxa > 0.20:
        return Severidade.ALTA
    return Severidade.MEDIA


def _severidade_atrito(consolidado: SkuFilhoConsolidado) -> Severidade:
    try:
        queda, _ = calcular_queda_maxima_checkout(PerformanceSKU.de_consolidado(consolidado))
    except FunilNaoAvaliavel:
        return Severidade.NAO_AVALIAVEL
    if queda >= 0.60:
        return Severidade.CRITICA
    if queda >= 0.45:
        return Severidade.ALTA
    if queda >= QUEDA_FUNIL_ACENTUADA:
        return Severidade.MEDIA
    return Severidade.BAIXA


def _severidade_preco(consolidado: SkuFilhoConsolidado) -> Severidade:
    delta = consolidado.delta_preco
    if delta is None:
        return Severidade.NAO_AVALIAVEL
    if delta >= 20.0:
        return Severidade.CRITICA
    if delta >= 10.0:
        return Severidade.ALTA
    return Severidade.MEDIA


_FUNCOES_SEVERIDADE: dict[TipoGargalo, Callable[[SkuFilhoConsolidado], Severidade]] = {
    TipoGargalo.RUPTURA_CURVA_A: _severidade_ruptura,
    TipoGargalo.LOGISTICA_PRAZO_FRETE: _severidade_logistica,
    TipoGargalo.PRECO_ACIMA_CONCORRENTE: _severidade_preco,
    TipoGargalo.CANCELAMENTO_ALTO: _severidade_cancelamento,
    TipoGargalo.ATRITO_CHECKOUT: _severidade_atrito,
}


# --- Ação recomendada ------------------------------------------------------


def _acao_permitida(registro: PerformanceSKU, gargalo: TipoGargalo) -> TipoRecomendacao:
    """Ação do gargalo, exceto redução de preço quando proibida (spec)."""
    acao = _RECOMENDACAO_POR_GARGALO.get(gargalo, TipoRecomendacao.NENHUMA)
    if acao is not TipoRecomendacao.REDUCAO_PRECO:
        return acao

    if registro.tem_1p:
        # 1P ativo: sinaliza, não disputa preço.
        return TipoRecomendacao.NENHUMA
    if avaliar_ruptura_curva_a(registro).resultado is ResultadoGuardrail.BLOQUEADO:
        return TipoRecomendacao.REPOSICAO_ESTOQUE
    return TipoRecomendacao.REDUCAO_PRECO


def _curva_a_sem_cobertura(consolidado: SkuFilhoConsolidado) -> bool:
    """True quando a curva é A mas a cobertura não foi medida."""
    curva = consolidado.categoria_curva
    return curva is not None and curva.upper() == "A" and consolidado.cobertura is None


def diagnosticar_sku(consolidado: SkuFilhoConsolidado) -> DiagnosticoSKU:
    """Produz o diagnóstico de um SKU consolidado."""
    registro = PerformanceSKU.de_consolidado(consolidado)

    if not consolidado.exige_sku_filho:
        return DiagnosticoSKU(
            sku_pai=consolidado.sku_pai,
            sku_filho=consolidado.sku_filho,
            gargalo=TipoGargalo.NAO_AVALIAVEL,
            severidade=Severidade.NAO_AVALIAVEL,
            acao_recomendada=TipoRecomendacao.NENHUMA,
            impacto_mensal_estimado=None,
            motivo="Registro de granularidade 'sku_pai': análise exige SKU filho.",
            guardrails=(avaliar_trava_1p(registro),),
        )

    # Curva A sem cobertura é indecidível: a proteção de ruptura não pode ser
    # descartada só porque o insumo falta, senão um SKU em risco receberia
    # diagnóstico logístico ou de preço com confiança que o dado não sustenta.
    if _curva_a_sem_cobertura(consolidado):
        return DiagnosticoSKU(
            sku_pai=consolidado.sku_pai,
            sku_filho=consolidado.sku_filho,
            gargalo=TipoGargalo.NAO_AVALIAVEL,
            severidade=Severidade.NAO_AVALIAVEL,
            acao_recomendada=TipoRecomendacao.NENHUMA,
            impacto_mensal_estimado=None,
            motivo="Cobertura de estoque ausente para SKU de Curva A.",
            guardrails=(avaliar_ruptura_curva_a(registro),),
        )

    gargalo = classificar_gargalo(registro)

    if gargalo is TipoGargalo.NENHUM:
        return DiagnosticoSKU(
            sku_pai=consolidado.sku_pai,
            sku_filho=consolidado.sku_filho,
            gargalo=TipoGargalo.NENHUM,
            severidade=Severidade.BAIXA,
            acao_recomendada=TipoRecomendacao.NENHUMA,
            impacto_mensal_estimado=0.0,
            motivo="Nenhum gargalo identificado no SKU filho.",
            guardrails=guardrails_da_acao(registro, TipoRecomendacao.NENHUMA),
        )

    if gargalo is TipoGargalo.NAO_AVALIAVEL:
        return DiagnosticoSKU(
            sku_pai=consolidado.sku_pai,
            sku_filho=consolidado.sku_filho,
            gargalo=TipoGargalo.NAO_AVALIAVEL,
            severidade=Severidade.NAO_AVALIAVEL,
            acao_recomendada=TipoRecomendacao.NENHUMA,
            impacto_mensal_estimado=None,
            motivo="Insumo obrigatório ausente para decidir o gargalo.",
            guardrails=(),
        )

    severidade = _FUNCOES_SEVERIDADE[gargalo](consolidado)
    acao = _acao_permitida(registro, gargalo)
    impacto = FUNCOES_IMPACTO[gargalo](consolidado)

    if severidade is Severidade.NAO_AVALIAVEL:
        return DiagnosticoSKU(
            sku_pai=consolidado.sku_pai,
            sku_filho=consolidado.sku_filho,
            gargalo=TipoGargalo.NAO_AVALIAVEL,
            severidade=Severidade.NAO_AVALIAVEL,
            acao_recomendada=TipoRecomendacao.NENHUMA,
            impacto_mensal_estimado=None,
            motivo=f"Insumo de severidade ausente para o gargalo '{gargalo.value}'.",
            guardrails=guardrails_da_acao(registro, acao),
        )

    motivo = (
        f"Gargalo '{gargalo.value}' com severidade {severidade.value} "
        f"no SKU {consolidado.sku_filho or consolidado.sku_pai}."
    )
    return DiagnosticoSKU(
        sku_pai=consolidado.sku_pai,
        sku_filho=consolidado.sku_filho,
        gargalo=gargalo,
        severidade=severidade,
        acao_recomendada=acao,
        impacto_mensal_estimado=impacto,
        motivo=motivo,
        guardrails=guardrails_da_acao(registro, acao),
    )


def diagnosticar_catalogo(
    consolidados: Iterable[SkuFilhoConsolidado],
) -> tuple[DiagnosticoSKU, ...]:
    """Diagnostica cada consolidado, com ordem determinística.

    Ordena por impacto decrescente (ausente por último), depois ``sku_pai`` e
    ``sku_filho`` — estável entre execuções.
    """
    diagnosticos = [diagnosticar_sku(c) for c in consolidados]
    return tuple(
        sorted(
            diagnosticos,
            key=lambda d: (
                -(d.impacto_mensal_estimado if d.impacto_mensal_estimado is not None else -1.0),
                d.sku_pai,
                d.sku_filho or "",
            ),
        )
    )
