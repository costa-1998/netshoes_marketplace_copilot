"""Ponte entre a sessão do ADK e o ``SessionStorePort`` (design D7, task 6.4).

O que se verifica: o histórico sobrevive ao turno, o isolamento por seller é
respeitado, e o formato gravado continua sendo ``turnos`` — o mesmo que o
Firestore já usa. Se a ponte trocasse esse formato, a memória em produção
quebraria sem nenhum teste de pipeline acusar.
"""

from __future__ import annotations

import asyncio

import pytest

from kam_agent.adapters.adk_session import (
    CHAVE_TURNOS,
    SessionStoreBridge,
    turnos_do_estado,
)
from kam_agent.adapters.memory_session_store import MemorySessionStore
from kam_agent.agents.contexto import TurnoConversa


def _bridge() -> tuple[MemorySessionStore, SessionStoreBridge]:
    store = MemorySessionStore(ttl_segundos=600)
    return store, SessionStoreBridge(store, app_name="kam_copiloto")


def test_cria_sessao_no_armazenamento() -> None:
    store, bridge = _bridge()
    sessao = asyncio.run(
        bridge.create_session(app_name="kam_copiloto", user_id="10024", session_id="s1")
    )
    assert sessao.id == "s1"
    assert sessao.user_id == "10024"
    assert store.ler("s1", "10024") is not None


def test_get_session_devolve_none_para_sessao_inexistente() -> None:
    _, bridge = _bridge()
    assert asyncio.run(bridge.get_session(app_name="a", user_id="10024", session_id="nada")) is None


def test_historico_de_turnos_vira_eventos() -> None:
    store, bridge = _bridge()
    store.gravar(
        "s1",
        "10024",
        {
            "id_seller": "10024",
            CHAVE_TURNOS: [
                {"papel": "seller", "texto": "qual meu principal produto?"},
                {"papel": "agente", "texto": "É o Conjunto Santos."},
            ],
        },
    )
    sessao = asyncio.run(bridge.get_session(app_name="a", user_id="10024", session_id="s1"))
    assert sessao is not None
    assert len(sessao.events) == 2
    assert sessao.events[0].content.role == "user"
    assert sessao.events[1].content.role == "model"


def test_turno_anterior_chega_ao_proximo_turno() -> None:
    """A memória que a rota grava é a mesma que o ``Runner`` enxerga."""
    store, bridge = _bridge()
    store.gravar(
        "s1",
        "10024",
        {"id_seller": "10024", CHAVE_TURNOS: [{"papel": "seller", "texto": "oi"}]},
    )
    sessao = asyncio.run(bridge.get_session(app_name="a", user_id="10024", session_id="s1"))
    assert sessao is not None
    assert sessao.events[0].content.parts[0].text == "oi"


def test_append_event_persiste_o_delta_de_estado() -> None:
    from google.adk.events.event import Event
    from google.adk.events.event_actions import EventActions

    store, bridge = _bridge()
    asyncio.run(bridge.create_session(app_name="a", user_id="10024", session_id="s1"))
    sessao = asyncio.run(bridge.get_session(app_name="a", user_id="10024", session_id="s1"))
    assert sessao is not None

    evento = Event(author="validar", actions=EventActions(state_delta={"resposta": "ok"}))
    asyncio.run(bridge.append_event(sessao, evento))

    estado = store.ler("s1", "10024")
    assert estado is not None
    assert estado["resposta"] == "ok"


def test_append_event_preserva_o_historico_de_turnos() -> None:
    """Quem grava ``turnos`` é a camada HTTP; a ponte não pode apagá-los."""
    from google.adk.events.event import Event
    from google.adk.events.event_actions import EventActions

    store, bridge = _bridge()
    store.gravar(
        "s1",
        "10024",
        {
            "id_seller": "10024",
            CHAVE_TURNOS: [{"papel": "seller", "texto": "oi"}],
        },
    )
    sessao = asyncio.run(bridge.get_session(app_name="a", user_id="10024", session_id="s1"))
    assert sessao is not None
    asyncio.run(
        bridge.append_event(sessao, Event(actions=EventActions(state_delta={"resposta": "ok"})))
    )
    estado = store.ler("s1", "10024")
    assert estado is not None
    assert estado[CHAVE_TURNOS][0]["texto"] == "oi"


def test_sessao_de_outro_seller_nao_e_servida() -> None:
    """O escopo por seller é do armazenamento, e a ponte o respeita."""
    store, bridge = _bridge()
    store.gravar("s1", "10024", {"id_seller": "10024"})
    assert asyncio.run(bridge.get_session(app_name="a", user_id="99999", session_id="s1")) is None


def test_delete_session_apaga_do_armazenamento() -> None:
    store, bridge = _bridge()
    asyncio.run(bridge.create_session(app_name="a", user_id="10024", session_id="s1"))
    asyncio.run(bridge.delete_session(app_name="a", user_id="10024", session_id="s1"))
    assert store.ler("s1", "10024") is None


def test_list_sessions_nao_inventa_sessoes() -> None:
    """A porta não lista; devolver vazio é mais honesto que fingir suporte."""
    _, bridge = _bridge()
    resultado = asyncio.run(bridge.list_sessions(app_name="a", user_id="10024"))
    assert resultado.sessions == []


def test_turno_corrompido_e_ignorado() -> None:
    """Um turno inválido não derruba o turno inteiro — mesma política da rota."""
    turnos = turnos_do_estado(
        {CHAVE_TURNOS: [{"papel": "seller"}, {"papel": "seller", "texto": "ok"}]}
    )
    assert turnos == (TurnoConversa(papel="seller", texto="ok"),)


@pytest.mark.parametrize("num_recent", [1, 2])
def test_get_session_respeita_num_recent_events(num_recent: int) -> None:
    from google.adk.sessions.base_session_service import GetSessionConfig

    store, bridge = _bridge()
    store.gravar(
        "s1",
        "10024",
        {
            "id_seller": "10024",
            CHAVE_TURNOS: [
                {"papel": "seller", "texto": "um"},
                {"papel": "agente", "texto": "dois"},
                {"papel": "seller", "texto": "três"},
            ],
        },
    )
    sessao = asyncio.run(
        bridge.get_session(
            app_name="a",
            user_id="10024",
            session_id="s1",
            config=GetSessionConfig(num_recent_events=num_recent),
        )
    )
    assert sessao is not None
    assert len(sessao.events) == num_recent
