"""Roteamento determinístico por intenção — sem chamada a LLM (D9).

As intenções são avaliadas em ordem: a primeira que casar vence. A ordem não é
arbitrária — ``catalogo_sku`` vem antes de ``estoque`` para que "qual o estoque
do SKU X" seja uma consulta de catálogo, enquanto "estou com ruptura" segue
como diagnóstico (design D1 da change 009).
"""

from __future__ import annotations

import re

from kam_agent.domain.enums import TipoGargalo

#: Intenções suportadas e as palavras-chave que as disparam.
#:
#: ``catalogo_sku`` responde pergunta sobre produto/SKU/ranking/estoque/1P.
#: ``conversa`` cobre saudação e dúvida geral sem termo de dados.
INTENCOES: dict[str, tuple[str, ...]] = {
    # Ficha técnica vem antes de catalogo_sku: "ficha técnica desse produto"
    # casa as duas, e a específica deve vencer (D3 da 010).
    "ficha_tecnica": (
        "ficha tecnica",
        "ficha técnica",
        "raio-x",
        "raio x",
        "raiox",
        "detalhes dele",
        "detalhes desse",
        "detalhes do produto",
        "detalhes daquele",
        "me da os dados",
        "me dá os dados",
        "me passa os dados",
        "informacoes do produto",
        "informações do produto",
    ),
    "catalogo_sku": (
        "qual meu principal produto",
        "principal produto",
        "produto mais vendido",
        "mais vendido",
        "ranking",
        "nome do sku",
        "nome do produto",
        "nome desse",
        "qual o nome",
        "sku",
        "produto",
        "produtos",
        "catálogo",
        "catalogo",
        "estoque do sku",
        "estoque dele",
        "tem em estoque",
        "quanto tenho em estoque",
        "estoque desse",
        "1p",
    ),
    "diagnostico": (
        "diagnostico",
        "diagnóstico",
        "gargalo",
        "problema",
        "vendas",
        # "quais são minhas maiores oportunidades hoje?" é o pedido de
        # diagnóstico em linguagem de mentor, não uma consulta de catálogo.
        "oportunidade",
        "oportunidades",
    ),
    "preco": ("preco", "preço", "buybox", "buy box", "concorrente"),
    "estoque": ("estoque", "ruptura", "reposicao", "reposição", "cobertura"),
    "funil": ("funil", "checkout", "carrinho", "conversao", "conversão", "cancelamento"),
    "conversa": (
        "oi",
        "olá",
        "ola",
        "bom dia",
        "boa tarde",
        "boa noite",
        "tudo bem",
        "obrigado",
        "obrigada",
        "valeu",
        "quem é você",
        "quem e voce",
        "o que você faz",
        "o que voce faz",
    ),
}

ESPECIALISTA_PADRAO = "padrao"

#: Intenções que o modelo pode devolver, na ordem em que o prompt as apresenta.
#: É o contrato da interpretação estruturada: a saída do modelo é validada
#: contra este conjunto antes de selecionar a rota (design D3).
INTENCOES_DO_CONTRATO: tuple[str, ...] = (
    "ficha_tecnica",
    "catalogo_sku",
    "diagnostico",
    "preco",
    "estoque",
    "funil",
    "conversa",
    ESPECIALISTA_PADRAO,
)

#: Ferramentas determinísticas que o modelo pode escolher. Qualquer outra é
#: saída fora do contrato e o roteamento recai na regra determinística.
FERRAMENTAS_CONHECIDAS: frozenset[str] = frozenset({"diagnosticar_catalogo", "simular_preco_sku"})

#: Códigos de SKU no texto: blocos alfanuméricos separados por hífen, com ao
#: menos um dígito. Cobre ``C79-1588-010-38`` e ``206-0246-068-6``.
_PADRAO_SKU = re.compile(r"\b[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+\b")


def _tem_codigo_de_sku(texto: str) -> bool:
    """True quando o texto cita algo com cara de código de SKU."""
    return any(any(c.isdigit() for c in token) for token in _PADRAO_SKU.findall(texto))


def rotear(mensagem: str) -> str:
    """Seleciona o especialista pela primeira intenção que casar.

    Determinístico: a mesma mensagem sempre devolve o mesmo especialista.
    Intenção não reconhecida cai no especialista padrão, não em erro.
    """
    texto = (mensagem or "").lower()

    # Ficha técnica é checada antes do código de SKU: "ficha técnica do SKU X"
    # tem código, mas o pedido é a ficha, não a consulta genérica (D3 da 010).
    if any(palavra in texto for palavra in INTENCOES["ficha_tecnica"]):
        return "ficha_tecnica"

    # Código de SKU explícito é sinal forte de consulta de catálogo, mesmo que
    # a mensagem traga outra palavra-chave ("qual o estoque do SKU 206-...").
    if _tem_codigo_de_sku(texto):
        return "catalogo_sku"

    for especialista, palavras in INTENCOES.items():
        if especialista == "ficha_tecnica":
            continue
        if any(palavra in texto for palavra in palavras):
            return especialista
    return ESPECIALISTA_PADRAO


def gargalos_por_especialista(especialista: str) -> tuple[TipoGargalo, ...]:
    """Gargalos que o especialista investiga.

    ``catalogo_sku``, ``ficha_tecnica`` e ``conversa`` não investigam gargalo:
    devolvem ``()``, e o chamador interpreta vazio como "não filtrar" — as
    recomendações seguem sendo calculadas no estado, mas não são apresentadas
    nessas intenções.
    """
    mapa = {
        # A presença de estoque próprio saiu daqui na change 014: deixou de ser
        # gargalo classificado, então não há o que filtrar por ela.
        "diagnostico": (
            TipoGargalo.RUPTURA_CURVA_A,
            TipoGargalo.LOGISTICA_PRAZO_FRETE,
            TipoGargalo.PRECO_ACIMA_CONCORRENTE,
        ),
        "preco": (TipoGargalo.PRECO_ACIMA_CONCORRENTE,),
        "estoque": (TipoGargalo.RUPTURA_CURVA_A,),
        "funil": (TipoGargalo.ATRITO_CHECKOUT, TipoGargalo.CANCELAMENTO_ALTO),
    }
    return mapa.get(especialista, ())
