"""Ferramenta determinística de simulação de preço por SKU.

O seller vem **apenas** do estado da execução (guardrail #7): a assinatura
pública não expõe ``id_seller``.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

from kam_agent.domain.aggregation import JANELA_PADRAO_DIAS, consolidar_janela
from kam_agent.domain.models import PerformanceSKU
from kam_agent.domain.price_simulation import ResultadoSimulacaoPreco, simular_reducao_para_vencedor
from kam_agent.ports.seller_data import SellerDataPort
from kam_agent.tools.seller_performance import resumir_performance


def simular_preco_sku(
    porta: SellerDataPort,
    estado: Mapping[str, Any],
    sku_filho: str,
    data_fim: date,
    janela_dias: int = JANELA_PADRAO_DIAS,
) -> ResultadoSimulacaoPreco:
    """Simula a redução de preço do SKU filho do seller do estado.

    Consolida a janela do seller e simula sobre o estado consolidado do SKU,
    de modo que a decisão use o último snapshot e os totais da janela.
    """
    registros = resumir_performance(porta, estado, data_fim, janela_dias=janela_dias)
    consolidados = consolidar_janela(registros, janela_dias=janela_dias)

    for consolidado in consolidados:
        if consolidado.sku_filho == sku_filho:
            return simular_reducao_para_vencedor(PerformanceSKU.de_consolidado(consolidado))

    return ResultadoSimulacaoPreco(
        guardrail="rentabilidade_simulacao_preco",
        resultado="nao_avaliavel",
        motivo=f"SKU filho '{sku_filho}' não encontrado na janela do seller.",
    )
