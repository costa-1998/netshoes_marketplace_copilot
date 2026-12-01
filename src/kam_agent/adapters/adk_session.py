"""Ponte entre o serviço de sessão do ADK e o ``SessionStorePort`` (design D7).

O ``SessionStorePort`` é a fonte de verdade do histórico: é ele que sobrevive a
restart com Firestore e que isola a sessão por seller. Entregar
``InMemorySessionService`` ao ``Runner`` trocaria essa garantia por conveniência
de framework — a conversa se perderia a cada instância.

Esta ponte faz o ``Runner`` enxergar o mesmo estado que a camada HTTP gerencia,
sem mudar o formato de armazenamento que o Firestore já usa.
"""

from __future__ import annotations

import copy
import time
import uuid
from typing import Any, override

from google.adk.events.event import Event
from google.adk.sessions.base_session_service import (
    BaseSessionService,
    GetSessionConfig,
    ListSessionsResponse,
)
from google.adk.sessions.session import Session

from kam_agent.agents.contexto import TurnoConversa
from kam_agent.ports.session_store import SessionStorePort

#: Chave do histórico de turnos no estado da sessão (mesma da change 009).
CHAVE_TURNOS = "turnos"

#: Papel usado nos eventos de sessão do ADK.
PAPEL_USUARIO = "user"
PAPEL_AGENTE = "model"


def turnos_do_estado(estado: dict[str, Any]) -> tuple[TurnoConversa, ...]:
    """Histórico do armazenamento no formato que o grafo consome.

    Turno corrompido é ignorado em vez de derrubar o turno inteiro — a mesma
    política da camada HTTP (change 009).
    """
    turnos: list[TurnoConversa] = []
    for bruto in estado.get(CHAVE_TURNOS) or ():
        try:
            turnos.append(TurnoConversa(**bruto))
        except Exception:  # noqa: BLE001 - turno inválido não derruba o turno
            continue
    return tuple(turnos)


def _eventos_dos_turnos(turnos: tuple[TurnoConversa, ...]) -> list[Event]:
    """Converte o histórico em eventos, para o ``Runner`` ver a conversa."""
    eventos: list[Event] = []
    for turno in turnos:
        papel = PAPEL_USUARIO if turno.papel == "seller" else PAPEL_AGENTE
        eventos.append(
            Event(
                author=turno.papel,
                content=_conteudo(papel, turno.texto),
            )
        )
    return eventos


def _conteudo(papel: str, texto: str):
    from google.genai import types

    return types.Content(role=papel, parts=[types.Part(text=texto)])


class SessionStoreBridge(BaseSessionService):
    """``BaseSessionService`` que lê e grava no ``SessionStorePort``."""

    def __init__(self, store: SessionStorePort, app_name: str = "kam") -> None:
        self._store = store
        self._app_name = app_name

    @override
    async def create_session(
        self,
        *,
        app_name: str,
        user_id: str,
        state: dict[str, Any] | None = None,
        session_id: str | None = None,
    ) -> Session:
        chave = session_id or str(uuid.uuid4())
        existente = self._store.ler_ou_criar(chave, user_id)
        if state:
            existente.update(state)
            self._store.gravar(chave, user_id, existente)
        return self._montar(chave, user_id, existente)

    @override
    async def get_session(
        self,
        *,
        app_name: str,
        user_id: str,
        session_id: str,
        config: GetSessionConfig | None = None,
    ) -> Session | None:
        estado = self._store.ler(session_id, user_id)
        if estado is None:
            return None
        sessao = self._montar(session_id, user_id, estado)
        if config and config.num_recent_events is not None:
            eventos = sessao.events[-config.num_recent_events :]
            sessao = sessao.model_copy(update={"events": eventos})
        return sessao

    @override
    async def list_sessions(
        self, *, app_name: str, user_id: str | None = None
    ) -> ListSessionsResponse:
        # A porta não expõe listagem: a aplicação sempre conhece a chave da
        # sessão (ela vem no header ou é gerada por ela).
        return ListSessionsResponse(sessions=[])

    @override
    async def delete_session(self, *, app_name: str, user_id: str, session_id: str) -> None:
        self._store.apagar(session_id)

    @override
    async def append_event(self, session: Session, event: Event) -> Event:
        """Aplica o delta de estado do evento no armazenamento.

        O histórico de turnos é preservado: quem o grava é a camada HTTP, no
        formato que o Firestore já usa. Aqui só os campos produzidos pelo
        pipeline são persistidos.
        """
        if event.partial:
            return event

        estado = self._store.ler(session.id, session.user_id) or {"id_seller": session.user_id}
        delta = dict(event.actions.state_delta or {})
        if delta:
            estado.update(copy.deepcopy(delta))
            self._store.gravar(session.id, session.user_id, estado)
        return event

    def _montar(self, chave: str, user_id: str, estado: dict[str, Any]) -> Session:
        turnos = turnos_do_estado(estado)
        return Session(
            id=chave,
            app_name=self._app_name,
            user_id=user_id,
            state=dict(estado),
            events=_eventos_dos_turnos(turnos),
            last_update_time=time.time(),
        )


__all__ = ["CHAVE_TURNOS", "SessionStoreBridge", "turnos_do_estado"]
