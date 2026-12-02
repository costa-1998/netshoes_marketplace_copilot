"""Plano do contato proativo: diagnóstico pré-computado e aprofundamento (013).

O contato proativo abre a conversa com o seller. O trabalho caro — ler a
performance, consolidar a janela, diagnosticar cada SKU filho e montar o Top 3
— acontece **antes** da mensagem, e o resultado fica na sessão como um
dicionário serializável (``proativo``). O turno seguinte, quando o seller
escolhe um gargalo, reconstrói o diagnóstico e a estratégia dali, sem reler a
origem: o número que a Nath citou na abertura é o mesmo que ela aprofunda.

Três garantias moram aqui:

1. **O plano é a fonte de verdade do turno seguinte.** Nada é recalculado, e
   por isso a conversa não se contradiz.
2. **A escolha do gargalo é determinística.** O modelo redige; quem decide
   qual plano aplicar é a regra de ``resolver_gargalo_proativo``.
3. **Todo número do plano é auditável.** ``valores_auditados_do_plano`` varre o
   próprio plano — inclusive as formas formatadas —, de modo que a redação só
   pode citar o que está armazenado.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from kam_agent.agents.contexto import GargaloNoContexto
from kam_agent.apresentacao import (
    ROTULO_ACAO,
    ROTULO_GARGALO,
    enfatizar,
    formatar_moeda,
    formatar_percentual,
    frase_ajuste_percentual,
    identidade_produto,
    nome_exibicao,
)
from kam_agent.domain.diagnostic_engine import DiagnosticoSKU
from kam_agent.domain.enums import Severidade, TipoGargalo, TipoRecomendacao
from kam_agent.domain.models import (
    Recomendacao,
    ResultadoGuardrailDetalhado,
    SellerMaster,
    SkuFilhoConsolidado,
)
from kam_agent.domain.price_simulation import (
    ResultadoSimulacaoPreco,
    simular_reducao_para_vencedor,
)

#: Chave do plano no estado da sessão (design D2).
CHAVE_PROATIVO = "proativo"

#: Gargalo escolhido pelo seller no turno de aprofundamento (design D5).
CHAVE_GARGALO_FOCO = "gargalo_foco"

#: Limite de brevidade do **corpo** da mensagem proativa (design D4). Acima
#: disso a redação é descartada: uma abertura longa não é lida no WhatsApp.
#:
#: A partir da 015 o limite vale sobre o corpo, sem o preâmbulo fixo de
#: apresentação: a Nath nunca deve perder um gargalo só para caber o próprio
#: nome.
LIMITE_CARACTERES_PROATIVO = 700

#: Limite total, com o preâmbulo de apresentação incluído (D7/015).
LIMITE_TOTAL_PROATIVO = 800

#: Apresentação fixa da abertura (D7/015). Montada em código, e não pedida ao
#: modelo: quando a redação reprova e cai no fallback, a primeira impressão não
#: pode desaparecer.
APRESENTACAO_NATH = "Oi, {nome}! Aqui é a **Nath**, sua **Gerente de Contas** na **Netshoes**."


def apresentacao_nath(nome: str | None) -> str:
    """Preâmbulo de apresentação da Nath (D7/015)."""
    return APRESENTACAO_NATH.format(nome=(nome or "sua loja"))


#: Quantos gargalos a abertura apresenta, no máximo (spec proactive-outreach).
MAX_GARGALOS_ABERTURA = 3

#: Gancho final obrigatório da mensagem proativa (design D4).
GANCHO_FINAL = "Em qual desses gargalos você quer focar primeiro?"

#: Rótulo de gargalo exibido no aprofundamento, quando o domínio não o tem.
_ROTULO_POR_TIPO: dict[str, str] = dict(ROTULO_GARGALO)


# --- Serialização -----------------------------------------------------------


def _serializar_guardrail(guardrail: ResultadoGuardrailDetalhado) -> dict[str, Any]:
    return {
        "guardrail": guardrail.guardrail,
        "resultado": guardrail.resultado.value,
        "motivo": guardrail.motivo,
    }


def _serializar_simulacao(simulacao: ResultadoSimulacaoPreco | None) -> dict[str, Any] | None:
    if simulacao is None:
        return None
    return {
        "guardrail": simulacao.guardrail,
        "resultado": simulacao.resultado.value,
        "motivo": simulacao.motivo,
        "preco_projetado": simulacao.preco_projetado,
        "rentabilidade_projetada": simulacao.rentabilidade_projetada,
        "margem_projetada": simulacao.margem_projetada,
        "preco_piso": simulacao.preco_piso,
    }


def _serializar_recomendacao(recomendacao: Recomendacao) -> dict[str, Any]:
    return {
        "tipo": recomendacao.tipo.value,
        "impacto_financeiro_estimado": recomendacao.impacto_financeiro_estimado,
        "justificativa": recomendacao.justificativa,
        "sku_pai": recomendacao.sku_pai,
        "sku_filho": recomendacao.sku_filho,
        "gargalo": recomendacao.gargalo.value,
        "guardrails": [_serializar_guardrail(g) for g in recomendacao.guardrails],
    }


def _serializar_diagnostico(diagnostico: DiagnosticoSKU) -> dict[str, Any]:
    return {
        "sku_pai": diagnostico.sku_pai,
        "sku_filho": diagnostico.sku_filho,
        "gargalo": diagnostico.gargalo.value,
        "severidade": diagnostico.severidade.value,
        "acao_recomendada": diagnostico.acao_recomendada.value,
        "impacto_mensal_estimado": diagnostico.impacto_mensal_estimado,
        "motivo": diagnostico.motivo,
        "delta_percentual_preco": diagnostico.delta_percentual_preco,
        "delta_percentual_prazo": diagnostico.delta_percentual_prazo,
        "participacao_receita": diagnostico.participacao_receita,
        "guardrails": [_serializar_guardrail(g) for g in diagnostico.guardrails],
    }


# --- Estratégia por gargalo -------------------------------------------------


def _produto_do_consolidado(consolidado: SkuFilhoConsolidado) -> str | None:
    return consolidado.nome_produto


def _estrategia(
    diagnostico: DiagnosticoSKU,
    consolidado: SkuFilhoConsolidado | None,
    simulacao: ResultadoSimulacaoPreco | None,
) -> tuple[str, ...]:
    """Frases acionáveis do gargalo, montadas do dado já auditado.

    É o "plano detalhado" que o turno seguinte entrega. Não calcula nada novo:
    usa a cobertura, o win rate, a taxa de cancelamento e a simulação que o
    motor determinístico já produziu. Cada número citado é absorvido por
    ``valores_auditados_do_plano``, que varre o próprio plano.
    """
    identidade = diagnostico.sku_filho or diagnostico.sku_pai
    nome = _produto_do_consolidado(consolidado) if consolidado else None
    # "de {alvo}", e não "do {alvo}": o nome do produto pode ser feminino
    # ("Caneca"), e a frase não pode depender do gênero do item.
    alvo = identidade_produto(nome, identidade)
    impacto = diagnostico.impacto_mensal_estimado

    linhas: list[str] = []
    gargalo = diagnostico.gargalo

    if gargalo is TipoGargalo.RUPTURA_CURVA_A:
        linhas.append(f"Reponha o estoque de {alvo} hoje: cada dia descoberto é venda perdida.")
        if consolidado is not None and consolidado.cobertura is not None:
            linhas.append(f"A cobertura atual é de {_decimal(consolidado.cobertura)} dias.")
    elif gargalo is TipoGargalo.LOGISTICA_PRAZO_FRETE:
        linhas.append(
            f"Ajuste {enfatizar('frete e prazo')} de {alvo}: o problema aqui é entrega, não preço."
        )
        if consolidado is not None and consolidado.buybox_win_rate is not None:
            linhas.append(
                f"Você vence a Buy Box em {formatar_percentual(consolidado.buybox_win_rate)} "
                "das disputas."
            )
        delta_prazo = diagnostico.delta_percentual_prazo
        if delta_prazo is not None:
            linhas.append(_frase_delta(delta_prazo, "o prazo vencedor"))
    elif gargalo is TipoGargalo.PRECO_ACIMA_CONCORRENTE:
        delta_preco = diagnostico.delta_percentual_preco
        if delta_preco is not None:
            linhas.append(_frase_delta(delta_preco, "o preço vencedor"))
        # A simulação decide se o corte é autorizado; o percentual de ajuste
        # (D4/015) só é emitido quando ela aprova — quem manda continua sendo
        # o guardrail, e a razão da recusa não é explicada ao seller.
        aprovado = simulacao is not None and simulacao.preco_projetado is not None
        frase_ajuste = frase_ajuste_percentual(delta_preco, autorizado=aprovado)
        if frase_ajuste:
            linhas.append(frase_ajuste)
        if aprovado:
            alvo_do_preco = enfatizar(formatar_moeda(simulacao.preco_projetado))
            linhas.append(f"Reduza o preço de {alvo} até {alvo_do_preco}.")
            if simulacao.preco_piso is not None:
                linhas.append(
                    f"Não desça abaixo de {enfatizar(formatar_moeda(simulacao.preco_piso))}: "
                    "é o piso que ainda compensa para você."
                )
        else:
            linhas.append(
                f"Não mexa no preço de {alvo}: a simulação não aprova o corte dentro do piso."
            )
    elif gargalo is TipoGargalo.CANCELAMENTO_ALTO:
        linhas.append(f"Investigue os cancelamentos de {alvo}: há ruptura fantasma ou atraso.")
        if consolidado is not None and consolidado.taxa_cancelamento is not None:
            linhas.append(
                f"A taxa de cancelamento está em "
                f"{formatar_percentual(consolidado.taxa_cancelamento)}."
            )
    elif gargalo is TipoGargalo.ATRITO_CHECKOUT:
        linhas.append(f"Corrija o atrito no checkout de {alvo}: revise frete e prazo exibidos.")
    else:
        linhas.append(f"Corrija o gargalo de {alvo}.")

    if impacto is not None:
        linhas.append(f"Impacto estimado: {enfatizar(formatar_moeda(impacto))}/mês.")

    participacao = diagnostico.participacao_receita
    if participacao is not None:
        linhas.append(
            f"Esse item é responsável por {enfatizar(formatar_percentual(participacao))} "
            "da receita do período."
        )
    return tuple(linhas)


def _frase_delta(delta: float, referencia: str) -> str:
    """Frase de delta percentual frente a uma referência (D4/014).

    Percentual é a forma de comparar: o valor absoluto da diferença expõe a
    régua da plataforma sem dizer mais nada ao seller. Delta zero vira
    "alinhado", e não "0,0% acima", que soaria a erro de cálculo.
    """
    pontos = delta * 100.0
    if abs(pontos) < 0.05:
        return f"Seu valor está alinhado com {referencia}."
    sentido = "acima" if pontos > 0 else "abaixo"
    return f"Você está {_decimal(abs(pontos))}% {sentido} de {referencia}."


def _decimal(valor: float) -> str:
    """Número com uma casa decimal, no separador pt-BR."""
    return f"{valor:.1f}".replace(".", ",")


def _simulacao_do_gargalo(
    diagnostico: DiagnosticoSKU, consolidado: SkuFilhoConsolidado | None
) -> ResultadoSimulacaoPreco | None:
    """Simulação de preço do gargalo, quando ele é de preço e há consolidado."""
    if diagnostico.gargalo is not TipoGargalo.PRECO_ACIMA_CONCORRENTE:
        return None
    if consolidado is None:
        return None
    from kam_agent.domain.models import PerformanceSKU

    return simular_reducao_para_vencedor(PerformanceSKU.de_consolidado(consolidado))


# --- Montagem do plano ------------------------------------------------------


def montar_plano(
    seller: Any,
    consolidados: Sequence[SkuFilhoConsolidado],
    diagnosticos: Sequence[DiagnosticoSKU],
    recomendacoes: Sequence[Recomendacao],
    data_referencia: date,
    *,
    kpis: Mapping[str, float] | None = None,
    ocasiao: str | None = None,
) -> dict[str, Any]:
    """Monta o plano serializável do contato proativo (design D2).

    Recebe o resultado do diagnóstico determinístico e o Top 3 já consolidado.
    O plano guarda, por gargalo apresentado: o diagnóstico, a recomendação, o
    consolidado de origem, a simulação de preço e a estratégia detalhada.

    A partir da 015 registra também a ocasião comercial e os produtos sazonais
    destacados (D6), de modo que o turno de aprofundamento saiba em que
    contexto a conversa começou.
    """
    por_sku = {c.sku_filho or c.sku_pai: c for c in consolidados}
    por_gargalo_sku = {(d.sku_filho or d.sku_pai): d for d in diagnosticos if d.avaliado}

    gargalos: list[dict[str, Any]] = []
    for recomendacao in recomendacoes:
        identidade = recomendacao.sku_filho or recomendacao.sku_pai
        diagnostico = por_gargalo_sku.get(identidade)
        if diagnostico is None:
            # Sem diagnóstico correspondente não há plano: a recomendação veio
            # de um SKU que a consolidação não avaliou.
            continue
        consolidado = por_sku.get(identidade)
        simulacao = _simulacao_do_gargalo(diagnostico, consolidado)
        gargalos.append(
            {
                "ordem": len(gargalos) + 1,
                "gargalo": diagnostico.gargalo.value,
                "sku_pai": diagnostico.sku_pai,
                "sku_filho": diagnostico.sku_filho,
                "nome_produto": _produto_do_consolidado(consolidado) if consolidado else None,
                "severidade": diagnostico.severidade.value,
                "acao_recomendada": diagnostico.acao_recomendada.value,
                "impacto_mensal_estimado": diagnostico.impacto_mensal_estimado,
                "motivo": diagnostico.motivo,
                "diagnostico": _serializar_diagnostico(diagnostico),
                "recomendacao": _serializar_recomendacao(recomendacao),
                "consolidado": (
                    consolidado.model_dump(mode="json") if consolidado is not None else None
                ),
                "simulacao_preco": _serializar_simulacao(simulacao),
                "guardrails": [_serializar_guardrail(g) for g in diagnostico.guardrails],
                "estrategia": list(_estrategia(diagnostico, consolidado, simulacao)),
            }
        )

    sazonais = _produtos_sazonais_do_plano(consolidados, ocasiao)
    nome = nome_exibicao(seller)
    plano: dict[str, Any] = {
        "data_referencia": data_referencia.isoformat(),
        "nome_exibicao": nome,
        #: O nome fantasia cru fica no plano para o cadastro reconstruído; quem
        #: é escrito ao seller é ``nome_exibicao``, que já passou pelo filtro de
        #: razão social e documento (change 017, design D3).
        "nome_fantasia": getattr(seller, "nome_fantasia", None),
        "nome_seller": getattr(seller, "nome_seller", None),
        "kpis": dict(kpis or {}),
        "ocasiao": ocasiao,
        "produtos_sazonais": sazonais,
        "gargalos": gargalos,
    }
    plano["mensagem_fallback"] = texto_proativo(
        nome,
        gargalos_do_plano(plano),
        ocasiao=ocasiao,
        sazonais=[s["produto"] for s in sazonais],
    )
    plano["valores_auditados"] = list(valores_auditados_do_plano(plano))
    return plano


def _produtos_sazonais_do_plano(
    consolidados: Sequence[SkuFilhoConsolidado], ocasiao: str | None
) -> list[dict[str, Any]]:
    """Produtos com aderência à ocasião, no formato serializável (D6/015)."""
    if not ocasiao:
        return []
    from kam_agent.domain.calendario_comercial import OcasaoComercial, produtos_sazonais

    try:
        enum = OcasaoComercial(ocasiao)
    except ValueError:
        return []

    return [
        {
            "sku_pai": produto.sku_pai,
            "sku_filho": produto.sku_filho,
            "produto": identidade_produto(produto.nome_produto, produto.identidade),
            "nome_produto": produto.nome_produto,
            "categoria": produto.categoria,
            "termos": list(produto.termos),
            "receita": produto.receita,
        }
        for produto in produtos_sazonais(consolidados, enum)
    ]


def gargalos_do_plano(plano: Mapping[str, Any] | None) -> tuple[GargaloNoContexto, ...]:
    """Gargalos do plano no DTO que a redação consome."""
    if not plano:
        return ()
    return tuple(
        GargaloNoContexto(
            ordem=int(g.get("ordem") or indice),
            gargalo=str(g.get("gargalo") or ""),
            produto=g.get("nome_produto"),
            sku=g.get("sku_filho") or g.get("sku_pai"),
            severidade=g.get("severidade"),
            acao=g.get("acao_recomendada"),
            impacto_estimado=g.get("impacto_mensal_estimado"),
            impacto_formatado=(
                formatar_moeda(g["impacto_mensal_estimado"])
                if g.get("impacto_mensal_estimado") is not None
                else None
            ),
            estrategia=tuple(g.get("estrategia") or ()),
        )
        for indice, g in enumerate(plano.get("gargalos") or (), start=1)
    )


def gargalo_do_plano(plano: Mapping[str, Any] | None, ordem: int) -> GargaloNoContexto | None:
    """O gargalo de uma posição do plano, com a estratégia completa."""
    for gargalo in gargalos_do_plano(plano):
        if gargalo.ordem == ordem:
            return gargalo
    return None


# --- Texto determinístico ---------------------------------------------------


def _rotulo_do_gargalo(gargalo: GargaloNoContexto) -> str:
    return _ROTULO_POR_TIPO.get(gargalo.gargalo, gargalo.gargalo)


def _rotulo_da_acao(gargalo: GargaloNoContexto) -> str:
    """Rótulo da ação do gargalo — a chave do agrupamento na abertura (D3/015)."""
    acao = gargalo.acao or ""
    return ROTULO_ACAO.get(acao, acao) or _rotulo_do_gargalo(gargalo)


@dataclass(frozen=True, slots=True)
class _GrupoDeGargalos:
    """Gargalos da abertura que pedem a mesma ação (D3/015).

    Três itens com o mesmo ajuste viram **um** comando com os três produtos. O
    impacto combinado fica ausente quando algum item não foi medido: somar o
    não medido como zero apresentaria um total que o dado não sustenta.
    """

    acao: str
    gargalos: tuple[GargaloNoContexto, ...]

    @property
    def impacto_combinado(self) -> float | None:
        impactos = [g.impacto_estimado for g in self.gargalos]
        if any(i is None for i in impactos):
            return None
        return float(sum(i for i in impactos if i is not None))

    @property
    def impacto_formatado(self) -> str | None:
        combinado = self.impacto_combinado
        return formatar_moeda(combinado) if combinado is not None else None


def _agrupar_gargalos(gargalos: Sequence[GargaloNoContexto]) -> tuple[_GrupoDeGargalos, ...]:
    """Agrupa a abertura por ação, preservando a ordem de apresentação."""
    grupos: dict[str, list[GargaloNoContexto]] = {}
    for gargalo in gargalos:
        grupos.setdefault(_rotulo_da_acao(gargalo), []).append(gargalo)
    return tuple(
        _GrupoDeGargalos(acao=acao, gargalos=tuple(itens)) for acao, itens in grupos.items()
    )


def texto_proativo(
    nome: str,
    gargalos: Iterable[GargaloNoContexto],
    *,
    ocasiao: str | None = None,
    sazonais: Iterable[str] = (),
) -> str:
    """Mensagem de abertura determinística, no tom da Nath (design D4).

    Sempre começa com a apresentação da Nath (D7/015) e termina no gancho de
    escolha. O limite de brevidade vale sobre o **corpo**: a apresentação é
    fixa e não pode ser a razão de um gargalo ser cortado.
    """
    lista = list(gargalos)
    preambulo = apresentacao_nath(nome)
    contexto_sazonal = _frase_ocasiao(ocasiao, sazonais)

    if not lista:
        corpo = (
            "Tudo bem? Olhei a sua loja no período e não vi gargalo acionável: "
            "estoque, preço e prazo estão dentro do que dá para chamar de saudável. "
            "Quer que eu te mostre o desempenho por produto para a gente achar "
            "espaço de crescimento?"
        )
        if contexto_sazonal:
            corpo = f"{contexto_sazonal} {corpo}"
        return f"{preambulo}\n\n{corpo}"

    abertura = "Dei uma olhada na sua loja e separei o que mais está custando dinheiro agora:"
    if contexto_sazonal:
        abertura = f"{contexto_sazonal} {abertura}"

    # Uma linha por **ação**, não por SKU (D3/015): dois itens com o mesmo
    # ajuste viram um comando só, com os dois produtos e o impacto somado.
    grupos = _agrupar_gargalos(lista)

    for quantidade in range(min(len(grupos), MAX_GARGALOS_ABERTURA), 0, -1):
        linhas = [abertura, ""]
        for posicao, grupo in enumerate(grupos[:quantidade], start=1):
            linhas.append(f"{posicao}. {_linha_do_grupo(grupo)}")
        linhas.extend(["", GANCHO_FINAL])
        corpo = "\n".join(linhas)
        if len(corpo) <= LIMITE_CARACTERES_PROATIVO:
            return f"{preambulo}\n\n{corpo}"

    # Um único gargalo já passou do limite: encurta a frase, sem perder o gancho.
    gargalo = lista[0]
    produto = identidade_produto(gargalo.produto, gargalo.sku)
    corpo = (
        f"Achei um gargalo na sua loja: {produto} — {_rotulo_do_gargalo(gargalo)}. "
        "Quer que eu detalhe esse primeiro?"
    )
    return f"{preambulo}\n\n{corpo}"


def _linha_do_grupo(grupo: _GrupoDeGargalos) -> str:
    """Uma linha da abertura: ação, produtos e impacto (individual ou somado)."""
    produtos = " e ".join(enfatizar(identidade_produto(g.produto, g.sku)) for g in grupo.gargalos)
    impacto = grupo.impacto_formatado
    if impacto:
        return f"{grupo.acao} de {produtos} — {enfatizar(impacto)}/mês em risco."

    individuos = "; ".join(
        f"{identidade_produto(g.produto, g.sku)}: {enfatizar(g.impacto_formatado)}/mês"
        for g in grupo.gargalos
        if g.impacto_formatado
    )
    if individuos:
        return f"{grupo.acao} de {produtos} — {individuos}."
    return f"{grupo.acao} de {produtos}."


def _frase_ocasiao(ocasiao: str | None, sazonais: Iterable[str]) -> str:
    """Frase de contexto comercial da abertura (D6/015).

    Sem ocasião, ou sem produto sazonal, não há frase: anunciar "Black Friday"
    sem um produto que se beneficie dela seria gancho vazio.
    """
    if not ocasiao:
        return ""
    from kam_agent.domain.calendario_comercial import ROTULO_OCASIAO, OcasaoComercial

    try:
        rotulo = ROTULO_OCASIAO.get(OcasaoComercial(ocasiao))
    except ValueError:
        return ""
    if not rotulo:
        return ""

    produtos = [identidade for identidade in sazonais if identidade]
    if not produtos:
        # Sem produto aderente, anunciar a data é gancho vazio: "estamos na
        # Black Friday" não diz ao seller o que fazer com isso.
        return ""
    lista = ", ".join(enfatizar(produto) for produto in produtos)
    return f"Estamos em {rotulo}, e {lista} tem tudo para aproveitar o pico de procura."


def texto_proativo_deterministico(plano: Mapping[str, Any] | None) -> str:
    """Fallback da redação proativa: o texto já gravado no plano."""
    if not plano:
        return GANCHO_FINAL
    gravado = plano.get("mensagem_fallback")
    if isinstance(gravado, str) and gravado.strip():
        return gravado
    return texto_proativo(str(plano.get("nome_exibicao") or "sua loja"), gargalos_do_plano(plano))


# --- Valores auditados ------------------------------------------------------


def _numeros_do_texto(texto: str) -> list[float]:
    """Números de uma string formatada, nas duas formas (valor e percentual)."""
    from kam_agent.adapters.llm_validation import extrair_numeros

    valores: list[float] = []
    for numero in extrair_numeros(texto):
        valores.append(numero)
        if "%" in texto:
            valores.append(numero / 100)
    return valores


def _coletar_numeros(valor: Any, destino: list[float]) -> None:
    if isinstance(valor, bool):
        return
    if isinstance(valor, (int, float)):
        destino.append(float(valor))
        return
    if isinstance(valor, str):
        destino.extend(_numeros_do_texto(valor))
        return
    if isinstance(valor, Mapping):
        for item in valor.values():
            _coletar_numeros(item, destino)
        return
    if isinstance(valor, (list, tuple)):
        for item in valor:
            _coletar_numeros(item, destino)


def valores_auditados_do_plano(plano: Mapping[str, Any] | None) -> tuple[float, ...]:
    """Todo número que a redação pode citar: o que está no plano.

    A varredura é do próprio plano, inclusive das strings já formatadas
    (``R$ 1.234,56`` → ``1234.56`` e ``12,50%`` → ``12.5`` e ``0.125``). Assim
    a fronteira numérica não afrouxa — ela apenas reconhece como auditado o que
    o plano efetivamente apresenta.
    """
    if not plano:
        return ()
    numeros: list[float] = []
    _coletar_numeros(plano, numeros)
    return tuple(numeros)


# --- Resolução da escolha do seller ----------------------------------------

#: Ordinais e dígitos que indicam posição na mensagem proativa.
_ORDINAIS: dict[str, int] = {
    "primeiro": 1,
    "primeira": 1,
    "1": 1,
    "um": 1,
    "segundo": 2,
    "segunda": 2,
    "2": 2,
    "dois": 2,
    "terceiro": 3,
    "terceira": 3,
    "3": 3,
    "tres": 3,
}

#: Palavras-chave por gargalo. A ordem é a da checagem: o mais específico
#: primeiro, para "estoque 1P" não cair em ruptura.
_PALAVRAS_POR_GARGALO: tuple[tuple[str, tuple[str, ...]], ...] = (
    (TipoGargalo.CANCELAMENTO_ALTO.value, ("cancelamento", "cancelar", "cancelou")),
    (TipoGargalo.ATRITO_CHECKOUT.value, ("funil", "checkout", "carrinho", "conversao", "atrito")),
    (TipoGargalo.LOGISTICA_PRAZO_FRETE.value, ("frete", "prazo", "logistica", "entrega")),
    (
        TipoGargalo.PRECO_ACIMA_CONCORRENTE.value,
        ("preco", "buybox", "buy box", "concorrente", "caro", "desconto"),
    ),
    (TipoGargalo.RUPTURA_CURVA_A.value, ("ruptura", "estoque", "reposicao", "cobertura", "falta")),
)

_PADRAO_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn").lower()


def _ordinal_da_mensagem(mensagem: str) -> int | None:
    """Posição pedida ("primeiro", "2", "o segundo"), se houver."""
    normalizada = _sem_acento(mensagem)
    for token in _PADRAO_TOKEN.findall(normalizada):
        posicao = _ORDINAIS.get(token)
        if posicao is not None:
            return posicao
    return None


def _por_tipo(mensagem: str, gargalos: Sequence[GargaloNoContexto]) -> GargaloNoContexto | None:
    """Gargalo citado pelo tipo ("o gargalo de estoque")."""
    normalizada = _sem_acento(mensagem)
    for tipo, palavras in _PALAVRAS_POR_GARGALO:
        if not any(palavra in normalizada for palavra in palavras):
            continue
        candidatos = [g for g in gargalos if g.gargalo == tipo]
        if candidatos:
            # O plano já está em ordem de impacto: o primeiro é o mais caro.
            return candidatos[0]
    return None


def _por_produto(mensagem: str, gargalos: Sequence[GargaloNoContexto]) -> GargaloNoContexto | None:
    """Gargalo citado pelo produto ou pelo código do SKU."""
    tokens = {token.lower() for token in _PADRAO_TOKEN.findall(_sem_acento(mensagem))}
    for gargalo in gargalos:
        if gargalo.sku and gargalo.sku.lower() in tokens:
            return gargalo
    for gargalo in gargalos:
        nome = _sem_acento(gargalo.produto or "")
        palavras = {p for p in _PADRAO_TOKEN.findall(nome) if len(p) >= 4}
        if palavras & tokens:
            return gargalo
    return None


def resolver_gargalo_proativo(mensagem: str, plano: Mapping[str, Any] | None) -> int | None:
    """Posição do gargalo escolhido pelo seller, ou ``None`` (design D5).

    Ordem dos critérios: posição explícita ("o primeiro"), tipo de gargalo
    ("o de estoque") e produto ("a ruptura da caneca"). Determinístico e
    conservador: mensagem que não identifica nenhum gargalo devolve ``None``,
    e o turno segue o fluxo reativo normal.
    """
    gargalos = gargalos_do_plano(plano)
    if not gargalos:
        return None

    ordinal = _ordinal_da_mensagem(mensagem)
    if ordinal is not None:
        for gargalo in gargalos:
            if gargalo.ordem == ordinal:
                return gargalo.ordem

    encontrado = _por_tipo(mensagem, gargalos)
    if encontrado is not None:
        return encontrado.ordem

    encontrado = _por_produto(mensagem, gargalos)
    if encontrado is not None:
        return encontrado.ordem

    return None


# --- Reconstrução para o turno de aprofundamento ---------------------------


def _desserializar_guardrails(brutos: Iterable[Mapping[str, Any]]) -> tuple:
    from kam_agent.domain.enums import ResultadoGuardrail

    return tuple(
        ResultadoGuardrailDetalhado(
            guardrail=str(b.get("guardrail") or ""),
            resultado=ResultadoGuardrail(b.get("resultado")),
            motivo=str(b.get("motivo") or ""),
        )
        for b in brutos
    )


def _desserializar_diagnostico(bruto: Mapping[str, Any]) -> DiagnosticoSKU:
    return DiagnosticoSKU(
        sku_pai=str(bruto["sku_pai"]),
        sku_filho=bruto.get("sku_filho"),
        gargalo=TipoGargalo(bruto["gargalo"]),
        severidade=Severidade(bruto["severidade"]),
        acao_recomendada=TipoRecomendacao(bruto["acao_recomendada"]),
        impacto_mensal_estimado=bruto.get("impacto_mensal_estimado"),
        motivo=str(bruto.get("motivo") or ""),
        guardrails=_desserializar_guardrails(bruto.get("guardrails") or ()),
        delta_percentual_preco=bruto.get("delta_percentual_preco"),
        delta_percentual_prazo=bruto.get("delta_percentual_prazo"),
        participacao_receita=bruto.get("participacao_receita"),
    )


def _desserializar_recomendacao(bruto: Mapping[str, Any]) -> Recomendacao:
    return Recomendacao(
        tipo=TipoRecomendacao(bruto["tipo"]),
        impacto_financeiro_estimado=float(bruto.get("impacto_financeiro_estimado") or 0.0),
        justificativa=str(bruto.get("justificativa") or ""),
        sku_pai=str(bruto["sku_pai"]),
        sku_filho=bruto.get("sku_filho"),
        gargalo=TipoGargalo(bruto.get("gargalo") or TipoGargalo.NENHUM.value),
        guardrails=_desserializar_guardrails(bruto.get("guardrails") or ()),
    )


def _desserializar_simulacao(bruto: Mapping[str, Any] | None) -> ResultadoSimulacaoPreco | None:
    if not bruto:
        return None
    from kam_agent.domain.enums import ResultadoGuardrail

    return ResultadoSimulacaoPreco(
        guardrail=str(bruto.get("guardrail") or ""),
        resultado=ResultadoGuardrail(bruto.get("resultado")),
        motivo=str(bruto.get("motivo") or ""),
        preco_projetado=bruto.get("preco_projetado"),
        rentabilidade_projetada=bruto.get("rentabilidade_projetada"),
        margem_projetada=bruto.get("margem_projetada"),
        preco_piso=bruto.get("preco_piso"),
    )


def _seller_do_plano(plano: Mapping[str, Any]) -> SellerMaster | None:
    """Cadastro mínimo do seller a partir do plano, para a saudação.

    O plano guarda o nome de exibição e o nome do seller justamente para que o
    aprofundamento não precise reler o cadastro — e a saudação continue
    dizendo o nome da loja, não "Olá!".

    O cadastro é montado com o **nome de exibição** no lugar do fantasia, e não
    com o valor cru: ``nome_exibicao`` já resolveu razão social e documento, e
    reconstruir o cadastro com o dado bruto reabriria o caminho para a Nath
    cumprimentar o seller pelo CPF (change 017, design D3).
    """
    nome = plano.get("nome_exibicao") or plano.get("nome_seller")
    if not nome:
        return None
    return SellerMaster(id_seller="", nome_seller=str(nome))


def reconstruir_do_plano(estado: Mapping[str, Any]) -> dict[str, Any]:
    """Reconstrói o estado do turno de aprofundamento a partir do plano.

    Devolve as mesmas chaves que ``no_especialista`` produz, para que
    consolidação, redação e auditoria não saibam a diferença. Nenhuma leitura
    da origem de dados acontece aqui — o plano já é o diagnóstico.
    """
    plano = estado.get(CHAVE_PROATIVO) or {}
    ordem = estado.get(CHAVE_GARGALO_FOCO)

    gargalos = plano.get("gargalos") or []
    selecionado = next((g for g in gargalos if int(g.get("ordem") or 0) == ordem), None)
    if selecionado is None:
        return {}

    diagnostico = _desserializar_diagnostico(selecionado["diagnostico"])
    recomendacao = _desserializar_recomendacao(selecionado["recomendacao"])
    simulacao = _desserializar_simulacao(selecionado.get("simulacao_preco"))
    consolidado_bruto = selecionado.get("consolidado")
    consolidado = (
        SkuFilhoConsolidado.model_validate(consolidado_bruto) if consolidado_bruto else None
    )

    return {
        "seller": _seller_do_plano(plano),
        "diagnosticos": (diagnostico,),
        "recomendacoes": (recomendacao,),
        "consolidados": (consolidado,) if consolidado is not None else (),
        "guardrails": diagnostico.guardrails,
        "simulacao_preco": simulacao,
        # A janela inteira não foi relida: os KPIs vêm do plano, para o
        # contexto não exibir agregado de uma amostra parcial.
        "kpis_auditados": dict(plano.get("kpis") or {}),
        "valores_plano": list(plano.get("valores_auditados") or ()),
        "registros": (),
    }


__all__ = [
    "CHAVE_GARGALO_FOCO",
    "CHAVE_PROATIVO",
    "GANCHO_FINAL",
    "LIMITE_CARACTERES_PROATIVO",
    "MAX_GARGALOS_ABERTURA",
    "gargalo_do_plano",
    "gargalos_do_plano",
    "montar_plano",
    "reconstruir_do_plano",
    "resolver_gargalo_proativo",
    "texto_proativo",
    "texto_proativo_deterministico",
    "valores_auditados_do_plano",
]
