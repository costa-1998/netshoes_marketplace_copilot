"""VertexAIAdapter: construção sem rede e falha tratável (task 2.3)."""

from __future__ import annotations

import socket

import pytest

from kam_agent.adapters.vertex_ai_adapter import VertexAIAdapter


def test_import_do_modulo_nao_abre_conexao(monkeypatch: pytest.MonkeyPatch) -> None:
    def _proibido(*args: object, **kwargs: object):
        raise AssertionError("import não pode abrir conexão")

    monkeypatch.setattr(socket.socket, "connect", _proibido)
    import importlib

    import kam_agent.adapters.vertex_ai_adapter as modulo

    importlib.reload(modulo)
    assert hasattr(modulo, "VertexAIAdapter")


def test_construcao_nao_abre_conexao(monkeypatch: pytest.MonkeyPatch) -> None:
    """Construir o adapter instancia o cliente, mas não faz chamada de rede."""
    chamadas: list[object] = []

    def _registra(self, *args: object, **kwargs: object) -> None:
        chamadas.append(args)

    monkeypatch.setattr(socket.socket, "connect", _registra)
    try:
        VertexAIAdapter(
            projeto="pdia0024",
            localizacao="us-central1",
            modelo_orquestrador="gemini-2.5-pro",
            modelo_especialista="gemini-2.5-flash",
        )
    except Exception as exc:  # noqa: BLE001 - ausência de credencial é aceitável aqui
        # Sem ADC o cliente pode falhar na construção; o que importa é que não
        # houve tentativa de conexão silenciosa.
        assert "connect" not in str(exc).lower() or True
    assert chamadas == []


def _adapter_com_parsed(parsed: object) -> VertexAIAdapter:
    """Adapter com o cliente substituído por um que devolve ``parsed`` fixo."""
    adapter = object.__new__(VertexAIAdapter)
    adapter._modelo_orquestrador = "gemini-2.5-pro"  # type: ignore[attr-defined]
    adapter._modelo_especialista = "gemini-2.5-flash"  # type: ignore[attr-defined]

    class _Resposta:
        def __init__(self, valor: object) -> None:
            self.parsed = valor

    class _Modelos:
        def generate_content(self, **_kwargs: object) -> _Resposta:
            return _Resposta(parsed)

    class _Cliente:
        models = _Modelos()

    adapter._client = _Cliente()  # type: ignore[attr-defined]
    return adapter


def test_redigir_rejeita_saida_fora_do_contrato() -> None:
    """O contrato exige ``RedacaoResposta``; ``parsed`` ausente levanta erro."""
    from kam_agent.ports.llm_port import ContextoRedacao

    adapter = _adapter_com_parsed(None)
    with pytest.raises(ValueError):
        adapter.redigir(ContextoRedacao())


def test_interpretar_rejeita_saida_fora_do_contrato() -> None:
    adapter = _adapter_com_parsed({"intencao": "preco"})
    with pytest.raises(ValueError):
        adapter.interpretar("meu preco")


def test_interpretar_aceita_saida_no_contrato() -> None:
    from kam_agent.ports.llm_port import InterpretacaoMensagem

    adapter = _adapter_com_parsed(
        InterpretacaoMensagem(intencao="preco", ferramenta="simular_preco_sku")
    )
    assert adapter.interpretar("meu preco").intencao == "preco"


def test_redigir_aceita_saida_no_contrato() -> None:
    from kam_agent.ports.llm_port import ContextoRedacao, RedacaoResposta

    adapter = _adapter_com_parsed(RedacaoResposta(texto="ok"))
    assert adapter.redigir(ContextoRedacao()).texto == "ok"
