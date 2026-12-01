"""LLM no pipeline: roteamento e redação com fallback determinístico (change 012).

A versão anterior testava ``no_rotear`` como nó do LangGraph. Com o ADK, o
roteamento é do ``LlmAgent`` e o mapeamento é do ``FunctionNode``; o que os
testes verificam continua sendo o comportamento: interpretação válida escolhe o
especialista, interpretação fora do contrato cai na regra determinística, e a
redação reprovada é substituída antes de chegar ao seller.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from kam_agent.agents.contexto import (
    ContextoRedacao,
    InterpretacaoMensagem,
    RedacaoResposta,
)
from kam_agent.agents.graph import executar
from kam_agent.domain.enums import TipoRecomendacao
from kam_agent.domain.models import PerformanceSKU, Recomendacao
from kam_agent.ports.seller_data import DadosSeller

BASE = date(2026, 11, 27)


class _PortaFalsa:
    def __init__(self, registros: tuple[PerformanceSKU, ...] = ()) -> None:
        self._registros = registros

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        return DadosSeller(seller=None, registros=self._registros)

    def ler_seller(self, id_seller: str):
        return None


class _LLMFixo:
    """LLM de teste com interpretação e redação controladas pelo caso.

    Implementa o contrato antigo de propósito: a fachada ``executar`` o aceita e
    o adapta ao ``BaseLlm``, que é o caminho que os chamadores legados usam.
    """

    def __init__(
        self,
        interpretacao: object = None,
        texto: str = "Resposta redigida pelo modelo.",
    ) -> None:
        self._interpretacao = interpretacao
        self._texto = texto
        self.contextos: list[ContextoRedacao] = []

    def interpretar(self, mensagem: str) -> InterpretacaoMensagem:
        if isinstance(self._interpretacao, Exception):
            raise self._interpretacao
        if self._interpretacao is None:
            from kam_agent.adapters.adk_llm import interpretacao_deterministica

            return interpretacao_deterministica(mensagem)
        return self._interpretacao  # type: ignore[return-value]

    def redigir(self, contexto: ContextoRedacao) -> RedacaoResposta:
        if isinstance(self._texto, Exception):  # type: ignore[comparison-overlap]
            raise self._texto
        self.contextos.append(contexto)
        return RedacaoResposta(texto=self._texto)


class _LLMQueFalha:
    def interpretar(self, mensagem: str) -> InterpretacaoMensagem:
        raise RuntimeError("provedor indisponível")

    def redigir(self, contexto: ContextoRedacao) -> RedacaoResposta:
        raise RuntimeError("provedor indisponível")


def _registro(dia: int = 0, sku_filho: str = "F1", **extra: object) -> PerformanceSKU:
    dados: dict[str, object] = {
        "data": BASE - timedelta(days=dia),
        "id_seller": "10024",
        "sku_pai": "P1",
        "sku_filho": sku_filho,
        "categoria_curva": "A",
        "cobertura": 1.0,
        "tem_1p": False,
        "receita_faturada": 100.0,
    }
    dados.update(extra)
    return PerformanceSKU(**dados)


# --- Roteamento ------------------------------------------------------------


def test_interpretacao_valida_define_especialista() -> None:
    llm = _LLMFixo(InterpretacaoMensagem(intencao="funil", ferramenta="diagnosticar_catalogo"))
    estado = executar(_PortaFalsa((_registro(),)), "10024", "algo sobre funil", "c1", BASE, llm=llm)
    assert estado["especialista"] == "funil"
    assert estado["ferramenta"] == "diagnosticar_catalogo"
    assert estado.get("degradacao_llm") is None


def test_interpretacao_invalida_cai_no_deterministico() -> None:
    llm = _LLMFixo(InterpretacaoMensagem(intencao="preco", ferramenta="ferramenta_inventada"))
    estado = executar(
        _PortaFalsa((_registro(),)), "10024", "meu estoque esta baixo", "c1", BASE, llm=llm
    )
    assert estado["especialista"] == "estoque"
    assert estado["ferramenta"] == "diagnosticar_catalogo"
    assert estado["degradacao_llm"] == "llm_interpretacao_invalida"


def test_interpretacao_com_intencao_desconhecida_cai_no_deterministico() -> None:
    """Intenção fora do contrato recai no roteador; "oi" agora é ``conversa``."""
    llm = _LLMFixo(InterpretacaoMensagem(intencao="financeiro", ferramenta="diagnosticar_catalogo"))
    estado = executar(_PortaFalsa((_registro(),)), "10024", "oi", "c1", BASE, llm=llm)
    assert estado["especialista"] == "conversa"
    assert estado["degradacao_llm"] == "llm_interpretacao_invalida"


def test_falha_do_provedor_cai_no_deterministico() -> None:
    estado = executar(
        _PortaFalsa((_registro(),)), "10024", "meu preco esta alto", "c1", BASE, llm=_LLMQueFalha()
    )
    assert estado["especialista"] == "preco"
    assert estado.get("resposta")


# --- Redação --------------------------------------------------------------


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


def test_redacao_valida_substitui_template() -> None:
    """Texto sem número inventado é o que chega ao seller — não o template."""
    llm = _LLMFixo(texto="Reponha o estoque do SKU F1 antes do próximo ciclo.")
    estado = executar(_PortaFalsa((_registro(),)), "10024", "diagnostico", "c1", BASE, llm=llm)
    assert estado["resposta"].startswith("Reponha o estoque do SKU F1")
    assert "Top recomendações" not in estado["resposta"]


def test_redacao_com_numero_inventado_cai_no_template() -> None:
    llm = _LLMFixo(texto="Reponha o SKU F1: impacto de R$ 9.999,99/mês.")
    estado = executar(_PortaFalsa((_registro(),)), "10024", "diagnostico", "c1", BASE, llm=llm)
    assert "9.999,99" not in estado["resposta"]
    assert "Top recomendações" in estado["resposta"]


def test_falha_de_redacao_mantem_template() -> None:
    estado = executar(
        _PortaFalsa((_registro(),)), "10024", "diagnostico", "c1", BASE, llm=_LLMQueFalha()
    )
    assert "Top recomendações" in estado["resposta"]


def test_contexto_de_redacao_nao_carrega_seller_nem_registros() -> None:
    llm = _LLMFixo(texto="ok")
    executar(_PortaFalsa((_registro(),)), "10024", "diagnostico", "c1", BASE, llm=llm)
    contexto = llm.contextos[0]
    assert "id_seller" not in contexto.model_dump()
    assert "registros" not in contexto.model_dump()


# --- LLM nunca é fonte de número ------------------------------------------


def test_llm_divergente_nao_altera_recomendacoes_nem_diagnosticos() -> None:
    llm = _LLMFixo(texto="Impacto de R$ 9.999,99/mês no SKU F1.")
    estado = executar(_PortaFalsa((_registro(),)), "10024", "diagnostico", "c1", BASE, llm=llm)
    assert estado.get("erro") is None
    impacto = estado["recomendacoes"][0].impacto_financeiro_estimado
    assert impacto != 9999.99
    # O número inventado não chega ao seller: a redação foi descartada.
    assert "9.999,99" not in (estado.get("resposta") or "")


def test_recomendacoes_vem_da_ferramenta_mesmo_com_llm() -> None:
    llm = _LLMFixo()
    estado = executar(_PortaFalsa((_registro(),)), "10024", "diagnostico", "c1", BASE, llm=llm)
    assert len(estado["diagnosticos"]) == 1
    assert estado["diagnosticos"][0].sku_filho == "F1"


@pytest.mark.parametrize("mensagem", ["diagnostico", "preco", "estoque", "funil", "oi"])
def test_redacao_do_mock_nao_introduz_numero_inventado(mensagem: str) -> None:
    from kam_agent.adapters.adk_llm import MockKamLlm

    estado = executar(_PortaFalsa((_registro(),)), "10024", mensagem, "c1", BASE, llm=MockKamLlm())
    assert estado.get("erro") is None
    assert estado.get("resposta")


def test_redacao_do_mock_nao_duplica_numeracao() -> None:
    """O contexto já é numerado pelo template; numerar de novo gerava '1. 1. ...'."""
    from kam_agent.adapters.adk_llm import MockKamLlm

    estado = executar(
        _PortaFalsa((_registro(),)), "10024", "diagnostico", "c1", BASE, llm=MockKamLlm()
    )
    resposta = estado.get("resposta") or ""
    assert "1. 1." not in resposta
    assert "2. 2." not in resposta
    assert resposta.count("1. ") == 1


def test_contexto_recebe_descricao_sem_numeracao() -> None:
    """A numeração é do apresentador, não do contexto auditado."""
    llm = _LLMFixo(texto="ok")
    executar(_PortaFalsa((_registro(),)), "10024", "diagnostico", "c1", BASE, llm=llm)
    contexto = llm.contextos[0]
    assert contexto.recomendacoes
    assert not contexto.recomendacoes[0].startswith("1.")
