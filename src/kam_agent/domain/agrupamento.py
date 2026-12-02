"""Agrupamento de recomendações de ação idêntica (design D3 da 015).

O Top 3 é uma tupla de ``Recomendacao``, uma por SKU. Quando três itens pedem
ajuste de frete, o seller lê três comandos iguais e gasta a atenção três vezes
na mesma decisão.

Este módulo é **camada de apresentação**: recebe até três recomendações já
selecionadas por ``consolidar_top3`` e devolve de uma a três ações. O limite de
três é guardrail de negócio e não muda — agrupar é apresentar melhor o que já
foi escolhido, nunca recomendar mais.

Duas regras que parecem detalhe e não são:

- **A chave é o tipo de ação, não o gargalo.** Dois SKUs com
  ``AJUSTE_FRETE_PRAZO`` vão juntos ainda que um seja gargalo logístico e o
  outro, atrito de checkout rebaixado — o que o seller executa é a mesma coisa.
- **Impacto combinado ausente quando algum item não tem impacto medido.**
  Somar ``None`` como zero repetiria, numa camada nova, o defeito que a 014
  corrigiu no motor.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from kam_agent.domain.enums import Severidade, TipoGargalo, TipoRecomendacao
from kam_agent.domain.models import Recomendacao


@dataclass(frozen=True, slots=True)
class ItemAcao:
    """Um SKU dentro de uma ação agrupada."""

    sku_pai: str
    sku_filho: str | None
    impacto: float | None
    gargalo: TipoGargalo

    @property
    def identidade(self) -> str:
        return self.sku_filho or self.sku_pai


@dataclass(frozen=True, slots=True)
class AcaoAgrupada:
    """Uma ação do Top 3, com todos os SKUs que a compartilham."""

    tipo: TipoRecomendacao
    itens: tuple[ItemAcao, ...]
    #: Soma dos impactos medidos; ``None`` quando algum item não tem impacto.
    impacto_combinado: float | None
    #: Gargalo mais grave do grupo — o que define a cor e o badge no card.
    gargalo_principal: TipoGargalo

    @property
    def quantidade(self) -> int:
        return len(self.itens)

    @property
    def identidades(self) -> tuple[str, ...]:
        return tuple(item.identidade for item in self.itens)


#: Ordem de gravidade para escolher o gargalo principal do grupo (menor = pior).
_ORDEM_GARGALO: dict[TipoGargalo, int] = {
    TipoGargalo.RUPTURA_CURVA_A: 0,
    TipoGargalo.LOGISTICA_PRAZO_FRETE: 1,
    TipoGargalo.PRECO_ACIMA_CONCORRENTE: 2,
    TipoGargalo.CANCELAMENTO_ALTO: 3,
    TipoGargalo.ATRITO_CHECKOUT: 4,
    TipoGargalo.NENHUM: 5,
    TipoGargalo.NAO_AVALIAVEL: 6,
}


def _impacto_combinado(itens: tuple[ItemAcao, ...]) -> float | None:
    """Soma dos impactos medidos, ou ``None`` se algum item não foi medido."""
    if any(item.impacto is None for item in itens):
        return None
    return float(sum(item.impacto for item in itens if item.impacto is not None))


def _gargalo_principal(itens: tuple[ItemAcao, ...]) -> TipoGargalo:
    return min(
        (item.gargalo for item in itens),
        key=lambda g: (_ORDEM_GARGALO.get(g, 99), g.value),
    )


def agrupar_recomendacoes(
    recomendacoes: Iterable[Recomendacao],
) -> tuple[AcaoAgrupada, ...]:
    """Agrupa as recomendações por tipo de ação, com ordem determinística (D3).

    A ordem dos grupos é por impacto combinado decrescente (ausente por
    último), depois pelo tipo em ordem lexicográfica. Dentro do grupo, os itens
    seguem por impacto decrescente e identidade. Estável entre execuções.
    """
    por_tipo: dict[TipoRecomendacao, list[ItemAcao]] = {}
    for recomendacao in recomendacoes:
        por_tipo.setdefault(recomendacao.tipo, []).append(
            ItemAcao(
                sku_pai=recomendacao.sku_pai,
                sku_filho=recomendacao.sku_filho,
                impacto=recomendacao.impacto_financeiro_estimado,
                gargalo=recomendacao.gargalo,
            )
        )

    acoes: list[AcaoAgrupada] = []
    for tipo, itens in por_tipo.items():
        ordenados = tuple(
            sorted(
                itens,
                key=lambda i: (
                    -(i.impacto if i.impacto is not None else -1.0),
                    i.sku_pai,
                    i.identidade,
                ),
            )
        )
        acoes.append(
            AcaoAgrupada(
                tipo=tipo,
                itens=ordenados,
                impacto_combinado=_impacto_combinado(ordenados),
                gargalo_principal=_gargalo_principal(ordenados),
            )
        )

    acoes.sort(
        key=lambda a: (
            -(a.impacto_combinado if a.impacto_combinado is not None else -1.0),
            a.tipo.value,
        )
    )
    return tuple(acoes)


def severidade_do_grupo(acao: AcaoAgrupada, severidades: dict[str, Severidade]) -> Severidade:
    """Severidade mais grave entre os itens do grupo.

    O card mostra um badge por ação; usar a severidade do primeiro item faria a
    ação parecer mais leve do que o pior caso que ela contém.
    """
    candidatas = [
        severidades[item.identidade] for item in acao.itens if item.identidade in severidades
    ]
    if not candidatas:
        return Severidade.NAO_AVALIAVEL
    return min(candidatas, key=lambda s: s.ordem)


__all__ = [
    "AcaoAgrupada",
    "ItemAcao",
    "agrupar_recomendacoes",
    "severidade_do_grupo",
]
