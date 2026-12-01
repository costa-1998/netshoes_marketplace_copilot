"""Aplicação FastAPI: criação, handler global de erros e health check."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from kam_agent.adapters.factory import build_session_store_port
from kam_agent.api.dependencies import obter_settings
from kam_agent.api.routes import router
from kam_agent.config import Settings
from kam_agent.domain.exceptions import DomainError

logger = logging.getLogger(__name__)

_MENSAGEM_GENERICA = "Falha interna ao processar a solicitação."

#: Template do simulador de conversa (change 008). Lido do pacote, não do
#: checkout: em produção o arquivo vem do wheel, onde `artifacts` o inclui.
_TEMPLATE_SIMULADOR = (
    Path(__file__).resolve().parent.parent / "templates" / "whatsapp_simulator.html"
)


def _correlation_id(request: Request) -> str:
    return request.headers.get("X-Correlation-Id") or str(uuid.uuid4())


def create_app(settings: Settings | None = None) -> FastAPI:
    """Cria a aplicação, falhando na inicialização se a configuração é inválida."""
    if settings is None:
        settings = obter_settings()

    app = FastAPI(title="KAM Virtual — Netshoes Marketplace", version="0.1.0")
    app.state.settings = settings
    # O armazenamento de sessão vive enquanto a aplicação vive. Criá-lo por
    # requisição zeraria o histórico a cada turno (change 006).
    app.state.sessao = build_session_store_port(settings)
    # A configuração resolvida na criação é a fonte de verdade do processo;
    # sem o override, as rotas leriam o cache global do ambiente.
    app.dependency_overrides[obter_settings] = lambda: settings
    app.include_router(router)

    @app.get("/", include_in_schema=False)
    def _raiz() -> RedirectResponse:
        """A raiz é a porta de entrada: leva ao simulador (design D4)."""
        return RedirectResponse(url="/simulador", status_code=307)

    @app.get("/simulador", response_class=HTMLResponse, include_in_schema=False)
    def _simulador() -> HTMLResponse:
        """Serve a página de demonstração autocontida (design D1)."""
        # Lido a cada requisição: um template ausente no pacote falha de forma
        # visível no 500, em vez de servir uma página vazia em cache.
        return HTMLResponse(_TEMPLATE_SIMULADOR.read_text(encoding="utf-8"))

    @app.exception_handler(DomainError)
    async def _erro_dominio(request: Request, exc: DomainError) -> JSONResponse:
        correlation_id = _correlation_id(request)
        logger.info("Erro de domínio (correlation_id=%s): %s", correlation_id, exc)
        return JSONResponse(
            status_code=422,
            content={"erro": str(exc), "correlation_id": correlation_id},
        )

    @app.exception_handler(Exception)
    async def _erro_inesperado(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = getattr(exc, "correlation_id", None) or _correlation_id(request)
        logger.exception("Erro inesperado (correlation_id=%s)", correlation_id)
        return JSONResponse(
            status_code=500,
            content={"erro": _MENSAGEM_GENERICA, "correlation_id": correlation_id},
        )

    return app


app = create_app()
