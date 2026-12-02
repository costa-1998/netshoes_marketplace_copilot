"""Validação numérica da redação do LLM (design D1).

O modelo pode escrever texto, mas não pode introduzir número que não exista no
conjunto auditado. Esta é a garantia estrutural da fronteira: instrução de
prompt não é verificável, comparação de números é.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

#: Números estruturais sempre permitidos: contagens de recomendação (1..3) e
#: o próprio limite do Top 3, que aparecem legitimamente na redação.
NUMEROS_ESTRUTURAIS: frozenset[float] = frozenset({0.0, 1.0, 2.0, 3.0, 30.0, 100.0})

#: Captura valores monetários e percentuais: ``R$ 1.234,56``, ``1234.56``,
#: ``12,5%``, ``142,304.12`` e ``0.018377065422352904``.
#:
#: Os ramos de milhar vêm primeiro porque são mais específicos, mas cada um
#: termina em ``(?![.,\d])``: sem essa âncora o alternador do ``re`` devolve o
#: primeiro casamento, não o mais longo, e ``0.018377065422352904`` casaria só
#: até ``0.018`` — o resíduo ``377065422352904`` viraria um segundo número, que
#: é exatamente o falso positivo que motivou esta correção.
#:
#: O último ramo aceita **múltiplos** grupos decimais (``(?:[.,]\d+)*``), o que
#: cobre frações com muitas casas.
_PADRAO_NUMERO = re.compile(
    r"\d{1,3}(?:\.\d{3})+(?:,\d+)?(?![.,\d])"
    r"|\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![.,\d])"
    r"|\d+(?:[.,]\d+)*"
)

#: Notação científica (``1.5e-7``, ``2,5E+10``). Tratada numa passada própria
#: porque ``_remover_identificadores`` apagaria ``1.5e-7`` como se fosse um
#: código de SKU: é um token que mistura letra e dígito.
_PADRAO_CIENTIFICO = re.compile(r"\d+(?:[.,]\d+)?[eE][+-]?\d+")

#: Identificadores alfanuméricos (``C79-1588-010-38``, ``F1``) não são valores:
#: são códigos de SKU já auditados no estado. Sem este descarte, o validador
#: reprovaria qualquer redação que cite um SKU com dígitos no código.
_PADRAO_IDENTIFICADOR = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_TEM_LETRA = re.compile(r"[A-Za-z]")
_TEM_DIGITO = re.compile(r"\d")


def _remover_identificadores(texto: str, skus_auditados: frozenset[str] = frozenset()) -> str:
    """Apaga tokens que são identificadores, não valores.

    Dois critérios, nesta ordem:

    1. código de SKU conhecido do estado — inclusive puramente numérico, como
       ``206-0246-068-6`` (design D4 da change 009). É o único critério seguro
       para código numérico: uma heurística de formato apagaria valor legítimo;
    2. token que mistura letra e dígito, como ``C79-1588-010-38``.

    Notação científica é preservada: ``1.5e-7`` também mistura letra e dígito,
    mas é um valor, não um identificador.
    """
    auditados = {sku.lower() for sku in skus_auditados}

    def _apagar(match: re.Match[str]) -> str:
        token = match.group()
        if _PADRAO_CIENTIFICO.fullmatch(token):
            return token
        if token.lower() in auditados:
            return " "
        if _TEM_LETRA.search(token) and _TEM_DIGITO.search(token):
            return " "
        return token

    return _PADRAO_IDENTIFICADOR.sub(_apagar, texto)


#: Tolerância de comparação, para absorver arredondamento de exibição em
#: centavos: ``7862.752857`` exibido como ``R$ 7.862,75`` deve ser aceito.
_TOLERANCIA_ABSOLUTA = 0.01
#: Tolerância relativa para valores grandes (milhões), onde 1 centavo é ruído.
_TOLERANCIA_RELATIVA = 1e-4


def _normalizar(token: str) -> float | None:
    """Converte um token numérico em ``float``, tolerando os dois formatos."""
    texto = token.strip()
    if not texto:
        return None

    # ``1.234,56`` (pt-BR) -> ``1234.56``; ``1,234.56`` (en-US) -> ``1234.56``.
    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".")

    try:
        return float(texto)
    except ValueError:
        return None


def extrair_numeros(
    texto: str,
    skus_auditados: frozenset[str] = frozenset(),
) -> list[float]:
    """Extrai os números citados em um texto em português.

    Códigos de SKU são descartados: são identificadores auditados, não valores.
    Isso vale para os alfanuméricos (``C79-1588-010-38``) e, quando o conjunto
    de SKUs do estado é informado, também para os puramente numéricos
    (``206-0246-068-6``) — sem o conjunto, o código numérico seria lido como
    cinco valores e reprovaria toda redação que o citasse.

    A notação científica é consumida primeiro e substituída por um espaço, para
    que ``1.5e-7`` não seja partido em ``1.5`` e ``7`` pelo padrão decimal.
    """
    restante = texto or ""
    numeros: list[float] = []

    def _consumir_cientifico(match: re.Match[str]) -> str:
        valor = _normalizar(match.group())
        if valor is not None:
            numeros.append(valor)
        return " "

    restante = _PADRAO_CIENTIFICO.sub(_consumir_cientifico, restante)

    for match in _PADRAO_NUMERO.finditer(_remover_identificadores(restante, skus_auditados)):
        valor = _normalizar(match.group())
        if valor is not None:
            numeros.append(valor)
    return numeros


def _permitido(valor: float, permitidos: Iterable[float]) -> bool:
    for candidato in permitidos:
        margem = max(_TOLERANCIA_ABSOLUTA, abs(candidato) * _TOLERANCIA_RELATIVA)
        if abs(valor - candidato) <= margem:
            return True
    return False


#: Termos de arquitetura que jamais podem chegar ao seller (design D5 da 010).
#: Correspondência por palavra inteira: "capital" não casa "api".
_TERMOS_INTERNOS: frozenset[str] = frozenset(
    {
        "bigquery",
        "sql",
        "json",
        "pipeline",
        "prompt",
        "lente",
        "lentes",
        "comercial_",
        "especialista",
        "fallback",
        "validador",
        "adk",
        "api",
        "endpoint",
        "backend",
        "firestore",
        "vertex",
        "gemini",
        "llm",
        "schema",
        "token",
    }
)

#: Métricas internas da plataforma e a operação de estoque próprio (change 014).
#:
#: São números e termos que a Netshoes usa para decidir — não indicadores que o
#: seller contratou para ver. A redação orienta a mesma ação sem eles: delta
#: percentual frente ao vencedor, variação percentual de navegação e
#: participação na receita.
#:
#: Correspondência por palavra inteira e sem acento, de modo que "margem" e
#: "margens" casem mas "marginal" não.
_TERMOS_PROIBIDOS: frozenset[str] = frozenset(
    {
        "rentabilidade",
        "margem",
        "margens",
        "comissao",
        "take",
        "cvr",
        "conversao",
        "visitas",
        "sessoes",
        "canibalizacao",
    }
)

#: Expressões proibidas que não são palavra única e precisam de busca no texto
#: normalizado: a operação interna de estoque próprio e a disputa de Buy Box
#: contra a própria Netshoes (design D2 da 014).
_EXPRESSOES_PROIBIDAS: tuple[str, ...] = (
    "estoque 1p",
    "1p ativo",
    "estoque proprio",
    "propria netshoes",
    "proprio marketplace",
)

#: Bloco de código em markdown — sinal de resposta fora do papel consultivo.
_PADRAO_BLOCO_CODIGO = re.compile(r"```|`[^`\n]+`")
_PADRAO_PALAVRA = re.compile(r"[A-Za-zÀ-ÿ_]+")
#: ``1p``/``1P``: o extrator de palavras descarta dígito, então o termo precisa
#: de padrão próprio — e "1P" isolado é justamente o que vaza ao seller.
_PADRAO_UM_P = re.compile(r"\b1\s*[pP]\b")


def _sem_acento(texto: str) -> str:
    """Texto em minúsculas e sem acento, para casar termos e expressões."""
    import unicodedata

    decomposto = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn").lower()


def termos_internos_na_redacao(texto: str) -> tuple[str, ...]:
    """Termos internos presentes no texto, para auditoria do motivo.

    Cobre três famílias: vocabulário de arquitetura (change 010), métricas
    internas da plataforma e a operação de estoque próprio (change 014).
    """
    encontrados: list[str] = []
    for palavra in _PADRAO_PALAVRA.findall(texto or ""):
        # Sem acento: "sessões" e "canibalização" precisam casar com os termos
        # da lista, e o texto do seller vem acentuado.
        normalizada = _sem_acento(palavra)
        if normalizada in _TERMOS_INTERNOS or normalizada in _TERMOS_PROIBIDOS:
            encontrados.append(normalizada)

    normalizado = _sem_acento(texto)
    for expressao in _EXPRESSOES_PROIBIDAS:
        if expressao in normalizado:
            encontrados.append(expressao)
    if _PADRAO_UM_P.search(texto or ""):
        encontrados.append("1p")

    return tuple(encontrados)


def validar_sem_vazamento(texto: str) -> tuple[bool, tuple[str, ...]]:
    """Reprova redação que exponha arquitetura ou produza código (D5 da 010).

    Instrução de prompt não é verificável; comparação de termos é. Devolve
    ``(valido, termos)``. O filtro é conservador: prefere descartar uma redação
    boa a deixar vazar detalhe interno.
    """
    termos = list(termos_internos_na_redacao(texto))
    if _PADRAO_BLOCO_CODIGO.search(texto or ""):
        termos.append("bloco_de_codigo")
    return (not termos, tuple(termos))


def validar_numeros_da_redacao(
    texto: str,
    valores_permitidos: Iterable[float],
    skus_auditados: frozenset[str] = frozenset(),
) -> tuple[bool, tuple[float, ...]]:
    """Valida que todo número da redação existe no conjunto auditado.

    Devolve ``(valido, inventados)``. Números estruturais (1..3, 30, 100) são
    sempre aceitos, porque contagens de recomendação e percentuais de exibição
    aparecem legitimamente na redação. ``skus_auditados`` são os códigos do
    catálogo, descartados da extração como identificadores.
    """
    auditados = tuple(valores_permitidos) + tuple(NUMEROS_ESTRUTURAIS)
    inventados = tuple(
        numero
        for numero in extrair_numeros(texto, skus_auditados)
        if not _permitido(numero, auditados)
    )
    return (not inventados, inventados)
