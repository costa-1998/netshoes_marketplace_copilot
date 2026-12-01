"""Modelo remoto: construção sem rede e seleção por configuração (change 012).

O adapter ``VertexAIAdapter`` saiu junto com a ``LLMPort``: o modelo remoto é o
``Gemini`` do ADK. O que continua valendo é a garantia que estes testes
protegiam — construir o modelo não abre conexão, e a configuração inválida
falha nomeando os valores aceitos.
"""

from __future__ import annotations

import socket

import pytest

from kam_agent.adapters.adk_llm import (
    MODELO_LOCAL,
    build_llm_model,
    vertex_ai_disponivel,
)
from kam_agent.config import Settings


def test_import_do_modulo_nao_abre_conexao(monkeypatch: pytest.MonkeyPatch) -> None:
    def _proibido(*args: object, **kwargs: object):
        raise AssertionError("import não pode abrir conexão")

    monkeypatch.setattr(socket.socket, "connect", _proibido)
    import importlib

    import kam_agent.adapters.adk_llm as modulo

    importlib.reload(modulo)
    assert hasattr(modulo, "build_llm_model")


def test_construcao_do_modelo_remoto_nao_abre_conexao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O ``Gemini`` do ADK carrega credencial preguiçosamente, não conecta."""
    chamadas: list[object] = []

    def _registra(self, *args: object, **kwargs: object) -> None:
        chamadas.append(args)

    monkeypatch.setattr(socket.socket, "connect", _registra)
    modelo = build_llm_model(Settings(llm_backend="vertexai"))
    assert modelo is not None
    assert chamadas == []


def test_backend_mock_devolve_o_modelo_local() -> None:
    # Importado aqui: o teste de reload acima recria as classes do módulo.
    import kam_agent.adapters.adk_llm as modulo

    modelo = modulo.build_llm_model(Settings(llm_backend="mock"))
    assert isinstance(modelo, modulo.MockKamLlm)
    assert modelo.model == MODELO_LOCAL


def test_backend_desconhecido_falha_listando_os_aceitos() -> None:
    settings = Settings.model_construct(llm_backend="openai")
    with pytest.raises(ValueError) as exc:
        build_llm_model(settings)
    mensagem = str(exc.value)
    assert "mock" in mensagem and "vertexai" in mensagem


def test_modelo_remoto_usa_o_nome_configurado() -> None:
    modelo = build_llm_model(
        Settings(llm_backend="vertexai", llm_model_orchestrator="gemini-2.5-flash"),
        modelo="gemini-2.5-flash",
    )
    assert modelo.model == "gemini-2.5-flash"  # type: ignore[attr-defined]


def test_vertex_ai_disponivel_nao_levanta() -> None:
    """A checagem do ``/health`` devolve bool, nunca exceção."""
    assert isinstance(vertex_ai_disponivel(), bool)
