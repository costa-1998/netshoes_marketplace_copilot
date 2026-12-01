"""Formatação pt-BR e KPIs agregados da janela (design D5).

Módulo puro, sem dependência de framework: usado tanto pelo renderizador do
card quanto pelo contexto de redação do LLM. Nada aqui decide negócio — as
funções só somam campos já consolidados e formatam para exibição.
"""

from __future__ import annotations

from collections.abc import Iterable

#: Rótulo de exibição por gargalo (card e redação).
ROTULO_GARGALO: dict[str, str] = {
    "ruptura_curva_a": "Ruptura de estoque (Curva A)",
    "logistica_prazo_frete": "Prazo/frete abaixo do vencedor",
    "preco_acima_concorrente": "Preço acima do concorrente",
    "cancelamento_alto": "Cancelamentos acima do limite",
    "atrito_checkout": "Atrito no checkout",
    "trava_1p": "Estoque 1P ativo",
    "nenhum": "Sem gargalo",
    "nao_avaliavel": "Não avaliável",
}

#: Rótulo de exibição por ação recomendada.
ROTULO_ACAO: dict[str, str] = {
    "reposicao_estoque": "Repor estoque",
    "reducao_preco": "Reduzir preço com margem",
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


def conversao_agregada(consolidados: Iterable) -> float | None:
    """Compras faturadas sobre cliques na janela; ``None`` sem cliques."""
    consolidados = tuple(consolidados)
    cliques = sum(c.cliques or 0.0 for c in consolidados)
    faturadas = sum(c.compras_faturadas or 0.0 for c in consolidados)
    if cliques <= 0:
        return None
    return faturadas / cliques


def rentabilidade_agregada(consolidados: Iterable) -> float | None:
    """Margem sobre receita na janela; ``None`` sem receita."""
    consolidados = tuple(consolidados)
    receita = sum(c.receita_faturada or 0.0 for c in consolidados)
    margem = sum(c.margem or 0.0 for c in consolidados)
    if receita <= 0:
        return None
    return margem / receita


# --- Ficha técnica do SKU (change 010, D6) ---------------------------------


def diagnostico_comercial(sku) -> str:
    """Uma frase comercial direta sobre o SKU, com as lentes em silêncio.

    Recebe um ``SkuNoContexto`` por duck typing para o módulo seguir sem
    depender de ``ports`` — a ordem de checagem é a prioridade das lentes:
    1P antes de ruptura (não se repõe o que a Netshoes já tem), ruptura antes
    de impacto (o risco imediato vem primeiro).
    """
    if getattr(sku, "tem_1p", False):
        return (
            "Estoque 1P ativo: o foco aqui é disponibilidade e prazo, não redução "
            "de preço — não vamos disputar a Buy Box com a própria Netshoes."
        )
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
    if getattr(sku, "rentabilidade_formatada", None):
        linhas.append(f"Rentabilidade: {sku.rentabilidade_formatada}")
    linhas.append(f"Status 1P: {'ativo' if getattr(sku, 'tem_1p', False) else 'não'}")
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
