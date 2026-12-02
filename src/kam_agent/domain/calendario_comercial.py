"""Calendário comercial e seleção de produtos sazonais (design D6 da 015).

O contato proativo de segunda-feira e o de véspera de Black Friday não podem
dizer a mesma coisa. Este módulo responde duas perguntas, de forma puramente
determinística:

1. **Que ocasião comercial é esta data?** Tabela local, sem serviço externo:
   calendário externo traria rede, latência e imprevisibilidade para um dado que
   muda uma vez por ano.
2. **Quais SKUs do seller têm maior potencial no pico de procura?** Cruzamento
   por categoria e nome, ordenado por receita, sem aderência inventada.

Precedência: a ocasião **promocional** vence a rotina semanal. Uma Black Friday
que cai numa segunda-feira é pico de demanda, não cadência — e o pico é mais
específico e mais acionável.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from kam_agent.domain.guardrails import valor_medido
from kam_agent.domain.models import SkuFilhoConsolidado


class OcasaoComercial(StrEnum):
    """Ocasiões comerciais reconhecidas pelo copiloto."""

    ROTINA_SEMANAL = "rotina_semanal"
    DATA_DUPLA = "data_dupla"
    DIA_DAS_MAES = "dia_das_maes"
    DIA_DOS_PAIS = "dia_dos_pais"
    BLACK_FRIDAY = "black_friday"
    NATAL = "natal"
    DIA_DO_CONSUMIDOR = "dia_do_consumidor"


#: Rótulo legível da ocasião, para texto ao seller.
ROTULO_OCASIAO: dict[OcasaoComercial, str] = {
    OcasaoComercial.ROTINA_SEMANAL: "a rotina da semana",
    OcasaoComercial.DATA_DUPLA: "o 11/11",
    OcasaoComercial.DIA_DAS_MAES: "o Dia das Mães",
    OcasaoComercial.DIA_DOS_PAIS: "o Dia dos Pais",
    OcasaoComercial.BLACK_FRIDAY: "a Black Friday",
    OcasaoComercial.NATAL: "o Natal",
    OcasaoComercial.DIA_DO_CONSUMIDOR: "o Dia do Consumidor",
}

#: Palavras-chave por ocasião, aplicadas a categoria e nome do produto.
#:
#: São termos de aderência comercial, não de marca: "presente" e "infantil"
#: valem para qualquer data comemorativa, enquanto "mãe", "pai" e "natal"
#: apontam para o público da ocasião.
PALAVRAS_SAZONAIS: dict[OcasaoComercial, tuple[str, ...]] = {
    OcasaoComercial.ROTINA_SEMANAL: (),
    OcasaoComercial.DATA_DUPLA: (),
    OcasaoComercial.DIA_DAS_MAES: (
        "mae",
        "maes",
        "feminino",
        "mulher",
        "presente",
        "floral",
    ),
    OcasaoComercial.DIA_DOS_PAIS: (
        "pai",
        "pais",
        "masculin",
        "homem",
        "presente",
    ),
    OcasaoComercial.BLACK_FRIDAY: (
        "tenis",
        "chuteira",
        "camiseta",
        "conjunto",
        "esportivo",
    ),
    OcasaoComercial.NATAL: (
        "presente",
        "infantil",
        "conjunto",
        "kit",
        "camiseta",
    ),
    OcasaoComercial.DIA_DO_CONSUMIDOR: (
        "esportivo",
        "tenis",
        "camiseta",
        "acessorio",
    ),
}

#: Quantos produtos sazonais o plano destaca, no máximo.
MAX_PRODUTOS_SAZONAIS = 3

#: Janela em dias, antes e depois, em que a Black Friday está "ativa".
JANELA_BLACK_FRIDAY_DIAS = 7


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn").lower()


def _segundo_domingo(mes: int, ano: int) -> date:
    """Data do segundo domingo de um mês (Dia das Mães, Dia dos Pais)."""
    primeiro = date(ano, mes, 1)
    # ``weekday()``: segunda = 0, domingo = 6.
    dias_ate_domingo = (6 - primeiro.weekday()) % 7
    return primeiro + timedelta(days=dias_ate_domingo + 7)


def _ultima_sexta_de_novembro(ano: int) -> date:
    ultimo = date(ano, 12, 1) - timedelta(days=1)
    return ultimo - timedelta(days=(ultimo.weekday() - 4) % 7)


def _black_friday_ativa(data: date) -> bool:
    """True dentro da janela da Black Friday (semana antes e depois)."""
    alvo = _ultima_sexta_de_novembro(data.year)
    return abs((data - alvo).days) <= JANELA_BLACK_FRIDAY_DIAS


def ocasiao_para_data(data: date) -> OcasaoComercial | None:
    """Ocasião comercial da data, ou ``None`` quando não há (D6).

    Ordem de precedência: promocionais antes da rotina semanal; entre
    promocionais, a janela mais específica primeiro (Black Friday antes de
    Natal, porque a janela da BF pode encostar em dezembro).
    """
    if _black_friday_ativa(data):
        return OcasaoComercial.BLACK_FRIDAY
    if (data.month, data.day) == (11, 11):
        return OcasaoComercial.DATA_DUPLA
    if (data.month, data.day) == (3, 15):
        return OcasaoComercial.DIA_DO_CONSUMIDOR
    if (data.month, data.day) == (12, 25):
        return OcasaoComercial.NATAL
    if data == _segundo_domingo(5, data.year):
        return OcasaoComercial.DIA_DAS_MAES
    if data == _segundo_domingo(8, data.year):
        return OcasaoComercial.DIA_DOS_PAIS
    # Rotina semanal: segunda-feira, o dia em que o KAM fala com a carteira.
    if data.weekday() == 0:
        return OcasaoComercial.ROTINA_SEMANAL
    return None


@dataclass(frozen=True, slots=True)
class ProdutoSazonal:
    """SKU com aderência medida à ocasião comercial."""

    sku_pai: str
    sku_filho: str | None
    nome_produto: str | None
    categoria: str | None
    #: Termos da ocasião que casaram com categoria ou nome.
    termos: tuple[str, ...]
    receita: float | None = None

    @property
    def identidade(self) -> str:
        return self.sku_filho or self.sku_pai


def _termos_aderentes(
    consolidado: SkuFilhoConsolidado, palavras: tuple[str, ...]
) -> tuple[str, ...]:
    """Termos da ocasião presentes na categoria ou no nome do produto."""
    alvo = _sem_acento(
        " ".join(
            parte for parte in (consolidado.categoria_do_produto, consolidado.nome_produto) if parte
        )
    )
    if not alvo:
        return ()
    return tuple(palavra for palavra in palavras if palavra in alvo)


def produtos_sazonais(
    consolidados: Iterable[SkuFilhoConsolidado],
    ocasiao: OcasaoComercial | None,
    *,
    limite: int = MAX_PRODUTOS_SAZONAIS,
) -> tuple[ProdutoSazonal, ...]:
    """SKUs com maior potencial na ocasião, ordenados por receita (D6).

    Ocasião sem palavras-chave (rotina semanal, data dupla) não destaca produto:
    a cadência da semana não tem pico de categoria, e sugerir um item qualquer
    seria aderência inventada.
    """
    if ocasiao is None:
        return ()
    palavras = PALAVRAS_SAZONAIS.get(ocasiao, ())
    if not palavras:
        return ()

    candidatos: list[ProdutoSazonal] = []
    for consolidado in consolidados:
        if not consolidado.exige_sku_filho:
            continue
        termos = _termos_aderentes(consolidado, palavras)
        if not termos:
            continue
        candidatos.append(
            ProdutoSazonal(
                sku_pai=consolidado.sku_pai,
                sku_filho=consolidado.sku_filho,
                nome_produto=consolidado.nome_produto,
                categoria=consolidado.categoria_do_produto,
                termos=termos,
                receita=valor_medido(consolidado.receita_faturada),
            )
        )

    candidatos.sort(
        key=lambda p: (
            -(p.receita if p.receita is not None else -1.0),
            p.sku_pai,
            p.identidade,
        )
    )
    return tuple(candidatos[:limite])


def resolver_ocasiao(
    data_referencia: date,
    ocasiao_informada: OcasaoComercial | None = None,
) -> OcasaoComercial | None:
    """Ocasião efetiva: a informada vence a inferida (D6).

    ``ocasiao_informada`` explícita sempre prevalece — é o que permite ao
    operador do simulador testar Black Friday em junho.
    """
    if ocasiao_informada is not None:
        return ocasiao_informada
    return ocasiao_para_data(data_referencia)


__all__ = [
    "JANELA_BLACK_FRIDAY_DIAS",
    "MAX_PRODUTOS_SAZONAIS",
    "PALAVRAS_SAZONAIS",
    "ROTULO_OCASIAO",
    "OcasaoComercial",
    "ProdutoSazonal",
    "ocasiao_para_data",
    "produtos_sazonais",
    "resolver_ocasiao",
]
