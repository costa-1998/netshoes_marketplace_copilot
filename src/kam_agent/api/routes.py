"""Rotas HTTP do copiloto."""

from __future__ import annotations

import logging
import uuid
from datetime import date

from fastapi import APIRouter, Body, Depends, Header, Request, Response

from kam_agent.adapters.adk_llm import vertex_ai_disponivel
from kam_agent.adapters.bigquery_adapter import bigquery_disponivel
from kam_agent.adapters.card_renderer import chromium_disponivel
from kam_agent.adapters.firestore_session import firestore_disponivel
from kam_agent.agents.contexto import TurnoConversa
from kam_agent.agents.graph import executar
from kam_agent.agents.outreach import iniciar_contato_proativo, ler_plano_da_sessao
from kam_agent.api.dependencies import (
    obter_porta_dados,
    obter_porta_renderer,
    obter_porta_sessao,
    obter_settings,
)
from kam_agent.api.schemas import (
    GargaloResumo,
    RequisicaoChat,
    RequisicaoOutreach,
    RespostaChat,
    RespostaHealth,
    RespostaOutreach,
)
from kam_agent.config import Settings
from kam_agent.domain.exceptions import SellerNaoEncontrado
from kam_agent.ports.renderer_port import RendererPort
from kam_agent.ports.seller_data import SellerDataPort
from kam_agent.ports.session_store import SessionStorePort

logger = logging.getLogger(__name__)


class FalhaInterna(RuntimeError):
    """Falha não recuperável de uma etapa, sinalizada à camada HTTP."""

    def __init__(self, detalhe: str, correlation_id: str) -> None:
        self.detalhe = detalhe
        self.correlation_id = correlation_id
        super().__init__(detalhe)


router = APIRouter()

CHAVE_SELLER = "id_seller"

#: Chave do histórico no estado da sessão (D5 da change 009).
CHAVE_TURNOS = "turnos"

#: Pares pergunta/resposta retidos por sessão. Acima disso, os mais antigos
#: saem: o contexto é de curto prazo, não um log permanente.
MAX_TURNOS_MEMORIA = 6


def _ler_turnos(
    sessao: SessionStorePort, chave_sessao: str, id_seller: str
) -> tuple[TurnoConversa, ...]:
    """Turnos recentes da sessão, como referência de assunto para o grafo."""
    estado = sessao.ler(chave_sessao, id_seller) or {}
    brutos = estado.get(CHAVE_TURNOS) or ()
    turnos: list[TurnoConversa] = []
    for bruto in brutos[-MAX_TURNOS_MEMORIA:]:
        try:
            turnos.append(TurnoConversa(**bruto))
        except Exception:  # noqa: BLE001 - turno corrompido não derruba o turno
            logger.warning("Turno inválido na sessão %s; ignorado.", chave_sessao)
    return tuple(turnos)


def _gravar_turno(
    sessao: SessionStorePort,
    chave_sessao: str,
    id_seller: str,
    mensagem: str,
    resposta: str,
) -> None:
    """Anexa o par pergunta/resposta à sessão, respeitando o limite."""
    estado = sessao.ler(chave_sessao, id_seller) or {"id_seller": id_seller}
    turnos = list(estado.get(CHAVE_TURNOS) or ())
    turnos.append({"papel": "seller", "texto": mensagem})
    turnos.append({"papel": "agente", "texto": resposta})
    estado[CHAVE_TURNOS] = turnos[-(MAX_TURNOS_MEMORIA * 2) :]
    sessao.gravar(chave_sessao, id_seller, estado)


def _resolver_sessao(
    sessao: SessionStorePort,
    chave_sessao: str | None,
    id_seller_sessao: str | None,
) -> tuple[str, str]:
    """Devolve ``(chave_sessao, id_seller)``, criando sessão se necessário.

    O seller vem da sessão (ou do header autenticado), nunca do corpo.

    Quatro casos, em ordem:

    1. chave + seller → sessão daquele seller (cria se não existir);
    2. chave sem seller → o dono da sessão é o seller (design D3);
    3. sem chave, com seller → sessão nova, com chave gerada;
    4. sem chave nem seller → erro, como antes: criar sessão não inventa seller.
    """
    if chave_sessao and id_seller_sessao:
        sessao.ler_ou_criar(chave_sessao, id_seller_sessao)
        return chave_sessao, id_seller_sessao

    if chave_sessao:
        dono = sessao.dono_da_sessao(chave_sessao)
        if dono is None:
            raise SellerNaoEncontrado("(sessão sem seller)")
        return chave_sessao, dono

    if id_seller_sessao:
        chave = str(uuid.uuid4())
        sessao.ler_ou_criar(chave, id_seller_sessao)
        return chave, id_seller_sessao

    raise SellerNaoEncontrado("(sessão sem seller)")


def _dependencias_indisponiveis(
    settings: Settings,
    porta_dados: SellerDataPort,
) -> list[str]:
    """Dependências selecionadas que não estão operacionais (design D8/D6)."""
    indisponiveis: list[str] = []
    if settings.dw_backend == "bigquery":
        ok, motivo = bigquery_disponivel(settings)
        if not ok:
            indisponiveis.append(
                f"dw_backend=bigquery ({motivo}; verifique 'gcloud auth "
                "application-default login' e o acesso ao dataset)"
            )
    if settings.memory_backend == "firestore":
        ok, motivo = firestore_disponivel(settings)
        if not ok:
            indisponiveis.append(
                f"memory_backend=firestore ({motivo}; verifique a credencial ADC e "
                "a permissão 'datastore.user' na coleção)"
            )
    if settings.llm_backend == "vertexai" and not vertex_ai_disponivel():
        indisponiveis.append(
            "llm_backend=vertexai (Application Default Credentials ausente; "
            "rode 'gcloud auth application-default login')"
        )
    if settings.renderer_backend == "playwright" and not chromium_disponivel():
        indisponiveis.append(
            "renderer_backend=playwright (Chromium ausente; rode 'playwright install chromium')"
        )
    return indisponiveis


@router.get("/health", response_model=RespostaHealth)
def health(
    settings: Settings = Depends(obter_settings),
    porta_dados: SellerDataPort = Depends(obter_porta_dados),
) -> RespostaHealth:
    """Reporta os backends em uso e dependências indisponíveis."""
    indisponiveis = _dependencias_indisponiveis(settings, porta_dados)

    return RespostaHealth(
        status="degradado" if indisponiveis else "ok",
        dw_backend=settings.dw_backend,
        memory_backend=settings.memory_backend,
        llm_backend=settings.llm_backend,
        renderer_backend=settings.renderer_backend,
        dependencias_indisponiveis=indisponiveis,
    )


@router.post("/chat", response_model=RespostaChat)
def chat(
    requisicao: RequisicaoChat,
    request: Request,
    response: Response,
    porta_dados: SellerDataPort = Depends(obter_porta_dados),
    sessao: SessionStorePort = Depends(obter_porta_sessao),
    renderer: RendererPort | None = Depends(obter_porta_renderer),
    x_sessao: str | None = Header(default=None, alias="X-Sessao"),
    x_seller: str | None = Header(default=None, alias="X-Seller-Id"),
) -> RespostaChat:
    """Executa o grafo para o seller da sessão."""
    correlation_id = requisicao.correlation_id or request.headers.get(
        "X-Correlation-Id", str(uuid.uuid4())
    )
    chave_sessao, id_seller = _resolver_sessao(sessao, x_sessao, x_seller)

    estado = executar(
        porta=porta_dados,
        id_seller=id_seller,
        mensagem=requisicao.mensagem,
        correlation_id=correlation_id,
        data_referencia=date.today(),
        renderer=renderer,
        turnos=_ler_turnos(sessao, chave_sessao, id_seller),
        # O plano proativo é o contexto do turno: com ele, a escolha do seller
        # é resolvida e o aprofundamento usa o diagnóstico já auditado (013).
        proativo=ler_plano_da_sessao(sessao, chave_sessao, id_seller),
    )

    if estado.get("erro"):
        # O grafo registra a falha no estado sem propagar a exceção bruta
        # (task 8.4); a rota converte isso em erro interno para o handler
        # global, que responde 500 sem vazar detalhe (D11).
        raise FalhaInterna(estado["erro"], correlation_id)

    # A sessão é devolvida no corpo (cliente tipado) e no header (cliente
    # HTTP genérico), para que o cliente continue o histórico no turno
    # seguinte mesmo sem ter enviado ``X-Sessao`` (design D4 da change 006).
    response.headers["X-Sessao"] = chave_sessao

    resposta = estado.get("resposta") or ""
    _gravar_turno(sessao, chave_sessao, id_seller, requisicao.mensagem, resposta)

    return RespostaChat(
        resposta=resposta,
        correlation_id=correlation_id,
        id_seller=id_seller,
        sessao_id=chave_sessao,
        especialista=estado.get("especialista"),
        total_recomendacoes=len(estado.get("recomendacoes") or ()),
        card_png_base64=estado.get("card_png_base64"),
    )


@router.post("/outreach", response_model=RespostaOutreach)
def outreach(
    request: Request,
    response: Response,
    requisicao: RequisicaoOutreach | None = Body(default=None),
    porta_dados: SellerDataPort = Depends(obter_porta_dados),
    sessao: SessionStorePort = Depends(obter_porta_sessao),
    renderer: RendererPort | None = Depends(obter_porta_renderer),
    settings: Settings = Depends(obter_settings),
    x_sessao: str | None = Header(default=None, alias="X-Sessao"),
    x_seller: str | None = Header(default=None, alias="X-Seller-Id"),
) -> RespostaOutreach:
    """Inicia o contato proativo: diagnóstico, plano na sessão e mensagem.

    Reusa as quatro regras de resolução de sessão do chat — inclusive a recusa
    de sessão de outro seller — e não altera o contrato de ``POST /chat``.

    O corpo é opcional (D6/015): sem ele, o comportamento é o da 013 e a
    ocasião comercial é inferida pela data. Com ele, a ocasião informada
    prevalece.
    """
    correlation_id = request.headers.get("X-Correlation-Id", str(uuid.uuid4()))
    chave_sessao, id_seller = _resolver_sessao(sessao, x_sessao, x_seller)

    contato = iniciar_contato_proativo(
        porta=porta_dados,
        sessao=sessao,
        id_seller=id_seller,
        chave_sessao=chave_sessao,
        data_referencia=date.today(),
        settings=settings,
        renderer=renderer,
        correlation_id=correlation_id,
        ocasiao=requisicao.ocasiao if requisicao is not None else None,
    )

    response.headers["X-Sessao"] = chave_sessao

    return RespostaOutreach(
        resposta=contato.resposta,
        correlation_id=contato.correlation_id,
        id_seller=contato.id_seller,
        sessao_id=chave_sessao,
        gargalos_resumo=[GargaloResumo(**g) for g in contato.gargalos_resumo()],
        card_png_base64=contato.card_png_base64,
        ocasiao=contato.ocasiao,
    )
