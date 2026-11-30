"""Consolidação temporal da janela de performance por SKU (design D2).

Fluxo soma, estado lê o último snapshot. As duas listas são constantes
nomeadas para que a regra seja auditável por leitura, não por inspeção de
``if``s espalhados.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from kam_agent.domain.enums import Granularidade
from kam_agent.domain.models import PerformanceSKU, SkuFilhoConsolidado

#: Métricas que se acumulam no tempo — somadas na janela.
CAMPOS_FLUXO: tuple[str, ...] = (
    "unidades_vendidas",
    "receita_captada",
    "receita_faturada",
    "valor_de_comissao",
    "margem",
    "sessoes",
    "cliques",
    "adicao_ao_carrinho",
    "adicao_de_informacoes_de_envio",
    "adicao_de_pagamento",
    "compras_faturadas",
    "cancelamentos",
)

#: Métricas que descrevem um instante — lidas do registro de maior ``data``.
CAMPOS_ESTADO: tuple[str, ...] = (
    "estoque",
    "cobertura",
    "vmd",
    "preco_de",
    "preco_por",
    "preco_1p",
    "delta_preco",
    "prazo_medio_envio",
    "delta_prazo",
    "custo_frete",
    "tem_1p",
    "buybox_win_rate",
    "winner_avg_price",
    "winner_avg_prazo",
    "categoria_curva",
)

#: Campos textuais que acompanham o estado (do último snapshot).
CAMPOS_DESCRITIVOS: tuple[str, ...] = (
    "nome_produto",
    "categoria_do_produto",
    "percentual_de_comissao",
)

#: Janela histórica padrão, em dias.
JANELA_PADRAO_DIAS = 14


def _somar(registros: Sequence[PerformanceSKU], campo: str) -> float | None:
    """Soma o campo ignorando ausências; ``None`` só se nenhum dia fornecer."""
    valores = [getattr(r, campo) for r in registros if getattr(r, campo) is not None]
    if not valores:
        return None
    return float(sum(valores))


def _ultimo_snapshot(registros: Sequence[PerformanceSKU]) -> PerformanceSKU:
    """Registro de maior ``data``, com desempate determinístico.

    O desempate inclui o conteúdo serializado do registro: dois registros com a
    mesma data e o mesmo SKU ainda podem diferir em métricas, e a escolha não
    pode depender da ordem de entrada.
    """
    return max(
        registros,
        key=lambda r: (r.data, r.sku_filho or "", r.sku_pai, r.model_dump_json()),
    )


def _dividir(numerador: float | None, denominador: float | None) -> float | None:
    if numerador is None or denominador is None or denominador == 0:
        return None
    return numerador / denominador


def _chave(registro: PerformanceSKU) -> tuple[str, Granularidade, str]:
    identidade = registro.sku_filho if registro.granularidade is Granularidade.SKU_FILHO else None
    return (registro.id_seller, registro.granularidade, identidade or registro.sku_pai)


def consolidar_grupo(registros: Sequence[PerformanceSKU]) -> SkuFilhoConsolidado:
    """Consolida os registros de um único SKU filho (ou SKU pai)."""
    if not registros:
        raise ValueError("consolidar_grupo exige ao menos um registro")

    ultimo = _ultimo_snapshot(registros)
    datas = {r.data for r in registros}

    somados = {campo: _somar(registros, campo) for campo in CAMPOS_FLUXO}
    estado = {campo: getattr(ultimo, campo) for campo in CAMPOS_ESTADO}
    descritivos = {campo: getattr(ultimo, campo) for campo in CAMPOS_DESCRITIVOS}

    receita_faturada = somados["receita_faturada"]
    margem = somados["margem"]

    rentabilidade = _dividir(margem, receita_faturada)
    if rentabilidade is None and receita_faturada == 0:
        # Sem receita na janela: cai para a rentabilidade do último snapshot.
        rentabilidade = ultimo.rentabilidade

    return SkuFilhoConsolidado(
        id_seller=ultimo.id_seller,
        sku_pai=ultimo.sku_pai,
        sku_filho=ultimo.sku_filho,
        granularidade=ultimo.granularidade,
        data_ultimo_snapshot=ultimo.data,
        dias_na_janela=len(datas),
        **estado,
        **descritivos,
        **somados,
        taxa_conversao=_dividir(somados["compras_faturadas"], somados["cliques"]),
        rentabilidade=rentabilidade,
        taxa_cancelamento=_dividir(somados["cancelamentos"], somados["compras_faturadas"]),
    )


def consolidar_janela(
    registros: Iterable[PerformanceSKU],
    janela_dias: int = JANELA_PADRAO_DIAS,
) -> tuple[SkuFilhoConsolidado, ...]:
    """Consolida a janela em um registro por ``(seller, granularidade, sku)``.

    ``janela_dias`` é informativo: o filtro temporal é responsabilidade da
    porta de dados. O resultado é ordenado por chave para ser determinístico.
    """
    if janela_dias <= 0:
        raise ValueError("janela_dias deve ser positiva")

    grupos: dict[tuple[str, Granularidade, str], list[PerformanceSKU]] = {}
    for registro in registros:
        grupos.setdefault(_chave(registro), []).append(registro)

    return tuple(consolidar_grupo(grupos[chave]) for chave in sorted(grupos, key=str))
