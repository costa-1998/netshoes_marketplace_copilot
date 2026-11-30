"""Grafo multi-agente: rotear → especialista → consolidar → renderizar.

O LLM atua em dois pontos e só neles: interpreta a intenção (``no_rotear``) e
redige o texto consultivo (``no_consolidar``). Números, guardrails e a
composição do Top 3 vêm sempre das ferramentas determinísticas (design D1/D3).
Com ``LLM_BACKEND=mock`` ou sem porta de LLM, o fluxo reproduz a change 002.
"""

from __future__ import annotations

import base64
import logging
import re
from collections.abc import Iterable
from datetime import date
from typing import Any

from langgraph.graph import END, START, StateGraph

from kam_agent.adapters.llm_validation import validar_numeros_da_redacao
from kam_agent.agents.router import (
    ESPECIALISTA_PADRAO,
    INTENCOES,
    gargalos_por_especialista,
    rotear,
)
from kam_agent.agents.state import EstadoAgente, validar_estado
from kam_agent.apresentacao import (
    ROTULO_ACAO,
    ROTULO_GARGALO,
    conversao_agregada,
    formatar_moeda,
    gmv_agregado,
    rentabilidade_agregada,
)
from kam_agent.domain.aggregation import JANELA_PADRAO_DIAS, consolidar_janela
from kam_agent.domain.diagnostic_engine import DiagnosticoSKU, diagnosticar_catalogo
from kam_agent.domain.enums import TipoGargalo, TipoRecomendacao
from kam_agent.domain.guardrails import consolidar_top3, guardrails_da_acao
from kam_agent.domain.models import PerformanceSKU, Recomendacao
from kam_agent.ports.llm_port import ContextoRedacao, InterpretacaoMensagem
from kam_agent.ports.seller_data import SellerDataPort
from kam_agent.tools.seller_performance import resumir_performance
from kam_agent.tools.simulador import simular_preco_sku

logger = logging.getLogger(__name__)

_RECOMENDACAO_POR_GARGALO: dict[TipoGargalo, TipoRecomendacao] = {
    TipoGargalo.RUPTURA_CURVA_A: TipoRecomendacao.REPOSICAO_ESTOQUE,
    TipoGargalo.LOGISTICA_PRAZO_FRETE: TipoRecomendacao.AJUSTE_FRETE_PRAZO,
    TipoGargalo.PRECO_ACIMA_CONCORRENTE: TipoRecomendacao.REDUCAO_PRECO,
    TipoGargalo.CANCELAMENTO_ALTO: TipoRecomendacao.INVESTIGAR_CANCELAMENTO,
    TipoGargalo.ATRITO_CHECKOUT: TipoRecomendacao.AJUSTE_FUNIL,
}

#: Ferramentas que o modelo pode escolher. Qualquer outra é saída fora do
#: contrato e o fluxo cai para o roteamento determinístico (design D3).
FERRAMENTAS_CONHECIDAS: frozenset[str] = frozenset({"diagnosticar_catalogo", "simular_preco_sku"})

#: Intenção que aciona o simulador de preço (design D10).
INTENCAO_PRECO = "preco"

_PADRAO_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def _recomendar(
    registro: PerformanceSKU,
    gargalo: TipoGargalo,
    impacto_financeiro_estimado: float,
) -> Recomendacao | None:
    """Recomendação por SKU, com o impacto já calculado pelo diagnóstico.

    O impacto vem do diagnóstico determinístico (R$/mês), não de uma tabela
    constante por gargalo (design D8).
    """
    tipo = _RECOMENDACAO_POR_GARGALO.get(gargalo)
    if tipo is None:
        return None
    return Recomendacao(
        tipo=tipo,
        impacto_financeiro_estimado=impacto_financeiro_estimado,
        justificativa=(
            f"Gargalo {gargalo.value} identificado no SKU {registro.sku_filho or registro.sku_pai}."
        ),
        sku_pai=registro.sku_pai,
        sku_filho=registro.sku_filho,
        gargalo=gargalo,
        guardrails=guardrails_da_acao(registro, tipo),
    )


def _recomendar_do_diagnostico(diagnostico: DiagnosticoSKU) -> Recomendacao | None:
    """Converte um diagnóstico avaliável em recomendação, se houver ação."""
    if not diagnostico.avaliado:
        return None
    if diagnostico.acao_recomendada is TipoRecomendacao.NENHUMA:
        return None
    return Recomendacao(
        tipo=diagnostico.acao_recomendada,
        impacto_financeiro_estimado=diagnostico.impacto_mensal_estimado or 0.0,
        justificativa=diagnostico.motivo,
        sku_pai=diagnostico.sku_pai,
        sku_filho=diagnostico.sku_filho,
        gargalo=diagnostico.gargalo,
        guardrails=diagnostico.guardrails,
    )


def no_validar(estado: EstadoAgente) -> dict[str, Any]:
    """Interrompe o fluxo quando faltam campos obrigatórios."""
    ausentes = validar_estado(estado)
    if ausentes:
        return {
            "erro": f"Estado inválido: campos obrigatórios ausentes ({', '.join(ausentes)}).",
            "resposta": "Não foi possível processar: contexto de seller ausente.",
        }
    return {"erro": None}


def _interpretacao_util(interpretacao: InterpretacaoMensagem) -> bool:
    """A interpretação só prossegue se intenção e ferramenta estão no contrato."""
    if interpretacao.intencao not in (*INTENCOES, ESPECIALISTA_PADRAO):
        return False
    return interpretacao.ferramenta in FERRAMENTAS_CONHECIDAS


def _rotear_com_llm(estado: EstadoAgente) -> tuple[str, str | None, str | None]:
    """Interpreta com o modelo; devolve ``(especialista, ferramenta, degradacao)``.

    Qualquer falha — exceção, saída fora do contrato ou porta ausente — recai
    no roteador determinístico sem interromper a execução (design D3).
    """
    mensagem = estado["mensagem"]
    llm = estado.get("llm")
    if llm is None:
        return rotear(mensagem), None, None

    try:
        interpretacao = llm.interpretar(mensagem)
    except Exception:  # noqa: BLE001 - falha de LLM não quebra a resposta
        logger.warning(
            "Interpretação do LLM falhou; usando roteador determinístico (correlation_id=%s)",
            estado.get("correlation_id"),
            exc_info=True,
        )
        return rotear(mensagem), None, "llm_interpretacao_falhou"

    if not _interpretacao_util(interpretacao):
        logger.warning(
            "Interpretação fora do contrato (%s/%s); usando roteador determinístico "
            "(correlation_id=%s)",
            interpretacao.intencao,
            interpretacao.ferramenta,
            estado.get("correlation_id"),
        )
        return rotear(mensagem), None, "llm_interpretacao_invalida"

    return interpretacao.intencao, interpretacao.ferramenta, None


def no_rotear(estado: EstadoAgente) -> dict[str, Any]:
    """Seleciona o especialista pela intenção, com o LLM quando disponível."""
    if estado.get("erro"):
        return {}

    especialista, ferramenta, degradacao = _rotear_com_llm(estado)
    atualizacao: dict[str, Any] = {"especialista": especialista, "ferramenta": ferramenta}
    if degradacao is not None:
        atualizacao["degradacao_llm"] = degradacao
    return atualizacao


def _sku_mencionado(mensagem: str, skus: Iterable[str]) -> str | None:
    """Primeiro SKU do catálogo citado na mensagem (heurística determinística).

    O modelo não escolhe o SKU: só a intenção. Assim o identificador não pode
    ser inventado (design D10).
    """
    catalogo = {sku.lower(): sku for sku in skus if sku}
    for token in _PADRAO_TOKEN.findall(mensagem or ""):
        candidato = catalogo.get(token.lower())
        if candidato is not None:
            return candidato
    return None


def _sku_de_maior_impacto_de_preco(diagnosticos: Iterable[DiagnosticoSKU]) -> str | None:
    """SKU com maior impacto mensal entre os gargalos de preço (design D10)."""
    candidatos = [
        d
        for d in diagnosticos
        if d.gargalo is TipoGargalo.PRECO_ACIMA_CONCORRENTE
        and d.avaliado
        and (d.sku_filho or d.sku_pai)
    ]
    if not candidatos:
        return None
    melhor = max(
        candidatos,
        key=lambda d: (
            d.impacto_mensal_estimado or 0.0,
            d.sku_pai,
            d.sku_filho or "",
        ),
    )
    return melhor.sku_filho or melhor.sku_pai


def no_especialista(
    estado: EstadoAgente, porta: SellerDataPort, data_referencia: date
) -> dict[str, Any]:
    """Especialista: consome apenas as ferramentas determinísticas auditadas."""
    if estado.get("erro"):
        return {}

    especialista = estado.get("especialista") or ESPECIALISTA_PADRAO

    # O seller vem do estado da execução (a ferramenta não aceita id_seller).
    # A leitura usa a mesma janela da consolidação (design D9).
    registros = resumir_performance(porta, estado, data_referencia, janela_dias=JANELA_PADRAO_DIAS)

    gargalos_relevantes = gargalos_por_especialista(especialista)

    consolidados = consolidar_janela(registros, janela_dias=JANELA_PADRAO_DIAS)
    diagnosticos = diagnosticar_catalogo(consolidados)

    recomendacoes: list[Recomendacao] = []
    for diagnostico in diagnosticos:
        if gargalos_relevantes and diagnostico.gargalo not in gargalos_relevantes:
            continue
        recomendacao = _recomendar_do_diagnostico(diagnostico)
        if recomendacao is not None:
            recomendacoes.append(recomendacao)

    atualizacao: dict[str, Any] = {
        "registros": registros,
        "consolidados": consolidados,
        "diagnosticos": diagnosticos,
        "recomendacoes": tuple(recomendacoes),
        "guardrails": tuple(g for d in diagnosticos for g in d.guardrails),
        "seller": porta.ler_seller(estado["id_seller"]),
        "simulacao_preco": None,
    }

    if estado.get("ferramenta") == "simular_preco_sku" or especialista == INTENCAO_PRECO:
        atualizacao["simulacao_preco"] = _simular_preco(
            estado, porta, consolidados, diagnosticos, data_referencia
        )

    return atualizacao


def _simular_preco(
    estado: EstadoAgente,
    porta: SellerDataPort,
    consolidados: Iterable,
    diagnosticos: Iterable[DiagnosticoSKU],
    data_referencia: date,
):
    """Aciona ``simular_preco_sku`` para o SKU da mensagem ou o de maior impacto."""
    consolidados = tuple(consolidados)
    skus = {c.sku_filho for c in consolidados if c.sku_filho} | {
        c.sku_pai for c in consolidados if c.sku_pai
    }
    sku = _sku_mencionado(estado["mensagem"], skus) or _sku_de_maior_impacto_de_preco(diagnosticos)
    if sku is None:
        logger.info(
            "Intenção de preço sem SKU elegível; simulação não acionada (correlation_id=%s)",
            estado.get("correlation_id"),
        )
        return None
    return simular_preco_sku(
        porta,
        estado,
        sku_filho=sku,
        data_fim=data_referencia,
        janela_dias=JANELA_PADRAO_DIAS,
    )


def _descrever_recomendacao(recomendacao: Recomendacao) -> str:
    """Descrição da recomendação, **sem** numeração.

    A numeração é responsabilidade de quem apresenta (template ou redator).
    Numerar aqui duplicaria o item em quem também numera — foi o bug do
    ``1. 1. Repor estoque``.
    """
    return (
        f"{ROTULO_ACAO.get(recomendacao.tipo.value, recomendacao.tipo.value)} — "
        f"SKU {recomendacao.sku_filho or recomendacao.sku_pai} "
        f"({ROTULO_GARGALO.get(recomendacao.gargalo.value, recomendacao.gargalo.value)}; "
        f"impacto estimado {formatar_moeda(recomendacao.impacto_financeiro_estimado)}/mês)"
    )


def _linha_recomendacao(indice: int, recomendacao: Recomendacao) -> str:
    """Linha numerada do template determinístico."""
    return f"{indice}. {_descrever_recomendacao(recomendacao)}"


def _nota_1p(registros: Iterable[PerformanceSKU]) -> str:
    """Sinaliza SKUs 1P: explica por que não receberam recomendação de preço."""
    skus_1p = sorted({r.sku_filho or r.sku_pai for r in registros if r.tem_1p})
    if not skus_1p:
        return ""
    listados = ", ".join(skus_1p[:5]) + ("…" if len(skus_1p) > 5 else "")
    return (
        f"\n\nAtenção: {len(skus_1p)} SKU(s) filho com estoque 1P ativo ({listados}). "
        "Esses itens não recebem recomendação de preço para não disputar a "
        "Buy Box contra a própria Netshoes."
    )


def _detalhe_preco(simulacao) -> str | None:
    """Frase de preço-piso a partir da simulação auditada (design D10)."""
    if simulacao is None:
        return None
    piso = getattr(simulacao, "preco_piso", None)
    if piso is None:
        return None
    return (
        f"Não desça abaixo de {formatar_moeda(piso)}: é o menor preço que preserva "
        "a rentabilidade mínima exigida."
    )


#: Casas decimais com que os KPIs são entregues ao modelo (design D2 da 005).
#: Uma conversão como ``0.018377065422352904`` é ruído de IEEE 754: não é
#: informação a mais, é dígito que o dado não sustenta. O valor bruto continua
#: no conjunto auditado, então a redação pode citar qualquer das duas formas.
PRECISAO_KPI = 4


def _agregados(consolidados: Iterable) -> dict[str, float]:
    """Os três KPIs agregados da janela, omitindo os ausentes.

    Fonte única para o contexto do LLM e para o conjunto auditado: se cada um
    calculasse por conta própria, voltariam a divergir — que é justamente o
    defeito que a change 005 corrige.
    """
    agregados: dict[str, float] = {}
    for nome, valor in (
        ("gmv", gmv_agregado(consolidados)),
        ("conversao", conversao_agregada(consolidados)),
        ("rentabilidade", rentabilidade_agregada(consolidados)),
    ):
        if valor is not None:
            agregados[nome] = valor
    return agregados


def _valores_auditados(estado: EstadoAgente, top3: tuple[Recomendacao, ...]) -> tuple[float, ...]:
    """Conjunto fechado de números que a redação pode citar (design D1/D2).

    Cada agregado entra nas duas formas — bruta e arredondada — porque é em uma
    delas que o modelo vai citá-lo: arredondado se copiar do contexto, bruto se
    recomputar a partir dos mesmos dados.
    """
    valores: list[float] = [r.impacto_financeiro_estimado for r in top3]

    for agregado in _agregados(estado.get("consolidados") or ()).values():
        valores.append(agregado)
        arredondado = round(agregado, PRECISAO_KPI)
        if arredondado != agregado:
            valores.append(arredondado)

    simulacao = estado.get("simulacao_preco")
    if simulacao is not None:
        campos = ("preco_projetado", "rentabilidade_projetada", "margem_projetada", "preco_piso")
        for campo in campos:
            valor = getattr(simulacao, campo, None)
            if valor is not None:
                valores.append(valor)

    return tuple(valores)


def _contexto_redacao(estado: EstadoAgente, top3: tuple[Recomendacao, ...]) -> ContextoRedacao:
    """Contexto auditado do LLM: sem ``id_seller`` e sem registros brutos (D9)."""
    seller = estado.get("seller")
    kpis = {
        nome: round(valor, PRECISAO_KPI)
        for nome, valor in _agregados(estado.get("consolidados") or ()).items()
    }

    return ContextoRedacao(
        nome_seller=getattr(seller, "nome_seller", None),
        kpis=kpis,
        recomendacoes=tuple(_descrever_recomendacao(r) for r in top3),
        detalhe_preco=_detalhe_preco(estado.get("simulacao_preco")),
    )


def _texto_deterministico(
    estado: EstadoAgente,
    top3: tuple[Recomendacao, ...],
    total_bloqueadas: int,
) -> str:
    """Resposta por template — usada sem LLM e como fallback (design D3)."""
    if not top3:
        resposta = (
            "Nenhuma recomendação elegível para este seller no período. "
            f"{total_bloqueadas} recomendação(ões) bloqueada(s) por guardrail."
        )
    else:
        linhas = [_linha_recomendacao(i, r) for i, r in enumerate(top3, start=1)]
        resposta = "Top recomendações:\n" + "\n".join(linhas)

    detalhe = _detalhe_preco(estado.get("simulacao_preco"))
    if detalhe:
        resposta += f"\n\n{detalhe}"

    return resposta + _nota_1p(estado.get("registros") or ())


def _redigir(
    estado: EstadoAgente,
    top3: tuple[Recomendacao, ...],
    total_bloqueadas: int,
) -> str:
    """Tenta a redação do modelo; qualquer desvio cai no template (D1/D3)."""
    llm = estado.get("llm")
    if llm is None:
        return _texto_deterministico(estado, top3, total_bloqueadas)

    try:
        texto = llm.redigir(_contexto_redacao(estado, top3)).texto
    except Exception:  # noqa: BLE001 - falha de redação não quebra a resposta
        logger.warning(
            "Redação do LLM falhou; usando template determinístico (correlation_id=%s)",
            estado.get("correlation_id"),
            exc_info=True,
        )
        return _texto_deterministico(estado, top3, total_bloqueadas)

    valido, inventados = validar_numeros_da_redacao(texto, _valores_auditados(estado, top3))
    if not valido:
        logger.warning(
            "Redação citou números fora do auditado %s; usando template determinístico "
            "(correlation_id=%s)",
            inventados,
            estado.get("correlation_id"),
        )
        return _texto_deterministico(estado, top3, total_bloqueadas)

    return texto + _nota_1p(estado.get("registros") or ())


def no_consolidar(estado: EstadoAgente) -> dict[str, Any]:
    """Remove bloqueadas, aplica Top 3 e monta a resposta final."""
    if estado.get("erro"):
        return {}

    recomendacoes = estado.get("recomendacoes") or ()
    top3 = consolidar_top3(recomendacoes)
    total_bloqueadas = sum(1 for r in recomendacoes if r.bloqueada)

    return {"recomendacoes": top3, "resposta": _redigir(estado, top3, total_bloqueadas)}


def no_renderizar(estado: EstadoAgente) -> dict[str, Any]:
    """Gera o card PNG a partir do estado consolidado (design D4)."""
    if estado.get("erro"):
        return {}

    renderer = estado.get("renderer")
    recomendacoes = estado.get("recomendacoes") or ()
    if renderer is None or not recomendacoes:
        return {"card_png_base64": None}

    # Import tardio: mantém o grafo importável sem o adapter de renderização.
    from kam_agent.adapters.card_renderer import montar_view_model

    view_model = montar_view_model(estado)
    if view_model is None:
        return {"card_png_base64": None}

    try:
        png = renderer.renderizar(view_model)
    except Exception:  # noqa: BLE001 - falha de render não quebra a resposta
        logger.exception(
            "Falha ao renderizar o card; a resposta textual segue (correlation_id=%s)",
            estado.get("correlation_id"),
        )
        return {"card_png_base64": None}

    if not png:
        return {"card_png_base64": None}
    return {"card_png_base64": base64.b64encode(png).decode("ascii")}


def _apos_validar(estado: EstadoAgente) -> str:
    return "consolidar" if estado.get("erro") else "rotear"


def construir_grafo(porta: SellerDataPort, data_referencia: date):
    """Monta e compila o ``StateGraph`` do copiloto."""

    grafo = StateGraph(EstadoAgente)
    grafo.add_node("validar", no_validar)
    grafo.add_node("rotear", no_rotear)
    grafo.add_node(
        "especialista",
        lambda estado: no_especialista(estado, porta, data_referencia),
    )
    grafo.add_node("consolidar", no_consolidar)
    grafo.add_node("renderizar", no_renderizar)

    grafo.add_edge(START, "validar")
    grafo.add_conditional_edges(
        "validar", _apos_validar, {"rotear": "rotear", "consolidar": "consolidar"}
    )
    grafo.add_edge("rotear", "especialista")
    grafo.add_edge("especialista", "consolidar")
    grafo.add_edge("consolidar", "renderizar")
    grafo.add_edge("renderizar", END)

    return grafo.compile()


def executar(
    porta: SellerDataPort,
    id_seller: str,
    mensagem: str,
    correlation_id: str,
    data_referencia: date,
    llm=None,
    renderer=None,
) -> EstadoAgente:
    """Executa o grafo com estado inicial e devolve o estado final."""
    estado_inicial: EstadoAgente = {
        "id_seller": id_seller,
        "mensagem": mensagem,
        "correlation_id": correlation_id,
        "llm": llm,
        "renderer": renderer,
    }
    try:
        return construir_grafo(porta, data_referencia).invoke(estado_inicial)
    except Exception as exc:  # noqa: BLE001 - falha vira estado, não exceção bruta
        logger.exception("Falha na execução do grafo (correlation_id=%s)", correlation_id)
        return {
            **estado_inicial,
            "erro": "Falha interna ao processar a solicitação.",
            "resposta": "Não foi possível concluir a análise.",
            "correlation_id": correlation_id,
            "_excecao": type(exc).__name__,
        }


__all__ = [
    "FERRAMENTAS_CONHECIDAS",
    "construir_grafo",
    "executar",
    "no_consolidar",
    "no_especialista",
    "no_renderizar",
    "no_rotear",
    "no_validar",
]
