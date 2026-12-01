"""Adapters de LLM: mock determinístico e Vertex AI (design D2).

O mock reusa o roteador determinístico e um template de redação, de modo que
``LLM_BACKEND=mock`` reproduza exatamente o comportamento da change 002 — sem
chamada de rede. O adapter Vertex AI só instancia cliente no construtor, nunca
no import.
"""

from __future__ import annotations

import logging
from functools import lru_cache

from kam_agent.agents.router import ESPECIALISTA_PADRAO, rotear
from kam_agent.apresentacao import FICHA_INDISPONIVEL, ficha_tecnica
from kam_agent.ports.llm_port import (
    ContextoRedacao,
    InterpretacaoMensagem,
    RedacaoResposta,
)
from kam_agent.prompts import carregar

logger = logging.getLogger(__name__)

#: Ferramenta determinística associada a cada intenção.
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

#: Intenções que o modelo pode devolver, na ordem em que o prompt as apresenta.
INTENCOES_DO_CONTRATO = (
    "ficha_tecnica",
    "catalogo_sku",
    "diagnostico",
    "preco",
    "estoque",
    "funil",
    "conversa",
    ESPECIALISTA_PADRAO,
)


class MockLLMAdapter:
    """LLM determinístico: interpreta por palavra-chave e redige por template."""

    def interpretar(self, mensagem: str) -> InterpretacaoMensagem:
        intencao = rotear(mensagem)
        return InterpretacaoMensagem(
            intencao=intencao,
            ferramenta=FERRAMENTA_POR_INTENCAO.get(intencao, "diagnosticar_catalogo"),
            justificativa=f"Intenção '{intencao}' reconhecida por regra determinística.",
        )

    def redigir(self, contexto: ContextoRedacao) -> RedacaoResposta:
        return RedacaoResposta(texto=_redigir_por_template(contexto))


def _redigir_por_template(contexto: ContextoRedacao) -> str:
    """Redação determinística usada pelo mock e como fallback (design D3).

    Respeita a intenção: consulta de catálogo e conversa não recebem a lista de
    Top recomendações (D7 da change 009).
    """
    if contexto.intencao == "ficha_tecnica":
        return _redigir_ficha(contexto)
    if contexto.intencao == "catalogo_sku":
        return _redigir_catalogo(contexto)
    if contexto.intencao == "conversa":
        return _redigir_conversa(contexto)

    linhas: list[str] = []

    if contexto.recomendacoes:
        saudacao = f"Olá, {contexto.nome_seller}!" if contexto.nome_seller else "Olá!"
        linhas.append(saudacao)
        linhas.append("")
        linhas.append("Estas são as recomendações prioritárias para o seu catálogo:")
        linhas.extend(f"{i}. {texto}" for i, texto in enumerate(contexto.recomendacoes, start=1))
    else:
        linhas.append(
            "Nenhuma recomendação elegível para este seller no período. "
            "O catálogo está sem gargalos acionáveis dentro dos guardrails vigentes."
        )

    if contexto.detalhe_preco:
        linhas.append("")
        linhas.append(contexto.detalhe_preco)

    return "\n".join(linhas)


def _redigir_catalogo(contexto: ContextoRedacao) -> str:
    """Resposta determinística de consulta de catálogo, sem Top 3."""
    if not contexto.skus:
        return "Não encontrei dados de catálogo para este seller no período."

    linhas = ["Seus produtos de maior receita no período:"]
    for posicao, sku in enumerate(contexto.skus[:5], start=1):
        nome = sku.nome or sku.sku
        receita = sku.gmv_formatado or ""
        estoque = f", estoque {int(sku.estoque)} un." if sku.estoque is not None else ""
        selo_1p = " (estoque 1P ativo)" if sku.tem_1p else ""
        linhas.append(f"{posicao}. {nome} — SKU {sku.sku}: {receita}{estoque}{selo_1p}")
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


class VertexAIAdapter:
    """LLM via Vertex AI (ADC) usando o SDK ``google-genai``.

    O SDK nativo é usado em vez de ``langchain-google-vertexai`` porque o
    ``ChatVertexAI`` está depreciado em favor de ``langchain-google-genai``,
    que não está nas dependências. ``google-genai`` já está declarado e suporta
    ``response_schema`` (Structured Output), que é tudo o que a fronteira
    numérica precisa (design D1).
    """

    def __init__(
        self,
        projeto: str,
        localizacao: str,
        modelo_orquestrador: str,
        modelo_especialista: str,
    ) -> None:
        # Import tardio: o módulo importa sem ADC e sem a lib disponível.
        from google import genai

        self._client = genai.Client(vertexai=True, project=projeto, location=localizacao)
        self._modelo_orquestrador = modelo_orquestrador
        self._modelo_especialista = modelo_especialista
        # Carga antecipada: instrução ausente ou vazia falha aqui, onde a causa
        # é nomeável, e não na primeira mensagem do seller.
        instrucao_interpretar()
        instrucao_redigir()

    def _estruturar(self, modelo: str, prompt: str, schema: type) -> object:
        """Chama o modelo com ``response_schema`` e devolve o objeto parseado."""
        from google.genai import types

        resposta = self._client.models.generate_content(
            model=modelo,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=schema,
                temperature=0.0,
            ),
        )
        if getattr(resposta, "parsed", None) is None:
            raise ValueError("Saída do modelo fora do contrato estruturado.")
        return resposta.parsed

    def interpretar(self, mensagem: str) -> InterpretacaoMensagem:
        """Interpreta a mensagem com Structured Output validado por Pydantic."""
        resultado = self._estruturar(
            self._modelo_orquestrador,
            instrucao_interpretar().format(
                intencoes=", ".join(INTENCOES_DO_CONTRATO), mensagem=mensagem
            ),
            InterpretacaoMensagem,
        )
        if not isinstance(resultado, InterpretacaoMensagem):
            raise ValueError("Interpretação fora do contrato estruturado.")
        return resultado

    def redigir(self, contexto: ContextoRedacao) -> RedacaoResposta:
        """Redige a resposta em português, restrita aos dados auditados."""
        resultado = self._estruturar(
            self._modelo_especialista,
            instrucao_redigir().format(
                intencao=contexto.intencao or "diagnostico",
                pergunta=contexto.mensagem or "(não informada)",
                contexto=contexto.model_dump_json(),
            ),
            RedacaoResposta,
        )
        if not isinstance(resultado, RedacaoResposta):
            raise ValueError("Redação fora do contrato estruturado.")
        return resultado


#: Instrução do orquestrador (D1 da 009), em ``prompts/router_instructions.txt``.
#: As intenções são enumeradas pelo contrato, não escritas à mão, para não
#: divergirem do roteador.
NOME_PROMPT_ROTEADOR = "router_instructions.txt"

#: Instrução do redator (D1/D2/D5 da 010), em
#: ``prompts/kam_consultative_instructions.txt``. Persona de mentor comercial,
#: regra antivaguidão e formato por intenção. As lentes comerciais são critério
#: de leitura, nunca vocabulário: nomeá-las ao seller é vazamento.
NOME_PROMPT_CONSULTIVO = "kam_consultative_instructions.txt"


@lru_cache(maxsize=1)
def instrucao_interpretar() -> str:
    """Texto do orquestrador, lido uma vez do pacote (change 011, D1–D3)."""
    return carregar(NOME_PROMPT_ROTEADOR)


@lru_cache(maxsize=1)
def instrucao_redigir() -> str:
    """Texto do redator, lido uma vez do pacote (change 011, D1–D3)."""
    return carregar(NOME_PROMPT_CONSULTIVO)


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
