"""Ferramenta determinística de diagnóstico do catálogo.

O seller vem **apenas** do estado da execução (guardrail #7): a assinatura
pública não expõe ``id_seller``.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

from kam_agent.domain.aggregation import JANELA_PADRAO_DIAS, consolidar_janela
from kam_agent.domain.diagnostic_engine import DiagnosticoSKU, diagnosticar_catalogo
from kam_agent.ports.seller_data import SellerDataPort
from kam_agent.tools.seller_performance import resumir_performance


def diagnosticar_catalogo_do_seller(
    porta: SellerDataPort,
    estado: Mapping[str, Any],
    data_fim: date,
    janela_dias: int = JANELA_PADRAO_DIAS,
) -> tuple[DiagnosticoSKU, ...]:
    """Consolida a janela do seller do estado e diagnostica cada SKU filho."""
    registros = resumir_performance(porta, estado, data_fim, janela_dias=janela_dias)
    consolidados = consolidar_janela(registros, janela_dias=janela_dias)
    return diagnosticar_catalogo(consolidados)
