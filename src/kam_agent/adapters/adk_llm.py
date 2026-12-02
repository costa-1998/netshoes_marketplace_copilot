"""Modelos de linguagem do pipeline ADK (change 012, design D6).

O modo local e o modo remoto são os dois um ``BaseLlm`` do framework: o
``Runner`` e o ``Workflow`` são exatamente os mesmos, e só o modelo muda. É o
que impede o mock de virar um caminho paralelo que diverge do real.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from google.adk.models import BaseLlm, LlmResponse
from google.genai import types

from kam_agent.agents.contexto import (
    ContextoRedacao,
    InterpretacaoMensagem,
    RedacaoResposta,
)
from kam_agent.agents.router import ESPECIALISTA_PADRAO, rotear
from kam_agent.apresentacao import (
    FICHA_INDISPONIVEL,
    enfatizar,
    ficha_tecnica,
    identidade_produto,
)

if TYPE_CHECKING:
    from google.adk.models.llm_request import LlmRequest

    from kam_agent.config import Settings

#: Nome do modelo local. Casa com ``supported_models`` do ``MockKamLlm``.
MODELO_LOCAL = "kam-mock"

#: Ferramenta determinística de cada intenção (mesma tabela da change 009).
FERRAMENTA_POR_INTENCAO: dict[str, str] = {
    "ficha_tecnica": "diagnosticar_catalogo",
    "catalogo_sku": "diagnosticar_catalogo",
    "diagnostico": "diagnosticar_catalogo",
    "preco": "simular_preco_sku",
    "estoque": "diagnosticar_catalogo",
    "funil": "diagnosticar_catalogo",
    "conversa": "diagnosticar_catalogo",
    ESPECIALISTA_PADRAO: "diagnosticar_catalogo",
}


def redigir_proativo(contexto: ContextoRedacao) -> str:
    """Redação determinística do contato proativo (change 013, design D3).

    O modo local tem de produzir o **mesmo tipo** de texto do modo remoto: uma
    abertura curta, com o nome da loja e o gancho de escolha. Devolver o
    template consultivo aqui faria o mock divergir do real justamente no
    caminho que esta change introduz.
    """
    from kam_agent.agents.proativo import texto_proativo

    if contexto.plano_gargalo is not None:
        # Turno de aprofundamento: entrega a estratégia do gargalo escolhido.
        gargalo = contexto.plano_gargalo
        produto = gargalo.produto or gargalo.sku or "seu produto"
        linhas = [f"Fechado! Vamos no gargalo de {produto}."]
        linhas.extend(gargalo.estrategia)
        return "\n".join(linhas)

    nome = contexto.nome_fantasia or contexto.nome_seller or "sua loja"
    return texto_proativo(nome, contexto.gargalos_proativos)


def redigir_por_template(contexto: ContextoRedacao) -> str:
    """Redação determinística do modo local (design D6, task 3.1).

    Respeita a intenção: consulta de catálogo e conversa não recebem a lista de
    Top recomendações (D7 da change 009). É o texto que o mock devolve — o
    mesmo de quando a redação vivia no adapter de porta.
    """
    # Aprofundamento do gargalo escolhido (change 013): a resposta é o plano
    # daquele gargalo, não o Top 3 genérico. A checagem vem primeiro porque o
    # turno continua sendo reativo — o que muda é que o plano já está pronto.
    if contexto.plano_gargalo is not None:
        return redigir_proativo(contexto)

    if contexto.intencao == "ficha_tecnica":
        return _redigir_ficha(contexto)
    if contexto.intencao == "catalogo_sku":
        return _redigir_catalogo(contexto)
    if contexto.intencao == "conversa":
        return _redigir_conversa(contexto)

    linhas: list[str] = []

    # Ação agrupada primeiro (D3/015): o mock precisa produzir o mesmo tipo de
    # texto do modelo real — uma orientação por ação, não uma por SKU.
    descricoes = _descricoes_das_acoes(contexto)

    if descricoes:
        saudacao = f"Olá, {contexto.nome_seller}!" if contexto.nome_seller else "Olá!"
        linhas.append(saudacao)
        linhas.append("")
        linhas.append("Estas são as recomendações prioritárias para o seu catálogo:")
        linhas.extend(f"{i}. {texto}" for i, texto in enumerate(descricoes, start=1))
    else:
        linhas.append(
            "Nenhuma recomendação elegível para este seller no período. "
            "O catálogo está sem gargalos acionáveis dentro dos guardrails vigentes."
        )

    if contexto.detalhe_preco:
        linhas.append("")
        linhas.append(contexto.detalhe_preco)

    if contexto.ascensoes:
        linhas.append("")
        linhas.append("Oportunidades de crescimento:")
        linhas.extend(
            f"- {ascensao.produto}: {'; '.join(ascensao.sinais)}."
            for ascensao in contexto.ascensoes
        )

    return "\n".join(linhas)


def _descricoes_das_acoes(contexto: ContextoRedacao) -> tuple[str, ...]:
    """Linhas de ação agrupada; recai nas recomendações soltas sem agrupamento.

    O mock e o fallback do grafo usam a mesma regra: quando o contexto já traz
    o agrupamento, ele manda; senão, a lista antiga evita perder conteúdo em
    contextos construídos à mão (testes, turnos de aprofundamento).
    """
    if contexto.acoes_agrupadas:
        return tuple(_linha_da_acao(acao) for acao in contexto.acoes_agrupadas)
    return tuple(contexto.recomendacoes)


def _linha_da_acao(acao) -> str:
    """Uma ação agrupada em linha, com produtos e impacto combinado."""
    produtos = " e ".join(enfatizar(item.produto) for item in acao.itens)
    linha = f"{acao.acao} — {produtos} ({acao.gargalo})."
    if acao.quantidade > 1:
        individuos = "; ".join(
            f"{item.produto}: {enfatizar(item.impacto_formatado)}/mês"
            if item.impacto_formatado
            else f"{item.produto}: impacto não estimado"
            for item in acao.itens
        )
        linha += f" Impacto individual: {individuos}."
    if acao.impacto_combinado_formatado:
        rotulo = "Juntos" if acao.quantidade > 1 else "Impacto estimado"
        linha += f" {rotulo}: {enfatizar(acao.impacto_combinado_formatado)}/mês."
    return linha


def _redigir_catalogo(contexto: ContextoRedacao) -> str:
    """Resposta determinística de consulta de catálogo, sem Top 3."""
    if not contexto.skus:
        return "Não encontrei dados de catálogo para este seller no período."

    linhas = ["Seus produtos de maior receita no período:"]
    for posicao, sku in enumerate(contexto.skus[:5], start=1):
        receita = sku.gmv_formatado or ""
        estoque = f", estoque {int(sku.estoque)} un." if sku.estoque is not None else ""
        produto = identidade_produto(sku.nome, sku.sku)
        linhas.append(f"{posicao}. {produto}: {enfatizar(receita)}{estoque}")
    return "\n".join(linhas)


def _redigir_ficha(contexto: ContextoRedacao) -> str:
    """Ficha técnica determinística, no mesmo formato estruturado (D6 da 010)."""
    sku = contexto.sku_foco or (contexto.skus[0] if contexto.skus else None)
    if sku is None:
        return FICHA_INDISPONIVEL
    return ficha_tecnica(sku)


def _redigir_conversa(contexto: ContextoRedacao) -> str:
    """Resposta determinística de saudação/dúvida geral."""
    saudacao = f"Olá, {contexto.nome_seller}!" if contexto.nome_seller else "Olá!"
    return (
        f"{saudacao} Sou o KAM Virtual da Netshoes. Posso falar sobre os gargalos "
        "da sua operação, o desempenho dos seus produtos, estoque, preço e Buy "
        "Box. O que você quer analisar?"
    )


def interpretacao_deterministica(mensagem: str) -> InterpretacaoMensagem:
    """Interpretação sem modelo: o roteador por palavra-chave (D6).

    É a fonte única do fallback de roteamento — usada pelo modelo local e pelo
    callback de erro do modelo remoto, para que os dois caminhos concordem.
    """
    intencao = rotear(mensagem)
    return InterpretacaoMensagem(
        intencao=intencao,
        ferramenta=FERRAMENTA_POR_INTENCAO.get(intencao, "diagnosticar_catalogo"),
        justificativa=f"Intenção '{intencao}' reconhecida por regra determinística.",
    )


@dataclass
class ContextoMock:
    """O que o modelo local precisa saber do turno corrente.

    Preenchido pelo pipeline a cada execução: a mensagem, para interpretar, e o
    contexto auditado, para redigir. Como cada execução monta o seu próprio
    pipeline, este objeto não é compartilhado entre turnos nem entre sellers.
    """

    mensagem: str = ""
    contexto: ContextoRedacao = field(default_factory=ContextoRedacao)


class MockKamLlm(BaseLlm):
    """Modelo determinístico, sem rede (``LLM_BACKEND=mock``).

    Interpreta pelo roteador e redige pelo template, sobre o mesmo contexto
    auditado que o modelo real recebe. Assim o modo local não é "parecido" com
    o caminho real: é o mesmo fluxo com um modelo que não inventa.
    """

    model: str = MODELO_LOCAL
    contexto: ContextoMock = field(default_factory=ContextoMock)

    @classmethod
    def supported_models(cls) -> list[str]:
        return [rf"{MODELO_LOCAL}.*"]

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        payload = self._payload(llm_request)
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=payload)]))

    def _payload(self, llm_request: LlmRequest) -> str:
        schema = llm_request.config.response_schema
        if schema is InterpretacaoMensagem:
            return interpretacao_deterministica(self.contexto.mensagem).model_dump_json()
        if schema is RedacaoResposta:
            if self.contexto.contexto.modo == "proativo":
                texto = redigir_proativo(self.contexto.contexto)
            else:
                texto = redigir_por_template(self.contexto.contexto)
            return RedacaoResposta(texto=texto).model_dump_json()
        # Saída livre não é usada pelo pipeline; devolve texto vazio explícito em
        # vez de inventar conteúdo.
        return RedacaoResposta(texto="Não encontrei dados para responder.").model_dump_json()


class PortaLegadaLlm(BaseLlm):
    """Adapta um objeto ``interpretar``/``redigir`` ao contrato ``BaseLlm``.

    Só existe para a fachada ``executar`` continuar aceitando o parâmetro
    ``llm`` que os testes de grafo já usavam. Em produção o modelo vem de
    ``LLM_BACKEND``; aqui o objetivo é rodar o **mesmo** ``Workflow`` com um
    texto controlado, não manter a porta antiga viva.

    O pipeline entrega a mensagem e o contexto auditado por
    ``preparar_turno``, no mesmo ponto em que o ``MockKamLlm`` os recebe: o
    ``BaseLlm`` não tem acesso ao estado da sessão, e reconstruí-los do prompt
    seria adivinhação.
    """

    model: str = "kam-legado"
    porta: Any = None
    #: Turno corrente, preenchido pelo pipeline antes de cada chamada.
    mensagem: str = ""
    contexto: ContextoRedacao = field(default_factory=ContextoRedacao)

    @classmethod
    def supported_models(cls) -> list[str]:
        return [r"kam-legado.*"]

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part(text=self._payload(llm_request))])
        )

    def _payload(self, llm_request: LlmRequest) -> str:
        schema = llm_request.config.response_schema
        if schema is InterpretacaoMensagem:
            return self.porta.interpretar(self.mensagem).model_dump_json()
        if schema is RedacaoResposta:
            return self.porta.redigir(self.contexto).model_dump_json()
        return RedacaoResposta(texto="Não encontrei dados para responder.").model_dump_json()


def preencher_mensagem(modelo: BaseLlm, mensagem: str) -> None:
    """Entrega ao modelo local a mensagem do turno.

    Um ``BaseLlm`` só vê o prompt montado pelo ADK. Os modelos determinísticos
    preferem o dado estruturado — a mensagem crua e o contexto auditado — para
    não reinterpretarem texto formatado. Para modelos remotos não há nada a
    fazer: eles leem o prompt.
    """
    # Verificação estrutural, e não ``isinstance``: um ``importlib.reload``
    # deste módulo troca as classes, e quem criou o modelo guardou a referência
    # antiga — o ``isinstance`` falharia e o mock redigiria sem contexto.
    #
    # O discriminador é o ``ContextoMock`` aninhado: ele tem ``mensagem`` **e**
    # ``contexto``. ``ContextoRedacao`` também tem ``mensagem``, então testar só
    # isso confundiria os dois e tentaria escrever num modelo congelado.
    aninhado = getattr(modelo, "contexto", None)
    if aninhado is not None and hasattr(aninhado, "contexto"):
        aninhado.mensagem = mensagem
    elif hasattr(modelo, "mensagem"):
        modelo.mensagem = mensagem


def preencher_contexto(modelo: BaseLlm, contexto: ContextoRedacao) -> None:
    """Entrega ao modelo local o contexto auditado do turno."""
    alvo = getattr(modelo, "contexto", None)
    if alvo is not None and hasattr(alvo, "contexto"):
        alvo.contexto = contexto
    elif hasattr(modelo, "contexto"):
        modelo.contexto = contexto


def build_llm_model(settings: Settings, *, modelo: str | None = None) -> BaseLlm:
    """Resolve o modelo conforme ``LLM_BACKEND`` (design D6).

    No modo remoto o ``Gemini`` do ADK já é o ``BaseLlm`` para Vertex AI: ele
    aceita ``client_kwargs`` com projeto e região, então envolver outro adapter
    só duplicaria a mesma chamada.

    ``modelo`` escolhe o modelo remoto (orquestrador ou especialista). No modo
    local ele é ignorado: o determinístico é um só, e o pipeline reusa a mesma
    instância para os dois agentes.
    """
    if settings.llm_backend == "mock":
        return MockKamLlm()
    if settings.llm_backend == "vertexai":
        from google.adk.models import Gemini

        return Gemini(
            model=modelo or settings.llm_model_orchestrator,
            client_kwargs={
                "vertexai": True,
                "project": settings.google_cloud_project,
                "location": settings.gcp_location,
            },
        )
    raise ValueError(
        f"LLM_BACKEND inválido: {settings.llm_backend!r}. Valores aceitos: 'mock', 'vertexai'."
    )


def vertex_ai_disponivel() -> bool:
    """True quando há Application Default Credentials para o Vertex AI.

    Usado pelo ``/health`` para nomear a indisponibilidade (design D8). Não abre
    conexão: só resolve a credencial padrão.
    """
    try:
        import google.auth
    except ImportError:  # pragma: no cover - depende do ambiente
        return False
    try:
        google.auth.default()
    except Exception:  # noqa: BLE001 - qualquer falha significa indisponível
        return False
    return True


__all__ = [
    "FERRAMENTA_POR_INTENCAO",
    "MODELO_LOCAL",
    "ContextoMock",
    "MockKamLlm",
    "PortaLegadaLlm",
    "build_llm_model",
    "interpretacao_deterministica",
    "preencher_contexto",
    "preencher_mensagem",
    "redigir_por_template",
    "redigir_proativo",
    "vertex_ai_disponivel",
]
