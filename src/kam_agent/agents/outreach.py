"""Caso de uso do contato proativo (change 013, design D2/D3/D6).

Uma chamada faz quatro coisas, nesta ordem:

1. **Diagnostica** — a mesma leitura, consolidação e Top 3 do turno reativo.
2. **Monta o plano** — gargalos, estratégias e valores auditados, serializáveis.
3. **Redige** — pelo ``Runner`` do ADK, com a instrução de contato proativo e a
   auditoria própria, caindo no texto determinístico quando a redação reprova.
4. **Grava na sessão** — plano, turno inicial e mensagem, para o turno seguinte
   aprofundar sem recalcular.

O card é opcional: quando a renderização não está disponível ou não há
recomendação, ``card_png_base64`` é ``None`` — a resposta textual segue.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import date
from typing import Any

from kam_agent.adapters.adk_llm import (
    MockKamLlm,
    build_llm_model,
    preencher_contexto,
)
from kam_agent.adapters.adk_session import SessionStoreBridge
from kam_agent.adapters.memory_session_store import MemorySessionStore
from kam_agent.agents.adk_outreach import APP_ADK, construir_workflow_proativo
from kam_agent.agents.contexto import ContextoRedacao
from kam_agent.agents.graph import no_renderizar
from kam_agent.agents.proativo import (
    CHAVE_PROATIVO,
    gargalos_do_plano,
    montar_plano,
    texto_proativo_deterministico,
)
from kam_agent.agents.router import gargalos_por_especialista
from kam_agent.apresentacao import nome_exibicao
from kam_agent.config import Settings
from kam_agent.domain.aggregation import JANELA_PADRAO_DIAS, consolidar_janela
from kam_agent.domain.calendario_comercial import OcasaoComercial, resolver_ocasiao
from kam_agent.domain.diagnostic_engine import diagnosticar_catalogo
from kam_agent.domain.guardrails import consolidar_top3
from kam_agent.domain.models import Recomendacao
from kam_agent.ports.renderer_port import RendererPort
from kam_agent.ports.seller_data import SellerDataPort
from kam_agent.ports.session_store import SessionStorePort
from kam_agent.tools.seller_performance import resumir_performance

logger = logging.getLogger(__name__)

#: Chave do histórico de turnos na sessão (a mesma do chat).
CHAVE_TURNOS = "turnos"

#: Intenção usada no contato proativo: o diagnóstico completo, sem filtro.
INTENCAO_PROATIVO = "diagnostico"


class ContatoProativo:
    """Resultado do contato proativo, no contrato que a rota consome."""

    __slots__ = ("plano", "resposta", "card_png_base64", "correlation_id", "id_seller")

    def __init__(
        self,
        plano: dict[str, Any],
        resposta: str,
        card_png_base64: str | None,
        correlation_id: str,
        id_seller: str,
    ) -> None:
        self.plano = plano
        self.resposta = resposta
        self.card_png_base64 = card_png_base64
        self.correlation_id = correlation_id
        self.id_seller = id_seller

    @property
    def ocasiao(self) -> str | None:
        """Ocasião comercial aplicada ao plano (D6/015)."""
        return self.plano.get("ocasiao")

    def gargalos_resumo(self) -> list[dict[str, Any]]:
        """Resumo dos gargalos apresentados, para o cliente tipado."""
        return [
            {
                "ordem": gargalo.ordem,
                "gargalo": gargalo.gargalo,
                "sku": gargalo.sku,
                "nome_produto": gargalo.produto,
                "impacto_formatado": gargalo.impacto_formatado,
            }
            for gargalo in gargalos_do_plano(self.plano)
        ]


def _diagnostico_do_seller(
    porta: SellerDataPort,
    id_seller: str,
    data_referencia: date,
) -> tuple[Any, tuple, tuple, tuple[Recomendacao, ...]]:
    """Leitura, consolidação, diagnóstico e Top 3 — as etapas do turno reativo."""
    estado_base: dict[str, Any] = {"id_seller": id_seller}
    registros = resumir_performance(
        porta, estado_base, data_referencia, janela_dias=JANELA_PADRAO_DIAS
    )
    consolidados = consolidar_janela(registros, janela_dias=JANELA_PADRAO_DIAS)
    diagnosticos = diagnosticar_catalogo(consolidados)

    relevantes = gargalos_por_especialista(INTENCAO_PROATIVO)
    recomendacoes = [
        Recomendacao(
            tipo=d.acao_recomendada,
            # ``None`` continua ``None`` (D2/014): o ``or 0.0`` transformava
            # "não medido" em "zero" e contaminava o impacto combinado
            # da ação agrupada (D3/015).
            impacto_financeiro_estimado=d.impacto_mensal_estimado,
            justificativa=d.motivo,
            sku_pai=d.sku_pai,
            sku_filho=d.sku_filho,
            gargalo=d.gargalo,
            guardrails=d.guardrails,
        )
        for d in diagnosticos
        if d.avaliado
        and (not relevantes or d.gargalo in relevantes)
        and d.acao_recomendada.value != "nenhuma"
    ]
    top3 = consolidar_top3(recomendacoes)
    return porta.ler_seller(id_seller), consolidados, diagnosticos, top3


def _kpis_do_plano(consolidados: tuple) -> dict[str, float]:
    """KPIs agregados da janela, na precisão de exibição do contexto."""
    from kam_agent.apresentacao import (
        gmv_agregado,
        unidades_agregadas,
    )

    agregados: dict[str, float] = {}
    for nome, valor in (
        ("gmv", gmv_agregado(consolidados)),
        ("unidades", unidades_agregadas(consolidados)),
    ):
        if valor is not None:
            agregados[nome] = round(valor, 4)
    return agregados


def _contexto_do_contato(plano: dict[str, Any], seller: Any, id_seller: str) -> ContextoRedacao:
    """Contexto auditado que o redator proativo enxerga."""
    return ContextoRedacao(
        nome_seller=getattr(seller, "nome_seller", None),
        #: Nome de exibição, não o ``nome_fantasia`` cru (change 017, design D3).
        nome_fantasia=nome_exibicao(seller),
        kpis=dict(plano.get("kpis") or {}),
        intencao=INTENCAO_PROATIVO,
        mensagem="contato proativo",
        modo="proativo",
        gargalos_proativos=gargalos_do_plano(plano),
        ocasiao_comercial=plano.get("ocasiao"),
        # O modelo precisa ver o produto sazonal para citá-lo: instrução no
        # prompt não basta se o dado não estiver no contexto (D3/014).
        produtos_sazonais=tuple(
            str(s.get("produto") or "") for s in (plano.get("produtos_sazonais") or ())
        ),
    )


def _redigir_contato(
    plano: dict[str, Any],
    contexto: ContextoRedacao,
    settings: Settings,
    correlation_id: str,
    id_seller: str,
    modelo_injetado: Any = None,
) -> str:
    """Redige a mensagem proativa pelo ``Runner`` do ADK.

    O fallback é o texto já gravado no plano: se o pipeline falhar por qualquer
    motivo, o seller recebe a mensagem determinística — nunca um erro.
    """
    fallback = texto_proativo_deterministico(plano)

    modelo = modelo_injetado
    if modelo is None:
        modelo = MockKamLlm() if settings.llm_backend == "mock" else None
    if modelo is None:
        modelo = build_llm_model(settings, modelo=settings.llm_model_specialists)

    # Incondicional: ``preencher_contexto`` é no-op para modelo remoto, e a
    # checagem por ``isinstance`` quebraria se o módulo do mock fosse recarregado.
    preencher_contexto(modelo, contexto)

    from google.adk.runners import Runner
    from google.genai import types

    store = MemorySessionStore()
    bridge = SessionStoreBridge(store, app_name=APP_ADK)
    chave = f"proativo-{correlation_id}"
    store.gravar(
        chave,
        id_seller,
        {
            "id_seller": id_seller,
            "correlation_id": correlation_id,
            "proativo": plano,
            "contexto_redacao": contexto.model_dump_json(),
        },
    )

    def _rodar() -> str:
        grafo = construir_workflow_proativo(modelo)
        runner = Runner(app_name=APP_ADK, agent=grafo, session_service=bridge)
        mensagem = types.Content(
            role="user", parts=[types.Part(text="Escreva a mensagem de abertura.")]
        )
        for evento in runner.run(user_id=id_seller, session_id=chave, new_message=mensagem):
            if evento.error_code:
                raise RuntimeError(evento.error_message or evento.error_code)
        final = asyncio.run(
            bridge.get_session(app_name=APP_ADK, user_id=id_seller, session_id=chave)
        )
        estado = final.state if final is not None else {}
        redacao = estado.get("redacao")
        texto = redacao.get("texto") if isinstance(redacao, dict) else None
        return texto if isinstance(texto, str) and texto.strip() else fallback

    try:
        return _rodar()
    except Exception:  # noqa: BLE001 - o contato não pode falhar por redação
        logger.exception(
            "Falha na redação proativa; usando texto determinístico (correlation_id=%s)",
            correlation_id,
        )
        return fallback


def _renderizar_card(estado: dict[str, Any], renderer: RendererPort | None) -> str | None:
    """Card do contato proativo, quando há recomendações e renderização."""
    if renderer is None:
        return None
    atualizacao = no_renderizar({**estado, "renderer": renderer})
    return atualizacao.get("card_png_base64")


def iniciar_contato_proativo(
    porta: SellerDataPort,
    sessao: SessionStorePort,
    id_seller: str,
    chave_sessao: str,
    *,
    data_referencia: date | None = None,
    settings: Settings | None = None,
    renderer: RendererPort | None = None,
    modelo_injetado: Any = None,
    correlation_id: str | None = None,
    ocasiao: OcasaoComercial | None = None,
) -> ContatoProativo:
    """Executa o contato proativo e grava o plano na sessão (design D2).

    ``sessao`` é o armazenamento já resolvido pela rota, e ``id_seller`` é o
    seller autenticado — nunca vem do corpo da requisição.

    ``ocasiao`` é opcional (D6/015): informada, prevalece; ausente, é inferida
    pela data de referência.
    """
    settings = settings or Settings()
    data_referencia = data_referencia or date.today()
    correlation_id = correlation_id or str(uuid.uuid4())
    ocasiao_efetiva = resolver_ocasiao(data_referencia, ocasiao)

    seller, consolidados, diagnosticos, top3 = _diagnostico_do_seller(
        porta, id_seller, data_referencia
    )
    plano = montar_plano(
        seller,
        consolidados,
        diagnosticos,
        top3,
        data_referencia,
        kpis=_kpis_do_plano(consolidados),
        ocasiao=ocasiao_efetiva.value if ocasiao_efetiva is not None else None,
    )

    contexto = _contexto_do_contato(plano, seller, id_seller)
    resposta = _redigir_contato(
        plano, contexto, settings, correlation_id, id_seller, modelo_injetado
    )

    estado_card = {
        "id_seller": id_seller,
        "especialista": INTENCAO_PROATIVO,
        "recomendacoes": top3,
        "diagnosticos": diagnosticos,
        "consolidados": consolidados,
        "seller": seller,
        "correlation_id": correlation_id,
    }
    card = _renderizar_card(estado_card, renderer)

    plano["mensagem_inicial"] = resposta
    _gravar_na_sessao(sessao, chave_sessao, id_seller, plano, resposta, correlation_id)

    return ContatoProativo(
        plano=plano,
        resposta=resposta,
        card_png_base64=card,
        correlation_id=correlation_id,
        id_seller=id_seller,
    )


def _gravar_na_sessao(
    sessao: SessionStorePort,
    chave_sessao: str,
    id_seller: str,
    plano: dict[str, Any],
    resposta: str,
    correlation_id: str,
) -> None:
    """Grava plano e turno inicial no estado da sessão do seller.

    A sessão é a fonte de verdade do plano até o próximo contato: é dela que o
    turno seguinte reconstrói o diagnóstico sem reler a origem.
    """
    estado = sessao.ler(chave_sessao, id_seller) or {"id_seller": id_seller}
    estado[CHAVE_PROATIVO] = plano
    turnos = list(estado.get(CHAVE_TURNOS) or ())
    turnos.append({"papel": "agente", "texto": resposta})
    estado[CHAVE_TURNOS] = turnos[-12:]
    estado["correlation_id_proativo"] = correlation_id
    sessao.gravar(chave_sessao, id_seller, estado)


def ler_plano_da_sessao(
    sessao: SessionStorePort, chave_sessao: str, id_seller: str
) -> dict[str, Any] | None:
    """Plano proativo gravado na sessão, ou ``None`` quando não há."""
    estado = sessao.ler(chave_sessao, id_seller) or {}
    plano = estado.get(CHAVE_PROATIVO)
    return plano if isinstance(plano, dict) else None


__all__ = [
    "ContatoProativo",
    "iniciar_contato_proativo",
    "ler_plano_da_sessao",
]
