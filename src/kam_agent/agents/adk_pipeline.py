"""Pipeline do copiloto em Google ADK (change 012, design D1–D5).

O fluxo é o mesmo da versão LangGraph — validar → rotear → especialista →
consolidar → renderizar — montado com as primitivas do ``google-adk``:

- ``FunctionNode`` para as etapas puras (validação, mapeamento de intenção,
  consolidação e renderização);
- ``FunctionTool`` para o especialista determinístico, que lê o seller do
  estado e grava os valores auditados;
- ``LlmAgent`` para a interpretação estruturada e para a redação, com as
  instruções carregadas dos ``.txt`` do pacote;
- ``after_model_callback`` para a auditoria numérica e de caixa preta, que
  **substitui** a resposta reprovada antes de ela ser emitida.

O encaminhamento por intenção é declarado no grafo: o modelo classifica, mas
não escolhe o próximo passo.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any

from google.adk.agents import LlmAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models import BaseLlm, LlmResponse
from google.adk.workflow import DEFAULT_ROUTE, START, FunctionNode, Workflow
from google.genai import types
from pydantic import BaseModel

from kam_agent.adapters.adk_llm import (
    MockKamLlm,
    build_llm_model,
    interpretacao_deterministica,
    preencher_contexto,
)
from kam_agent.adapters.llm_validation import (
    validar_numeros_da_redacao,
    validar_sem_vazamento,
    validar_tom_da_redacao,
)
from kam_agent.agents.adk_tools import construir_tools
from kam_agent.agents.contexto import (
    ContextoRedacao,
    InterpretacaoMensagem,
    RedacaoResposta,
    TurnoConversa,
)
from kam_agent.agents.graph import (
    FERRAMENTAS_CONHECIDAS,
    _contexto_redacao,
    _skus_auditados,
    _texto_deterministico,
    _valores_auditados,
    no_consolidar,
    no_validar,
)
from kam_agent.agents.router import INTENCOES_DO_CONTRATO, rotear
from kam_agent.agents.state import EstadoAgente
from kam_agent.config import Settings
from kam_agent.ports.renderer_port import RendererPort
from kam_agent.ports.seller_data import SellerDataPort
from kam_agent.prompts import carregar

if TYPE_CHECKING:
    from google.adk.models.llm_request import LlmRequest

logger = logging.getLogger(__name__)

#: Instruções do modelo (change 011).
NOME_PROMPT_ROTEADOR = "router_instructions.txt"
NOME_PROMPT_CONSULTIVO = "kam_consultative_instructions.txt"

#: Nome da aplicação/sessão no ADK. Fixo: o escopo real é (sessão, seller).
APP_ADK = "kam_copiloto"

#: Nomes dos nós, iguais aos das etapas para o log e os testes.
NO_VALIDAR = "validar"
NO_ROTEAR = "rotear"
NO_MAPEAR = "mapear"
NO_ESPECIALISTA = "especialista"
NO_CONSOLIDAR = "consolidar"
NO_REDIGIR = "redigir"
NO_RENDERIZAR = "renderizar"


@dataclass
class ResultadoPipeline:
    """Estado final e eventos do turno."""

    estado: EstadoAgente
    eventos: list[Any]


def _estado_da(ctx: CallbackContext | Any) -> dict[str, Any]:
    """Vista em ``dict`` do estado da sessão, com os turnos já tipados.

    O estado do ADK só carrega valores serializáveis, então ``turnos`` chega
    como lista de ``dict``. As etapas determinísticas esperam
    ``TurnoConversa``; a normalização fica aqui, uma vez, em vez de em cada nó.
    """
    bruto = ctx.state.to_dict() if hasattr(ctx.state, "to_dict") else dict(ctx.state)
    estado = dict(bruto)
    turnos = estado.get("turnos")
    if isinstance(turnos, list):
        estado["turnos"] = tuple(TurnoConversa(**t) if isinstance(t, dict) else t for t in turnos)
    return estado


def _como_dict(valor: Any) -> dict[str, Any]:
    """Normaliza o que o ``output_key`` gravou para ``dict``.

    Dependendo de como o modelo devolveu, o estado guarda o modelo Pydantic ou
    o JSON cru — os dois são válidos, e o mapeamento não deve depender de qual.
    """
    if isinstance(valor, dict):
        return valor
    if isinstance(valor, BaseModel):
        return valor.model_dump()
    if isinstance(valor, str):
        try:
            carregado = json.loads(valor)
        except json.JSONDecodeError:
            return {}
        return carregado if isinstance(carregado, dict) else {}
    return {}


# --- Instruções por callable (design D4) -----------------------------------


def instrucao_roteador(ctx: Any) -> str:
    """Instrução do orquestrador, já formatada.

    Callable, e não template: o ADK interpolava ``{...}`` contra o estado, e o
    contexto auditado é JSON — as chaves colidiriam com variáveis de template.
    Devolver o texto pronto elimina a colisão.
    """
    estado = _estado_da(ctx)
    return carregar(NOME_PROMPT_ROTEADOR).format(
        intencoes=", ".join(INTENCOES_DO_CONTRATO),
        mensagem=estado.get("mensagem") or "",
    )


def instrucao_redator(ctx: Any) -> str:
    """Instrução do redator, com o contexto auditado já serializado."""
    estado = _estado_da(ctx)
    contexto = estado.get("contexto_redacao")
    return carregar(NOME_PROMPT_CONSULTIVO).format(
        intencao=estado.get("especialista") or "diagnostico",
        pergunta=estado.get("mensagem") or "(não informada)",
        contexto=contexto if isinstance(contexto, str) else ContextoRedacao().model_dump_json(),
    )


# --- Nós puros -------------------------------------------------------------


def no_validar_adk(ctx: Any, node_input: Any) -> None:
    """Valida o estado inicial e decide se o fluxo pode seguir.

    Devolve ``None`` de propósito: o retorno de um nó vira o ``node_input`` do
    seguinte, e o ADK serializa esse valor em JSON para montar a mensagem do
    agente. Estado de negócio tem objetos de domínio (``Recomendacao``, por
    exemplo) que não são JSON — o estado da sessão é o canal, não o retorno.
    """
    estado = _estado_da(ctx)
    for chave, valor in no_validar(estado).items():  # type: ignore[arg-type]
        ctx.state[chave] = valor


def no_mapear(ctx: Any, node_input: Any) -> None:
    """Converte a interpretação em rota, validando contra o contrato.

    A intenção que não está no contrato cai na rota padrão — o grafo não tem
    aresta para ela, e ``DEFAULT_ROUTE`` a recebe.

    A rota vai em ``ctx.route``, e não no retorno: o retorno de um nó é o
    ``node_input`` do próximo, e o especialista é um ``ToolNode``, que exige
    dicionário de argumentos. Devolver a intenção como texto quebraria a
    chamada da ferramenta.
    """
    estado = _estado_da(ctx)

    # Aprofundamento proativo (change 013): o seller escolheu um gargalo do
    # plano. A escolha foi resolvida deterministicamente na fachada, e a rota
    # é a do especialista daquele gargalo — o modelo não decide qual plano
    # aplicar, do mesmo modo que não escolhe o SKU da simulação.
    if estado.get("gargalo_foco") is not None:
        intencao = _especialista_do_gargalo(estado)
        ctx.state["especialista"] = intencao
        ctx.state["ferramenta"] = "diagnosticar_catalogo"
        ctx.route = intencao if intencao in INTENCOES_DO_CONTRATO else "diagnostico"
        return

    # A interpretação chega como ``node_input``: o ADK entrega o retorno do nó
    # anterior ao seguinte. O estado é o fallback, porque o ``output_key`` do
    # agente também pode tê-la gravado lá.
    interpretacao = _como_dict(node_input) or _como_dict(estado.get("interpretacao"))
    intencao = interpretacao.get("intencao")
    ferramenta = interpretacao.get("ferramenta")

    if intencao not in INTENCOES_DO_CONTRATO or ferramenta not in FERRAMENTAS_CONHECIDAS:
        intencao = rotear(estado.get("mensagem") or "")
        ferramenta = interpretacao_deterministica(estado.get("mensagem") or "").ferramenta
        ctx.state["degradacao_llm"] = "llm_interpretacao_invalida"

    ctx.state["especialista"] = intencao
    ctx.state["ferramenta"] = ferramenta
    ctx.route = intencao


def _especialista_do_gargalo(estado: dict[str, Any]) -> str:
    """Especialista que aprofunda o gargalo escolhido, pelo tipo do gargalo.

    A rota de preço continua indo para a simulação — mas a simulação já está no
    plano, e ``no_especialista`` a reconstrói de lá. O que muda é só o rótulo
    do especialista, que decide o formato da resposta.
    """
    from kam_agent.agents.proativo import gargalo_do_plano
    from kam_agent.domain.enums import TipoGargalo

    gargalo = gargalo_do_plano(estado.get("proativo"), estado.get("gargalo_foco"))
    if gargalo is None:
        return "diagnostico"

    por_tipo = {
        TipoGargalo.PRECO_ACIMA_CONCORRENTE.value: "preco",
        TipoGargalo.RUPTURA_CURVA_A.value: "estoque",
        TipoGargalo.ATRITO_CHECKOUT.value: "funil",
        TipoGargalo.CANCELAMENTO_ALTO.value: "funil",
        TipoGargalo.LOGISTICA_PRAZO_FRETE.value: "diagnostico",
    }
    return por_tipo.get(gargalo.gargalo, "diagnostico")


def no_consolidar_adk(ctx: Any, node_input: Any) -> None:
    """Aplica guardrails, monta o Top 3 e prepara o contexto de redação."""
    estado = _estado_da(ctx)
    if estado.get("erro"):
        return

    atualizacao = no_consolidar(estado)  # type: ignore[arg-type]
    for chave, valor in atualizacao.items():
        ctx.state[chave] = valor

    # Contexto e texto determinístico já ficam prontos aqui: o redator e o
    # callback de auditoria precisam deles, e recomputá-los em cada ponto
    # abriria espaço para divergência.
    top3 = atualizacao.get("recomendacoes") or ()
    estado_atualizado = {**estado, **atualizacao}
    contexto = _contexto_redacao(estado_atualizado, top3)  # type: ignore[arg-type]
    ctx.state["contexto_redacao"] = contexto.model_dump_json()
    ctx.state["texto_deterministico"] = _texto_deterministico(
        estado_atualizado,  # type: ignore[arg-type]
        top3,
        sum(1 for r in (estado.get("recomendacoes") or ()) if r.bloqueada),
    )


def no_renderizar_adk(ctx: Any, node_input: Any) -> None:
    """Publica a redação auditada e renderiza o card.

    ``no_consolidar`` deixa em ``resposta`` o template determinístico, que é o
    fallback. Aqui a redação do agente — já aprovada pelo
    ``after_model_callback`` — substitui esse texto; reprovada, o callback já
    devolveu o próprio fallback, então os dois caminhos convergem no mesmo
    campo.
    """
    estado = _estado_da(ctx)

    # A redação chega como ``node_input`` — é o retorno do agente anterior, e o
    # ADK entrega o retorno de um nó ao seguinte. O estado é o fallback, porque
    # o ``output_key`` também pode tê-la gravado.
    redacao = _como_dict(node_input) or _como_dict(estado.get("redacao"))
    texto = redacao.get("texto")
    if isinstance(texto, str) and texto.strip():
        ctx.state["resposta"] = texto
        estado["resposta"] = texto

    renderer = estado.get("renderer")
    if estado.get("erro") or renderer is None:
        ctx.state["card_png_base64"] = None
        return

    from kam_agent.agents.graph import no_renderizar

    # O nó roda dentro do event loop do ``Runner``, e o renderizador Playwright
    # usa a API síncrona, que recusa rodar num loop ativo. A renderização vai
    # para uma thread própria — ela é bloqueante de qualquer forma.
    atualizacao = _fora_do_loop(no_renderizar, estado)
    for chave, valor in atualizacao.items():
        ctx.state[chave] = valor


def _fora_do_loop(funcao: Any, estado: dict[str, Any]) -> dict[str, Any]:
    """Executa uma etapa bloqueante fora do event loop, quando há um ativo."""
    import asyncio
    import concurrent.futures

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return funcao(estado)  # type: ignore[no-any-return]

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(funcao, estado).result()  # type: ignore[no-any-return]


# --- Auditoria pós-modelo (design D5) --------------------------------------


def auditar_redacao(ctx: Any, resposta: LlmResponse) -> LlmResponse | None:
    """Valida a redação e substitui a resposta reprovada.

    O callback roda antes de o evento ser emitido: devolver um ``LlmResponse``
    novo faz o ADK usar o substituto, então o texto reprovado não chega nem ao
    ``output_key`` do agente nem ao seller.
    """
    texto = _texto_da_resposta(resposta)
    if texto is None:
        return None

    estado = _estado_da(ctx)
    fallback = estado.get("texto_deterministico") or "Não foi possível concluir a análise."

    sem_vazamento, termos = validar_sem_vazamento(texto)
    if not sem_vazamento:
        logger.warning(
            "Redação expôs termo interno %s; usando fallback da intenção (correlation_id=%s)",
            termos,
            estado.get("correlation_id"),
        )
        return _substituir(fallback)

    tom_valido, fora_de_tom = validar_tom_da_redacao(texto)
    if not tom_valido:
        logger.warning(
            "Redação fora das diretrizes de tom %s; usando fallback da intenção "
            "(correlation_id=%s)",
            fora_de_tom,
            estado.get("correlation_id"),
        )
        return _substituir(fallback)

    top3 = estado.get("recomendacoes") or ()
    valido, inventados = validar_numeros_da_redacao(
        texto,
        _valores_auditados(estado, top3),  # type: ignore[arg-type]
        skus_auditados=_skus_auditados(estado),  # type: ignore[arg-type]
    )
    if not valido:
        logger.warning(
            "Redação citou números fora do auditado %s; usando template determinístico "
            "(correlation_id=%s)",
            inventados,
            estado.get("correlation_id"),
        )
        return _substituir(fallback)

    # Sem nota de trava: a presença de estoque próprio é interna e não compõe
    # texto ao seller (design D2 da 014). Antes havia aqui um anexo explicando
    # quais SKUs não recebiam recomendação de preço — era exatamente a menção
    # que a change remove.
    return None


def _texto_da_resposta(resposta: LlmResponse) -> str | None:
    """Extrai o texto comercial da resposta do modelo.

    O redator responde com ``RedacaoResposta`` serializado, porque o agente
    declara ``output_schema``. Validar o JSON cru acusaria vazamento em nomes
    de campo e números fora do texto; o que precisa passar pela auditoria é o
    texto que o seller lê.
    """
    conteudo = resposta.content
    if conteudo is None or not conteudo.parts:
        return None
    bruto = "".join(p.text for p in conteudo.parts if p.text)
    if not bruto:
        return None
    texto = _como_dict(bruto).get("texto")
    return texto if isinstance(texto, str) and texto.strip() else bruto


def _substituir(texto: str) -> LlmResponse:
    return LlmResponse(
        content=types.Content(
            role="model",
            parts=[types.Part(text=RedacaoResposta(texto=texto).model_dump_json())],
        )
    )


# --- Fallback do modelo remoto (design D6) ---------------------------------


def ao_falhar_modelo_roteador(ctx: Any, request: LlmRequest, exc: Exception) -> LlmResponse:
    """Interpretação determinística quando o provedor falha."""
    logger.warning(
        "Interpretação do LLM falhou; usando roteador determinístico (correlation_id=%s)",
        _estado_da(ctx).get("correlation_id"),
        exc_info=exc,
    )
    mensagem = _estado_da(ctx).get("mensagem") or ""
    return LlmResponse(
        content=types.Content(
            role="model",
            parts=[types.Part(text=interpretacao_deterministica(mensagem).model_dump_json())],
        )
    )


def ao_falhar_modelo_redator(ctx: Any, request: LlmRequest, exc: Exception) -> LlmResponse:
    """Redação determinística quando o provedor falha."""
    logger.warning(
        "Redação do LLM falhou; usando template determinístico (correlation_id=%s)",
        _estado_da(ctx).get("correlation_id"),
        exc_info=exc,
    )
    fallback = _estado_da(ctx).get("texto_deterministico") or "Não foi possível concluir a análise."
    return _substituir(fallback)


# --- Montagem --------------------------------------------------------------


def construir_pipeline(
    porta: SellerDataPort,
    data_referencia: date,
    settings: Settings,
    renderer: RendererPort | None = None,
    modelo_injetado: BaseLlm | None = None,
) -> tuple[Workflow, BaseLlm | None]:
    """Monta o ``Workflow`` do turno.

    O modelo local é devolvido junto para que o chamador preencha o contexto
    determinístico (mensagem e contexto auditado) antes de executar — ele é
    criado uma vez por turno, e não compartilhado entre execuções.

    ``modelo_injetado`` existe para o teste exercitar o pipeline real com um
    modelo controlado: o ``Workflow``, o ``Runner`` e os callbacks são os
    mesmos, só o texto que o modelo devolve muda.
    """
    diagnostico, simulador, _renderizar = construir_tools(porta, data_referencia, renderer)

    modelo = modelo_injetado
    if modelo is None:
        modelo = MockKamLlm() if settings.llm_backend == "mock" else None

    if modelo is not None:
        modelo_roteador = modelo
        modelo_redator = modelo
    else:
        modelo_roteador = build_llm_model(settings, modelo=settings.llm_model_orchestrator)
        modelo_redator = build_llm_model(settings, modelo=settings.llm_model_specialists)

    roteador = LlmAgent(
        name=NO_ROTEAR,
        model=modelo_roteador,
        instruction=instrucao_roteador,
        output_schema=InterpretacaoMensagem,
        output_key="interpretacao",
        on_model_error_callback=ao_falhar_modelo_roteador,
    )

    redator = LlmAgent(
        name=NO_REDIGIR,
        model=modelo_redator,
        instruction=instrucao_redator,
        output_schema=RedacaoResposta,
        output_key="redacao",
        after_model_callback=auditar_redacao,
        on_model_error_callback=ao_falhar_modelo_redator,
    )

    validar = FunctionNode(func=no_validar_adk, name=NO_VALIDAR)
    mapear = FunctionNode(func=no_mapear, name=NO_MAPEAR)

    # O modelo local não tem acesso ao estado da sessão (é um ``BaseLlm``),
    # então a consolidação entrega a ele a mensagem, o contexto auditado e o
    # texto determinístico no mesmo ponto em que os grava.
    if modelo is not None:

        def no_consolidar_com_modelo(ctx: Any, node_input: Any) -> None:
            no_consolidar_adk(ctx, node_input)
            contexto = ctx.state.get("contexto_redacao")
            if contexto is None:
                # Turno já interrompido (estado inválido): não há redação a
                # preparar, e o fluxo segue até a renderização com o erro.
                return
            preencher_contexto(modelo, ContextoRedacao.model_validate_json(contexto))

        consolidar = FunctionNode(func=no_consolidar_com_modelo, name=NO_CONSOLIDAR)
    else:
        consolidar = FunctionNode(func=no_consolidar_adk, name=NO_CONSOLIDAR)

    renderizar = FunctionNode(func=no_renderizar_adk, name=NO_RENDERIZAR)

    grafo = Workflow(
        name=APP_ADK,
        edges=[
            (START, validar, roteador, mapear),
            (mapear, {"preco": simulador, DEFAULT_ROUTE: diagnostico}),
            (diagnostico, consolidar),
            (simulador, consolidar),
            (consolidar, redator, renderizar),
        ],
    )
    return grafo, modelo


__all__ = [
    "APP_ADK",
    "ResultadoPipeline",
    "auditar_redacao",
    "construir_pipeline",
    "instrucao_redator",
    "instrucao_roteador",
    "no_consolidar_adk",
    "no_mapear",
    "no_renderizar_adk",
    "no_validar_adk",
]
