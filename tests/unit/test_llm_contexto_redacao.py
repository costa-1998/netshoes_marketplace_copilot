"""Composição contexto → redação → validação numérica (change 005, design D2/D4).

O defeito que motivou a change vivia **entre** os adapters: o contexto
produzia um KPI fracionário, o modelo repetia o valor e o extrator o partia em
dois. Testar o extrator isolado ou o contexto isolado não cobria essa junção —
por isso ela tem teste próprio.
"""

from __future__ import annotations

from datetime import date, timedelta

from kam_agent.agents.graph import PRECISAO_KPI, no_consolidar
from kam_agent.domain.aggregation import consolidar_janela
from kam_agent.domain.enums import TipoRecomendacao
from kam_agent.domain.models import PerformanceSKU, Recomendacao
from kam_agent.ports.llm_port import ContextoRedacao, InterpretacaoMensagem, RedacaoResposta
from kam_agent.ports.seller_data import DadosSeller

BASE = date(2026, 11, 27)


class _PortaFalsa:
    def __init__(self, registros: tuple[PerformanceSKU, ...] = ()) -> None:
        self._registros = registros

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        return DadosSeller(seller=None, registros=self._registros)

    def ler_seller(self, id_seller: str):
        return None


class _LLMQueEcoa:
    """Redige repetindo os KPIs do contexto — o que o modelo real fez.

    A primeira versão citava o valor como recebido; é exatamente o caminho que
    reprovava antes da correção do extrator.
    """

    def __init__(self, forma: str = "contexto") -> None:
        self._forma = forma
        self.contextos: list[ContextoRedacao] = []

    def interpretar(self, mensagem: str) -> InterpretacaoMensagem:
        return InterpretacaoMensagem(intencao="diagnostico", ferramenta="diagnosticar_catalogo")

    def redigir(self, contexto: ContextoRedacao) -> RedacaoResposta:
        self.contextos.append(contexto)
        conversao = contexto.kpis.get("conversao")
        if conversao is None:
            return RedacaoResposta(texto="Catálogo sem gargalos acionáveis no período.")
        if self._forma == "bruta":
            # Simula o modelo recomputando a partir dos mesmos dados.
            conversao = 0.018377065422352904
        return RedacaoResposta(
            texto=f"A taxa de conversão do catálogo é {conversao} no período analisado."
        )


def _registro(**extra: object) -> PerformanceSKU:
    dados: dict[str, object] = {
        "data": BASE - timedelta(days=1),
        "id_seller": "10024",
        "sku_pai": "P1",
        "sku_filho": "F1",
        "categoria_curva": "A",
        "cobertura": 1.0,
        "tem_1p": False,
        "receita_faturada": 100.0,
        # 1 compra / 54 cliques = 0.0185185185... — fração com muitas casas.
        "compras_faturadas": 1.0,
        "cliques": 54.0,
    }
    dados.update(extra)
    return PerformanceSKU(**dados)


def _top3() -> tuple[Recomendacao, ...]:
    return (
        Recomendacao(
            tipo=TipoRecomendacao.REPOSICAO_ESTOQUE,
            impacto_financeiro_estimado=1234.56,
            justificativa="teste",
            sku_pai="P1",
            sku_filho="F1",
        ),
    )


def _estado(llm: object, registros: tuple[PerformanceSKU, ...]) -> dict:
    return {
        "id_seller": "10024",
        "mensagem": "diagnostico",
        "correlation_id": "c1",
        "llm": llm,
        "registros": registros,
        "consolidados": consolidar_janela(registros),
        "recomendacoes": _top3(),
    }


def test_contexto_limita_precisao_do_kpi() -> None:
    """O modelo não recebe o ruído de IEEE 754 — recebe a forma de exibição."""
    llm = _LLMQueEcoa()
    no_consolidar(_estado(llm, (_registro(),)))  # type: ignore[arg-type]
    conversao = llm.contextos[0].kpis["conversao"]
    assert conversao == round(1 / 54, PRECISAO_KPI)
    assert conversao != 1 / 54


def test_redacao_citando_valor_do_contexto_e_aceita() -> None:
    """Regressão do smoke test: antes, esta redação era descartada."""
    llm = _LLMQueEcoa(forma="contexto")
    resultado = no_consolidar(_estado(llm, (_registro(),)))  # type: ignore[arg-type]
    assert "Top recomendações" not in resultado["resposta"]
    assert "taxa de conversão" in resultado["resposta"]


def test_redacao_citando_valor_bruto_tambem_e_aceita() -> None:
    """O conjunto auditado carrega as duas formas; citar a bruta não reprova."""
    llm = _LLMQueEcoa(forma="bruta")
    resultado = no_consolidar(_estado(llm, (_registro(),)))  # type: ignore[arg-type]
    assert "Top recomendações" not in resultado["resposta"]
    assert "0.018377065422352904" in resultado["resposta"]


def test_valor_fora_do_auditado_ainda_cai_no_template() -> None:
    """Limitar a precisão não pode abrir o guardrail para número inventado."""

    class _LLMInventor(_LLMQueEcoa):
        def redigir(self, contexto: ContextoRedacao) -> RedacaoResposta:
            self.contextos.append(contexto)
            return RedacaoResposta(texto="A conversão é 0.0999 no período analisado.")

    resultado = no_consolidar(_estado(_LLMInventor(), (_registro(),)))  # type: ignore[arg-type]
    assert "Top recomendações" in resultado["resposta"]
    assert "0.0999" not in resultado["resposta"]
