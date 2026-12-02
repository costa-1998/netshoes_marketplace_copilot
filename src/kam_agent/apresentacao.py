"""Formatação pt-BR e indicadores agregados da janela (design D5).

Módulo puro, sem dependência de framework: usado tanto pelo renderizador do
card quanto pelo contexto de redação do LLM. Nada aqui decide negócio — as
funções só somam campos já consolidados e formatam para exibição.

A partir da change 014, o que este módulo expõe é **transparente ao seller**:
receita, unidades, participação na receita e variação percentual. Métricas
internas da plataforma — margem, rentabilidade, conversão, comissão — não
nascem aqui e não devem nascer em outro lugar para virar texto.
"""

from __future__ import annotations

from collections.abc import Iterable

#: Rótulo de exibição por gargalo (card e redação).
#:
#: Sem ``trava_1p`` (design D2 da 014): a presença de estoque próprio deixou de
#: ser gargalo, e o rótulo era o caminho pelo qual ela virava texto ao seller.
ROTULO_GARGALO: dict[str, str] = {
    "ruptura_curva_a": "Ruptura de estoque (Curva A)",
    "logistica_prazo_frete": "Prazo/frete abaixo do vencedor",
    "preco_acima_concorrente": "Preço acima do concorrente",
    "cancelamento_alto": "Cancelamentos acima do limite",
    "atrito_checkout": "Atrito no checkout",
    "nenhum": "Sem gargalo",
    "nao_avaliavel": "Não avaliável",
}

#: Rótulo de exibição por ação recomendada.
ROTULO_ACAO: dict[str, str] = {
    "reposicao_estoque": "Repor estoque",
    "reducao_preco": "Reduzir preço",
    "ajuste_frete_prazo": "Ajustar frete e prazo",
    "investigar_cancelamento": "Investigar cancelamentos",
    "ajuste_funil": "Ajustar funil de checkout",
    "nenhuma": "Nenhuma ação",
}


def formatar_moeda(valor: float | None) -> str:
    """Formata em reais no padrão pt-BR, preservando os centavos auditados."""
    if valor is None:
        return "R$ 0,00"
    inteiro = f"{valor:,.2f}"
    return "R$ " + inteiro.replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_percentual(valor: float | None) -> str:
    """Formata uma fração (0.0293) como percentual pt-BR (``2,93%``)."""
    if valor is None:
        return "—"
    return f"{valor * 100:.2f}%".replace(".", ",")


def gmv_agregado(consolidados: Iterable) -> float | None:
    """Receita faturada somada na janela; ``None`` quando não há base."""
    valores = [c.receita_faturada or 0.0 for c in consolidados]
    return sum(valores) if valores else None


def unidades_agregadas(consolidados: Iterable) -> float | None:
    """Unidades vendidas somadas na janela; ``None`` quando não há base."""
    consolidados = tuple(consolidados)
    if not consolidados:
        return None
    valores = [c.unidades_vendidas for c in consolidados if c.unidades_vendidas is not None]
    return sum(valores) if valores else None


def participacao_na_receita(receita: float | None, receita_total: float | None) -> float | None:
    """Fração da receita da janela que o item representa (D4 da 014).

    ``0.145`` = 14,5% da receita do período. ``None`` quando qualquer um dos
    dois não é medição — divisão por zero ou percentual sobre campo não
    preenchido não entram no card nem na redação.
    """
    if receita is None or receita_total is None or receita <= 0 or receita_total <= 0:
        return None
    return receita / receita_total


def participacao_top3(consolidados: Iterable, top3: Iterable) -> float | None:
    """Participação das recomendações consolidadas na receita da janela.

    Explica ao seller por que aqueles três itens foram priorizados: eles
    respondem por tal fatia da receita do período.
    """
    consolidados = tuple(consolidados)
    receita_total = sum(c.receita_faturada or 0.0 for c in consolidados)
    if receita_total <= 0:
        return None

    por_sku = {c.sku_filho or c.sku_pai: c.receita_faturada or 0.0 for c in consolidados}
    receita_top3 = sum(
        por_sku.get(r.sku_filho or r.sku_pai, 0.0) for r in top3 if r.sku_filho or r.sku_pai
    )
    if receita_top3 <= 0:
        return None
    return receita_top3 / receita_total


def variacao_de_navegacao(registros: Iterable) -> float | None:
    """Variação percentual de sessões contra o período anterior (D4 da 014).

    O "período anterior" são as duas metades da própria janela lida: compara a
    soma de ``sessoes`` da metade recente com a da metade antiga. Nenhum número
    absoluto de navegação é exposto — só a variação.

    Devolve ``None`` quando a janela tem menos de dois dias distintos, quando
    a metade anterior não tem sessão medida ou quando não há sessão nenhuma.
    """
    registros = tuple(registros)
    datas = sorted({r.data for r in registros})
    if len(datas) < 2:
        return None

    corte = datas[len(datas) // 2]
    antigas = [r for r in registros if r.data < corte]
    recentes = [r for r in registros if r.data >= corte]

    def _sessoes(lista: Iterable) -> float:
        return sum(r.sessoes for r in lista if r.sessoes is not None)

    total_anterior = _sessoes(antigas)
    total_recente = _sessoes(recentes)
    if total_anterior <= 0:
        return None
    return (total_recente - total_anterior) / total_anterior


# --- Ficha técnica do SKU (change 010, D6) ---------------------------------


def diagnostico_comercial(sku) -> str:
    """Uma frase comercial direta sobre o SKU, com as lentes em silêncio.

    Recebe um ``SkuNoContexto`` por duck typing para o módulo seguir sem
    depender de ``ports``. A ordem é a das lentes: ruptura antes de impacto (o
    risco imediato vem primeiro).

    Não há mais ramo de estoque próprio (D2 da 014): a trava é interna, e o
    texto ao seller fala de disponibilidade e prazo — sem nomear a razão.
    """
    estoque = getattr(sku, "estoque", None)
    if estoque is not None and estoque <= 5:
        gmv = getattr(sku, "gmv_formatado", None)
        receita = f" para um item de {gmv} de receita" if gmv else ""
        return (
            f"Atenção imediata: restam apenas {int(estoque)} unidades{receita}. "
            "Reponha agora para não perder vendas por ruptura."
        )
    impacto = getattr(sku, "impacto_formatado", None)
    if impacto:
        return (
            f"Corrija o gargalo e recupere até {impacto}/mês: cada dia parado é "
            "receita que não entra."
        )
    return "Produto sem gargalo crítico no período. Mantenha o estoque e o preço atuais."


def ficha_tecnica(sku) -> str:
    """Card textual estruturado do SKU, no formato que o WhatsApp lê bem.

    Campo ausente é omitido, nunca estimado (spec da 010). Usado pelo fallback
    do grafo e pelo mock, para os dois não divergirem.

    Sem rentabilidade e sem status de estoque próprio (D3 da 014): são métricas
    internas da plataforma, e a ficha é material que o seller encaminha.
    """
    linhas = [f"Ficha técnica — {sku.nome or sku.sku}", f"SKU: {sku.sku}"]
    if getattr(sku, "categoria_curva", None):
        linhas.append(f"Curva: {sku.categoria_curva}")
    if getattr(sku, "preco_formatado", None):
        linhas.append(f"Preço atual: {sku.preco_formatado}")
    if getattr(sku, "gmv_formatado", None):
        linhas.append(f"Receita no período: {sku.gmv_formatado}")
    if getattr(sku, "unidades", None) is not None:
        linhas.append(f"Unidades vendidas: {int(sku.unidades)}")
    if getattr(sku, "estoque", None) is not None:
        linhas.append(f"Estoque atual: {int(sku.estoque)} un.")
    if getattr(sku, "participacao_receita_formatada", None):
        linhas.append(f"Participação na receita: {sku.participacao_receita_formatada}")
    if getattr(sku, "gargalo_principal", None):
        linhas.append(f"Gargalo: {sku.gargalo_principal}")
    if getattr(sku, "impacto_formatado", None):
        linhas.append(f"Impacto estimado: {sku.impacto_formatado}/mês")
    linhas.append("")
    linhas.append(diagnostico_comercial(sku))
    return "\n".join(linhas)


FICHA_INDISPONIVEL = (
    "Não encontrei esse produto no seu catálogo. Me passe o código do SKU que você quer analisar."
)

#: Nome neutro quando a origem não traz nome fantasia nem nome do seller.
NOME_NEUTRO = "sua loja"


def nome_exibicao(seller) -> str:
    """Nome da loja para exibição: fantasia, depois seller, nunca o id.

    O ``id_seller`` é identificador de leitura, não nome de loja: exibi-lo
    ("Olá, 10026!") soaria a vazamento de sistema, e o seller não se reconhece.
    """
    if seller is None:
        return NOME_NEUTRO
    fantasia = getattr(seller, "nome_fantasia", None)
    if fantasia and str(fantasia).strip():
        return str(fantasia).strip()
    nome = getattr(seller, "nome_seller", None)
    if nome and str(nome).strip():
        return str(nome).strip()
    return NOME_NEUTRO
