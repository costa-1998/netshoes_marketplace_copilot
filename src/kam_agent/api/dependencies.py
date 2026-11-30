"""Resolução de portas e configuração via dependências FastAPI (D10)."""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends, Request

from kam_agent.adapters.factory import (
    build_llm_port,
    build_renderer_port,
    build_seller_data_port,
)
from kam_agent.config import Settings
from kam_agent.ports.llm_port import LLMPort
from kam_agent.ports.renderer_port import RendererPort
from kam_agent.ports.seller_data import SellerDataPort
from kam_agent.ports.session_store import SessionStorePort


@lru_cache(maxsize=1)
def obter_settings() -> Settings:
    """Configuração resolvida uma vez por processo."""
    return Settings()


def obter_porta_dados(
    settings: Settings = Depends(obter_settings),
) -> SellerDataPort:
    """Porta de dados conforme a configuração."""
    return build_seller_data_port(settings)


def obter_porta_sessao(request: Request) -> SessionStorePort:
    """Armazenamento de sessão da aplicação, criado uma vez em ``create_app``.

    Construir um store por requisição faria cada turno começar com um
    armazenamento vazio, e o histórico nunca seria encontrado. O defeito
    existia antes desta change, mas era invisível porque o seller vinha sempre
    do header; com ``sessao_id`` como forma de retomar a conversa, ele
    quebraria todo segundo turno.
    """
    return request.app.state.sessao  # type: ignore[no-any-return]


def obter_porta_llm(
    settings: Settings = Depends(obter_settings),
) -> LLMPort:
    """Porta de LLM conforme ``LLM_BACKEND``."""
    return build_llm_port(settings)


def obter_porta_renderer(
    settings: Settings = Depends(obter_settings),
) -> RendererPort:
    """Porta de renderização conforme ``RENDERER_BACKEND``."""
    return build_renderer_port(settings)
