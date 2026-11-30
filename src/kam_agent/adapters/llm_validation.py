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
#: ``12,5%``. Aceita separador de milhar com ponto e decimal com vírgula.
_PADRAO_NUMERO = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?")

#: Identificadores alfanuméricos (``C79-1588-010-38``, ``F1``) não são valores:
#: são códigos de SKU já auditados no estado. Sem este descarte, o validador
#: reprovaria qualquer redação que cite um SKU com dígitos no código.
_PADRAO_IDENTIFICADOR = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_TEM_LETRA = re.compile(r"[A-Za-z]")
_TEM_DIGITO = re.compile(r"\d")


def _remover_identificadores(texto: str) -> str:
    """Apaga tokens alfanuméricos que misturam letra e dígito (códigos de SKU)."""

    def _apagar(match: re.Match[str]) -> str:
        token = match.group()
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


def extrair_numeros(texto: str) -> list[float]:
    """Extrai os números citados em um texto em português.

    Códigos de SKU (tokens que misturam letra e dígito) são descartados: são
    identificadores auditados, não valores.
    """
    numeros: list[float] = []
    for match in _PADRAO_NUMERO.finditer(_remover_identificadores(texto or "")):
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


def validar_numeros_da_redacao(
    texto: str,
    valores_permitidos: Iterable[float],
) -> tuple[bool, tuple[float, ...]]:
    """Valida que todo número da redação existe no conjunto auditado.

    Devolve ``(valido, inventados)``. Números estruturais (1..3, 30, 100) são
    sempre aceitos, porque contagens de recomendação e percentuais de exibição
    aparecem legitimamente na redação.
    """
    auditados = tuple(valores_permitidos) + tuple(NUMEROS_ESTRUTURAIS)
    inventados = tuple(
        numero for numero in extrair_numeros(texto) if not _permitido(numero, auditados)
    )
    return (not inventados, inventados)
