"""Regras de guardrail como funções puras.

Cada regra devolve :class:`ResultadoGuardrailDetalhado` com um de três
estados — ``APROVADO``, ``BLOQUEADO`` ou ``NAO_AVALIAVEL`` (D2). Ausência de
dado nunca vira aprovação silenciosa.
"""

from __future__ import annotations

from collections.abc import Sequence

from kam_agent.domain.enums import (
    EtapaFunil,
    ResultadoGuardrail,
    TipoGargalo,
    TipoRecomendacao,
)
from kam_agent.domain.models import PerformanceSKU, ResultadoGuardrailDetalhado

#: Piso de rentabilidade exigido pela constituição (guardrail #6).
PISO_RENTABILIDADE = 0.05
#: Cobertura mínima de estoque, em dias, para Curva A.
COBERTURA_MINIMA_CURVA_A = 3.0
#: Taxa de vitória de Buy Box abaixo da qual há perda de Buy Box.
BUYBOX_WIN_RATE_MINIMO = 0.50
#: Razão de cancelamento acima da qual há alerta operacional.
TAXA_CANCELAMENTO_LIMITE = 0.15
#: Queda relativa entre etapas do funil considerada acentuada.
QUEDA_FUNIL_ACENTUADA = 0.30


class FunilNaoAvaliavel(ValueError):
    """O funil não tem etapas suficientes para calcular a queda."""


def medido(valor: float | None, *, minimo: float = 0.0) -> bool:
    """True quando ``valor`` é uma medição válida (design D1 da 014).

    Nem todo zero é ausência: em **contagem** (estoque, cancelamentos, etapas do
    funil) e em **diferença** (``delta_preco``, ``delta_prazo``, margem da
    janela) zero é informação — "não vendeu", "preço igual ao vencedor".

    Já em **preço**, **duração** (prazo, cobertura) e **receita** zero não é
    medição: é campo que a origem não preencheu. Comparar preço com zero, ou
    acusar ruptura a partir de cobertura zero, é inventar gargalo — e o
    copiloto é auditado.

    A distinção fica com quem chama, escolhendo ``minimo``: o padrão exige
    valor positivo, que é o caso de preço, duração e receita.
    """
    return valor is not None and valor > minimo


def valor_medido(valor: float | None, *, minimo: float = 0.0) -> float | None:
    """O valor quando medido, senão ``None`` — para uso direto em cálculo."""
    return valor if medido(valor, minimo=minimo) else None


def _resultado(
    guardrail: str, resultado: ResultadoGuardrail, motivo: str
) -> ResultadoGuardrailDetalhado:
    return ResultadoGuardrailDetalhado(guardrail=guardrail, resultado=resultado, motivo=motivo)


def avaliar_granularidade(registro: PerformanceSKU) -> ResultadoGuardrailDetalhado:
    """Regra base: análise exige SKU filho (guardrail #1)."""
    if registro.exige_sku_filho:
        return _resultado(
            "granularidade",
            ResultadoGuardrail.APROVADO,
            f"Registro no grão de SKU filho '{registro.sku_filho}'.",
        )
    return _resultado(
        "granularidade",
        ResultadoGuardrail.NAO_AVALIAVEL,
        f"Registro do SKU pai '{registro.sku_pai}' não possui SKU filho.",
    )


def avaliar_trava_1p(registro: PerformanceSKU) -> ResultadoGuardrailDetalhado:
    """Trava anti-canibalização 1P (guardrail #2)."""
    if registro.tem_1p is None:
        return _resultado(
            "trava_1p",
            ResultadoGuardrail.NAO_AVALIAVEL,
            "Indicador de 1P ativo ausente.",
        )
    if not registro.tem_1p:
        return _resultado("trava_1p", ResultadoGuardrail.APROVADO, "Sem 1P ativo no SKU filho.")
    if registro.preco_por is None or registro.winner_avg_price is None:
        return _resultado(
            "trava_1p",
            ResultadoGuardrail.BLOQUEADO,
            "1P ativo: disputa de Buy Box por preço proibida (preço de referência ausente).",
        )
    if registro.preco_por > registro.winner_avg_price:
        return _resultado(
            "trava_1p",
            ResultadoGuardrail.BLOQUEADO,
            f"1P ativo com preço {registro.preco_por} acima do vencedor "
            f"{registro.winner_avg_price}: redução de preço e campanha proibidas.",
        )
    return _resultado(
        "trava_1p",
        ResultadoGuardrail.APROVADO,
        "1P ativo, mas sem disputa de preço contra o próprio marketplace.",
    )


def avaliar_buybox_preco_vs_logistica(
    registro: PerformanceSKU,
) -> ResultadoGuardrailDetalhado:
    """Priorização preço vs. logística na Buy Box (guardrail #3).

    Preço praticado e preço vencedor precisam ser **medições** (design D1 da
    014): comparar com zero inventaria "preço acima do vencedor" a partir de
    campo não preenchido.

    O desvio de prazo também: sem ele, a regra não pode afirmar que o gargalo é
    logístico. Antes, ``delta_prazo or 0.0`` transformava ausência em "sem
    desvio" e a regra respondia com confiança que o dado não sustentava.
    """
    if registro.buybox_win_rate is None:
        return _resultado(
            "buybox_preco_vs_logistica",
            ResultadoGuardrail.NAO_AVALIAVEL,
            "Taxa de vitória de Buy Box ausente.",
        )
    # Preço presente mas não positivo é campo não preenchido: comparar com zero
    # inventaria "preço acima do vencedor". Preço ausente não invalida por si
    # só — há origem que entrega apenas o desvio, e ele é medido abaixo.
    if registro.preco_por is not None and not medido(registro.preco_por):
        return _resultado(
            "buybox_preco_vs_logistica",
            ResultadoGuardrail.NAO_AVALIAVEL,
            "Preço praticado não medido.",
        )
    if registro.winner_avg_price is not None and not medido(registro.winner_avg_price):
        return _resultado(
            "buybox_preco_vs_logistica",
            ResultadoGuardrail.NAO_AVALIAVEL,
            "Preço de referência vencedor não medido.",
        )
    if registro.delta_preco is None:
        return _resultado(
            "buybox_preco_vs_logistica",
            ResultadoGuardrail.NAO_AVALIAVEL,
            "Desvio de preço ausente.",
        )
    if registro.delta_preco > 0:
        return _resultado(
            "buybox_preco_vs_logistica",
            ResultadoGuardrail.APROVADO,
            f"Preço {registro.delta_preco:.2f} acima do vencedor: redução permitida.",
        )
    if registro.buybox_win_rate < BUYBOX_WIN_RATE_MINIMO:
        # ``delta_prazo`` é diferença: zero é medição ("prazo igual"), ``None``
        # é ausência — e ausência não vira "sem desvio".
        if registro.delta_prazo is None:
            return _resultado(
                "buybox_preco_vs_logistica",
                ResultadoGuardrail.NAO_AVALIAVEL,
                "Desvio de prazo ausente com preço competitivo: não é possível "
                "atribuir o gargalo à logística.",
            )
        if registro.delta_prazo > 0:
            return _resultado(
                "buybox_preco_vs_logistica",
                ResultadoGuardrail.BLOQUEADO,
                "Preço competitivo com Buy Box < 50% e prazo acima do vencedor: "
                "gargalo logístico, redução de preço proibida.",
            )
        return _resultado(
            "buybox_preco_vs_logistica",
            ResultadoGuardrail.BLOQUEADO,
            "Preço competitivo com Buy Box < 50%: redução de preço não resolveria.",
        )
    return _resultado(
        "buybox_preco_vs_logistica",
        ResultadoGuardrail.APROVADO,
        "Buy Box saudável para o preço praticado.",
    )


def avaliar_ruptura_curva_a(registro: PerformanceSKU) -> ResultadoGuardrailDetalhado:
    """Proteção contra ruptura em Curva A (guardrail #4)."""
    if registro.categoria_curva is None:
        return _resultado(
            "ruptura_curva_a",
            ResultadoGuardrail.NAO_AVALIAVEL,
            "Curva do SKU ausente.",
        )
    if registro.categoria_curva.upper() != "A":
        return _resultado(
            "ruptura_curva_a",
            ResultadoGuardrail.APROVADO,
            f"SKU de Curva {registro.categoria_curva.upper()}: regra não se aplica.",
        )
    # Cobertura é duração: zero não é "ruptura iminente medida", é campo não
    # preenchido. Acusar ruptura a partir dele inventaria o gargalo (D1/014).
    if not medido(registro.cobertura):
        return _resultado(
            "ruptura_curva_a",
            ResultadoGuardrail.NAO_AVALIAVEL,
            "Cobertura de estoque ausente para SKU de Curva A.",
        )
    if registro.cobertura <= COBERTURA_MINIMA_CURVA_A:
        return _resultado(
            "ruptura_curva_a",
            ResultadoGuardrail.BLOQUEADO,
            f"Curva A com cobertura de {registro.cobertura:.1f} dias: "
            "redução de preço bloqueada, reposição priorizada.",
        )
    return _resultado(
        "ruptura_curva_a",
        ResultadoGuardrail.APROVADO,
        f"Curva A com cobertura de {registro.cobertura:.1f} dias.",
    )


#: Transições do funil que caracterizam atrito de **checkout**.
#:
#: ``cliques -> adicao_ao_carrinho`` fica de fora: é abandono natural de
#: navegação na PDP, não atrito de checkout (constituição, guardrail #5, que
#: nomeia apenas carrinho -> envio -> pagamento).
_ETAPAS_CHECKOUT: tuple[tuple[EtapaFunil, str], ...] = (
    (EtapaFunil.CARRINHO, "adicao_ao_carrinho"),
    (EtapaFunil.ENVIO, "adicao_de_informacoes_de_envio"),
    (EtapaFunil.PAGAMENTO, "adicao_de_pagamento"),
)


def _valor_etapa(registro: PerformanceSKU, campo: str) -> float | None:
    valor = getattr(registro, campo, None)
    return float(valor) if valor is not None else None


def calcular_queda_maxima_checkout(registro: PerformanceSKU) -> tuple[float, str | None]:
    """Maior queda relativa nas transições de checkout (design D11).

    Considera apenas ``carrinho -> envio`` e ``envio -> pagamento``. A queda
    ``cliques -> carrinho`` é abandono natural de navegação na PDP e não é
    atrito de checkout (constituição, guardrail #5).

    Devolve ``(queda, etapa)``, onde ``etapa`` é o nome do campo de destino da
    transição de maior queda, ou ``None`` quando nenhuma transição decresce.

    Levanta :class:`FunilNaoAvaliavel` quando uma etapa necessária está ausente
    ou a etapa anterior não tem volume — o chamador decide como degradar.
    """
    queda_maxima = 0.0
    etapa_queda: str | None = None

    for (_, campo_anterior), (etapa_atual, campo_atual) in zip(
        _ETAPAS_CHECKOUT, _ETAPAS_CHECKOUT[1:], strict=False
    ):
        anterior = _valor_etapa(registro, campo_anterior)
        atual = _valor_etapa(registro, campo_atual)
        if anterior is None or atual is None:
            raise FunilNaoAvaliavel(f"Etapa '{campo_anterior}' ou '{campo_atual}' ausente.")
        if anterior <= 0:
            raise FunilNaoAvaliavel(f"Etapa '{campo_anterior}' sem volume para calcular conversão.")
        # Etapa de destino negativa não é contagem: é dado corrompido, e a
        # queda calculada sobre ela seria maior que 100% por artefato.
        if atual < 0:
            raise FunilNaoAvaliavel(f"Etapa '{campo_atual}' com volume negativo.")
        # Destino zero é queda total — a maior possível. As transições seguintes
        # não têm denominador (a etapa anterior zerou), então a medição para
        # aqui: nada à frente superaria 100% de queda.
        if atual == 0:
            return 1.0, etapa_atual.value
        queda = (anterior - atual) / anterior
        if queda > queda_maxima:
            queda_maxima = queda
            etapa_queda = etapa_atual.value

    return queda_maxima, etapa_queda


def diagnosticar_funil(registro: PerformanceSKU) -> ResultadoGuardrailDetalhado:
    """Abandono de checkout entre etapas consecutivas (guardrail #5).

    ``sessoes`` e ``cliques`` ficam fora da comparação: a constituição só exige
    a cadeia carrinho -> envio -> pagamento, e o passo cliques -> carrinho é
    abandono de PDP, não atrito de checkout.
    """
    try:
        queda_maxima, etapa_queda = calcular_queda_maxima_checkout(registro)
    except FunilNaoAvaliavel as exc:
        return _resultado("funil", ResultadoGuardrail.NAO_AVALIAVEL, str(exc))

    if etapa_queda is not None and queda_maxima >= QUEDA_FUNIL_ACENTUADA:
        return _resultado(
            "funil",
            ResultadoGuardrail.BLOQUEADO,
            f"Queda de {queda_maxima:.0%} em '{etapa_queda}': atrito de checkout.",
        )
    return _resultado(
        "funil",
        ResultadoGuardrail.APROVADO,
        f"Maior queda entre etapas: {queda_maxima:.0%}.",
    )


def diagnosticar_cancelamento(registro: PerformanceSKU) -> ResultadoGuardrailDetalhado:
    """Cancelamentos sobre compras faturadas (guardrail #5)."""
    faturadas = registro.compras_faturadas
    cancelamentos = registro.cancelamentos
    if faturadas is None or cancelamentos is None:
        return _resultado(
            "cancelamento",
            ResultadoGuardrail.NAO_AVALIAVEL,
            "Compras faturadas ou cancelamentos ausentes.",
        )
    if faturadas <= 0:
        return _resultado(
            "cancelamento",
            ResultadoGuardrail.NAO_AVALIAVEL,
            "Sem compras faturadas para calcular a taxa de cancelamento.",
        )
    taxa = cancelamentos / faturadas
    if taxa > TAXA_CANCELAMENTO_LIMITE:
        return _resultado(
            "cancelamento",
            ResultadoGuardrail.BLOQUEADO,
            f"Cancelamentos em {taxa:.1%} das compras: alerta operacional.",
        )
    return _resultado(
        "cancelamento",
        ResultadoGuardrail.APROVADO,
        f"Cancelamentos em {taxa:.1%} das compras.",
    )


def classificar_gargalo(registro: PerformanceSKU) -> TipoGargalo:
    """Gargalo dominante do registro, na ordem de prioridade da constituição.

    A presença de 1P **não** suprime o gargalo real e **não** é gargalo (design
    D2 da 014): ela é trava da ação de preço, resolvida em
    :func:`avaliar_trava_1p` e em :func:`guardrails_da_acao`. Classificá-la
    como gargalo tinha três efeitos ruins — vazava a operação interna ao seller,
    não tinha fórmula de impacto (``KeyError`` no motor de diagnóstico) e
    contrariava a spec, que a descreve como trava, não como diagnóstico.

    Gargalo só é apontado a partir de insumo medido (D1/014): a Buy Box decide
    com preço, referência e desvio de prazo medidos, e o preço acima do
    vencedor é lido do próprio preço praticado — não de ``delta_preco or 0``.
    """
    if not registro.exige_sku_filho:
        return TipoGargalo.NAO_AVALIAVEL

    if avaliar_ruptura_curva_a(registro).resultado is ResultadoGuardrail.BLOQUEADO:
        return TipoGargalo.RUPTURA_CURVA_A

    buybox = avaliar_buybox_preco_vs_logistica(registro)
    if buybox.resultado is ResultadoGuardrail.BLOQUEADO:
        return TipoGargalo.LOGISTICA_PRAZO_FRETE
    if buybox.resultado is ResultadoGuardrail.APROVADO and preco_acima_do_vencedor(registro):
        return TipoGargalo.PRECO_ACIMA_CONCORRENTE

    if diagnosticar_cancelamento(registro).resultado is ResultadoGuardrail.BLOQUEADO:
        return TipoGargalo.CANCELAMENTO_ALTO

    if diagnosticar_funil(registro).resultado is ResultadoGuardrail.BLOQUEADO:
        return TipoGargalo.ATRITO_CHECKOUT

    return TipoGargalo.NENHUM


def preco_acima_do_vencedor(registro: PerformanceSKU) -> bool:
    """True quando o preço praticado supera o vencedor (D1/014).

    Prefere os dois preços medidos, porque a unidade é inequívoca: ``delta_preco``
    é diferença em reais na fixture e percentual na view. Quando um dos preços
    não veio, recai no desvio — que é diferença, e o sinal vale nas duas
    unidades —, mas nunca quando o desvio é ausente.
    """
    praticado = valor_medido(registro.preco_por)
    vencedor = valor_medido(registro.winner_avg_price)
    if praticado is not None and vencedor is not None:
        return praticado > vencedor
    return registro.delta_preco is not None and registro.delta_preco > 0


def delta_percentual(praticado: float | None, referencia: float | None) -> float | None:
    """Diferença relativa frente à referência, em fração (D4/014).

    ``(praticado - referencia) / referencia`` — ``0.085`` significa 8,5% acima
    do vencedor. Devolve ``None`` quando qualquer um dos dois não é medição:
    percentual calculado sobre campo não preenchido seria pior que percentual
    nenhum. Referência igual ao praticado devolve ``0.0``, e não ``None``: a
    igualdade é informação.
    """
    praticado_medido = valor_medido(praticado)
    referencia_medida = valor_medido(referencia)
    if praticado_medido is None or referencia_medida is None:
        return None
    return (praticado_medido - referencia_medida) / referencia_medida


def avaliar_todos(registro: PerformanceSKU) -> tuple[ResultadoGuardrailDetalhado, ...]:
    """Avalia todos os guardrails aplicáveis a um registro."""
    return (
        avaliar_granularidade(registro),
        avaliar_trava_1p(registro),
        avaliar_buybox_preco_vs_logistica(registro),
        avaliar_ruptura_curva_a(registro),
        diagnosticar_funil(registro),
        diagnosticar_cancelamento(registro),
    )


def guardrails_da_acao(
    registro: PerformanceSKU, tipo: TipoRecomendacao
) -> tuple[ResultadoGuardrailDetalhado, ...]:
    """Guardrails que governam uma ação específica.

    Um bloqueio de redução de preço não pode impedir uma reposição de estoque:
    só as regras pertinentes ao tipo de recomendação entram na decisão. Uma
    ação que *resolve* um gargalo não é bloqueada por ele — só o que a ação
    pode agravar ou o que a proíbe entram na conta.
    """
    granularidade = avaliar_granularidade(registro)

    if tipo is TipoRecomendacao.REDUCAO_PRECO:
        return (
            granularidade,
            avaliar_trava_1p(registro),
            avaliar_buybox_preco_vs_logistica(registro),
            avaliar_ruptura_curva_a(registro),
            _avaliar_piso_rentabilidade(registro),
        )
    if tipo is TipoRecomendacao.AJUSTE_FRETE_PRAZO:
        # A ação corrige o desvio de prazo; o guardrail de Buy Box aponta o
        # gargalo que ela endereça, não um impedimento. A trava 1P entra como
        # sinalização: registra a presença do 1P sem bloquear a logística.
        return (granularidade, avaliar_trava_1p(registro))
    if tipo is TipoRecomendacao.REPOSICAO_ESTOQUE:
        return (granularidade,)
    if tipo is TipoRecomendacao.INVESTIGAR_CANCELAMENTO:
        # O diagnóstico de cancelamento é a razão da ação, não um impedimento.
        return (granularidade,)
    if tipo is TipoRecomendacao.AJUSTE_FUNIL:
        # Idem: a queda no funil origina a ação de ajuste.
        return (granularidade,)
    return (granularidade,)


def _avaliar_piso_rentabilidade(registro: PerformanceSKU) -> ResultadoGuardrailDetalhado:
    """Adapta a simulação de preço ao contrato de resultado de guardrail."""
    from kam_agent.domain.price_simulation import simular_reducao_para_vencedor

    simulacao = simular_reducao_para_vencedor(registro)
    return ResultadoGuardrailDetalhado(
        guardrail="piso_rentabilidade",
        resultado=simulacao.resultado,
        motivo=simulacao.motivo,
    )


def consolidar_top3(
    recomendacoes: Sequence,
    limite: int = 3,
) -> tuple:
    """Consolida até ``limite`` recomendações aprovadas (guardrail #7).

    Desempate determinístico: impacto decrescente, depois ``sku_pai`` e
    ``tipo`` em ordem lexicográfica — estável entre execuções (D2).

    Impacto ausente vai para o fim (015): ele não é zero, e ordenar como zero
    o colocaria à frente de um impacto medido pequeno.
    """
    aprovadas = [r for r in recomendacoes if not r.bloqueada]
    ordenadas = sorted(
        aprovadas,
        key=lambda r: (
            -(r.impacto_financeiro_estimado if r.impacto_financeiro_estimado is not None else -1.0),
            r.sku_pai,
            r.sku_filho or "",
            r.tipo.value,
        ),
    )
    return tuple(ordenadas[:limite])
