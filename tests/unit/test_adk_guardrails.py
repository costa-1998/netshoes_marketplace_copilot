"""Auditoria no ``after_model_callback`` (change 012, design D5, task 6.2).

O ponto que estes testes protegem: o texto reprovado **nunca** é emitido. Não
basta a resposta final estar correta — o evento que o ``Runner`` emite não pode
carregar o texto descartado, senão um consumidor que leia eventos veria o
vazamento.
"""

from __future__ import annotations

import asyncio
from datetime import date, timedelta

import pytest
from google.adk.runners import Runner
from google.genai import types

from kam_agent.adapters.adk_llm import PortaLegadaLlm
from kam_agent.adapters.adk_session import SessionStoreBridge
from kam_agent.adapters.memory_session_store import MemorySessionStore
from kam_agent.agents.adk_pipeline import APP_ADK, construir_pipeline
from kam_agent.agents.contexto import InterpretacaoMensagem, RedacaoResposta
from kam_agent.config import Settings
from kam_agent.domain.models import PerformanceSKU
from kam_agent.ports.seller_data import DadosSeller

BASE = date(2026, 11, 27)


class _PortaFalsa:
    def __init__(self, registros: tuple[PerformanceSKU, ...] = ()) -> None:
        self._registros = registros

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        return DadosSeller(seller=None, registros=self._registros)

    def ler_seller(self, id_seller: str):
        return None


class _ModeloComTexto:
    """Modelo controlado que devolve um texto fixo na redação."""

    def __init__(self, texto: str) -> None:
        self._texto = texto
        self.contextos: list = []

    def interpretar(self, mensagem: str) -> InterpretacaoMensagem:
        from kam_agent.adapters.adk_llm import interpretacao_deterministica

        return interpretacao_deterministica(mensagem)

    def redigir(self, contexto) -> RedacaoResposta:
        self.contextos.append(contexto)
        return RedacaoResposta(texto=self._texto)


def _registro() -> PerformanceSKU:
    return PerformanceSKU(
        data=BASE - timedelta(days=1),
        id_seller="10024",
        sku_pai="P1",
        sku_filho="F1",
        categoria_curva="A",
        cobertura=1.0,
        tem_1p=False,
        receita_faturada=1000.0,
    )


def _rodar(texto: str, mensagem: str = "diagnostico"):
    """Roda o ``Runner`` real com um modelo que devolve ``texto``."""
    from kam_agent.adapters.adk_llm import preencher_mensagem

    porta = _PortaFalsa((_registro(),))
    modelo = PortaLegadaLlm(porta=_ModeloComTexto(texto))
    grafo, _ = construir_pipeline(
        porta,
        BASE,
        Settings(llm_backend="mock"),
        None,
        modelo_injetado=modelo,
    )
    preencher_mensagem(modelo, mensagem)

    store = MemorySessionStore()
    bridge = SessionStoreBridge(store, app_name=APP_ADK)
    store.gravar(
        "s1",
        "10024",
        {"id_seller": "10024", "mensagem": mensagem, "correlation_id": "c1"},
    )
    runner = Runner(app_name=APP_ADK, agent=grafo, session_service=bridge)
    eventos = list(
        runner.run(
            user_id="10024",
            session_id="s1",
            new_message=types.Content(role="user", parts=[types.Part(text=mensagem)]),
        )
    )
    final = asyncio.run(bridge.get_session(app_name=APP_ADK, user_id="10024", session_id="s1"))
    assert final is not None
    return dict(final.state), eventos


def _textos_dos_eventos(eventos) -> str:
    partes: list[str] = []
    for evento in eventos:
        if evento.content is None:
            continue
        partes.extend(p.text for p in (evento.content.parts or ()) if p.text)
    return "\n".join(partes)


def test_numero_inventado_e_substituido() -> None:
    estado, _ = _rodar("O impacto é de R$ 9.999,99/mês no SKU F1.")
    assert "9.999,99" not in estado["resposta"]
    assert "Top recomendações" in estado["resposta"]


def test_numero_inventado_nao_aparece_nem_nos_eventos() -> None:
    """A substituição acontece antes da emissão — não é filtro de saída."""
    _, eventos = _rodar("O impacto é de R$ 9.999,99/mês no SKU F1.")
    assert "9.999,99" not in _textos_dos_eventos(eventos)


def test_termo_interno_e_substituido() -> None:
    estado, _ = _rodar("O BigQuery retornou os dados do seu catálogo.")
    assert "BigQuery" not in estado["resposta"]
    assert "Top recomendações" in estado["resposta"]


def test_termo_interno_nao_aparece_nem_nos_eventos() -> None:
    _, eventos = _rodar("O BigQuery retornou os dados do seu catálogo.")
    assert "BigQuery" not in _textos_dos_eventos(eventos)


def test_texto_aprovado_chega_ao_seller() -> None:
    estado, _ = _rodar("Reponha o estoque do SKU F1 antes do próximo ciclo.")
    assert estado["resposta"].startswith("Reponha o estoque do SKU F1")


def test_texto_aprovado_nao_sofre_substituicao() -> None:
    estado, _ = _rodar("Reponha o estoque do SKU F1 antes do próximo ciclo.")
    assert "Top recomendações" not in estado["resposta"]


@pytest.mark.parametrize("termo", ["SQL", "JSON", "pipeline", "prompt", "fallback", "validador"])
def test_varios_termos_internos_sao_barrados(termo: str) -> None:
    estado, _ = _rodar(f"O {termo} mostrou o resultado do período.")
    assert termo.lower() not in estado["resposta"].lower()


def test_fallback_e_o_texto_da_intencao() -> None:
    """A substituição usa o determinístico da intenção, não um erro genérico."""
    estado, _ = _rodar("O BigQuery mostrou tudo.", mensagem="qual meu principal produto?")
    assert "principal" in estado["resposta"].lower() or "produto" in estado["resposta"].lower()
    assert "Não foi possível" not in estado["resposta"]
