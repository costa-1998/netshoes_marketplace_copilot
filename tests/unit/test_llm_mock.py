"""MockLLMAdapter: determinístico e idêntico ao roteador (task 2.2)."""

from __future__ import annotations

from kam_agent.adapters.vertex_ai_adapter import MockLLMAdapter
from kam_agent.agents.router import rotear
from kam_agent.ports.llm_port import ContextoRedacao


def test_interpretacao_igual_ao_roteador() -> None:
    llm = MockLLMAdapter()
    for mensagem in ("diagnostico", "preço do concorrente", "estoque", "funil", "oi"):
        assert llm.interpretar(mensagem).intencao == rotear(mensagem)


def test_interpretacao_e_deterministica() -> None:
    llm = MockLLMAdapter()
    primeira = llm.interpretar("quero ver meu diagnostico")
    segunda = llm.interpretar("quero ver meu diagnostico")
    assert primeira == segunda


def test_intencao_preco_escolhe_simulador() -> None:
    assert MockLLMAdapter().interpretar("meu preco esta alto").ferramenta == "simular_preco_sku"


def test_intencao_diagnostico_escolhe_catalogo() -> None:
    assert (
        MockLLMAdapter().interpretar("quero ver meu diagnostico").ferramenta
        == "diagnosticar_catalogo"
    )


def test_redacao_com_recomendacoes() -> None:
    contexto = ContextoRedacao(
        nome_seller="Mary Jane Calçados",
        recomendacoes=("Repor estoque do SKU F1", "Ajustar frete do SKU F2"),
    )
    texto = MockLLMAdapter().redigir(contexto).texto
    assert "Mary Jane Calçados" in texto
    assert "Repor estoque do SKU F1" in texto


def test_redacao_sem_recomendacoes_explica_ausencia() -> None:
    texto = MockLLMAdapter().redigir(ContextoRedacao()).texto
    assert "Nenhuma recomendação" in texto


def test_redacao_inclui_detalhe_de_preco() -> None:
    contexto = ContextoRedacao(detalhe_preco="Não desça abaixo de R$ 66,67.")
    assert "66,67" in MockLLMAdapter().redigir(contexto).texto
