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
