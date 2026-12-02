"""Ênfase em negrito no texto e no balão do simulador (change 015, design D2).

Dois lados do mesmo contrato: a Nath escreve ``**texto**`` e o simulador
precisa transformar isso em ``<strong>`` — sem deixar asterisco visível e sem
comer um asterisco solto, que é texto comum ("3 * 4", "*promoção").
"""

from __future__ import annotations

import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from kam_agent.adapters.memory_session_store import MemorySessionStore
from kam_agent.agents.contexto import SkuNoContexto
from kam_agent.api.app import create_app
from kam_agent.api.dependencies import obter_porta_dados, obter_porta_sessao, obter_settings
from kam_agent.apresentacao import enfatizar, ficha_tecnica
from kam_agent.config import Settings
from kam_agent.ports.seller_data import DadosSeller

#: A mesma expressão que o simulador usa para converter ``**x**`` em negrito.
_REGEX_DA_PAGINA = re.compile(
    r"replace\(/\\\*\\\*\(\[\^\*\\n\]\+\)\\\*\\\*/g, \"<strong>\$1</strong>\"\)"
)


def _formatar_como_o_simulador(texto: str) -> str:
    """Aplica a conversão do simulador, na ordem em que o navegador aplica."""
    return re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", texto)


# --- A função de ênfase ----------------------------------------------------


def test_enfatizar_marca_em_negrito() -> None:
    assert enfatizar("R$ 1.000,00") == "**R$ 1.000,00**"


@pytest.mark.parametrize("vazio", ["", "   ", None])
def test_enfatizar_texto_vazio_nao_vira_asterisco(vazio: str | None) -> None:
    """``****`` apareceria como asteriscos soltos no balão."""
    assert enfatizar(vazio) == ""


def test_enfatizar_apara_espacos_das_bordas() -> None:
    assert enfatizar("  7,5%  ") == "**7,5%**"


def test_ficha_tecnica_nao_enfatiza_campo_vazio() -> None:
    ficha = ficha_tecnica(SkuNoContexto(sku="F1"))
    assert "****" not in ficha


# --- A renderização do simulador ------------------------------------------


def test_negrito_duplo_vira_strong() -> None:
    assert _formatar_como_o_simulador("reduza **7,5%** hoje") == "reduza <strong>7,5%</strong> hoje"


def test_nao_sobra_asterisco_apos_converter() -> None:
    saida = _formatar_como_o_simulador("**Caneca (F1)**: **R$ 300,00**/mês")
    assert "*" not in saida
    assert saida.count("<strong>") == 2


def test_asterisco_isolado_e_texto() -> None:
    """Um asterisco sozinho não abre nem fecha ênfase."""
    assert _formatar_como_o_simulador("promoção *relâmpago*") == "promoção *relâmpago*"


def test_negrito_nao_atravessa_linha() -> None:
    """``**`` numa linha e ``**`` na outra não formam um negrito gigante."""
    saida = _formatar_como_o_simulador("**começo\nfim**")
    assert "<strong>" not in saida


def test_negrito_vazio_nao_casa() -> None:
    assert _formatar_como_o_simulador("****") == "****"


@pytest.fixture()
def html_do_simulador() -> str:
    class _PortaFalsa:
        def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
            return DadosSeller(seller=None, registros=())

        def ler_seller(self, id_seller: str):
            return None

    app = create_app(Settings(dw_backend="mock"))
    app.dependency_overrides[obter_porta_dados] = _PortaFalsa
    app.dependency_overrides[obter_porta_sessao] = lambda: MemorySessionStore(ttl_segundos=600)
    app.dependency_overrides[obter_settings] = lambda: Settings(dw_backend="mock")
    return TestClient(app).get("/simulador").text


def test_simulador_serve_a_regex_de_negrito(html_do_simulador: str) -> None:
    assert _REGEX_DA_PAGINA.search(html_do_simulador), (
        "a página precisa converter **x** em <strong>x</strong>"
    )


def test_simulador_nao_usa_a_regex_antiga_de_asterisco_unico(html_do_simulador: str) -> None:
    """A regex antiga casava ``**x**`` pelo primeiro asterisco e deixava o segundo."""
    assert "replace(/\\*([^*]+)\\*/g" not in html_do_simulador
