"""Adapters de LLM: mock determinístico e Vertex AI (design D2).

O mock reusa o roteador determinístico e um template de redação, de modo que
``LLM_BACKEND=mock`` reproduza exatamente o comportamento da change 002 — sem
chamada de rede. O adapter Vertex AI só instancia cliente no construtor, nunca
no import.
"""

from __future__ import annotations

import logging

from kam_agent.agents.router import ESPECIALISTA_PADRAO, rotear
from kam_agent.ports.llm_port import (
    ContextoRedacao,
    InterpretacaoMensagem,
    RedacaoResposta,
)

logger = logging.getLogger(__name__)

#: Ferramenta determinística associada a cada intenção.
FERRAMENTA_POR_INTENCAO: dict[str, str] = {
    "diagnostico": "diagnosticar_catalogo",
    "preco": "simular_preco_sku",
    "estoque": "diagnosticar_catalogo",
    "funil": "diagnosticar_catalogo",
    ESPECIALISTA_PADRAO: "diagnosticar_catalogo",
}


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
    """Redação determinística usada pelo mock e como fallback (design D3)."""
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
            "Classifique a mensagem de um seller de marketplace em uma intenção "
            "(diagnostico, preco, estoque, funil ou padrao) e escolha a ferramenta "
            "(diagnosticar_catalogo ou simular_preco_sku). Não produza números.\n\n"
            f"Mensagem: {mensagem}",
            InterpretacaoMensagem,
        )
        if not isinstance(resultado, InterpretacaoMensagem):
            raise ValueError("Interpretação fora do contrato estruturado.")
        return resultado

    def redigir(self, contexto: ContextoRedacao) -> RedacaoResposta:
        """Redige a resposta em português, restrita aos dados auditados."""
        resultado = self._estruturar(
            self._modelo_especialista,
            "Redija, em português, uma resposta consultiva para um seller de marketplace. "
            "Use SOMENTE os números presentes no contexto; nunca invente, arredonde ou "
            "recalcule valores. Explique o gargalo e a ação recomendada.\n\n"
            f"Contexto auditado: {contexto.model_dump_json()}",
            RedacaoResposta,
        )
        if not isinstance(resultado, RedacaoResposta):
            raise ValueError("Redação fora do contrato estruturado.")
        return resultado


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
