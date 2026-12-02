"""Etapas determinísticas do fluxo e fachada de execução (change 012).

As funções deste módulo são as mesmas da versão anterior: elas calculam,
formatam e consolidam, e não sabem qual framework as executa. A orquestração
— na ordem em que as etapas rodam — vive em ``agents/adk_pipeline.py``, montada
com as primitivas do Google ADK.

``executar`` permanece como fachada: a rota HTTP e os testes de integração
chamam essa função, e trocar o framework de orquestração não deve mudar o
contrato interno que eles consomem (design D8).
"""

from __future__ import annotations

import base64
import logging
import re
from collections.abc import Iterable
from datetime import date
from typing import Any

from google.genai import types

from kam_agent.agents.contexto import (
    AcaoNoContexto,
    AscensaoNoContexto,
    ContextoRedacao,
    SkuNoContexto,
    TurnoConversa,
)
from kam_agent.agents.router import (
    ESPECIALISTA_PADRAO,
    gargalos_por_especialista,
)
from kam_agent.agents.state import EstadoAgente, validar_estado
from kam_agent.apresentacao import (
    FICHA_INDISPONIVEL,
    ROTULO_ACAO,
    ROTULO_GARGALO,
    enfatizar,
    ficha_tecnica,
    formatar_moeda,
    formatar_percentual,
    frase_acao_agrupada,
    gmv_agregado,
    identidade_produto,
    nome_exibicao,
    participacao_na_receita,
    participacao_top3,
    unidades_agregadas,
    variacao_de_navegacao,
)
from kam_agent.domain.aggregation import JANELA_PADRAO_DIAS, consolidar_janela
from kam_agent.domain.diagnostic_engine import DiagnosticoSKU, diagnosticar_catalogo
from kam_agent.domain.enums import TipoGargalo, TipoRecomendacao
from kam_agent.domain.guardrails import consolidar_top3, guardrails_da_acao
from kam_agent.domain.models import PerformanceSKU, Recomendacao
from kam_agent.ports.seller_data import SellerDataPort
from kam_agent.tools.seller_performance import resumir_performance
from kam_agent.tools.simulador import simular_preco_sku

logger = logging.getLogger(__name__)

#: Ferramentas que o modelo pode escolher (reexportado de ``agents.router``
#: para os consumidores que já importavam daqui).
from kam_agent.agents.router import FERRAMENTAS_CONHECIDAS  # noqa: E402

#: Intenção que aciona o simulador de preço (design D10).
INTENCAO_PRECO = "preco"

_RECOMENDACAO_POR_GARGALO: dict[TipoGargalo, TipoRecomendacao] = {
    TipoGargalo.RUPTURA_CURVA_A: TipoRecomendacao.REPOSICAO_ESTOQUE,
    TipoGargalo.LOGISTICA_PRAZO_FRETE: TipoRecomendacao.AJUSTE_FRETE_PRAZO,
    TipoGargalo.PRECO_ACIMA_CONCORRENTE: TipoRecomendacao.REDUCAO_PRECO,
    TipoGargalo.CANCELAMENTO_ALTO: TipoRecomendacao.INVESTIGAR_CANCELAMENTO,
    TipoGargalo.ATRITO_CHECKOUT: TipoRecomendacao.AJUSTE_FUNIL,
}

#: Intenções que respondem pergunta pontual, sem lista de Top 3 (D1/D7 da 009).
INTENCAO_CATALOGO = "catalogo_sku"
INTENCAO_CONVERSA = "conversa"
INTENCAO_FICHA = "ficha_tecnica"

#: Intenções que anexam card PNG (D6 da 009). Resumo de vendas cai em
#: ``diagnostico``, que já está aqui — não existe intenção ``resumo`` própria.
INTENCOES_COM_CARD: frozenset[str] = frozenset({"diagnostico", "preco", "funil", "estoque"})

#: Quantos SKUs entram no contexto de catálogo (D2 da 009): os de maior GMV,
#: mais o SKU citado na pergunta ou nos turnos recentes.
MAX_SKUS_CONTEXTO = 15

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
        # ``None`` continua ``None`` (D2/014): ``or 0.0`` transformava "não
        # medido" em "zero" e contaminava o impacto combinado do grupo (D3/015).
        impacto_financeiro_estimado=diagnostico.impacto_mensal_estimado,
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


def _reconstruir_do_plano(estado: EstadoAgente) -> dict[str, Any]:
    """Diagnóstico do gargalo escolhido, lido do plano proativo da sessão."""
    from kam_agent.agents.proativo import reconstruir_do_plano

    return reconstruir_do_plano(estado)


def no_especialista(
    estado: EstadoAgente, porta: SellerDataPort, data_referencia: date
) -> dict[str, Any]:
    """Especialista: consome apenas as ferramentas determinísticas auditadas."""
    if estado.get("erro"):
        return {}

    especialista = estado.get("especialista") or ESPECIALISTA_PADRAO

    # Aprofundamento do contato proativo (change 013): o plano já carrega o
    # diagnóstico daquele gargalo. Reler a origem poderia trazer números
    # diferentes dos que a mensagem proativa citou, e a conversa contradiria a
    # si mesma — a sessão é a fonte de verdade do plano até o próximo contato.
    if estado.get("gargalo_foco") is not None:
        do_plano = _reconstruir_do_plano(estado)
        if do_plano:
            return do_plano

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
        "ascensoes": _ascensoes(consolidados, diagnosticos, registros),
    }

    if estado.get("ferramenta") == "simular_preco_sku" or especialista == INTENCAO_PRECO:
        atualizacao["simulacao_preco"] = _simular_preco(
            estado, porta, consolidados, diagnosticos, data_referencia
        )

    return atualizacao


def _ascensoes(
    consolidados: Iterable,
    diagnosticos: Iterable[DiagnosticoSKU],
    registros: Iterable[PerformanceSKU],
):
    """Oportunidades de ascensão de Curva B (D5/015).

    A variação de navegação é calculada **por SKU**: a alavanca fala do
    crescimento daquele item, e usar a variação da loja inteira atribuiria a um
    SKU o movimento de outro.
    """
    from kam_agent.domain.ascensao import avaliar_ascensoes

    consolidados = tuple(consolidados)
    por_sku: dict[str, list[PerformanceSKU]] = {}
    for registro in registros:
        identidade = registro.sku_filho or registro.sku_pai
        if identidade:
            por_sku.setdefault(identidade, []).append(registro)

    variacoes = {
        identidade: variacao
        for identidade, lista in por_sku.items()
        if (variacao := variacao_de_navegacao(lista)) is not None
    }
    receita_total = sum(c.receita_faturada or 0.0 for c in consolidados)

    return avaliar_ascensoes(
        consolidados,
        diagnosticos=diagnosticos,
        variacoes_navegacao=variacoes,
        receita_total=receita_total,
    )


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


def _descrever_recomendacao(recomendacao: Recomendacao, nomes: dict[str, str] | None = None) -> str:
    """Descrição da recomendação, **sem** numeração.

    A numeração é responsabilidade de quem apresenta (template ou redator).
    Numerar aqui duplicaria o item em quem também numera — foi o bug do
    ``1. 1. Repor estoque``.

    O produto é identificado por ``Nome (SKU)`` (D1/015) e o impacto vai em
    negrito (D2/015): é o número que decide a prioridade do seller.
    """
    nomes = nomes or {}
    identidade = recomendacao.sku_filho or recomendacao.sku_pai
    produto = identidade_produto(nomes.get(identidade), identidade)
    impacto = (
        f"{enfatizar(formatar_moeda(recomendacao.impacto_financeiro_estimado))}/mês"
        if recomendacao.impacto_financeiro_estimado is not None
        else "não estimado"
    )
    return (
        f"{ROTULO_ACAO.get(recomendacao.tipo.value, recomendacao.tipo.value)} — "
        f"{produto} "
        f"({ROTULO_GARGALO.get(recomendacao.gargalo.value, recomendacao.gargalo.value)}; "
        f"impacto estimado {impacto})"
    )


def _nomes_do_catalogo(estado: EstadoAgente) -> dict[str, str]:
    """Identidade do SKU → nome do produto, para o texto e o card (D1/015)."""
    return {
        (c.sku_filho or c.sku_pai): c.nome_produto
        for c in (estado.get("consolidados") or ())
        if (c.sku_filho or c.sku_pai) and c.nome_produto
    }


def _acoes_do_top3(estado: EstadoAgente, top3: tuple[Recomendacao, ...]):
    """Top 3 agrupado por ação idêntica (D3/015)."""
    from kam_agent.domain.agrupamento import agrupar_recomendacoes

    return agrupar_recomendacoes(top3)


def _acoes_no_contexto(
    estado: EstadoAgente, top3: tuple[Recomendacao, ...]
) -> tuple[AcaoNoContexto, ...]:
    """Ações agrupadas no DTO da redação (D3/015)."""
    from kam_agent.agents.contexto import AcaoNoContexto, ItemAcaoNoContexto

    nomes = _nomes_do_catalogo(estado)
    acoes: list[AcaoNoContexto] = []
    for acao in _acoes_do_top3(estado, top3):
        acoes.append(
            AcaoNoContexto(
                acao=ROTULO_ACAO.get(acao.tipo.value, acao.tipo.value),
                gargalo=ROTULO_GARGALO.get(
                    acao.gargalo_principal.value, acao.gargalo_principal.value
                ),
                quantidade=acao.quantidade,
                itens=tuple(
                    ItemAcaoNoContexto(
                        produto=identidade_produto(nomes.get(item.identidade), item.identidade),
                        sku=item.identidade,
                        impacto_estimado=item.impacto,
                        impacto_formatado=(
                            formatar_moeda(item.impacto) if item.impacto is not None else None
                        ),
                    )
                    for item in acao.itens
                ),
                impacto_combinado=acao.impacto_combinado,
                impacto_combinado_formatado=(
                    formatar_moeda(acao.impacto_combinado)
                    if acao.impacto_combinado is not None
                    else None
                ),
            )
        )
    return tuple(acoes)


def _ascensoes_no_contexto(estado: EstadoAgente) -> tuple[AscensaoNoContexto, ...]:
    """Oportunidades de ascensão no DTO da redação (D5/015)."""
    from kam_agent.agents.contexto import AscensaoNoContexto

    return tuple(
        AscensaoNoContexto(
            produto=identidade_produto(oportunidade.nome_produto, oportunidade.identidade),
            sku=oportunidade.identidade,
            sinais=tuple(sinal.descricao for sinal in oportunidade.sinais),
        )
        for oportunidade in (estado.get("ascensoes") or ())
    )


def _linha_recomendacao(indice: int, recomendacao: Recomendacao) -> str:
    """Linha numerada do template determinístico."""
    return f"{indice}. {_descrever_recomendacao(recomendacao)}"


def _detalhe_preco(simulacao) -> str | None:
    """Frase de preço-piso a partir da simulação auditada (design D10)."""
    if simulacao is None:
        return None
    piso = getattr(simulacao, "preco_piso", None)
    if piso is None:
        return None
    # Sem "rentabilidade" nem "margem": os dois termos estão no bloqueio do
    # validador (D3/014), e o texto ao seller não nomeia a régua interna.
    return (
        f"Não desça abaixo de {formatar_moeda(piso)}: é o menor preço que ainda compensa para você."
    )


#: Casas decimais com que os KPIs são entregues ao modelo (design D2 da 005).
#: Uma conversão como ``0.018377065422352904`` é ruído de IEEE 754: não é
#: informação a mais, é dígito que o dado não sustenta. O valor bruto continua
#: no conjunto auditado, então a redação pode citar qualquer das duas formas.
PRECISAO_KPI = 4


def _agregados(
    consolidados: Iterable,
    precomputados: dict[str, float] | None = None,
    *,
    top3: Iterable[Recomendacao] = (),
    estado_registros: Iterable[PerformanceSKU] = (),
) -> dict[str, float]:
    """Indicadores agregados da janela, omitindo os ausentes.

    Fonte única para o contexto do LLM e para o conjunto auditado: se cada um
    calculasse por conta própria, voltariam a divergir — que é justamente o
    defeito que a change 005 corrige.

    A partir da 014 (design D3/D4), só indicador transparente ao seller entra
    aqui: receita, unidades, participação do Top 3 na receita e variação
    percentual de navegação. Conversão e rentabilidade saíram — o modelo citava
    o que via, e são réguas internas da plataforma.

    ``precomputados`` vale no turno de aprofundamento: a janela inteira não foi
    relida, e o KPI tem de ser o que o plano já auditou — calcular sobre a
    amostra parcial do gargalo daria um agregado que o seller nunca viu.
    """
    if precomputados:
        return dict(precomputados)

    consolidados = tuple(consolidados)
    registros = tuple(estado_registros or ())
    agregados: dict[str, float] = {}
    for nome, valor in (
        ("gmv", gmv_agregado(consolidados)),
        ("unidades", unidades_agregadas(consolidados)),
        ("participacao_top3", participacao_top3(consolidados, top3 or ())),
        ("variacao_navegacao", variacao_de_navegacao(registros)),
    ):
        if valor is not None:
            agregados[nome] = valor
    return agregados


#: Agregados que são fração e cujo texto aparece em pontos percentuais.
_AGREGADOS_PERCENTUAIS: frozenset[str] = frozenset({"participacao_top3", "variacao_navegacao"})


def _valores_auditados(estado: EstadoAgente, top3: tuple[Recomendacao, ...]) -> tuple[float, ...]:
    """Conjunto fechado de números que a redação pode citar (design D1/D2).

    Cada agregado entra nas duas formas — bruta e arredondada — porque é em uma
    delas que o modelo vai citá-lo: arredondado se copiar do contexto, bruto se
    recomputar a partir dos mesmos dados.
    """
    valores: list[float] = [
        r.impacto_financeiro_estimado for r in top3 if r.impacto_financeiro_estimado is not None
    ]
    valores.extend(estado.get("valores_plano") or ())

    # O impacto combinado da ação agrupada (D3/015) é uma soma que o texto
    # cita: sem entrar no conjunto, toda redação com "Juntos: R$ X" seria
    # reprovada por número inventado.
    for acao in _acoes_do_top3(estado, top3):
        if acao.impacto_combinado is not None:
            valores.append(acao.impacto_combinado)

    # Os percentuais das oportunidades de ascensão (D5/015) também são citados.
    for oportunidade in estado.get("ascensoes") or ():
        for sinal in oportunidade.sinais:
            valores.append(sinal.valor)
            arredondado = round(sinal.valor, PRECISAO_KPI)
            if arredondado != sinal.valor:
                valores.append(arredondado)

    for nome, agregado in _agregados(
        estado.get("consolidados") or (),
        estado.get("kpis_auditados"),
        top3=top3,
        estado_registros=estado.get("registros") or (),
    ).items():
        valores.append(agregado)
        arredondado = round(agregado, PRECISAO_KPI)
        if arredondado != agregado:
            valores.append(arredondado)
        # Indicador percentual é citado em pontos ("3,34%"), não em fração: o
        # contexto o entrega como ``0.0334`` e o modelo converte. Sem a forma
        # em pontos, toda redação que citasse a variação seria reprovada por
        # número inventado.
        if nome in _AGREGADOS_PERCENTUAIS:
            # "caiu 3,34%" cita a magnitude; "-3,34%" cita o sinal. As duas
            # formas são o mesmo dado auditado, e o validador precisa aceitar
            # ambas — a queda é informação, não valor novo.
            for forma in (agregado * 100.0, abs(agregado) * 100.0):
                valores.append(forma)
                valores.append(round(forma, 2))

    # Só preço entra no conjunto auditado. ``rentabilidade_projetada`` e
    # ``margem_projetada`` ficam de fora de propósito (D3/014): são métricas
    # internas, e deixá-las aqui autorizaria a redação a citá-las.
    simulacao = estado.get("simulacao_preco")
    if simulacao is not None:
        for campo in ("preco_projetado", "preco_piso"):
            valor = getattr(simulacao, campo, None)
            if valor is not None:
                valores.append(valor)

    # Catálogo (D3 da 009): bruto e formatado, porque o modelo cita o que vê.
    for sku in _skus_relevantes(estado):
        for bruto, formatado in (
            (sku.gmv, sku.gmv_formatado),
            (sku.preco, sku.preco_formatado),
            (sku.estoque, None),
            (sku.unidades, None),
            (sku.participacao_receita, sku.participacao_receita_formatada),
            (sku.impacto_estimado, sku.impacto_formatado),
        ):
            if bruto is not None:
                valores.append(bruto)
            if formatado is not None:
                valores.extend(_numeros_de_formatado(formatado))
        # Nomes de produto carregam número ("3 Peças", "1200ml", "Aro 29"). Se o
    # modelo cita o nome, esses dígitos aparecem na redação e reprovariam o
    # texto — são parte do nome auditado, não valor calculado.
    nomes_do_catalogo = _nomes_do_catalogo(estado)
    for sku in _skus_relevantes(estado):
        if sku.nome:
            valores.extend(_numeros_de_formatado(sku.nome))

    # Os SKUs do Top 3 também são nomeados na redação, e o produto deles pode
    # não estar entre os mais relevantes por receita. Sem esta varredura, citar
    # "Gel-Cumulus **28**" reprovava a redação por "número inventado" — o 28 é
    # do nome, não uma estimativa. Só aparece com catálogo real: as fixtures não
    # tinham dígito em nome de produto.
    for recomendacao in top3:
        identidade = recomendacao.sku_filho or recomendacao.sku_pai
        nome = nomes_do_catalogo.get(identidade)
        if nome:
            valores.extend(_numeros_de_formatado(nome))

    return tuple(valores)


def _skus_auditados(estado: EstadoAgente) -> frozenset[str]:
    """Códigos de SKU do catálogo, para o validador não os ler como números."""
    return frozenset(
        sku for sku in (c.sku_filho or c.sku_pai for c in estado.get("consolidados") or ()) if sku
    )


def _numeros_de_formatado(texto: str) -> tuple[float, ...]:
    """Extrai os valores de uma string já formatada em pt-BR.

    ``R$ 71.388,00`` → ``71388.0``; ``1,89%`` → ``0.0189`` (fração). A fração é
    a forma que o conjunto auditado usa para percentuais, então a redação que
    escreve ``1,89%`` casa com ela.
    """
    from kam_agent.adapters.llm_validation import extrair_numeros

    valores: list[float] = []
    for numero in extrair_numeros(texto):
        valores.append(numero)
        if "%" in texto:
            valores.append(numero / 100)
    return tuple(valores)


def _skus_relevantes(estado: EstadoAgente) -> tuple[SkuNoContexto, ...]:
    """Catálogo achatado dos SKUs mais relevantes da janela (D2 da 009).

    Seleciona os de maior receita faturada, mais o SKU citado na mensagem ou
    nos turnos recentes — o referente de "e o estoque dele?" precisa estar no
    contexto mesmo que não esteja no topo por GMV.
    """
    consolidados = tuple(estado.get("consolidados") or ())
    if not consolidados:
        return ()

    texto_referencia = " ".join(
        [estado.get("mensagem") or ""]
        + [turno.texto for turno in (estado.get("turnos") or ()) if turno.papel == "seller"]
    )
    catalogo = {sku.lower(): sku for sku in (c.sku_filho or c.sku_pai for c in consolidados) if sku}
    citados = {
        catalogo[token.lower()]
        for token in _PADRAO_TOKEN.findall(texto_referencia)
        if token.lower() in catalogo
    }

    ordenados = sorted(
        consolidados,
        key=lambda c: (
            -(c.receita_faturada or 0.0),
            c.sku_pai,
            c.sku_filho or "",
        ),
    )
    selecionados = list(ordenados[:MAX_SKUS_CONTEXTO])
    presentes = {c.sku_filho or c.sku_pai for c in selecionados}
    for consolidado in ordenados:
        identidade = consolidado.sku_filho or consolidado.sku_pai
        if identidade in citados and identidade not in presentes:
            selecionados.append(consolidado)
            presentes.add(identidade)

    diagnosticos = {(d.sku_filho or d.sku_pai): d for d in (estado.get("diagnosticos") or ())}
    receita_total = sum(c.receita_faturada or 0.0 for c in consolidados)
    return tuple(
        _sku_do_contexto(
            c,
            diagnosticos.get(c.sku_filho or c.sku_pai),
            receita_total=receita_total,
        )
        for c in selecionados
    )


def _sku_do_contexto(
    consolidado, diagnostico=None, receita_total: float | None = None
) -> SkuNoContexto:
    """Achata um consolidado no DTO de catálogo, com valores nas duas formas.

    O gargalo e o impacto vêm do diagnóstico já calculado (D4 da 010): o
    contexto não recomputa nada, só transporta o que a ferramenta decidiu.

    Margem, rentabilidade e estoque próprio ficaram de fora (D3 da 014). No
    lugar delas entra a participação do SKU na receita do período — o dado que
    o seller reconhece como dele e que explica a prioridade.
    """
    identidade = consolidado.sku_filho or consolidado.sku_pai
    impacto = getattr(diagnostico, "impacto_mensal_estimado", None)
    gargalo = getattr(diagnostico, "gargalo", None)
    participacao = participacao_na_receita(consolidado.receita_faturada, receita_total)
    return SkuNoContexto(
        sku=identidade,
        nome=consolidado.nome_produto,
        categoria_curva=consolidado.categoria_curva,
        gmv=consolidado.receita_faturada,
        gmv_formatado=(
            formatar_moeda(consolidado.receita_faturada)
            if consolidado.receita_faturada is not None
            else None
        ),
        unidades=consolidado.unidades_vendidas,
        preco=consolidado.preco_por,
        preco_formatado=(
            formatar_moeda(consolidado.preco_por) if consolidado.preco_por is not None else None
        ),
        estoque=consolidado.estoque,
        participacao_receita=participacao,
        participacao_receita_formatada=formatar_percentual(participacao),
        gargalo_principal=(
            ROTULO_GARGALO.get(gargalo.value, gargalo.value) if gargalo is not None else None
        ),
        impacto_estimado=impacto,
        impacto_formatado=(formatar_moeda(impacto) if impacto is not None else None),
    )


def _contexto_redacao(estado: EstadoAgente, top3: tuple[Recomendacao, ...]) -> ContextoRedacao:
    """Contexto auditado do LLM: sem ``id_seller`` e sem registros brutos (D9)."""
    seller = estado.get("seller")
    kpis = {
        nome: round(valor, PRECISAO_KPI)
        for nome, valor in _agregados(
            estado.get("consolidados") or (),
            estado.get("kpis_auditados"),
            top3=top3,
            estado_registros=estado.get("registros") or (),
        ).items()
    }

    ordem_foco = estado.get("gargalo_foco")

    return ContextoRedacao(
        nome_seller=getattr(seller, "nome_seller", None),
        #: Nome de exibição, não o ``nome_fantasia`` cru: o cadastro real traz
        #: razão social e CPF nessa coluna (change 017, design D3). O LLM só vê
        #: o que pode escrever ao seller.
        nome_fantasia=nome_exibicao(seller),
        kpis=kpis,
        recomendacoes=tuple(_descrever_recomendacao(r, _nomes_do_catalogo(estado)) for r in top3),
        detalhe_preco=_detalhe_preco(estado.get("simulacao_preco")),
        intencao=estado.get("especialista"),
        mensagem=estado.get("mensagem"),
        skus=_skus_relevantes(estado),
        sku_foco=_sku_da_ficha(estado, _skus_relevantes(estado)),
        turnos=tuple(estado.get("turnos") or ()),
        modo="proativo" if estado.get("modo") == "proativo" else "consultivo",
        gargalos_proativos=_gargalos_proativos(estado),
        plano_gargalo=_gargalo_do_plano(estado, ordem_foco),
        acoes_agrupadas=_acoes_no_contexto(estado, top3),
        ascensoes=_ascensoes_no_contexto(estado),
        ocasiao_comercial=estado.get("ocasiao_comercial"),
    )


def _gargalos_proativos(estado: EstadoAgente):
    """Gargalos do plano proativo no DTO da redação (vazio no turno reativo)."""
    if not estado.get("proativo"):
        return ()
    from kam_agent.agents.proativo import gargalos_do_plano

    return gargalos_do_plano(estado.get("proativo"))


def _gargalo_do_plano(estado: EstadoAgente, ordem):
    """O gargalo escolhido, com a estratégia completa."""
    if not estado.get("proativo") or ordem is None:
        return None
    from kam_agent.agents.proativo import gargalo_do_plano

    return gargalo_do_plano(estado.get("proativo"), ordem)


def _texto_deterministico(
    estado: EstadoAgente,
    top3: tuple[Recomendacao, ...],
    total_bloqueadas: int,
) -> str:
    """Fallback por intenção (D7 da 009).

    Consulta de catálogo e conversa têm texto próprio; só diagnóstico e
    simulação caem no template de Top recomendações.
    """
    intencao = estado.get("especialista")

    # Aprofundamento do plano proativo (013): o fallback é o plano daquele
    # gargalo, não o Top 3 genérico — que é o que o seller acabou de escolher.
    plano_gargalo = _gargalo_do_plano(estado, estado.get("gargalo_foco"))
    if plano_gargalo is not None:
        produto = plano_gargalo.produto or plano_gargalo.sku or "seu produto"
        linhas = [f"Fechado! Vamos no gargalo de {produto}."]
        linhas.extend(plano_gargalo.estrategia)
        return "\n".join(linhas)

    if intencao == INTENCAO_FICHA:
        return _texto_ficha(estado)
    if intencao == INTENCAO_CATALOGO:
        return _texto_catalogo(estado)
    if intencao == INTENCAO_CONVERSA:
        return _texto_conversa(estado)

    if not top3:
        resposta = (
            "Nenhuma recomendação elegível para este seller no período. "
            f"{total_bloqueadas} recomendação(ões) bloqueada(s) por guardrail."
        )
    else:
        # Uma linha por ação, não por SKU (D3/015): três itens com o mesmo
        # ajuste viram um comando só, com o impacto somado.
        nomes = _nomes_do_catalogo(estado)
        linhas = [
            f"{indice}. {frase_acao_agrupada(acao, nomes)}"
            for indice, acao in enumerate(_acoes_do_top3(estado, top3), start=1)
        ]
        resposta = "Top recomendações:\n" + "\n".join(linhas)

    detalhe = _detalhe_preco(estado.get("simulacao_preco"))
    if detalhe:
        resposta += f"\n\n{detalhe}"

    resposta += _texto_ascensoes(estado)

    return resposta


def _texto_ascensoes(estado: EstadoAgente) -> str:
    """Seção de oportunidades de crescimento, separada do Top 3 (D5/015).

    Ascensão não é gargalo e não ocupa vaga no Top 3: ela é apresentada depois,
    como caminho de crescimento. Sem número em reais — só os sinais medidos.
    """
    ascensoes = estado.get("ascensoes") or ()
    if not ascensoes:
        return ""
    linhas = ["", "Oportunidades de crescimento:"]
    for oportunidade in ascensoes:
        produto = identidade_produto(oportunidade.nome_produto, oportunidade.identidade)
        sinais = "; ".join(sinal.descricao for sinal in oportunidade.sinais)
        linhas.append(f"- {produto}: {sinais}.")
    return "\n".join(linhas)


def _texto_catalogo(estado: EstadoAgente) -> str:
    """Fallback de consulta de catálogo: responde com dado auditado (D7 da 009).

    Sem LLM, a resposta é o ranking dos SKUs de maior receita da janela — a
    pergunta mais comum de ``catalogo_sku``. Nunca cai no template de Top 3.
    """
    skus = _skus_relevantes(estado)
    if not skus:
        return "Não encontrei dados de catálogo para este seller no período."

    linhas = ["Seus produtos de maior receita no período:"]
    for posicao, sku in enumerate(skus[:5], start=1):
        receita = sku.gmv_formatado or formatar_moeda(sku.gmv)
        estoque = f", estoque {int(sku.estoque)} un." if sku.estoque is not None else ""
        # ``Nome (SKU)`` (D1/015): o código sozinho não é reconhecível no
        # WhatsApp, e a lista é a resposta que o seller lê primeiro.
        produto = identidade_produto(sku.nome, sku.sku)
        linhas.append(f"{posicao}. {produto}: {enfatizar(receita)}{estoque}")
    return "\n".join(linhas)


def _sku_da_ficha(estado: EstadoAgente, skus: tuple[SkuNoContexto, ...]) -> SkuNoContexto | None:
    """SKU referido pela ficha: o citado na mensagem/turno anterior, senão o maior GMV.

    A busca é do mais recente para o mais antigo: "desse produto" aponta para o
    último SKU que o seller mencionou, não para o primeiro da conversa.
    """
    if not skus:
        return None

    # Do turno mais recente para o mais antigo, e a mensagem atual primeiro.
    textos = [estado.get("mensagem") or ""] + [
        turno.texto for turno in reversed(estado.get("turnos") or ()) if turno.papel == "seller"
    ]
    por_codigo = {sku.sku.lower(): sku for sku in skus}
    for texto in textos:
        for token in _PADRAO_TOKEN.findall(texto):
            candidato = por_codigo.get(token.lower())
            if candidato is not None:
                return candidato
    return skus[0]


def _texto_ficha(estado: EstadoAgente) -> str:
    """Fallback determinístico da ficha técnica, no mesmo formato estruturado."""
    sku = _sku_da_ficha(estado, _skus_relevantes(estado))
    if sku is None:
        return FICHA_INDISPONIVEL
    return ficha_tecnica(sku)


def _texto_conversa(estado: EstadoAgente) -> str:
    """Fallback de saudação/dúvida geral (D7 da 009), no tom da Nath (013)."""
    nome = nome_exibicao(estado.get("seller"))
    return (
        f"Oi, {nome}! Aqui é a Nath, da Netshoes. Posso te ajudar com os gargalos "
        "da sua loja, o desempenho dos seus produtos, estoque, preço e Buy Box. "
        "Por onde você quer começar?"
    )


def no_consolidar(estado: EstadoAgente) -> dict[str, Any]:
    """Remove bloqueadas, aplica Top 3 e monta a resposta determinística.

    O texto daqui é o **fallback** do turno, não a resposta final: quem redige
    é o agente do ADK, e o pipeline substitui ``resposta`` pela redação
    auditada. Quando o modelo falha ou é reprovado, é este texto que chega ao
    seller.
    """
    if estado.get("erro"):
        return {}

    recomendacoes = estado.get("recomendacoes") or ()
    top3 = consolidar_top3(recomendacoes)
    total_bloqueadas = sum(1 for r in recomendacoes if r.bloqueada)

    return {
        "recomendacoes": top3,
        "resposta": _texto_deterministico(estado, top3, total_bloqueadas),
    }


def no_renderizar(estado: EstadoAgente) -> dict[str, Any]:
    """Gera o card PNG a partir do estado consolidado (design D4)."""
    if estado.get("erro"):
        return {}

    renderer = estado.get("renderer")
    recomendacoes = estado.get("recomendacoes") or ()
    if renderer is None or not recomendacoes:
        return {"card_png_base64": None}

    # Card sob demanda (D6 da 009): consulta pontual e conversa não o anexam.
    if estado.get("especialista") not in INTENCOES_COM_CARD:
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


def executar(
    porta: SellerDataPort,
    id_seller: str,
    mensagem: str,
    correlation_id: str,
    data_referencia: date,
    llm=None,
    renderer=None,
    turnos: tuple[TurnoConversa, ...] = (),
    proativo: dict[str, Any] | None = None,
) -> EstadoAgente:
    """Executa o pipeline ADK com o estado inicial e devolve o estado final.

    Fachada preservada (design D8): a rota e os testes chamam esta função, e a
    troca de framework não deve mudar o contrato que eles consomem.

    ``llm`` mudou de forma: era uma porta com ``interpretar``/``redigir`` e
    agora é um ``BaseLlm`` do ADK. Aceita os dois — um objeto com esses dois
    métodos é embrulhado num ``BaseLlm`` compatível — para que a assinatura não
    quebre quem chama, mas o pipeline sempre roda o ``Workflow`` e o ``Runner``
    reais.
    """
    from kam_agent.config import Settings

    estado_inicial: EstadoAgente = {
        "id_seller": id_seller,
        "mensagem": mensagem,
        "correlation_id": correlation_id,
        "llm": llm,
        "renderer": renderer,
        "turnos": turnos,
        "proativo": proativo,
        # A escolha do gargalo é resolvida aqui, não pelo modelo (design D5 da
        # 013): a rota só passa o plano, e quem decide qual plano aplicar é a
        # regra determinística.
        "gargalo_foco": _gargalo_foco(mensagem, proativo),
    }
    settings = Settings()
    modelo = _modelo_do_parametro(llm)

    try:
        return _executar_pipeline(
            porta, data_referencia, settings, renderer, estado_inicial, modelo
        )
    except Exception as exc:  # noqa: BLE001 - falha vira estado, não exceção bruta
        logger.exception("Falha na execução do pipeline (correlation_id=%s)", correlation_id)
        return {
            **estado_inicial,
            "erro": "Falha interna ao processar a solicitação.",
            "resposta": "Não foi possível concluir a análise.",
            "correlation_id": correlation_id,
            "_excecao": type(exc).__name__,
        }


def _estado_final(bruto: Any) -> EstadoAgente:
    """Converte o estado da sessão do ADK no dicionário que a fachada devolve.

    O estado do framework só guarda valores serializáveis, então os turnos
    voltam como lista de ``dict``. A fachada sempre devolveu
    ``tuple[TurnoConversa, ...]`` — manter isso evita que todo chamador tenha
    que reconverter o tipo que já conhecia.
    """
    estado = dict(bruto.to_dict() if hasattr(bruto, "to_dict") else bruto)
    turnos = estado.get("turnos")
    if isinstance(turnos, list):
        estado["turnos"] = tuple(TurnoConversa(**t) if isinstance(t, dict) else t for t in turnos)
    return estado  # type: ignore[return-value]


def _gargalo_foco(mensagem: str, proativo: dict[str, Any] | None) -> int | None:
    """Posição do gargalo escolhido pelo seller, se houver plano (D5 da 013)."""
    if not proativo:
        return None
    from kam_agent.agents.proativo import resolver_gargalo_proativo

    return resolver_gargalo_proativo(mensagem, proativo)


def _modelo_do_parametro(llm: Any) -> Any:
    """Normaliza o ``llm`` legado da fachada para um ``BaseLlm`` do ADK.

    Três casos: ``None`` (a configuração decide), um ``BaseLlm`` (usado como
    está) e um objeto com ``interpretar``/``redigir`` — a antiga porta, que os
    testes ainda passam. O último é embrulhado, porque o pipeline não conhece
    mais esse contrato.
    """
    from google.adk.models import BaseLlm

    if llm is None or isinstance(llm, BaseLlm):
        return llm
    if hasattr(llm, "interpretar") and hasattr(llm, "redigir"):
        from kam_agent.adapters.adk_llm import PortaLegadaLlm

        return PortaLegadaLlm(porta=llm)
    return llm


def _executar_pipeline(
    porta: SellerDataPort,
    data_referencia: date,
    settings: Any,
    renderer: Any,
    estado_inicial: EstadoAgente,
    modelo_injetado: Any = None,
) -> EstadoAgente:
    """Roda o ``Workflow`` do ADK e devolve o estado final da sessão.

    A execução roda em thread própria quando já há um event loop ativo: o
    ``Runner.run`` do ADK abre o próprio loop, e chamá-lo de dentro de um loop
    em execução levantaria erro. Em contexto síncrono (a rota FastAPI), roda
    direto.
    """
    import asyncio
    import concurrent.futures

    from google.adk.runners import Runner

    from kam_agent.adapters.adk_llm import preencher_mensagem
    from kam_agent.adapters.adk_session import SessionStoreBridge
    from kam_agent.adapters.memory_session_store import MemorySessionStore
    from kam_agent.agents.adk_pipeline import APP_ADK, construir_pipeline

    grafo, modelo_local = construir_pipeline(
        porta, data_referencia, settings, renderer, modelo_injetado=modelo_injetado
    )

    if modelo_local is not None:
        preencher_mensagem(modelo_local, estado_inicial["mensagem"])

    # A sessão do ADK é efêmera: o histórico real é o que a camada HTTP
    # gerencia no SessionStorePort. Aqui o pipeline recebe os turnos do turno
    # corrente no estado inicial.
    store = MemorySessionStore()
    bridge = SessionStoreBridge(store, app_name=APP_ADK)
    chave = f"exec-{estado_inicial['correlation_id']}"
    store.gravar(
        chave,
        estado_inicial["id_seller"],
        {
            **estado_inicial,
            "turnos": [
                {"papel": t.papel, "texto": t.texto} for t in estado_inicial.get("turnos") or ()
            ],
        },
    )

    def _rodar() -> dict[str, Any]:
        runner = Runner(app_name=APP_ADK, agent=grafo, session_service=bridge)
        mensagem = types.Content(role="user", parts=[types.Part(text=estado_inicial["mensagem"])])
        for evento in runner.run(
            user_id=estado_inicial["id_seller"],
            session_id=chave,
            new_message=mensagem,
        ):
            if evento.error_code:
                raise RuntimeError(evento.error_message or evento.error_code)
        final = asyncio.run(
            bridge.get_session(
                app_name=APP_ADK,
                user_id=estado_inicial["id_seller"],
                session_id=chave,
            )
        )
        return _estado_final(final.state if final is not None else estado_inicial)

    try:
        asyncio.get_running_loop()
        em_loop = True
    except RuntimeError:
        em_loop = False

    if em_loop:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            return executor.submit(_rodar).result()  # type: ignore[return-value]
    return _rodar()  # type: ignore[return-value]


__all__ = [
    "FERRAMENTAS_CONHECIDAS",
    "executar",
    "no_consolidar",
    "no_especialista",
    "no_renderizar",
    "no_validar",
]
