"""Modelos de requisição e resposta do chat.

O corpo nunca carrega ``id_seller``: o seller vem da sessão autenticada
(guardrail #7). Qualquer ``id_seller`` enviado no corpo é descartado na
construção do comando.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from kam_agent.domain.calendario_comercial import OcasaoComercial


class RequisicaoChat(BaseModel):
    """Corpo aceito por ``POST /chat``."""

    model_config = ConfigDict(extra="ignore")

    mensagem: str = Field(min_length=1, max_length=4000)
    correlation_id: str | None = None

    @field_validator("mensagem")
    @classmethod
    def _nao_vazia(cls, valor: str) -> str:
        if not valor.strip():
            raise ValueError("mensagem não pode ser vazia")
        return valor.strip()


class RespostaChat(BaseModel):
    """Resposta consolidada do copiloto.

    ``card_png_base64`` é aditivo e opcional: ausência de card é ``None``, não
    erro (design D7). Nenhum campo da 001/002 muda de tipo ou obrigatoriedade.

    ``sessao_id`` é aditivo (design D4 da change 006): identifica a sessão em
    que a mensagem foi processada, para que o cliente continue o histórico no
    turno seguinte mesmo sem ter enviado ``X-Sessao``.
    """

    resposta: str
    correlation_id: str
    id_seller: str
    sessao_id: str = ""
    especialista: str | None = None
    total_recomendacoes: int = 0
    card_png_base64: str | None = None


class GargaloResumo(BaseModel):
    """Um gargalo apresentado na abertura proativa (change 013).

    O simulador não precisa dele para nada — é o cliente tipado que o usa para
    telemetria e para montar a escolha do seller.
    """

    ordem: int
    gargalo: str
    sku: str | None = None
    nome_produto: str | None = None
    impacto_formatado: str | None = None


class RequisicaoOutreach(BaseModel):
    """Corpo aceito por ``POST /outreach`` — opcional (change 015, design D6).

    Só a ocasião comercial. O ``id_seller`` continua vindo da sessão
    autenticada: campo de seller no corpo é descartado como no chat.
    """

    model_config = ConfigDict(extra="ignore")

    #: Ocasião do disparo. Ausente, é inferida pela data de referência; valor
    #: fora do conjunto aceito é rejeitado com 422, nunca ignorado.
    ocasiao: OcasaoComercial | None = None


class RespostaOutreach(BaseModel):
    """Resposta do contato proativo.

    ``card_png_base64`` é opcional: ausência de card é ``None``, não erro. A
    sessão vai no corpo e no header ``X-Sessao``, como no chat — é o que faz o
    turno seguinte encontrar o plano gravado.

    ``ocasiao`` é aditiva (change 015): informa a ocasião efetivamente
    aplicada, inclusive quando foi inferida pela data.
    """

    resposta: str
    correlation_id: str
    id_seller: str
    sessao_id: str = ""
    gargalos_resumo: list[GargaloResumo] = Field(default_factory=list)
    card_png_base64: str | None = None
    ocasiao: str | None = None


class RespostaHealth(BaseModel):
    """Estado do serviço e das dependências em uso."""

    status: str
    dw_backend: str
    memory_backend: str
    llm_backend: str = "mock"
    renderer_backend: str = "mock"
    dependencias_indisponiveis: list[str] = Field(default_factory=list)
