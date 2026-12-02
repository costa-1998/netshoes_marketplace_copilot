"""Oportunidade de ascensão de SKU de Curva B (design D5 da 015).

O motor de diagnóstico só sabe apontar defeito: um SKU saudável recebe
``NENHUM`` e impacto zero. Num catálogo majoritariamente B e C, isso deixa de
fora justamente onde está a maior parte do crescimento.

Aqui mora a outra metade: um SKU de Curva B **sem gargalo** que reúne sinais
medidos de ascensão vira uma alavanca de crescimento. A regra é deliberadamente
conservadora em dois sentidos:

1. **Dois de três sinais.** Um sinal só transformaria qualquer SKU B saudável
   em "oportunidade"; os três deixariam a alavanca quase invisível.
2. **Nenhum impacto em reais.** Não existe fórmula declarada para "quanto se
   ganha subindo de curva", e estimar seria inventar — o mesmo raciocínio que a
   014 aplicou ao impacto ``R$ 0,00``. A oportunidade expõe os sinais, que são
   medidos, e a decisão fica com o seller.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from kam_agent.domain.enums import TipoGargalo
from kam_agent.domain.guardrails import delta_percentual, valor_medido
from kam_agent.domain.models import SkuFilhoConsolidado

#: Variação percentual de sessões acima da qual a demanda está em alta.
ASCENSAO_CRESCIMENTO_MINIMO = 0.10
#: Participação mínima do SKU na receita da janela para ter peso.
ASCENSAO_PARTICIPACAO_MINIMA = 0.05
#: Gap percentual máximo frente ao vencedor para ser "quase lá" na Buy Box.
ASCENSAO_GAP_MAXIMO = 0.05
#: Quantos dos três sinais precisam estar presentes.
ASCENSAO_SINAIS_MINIMOS = 2

#: Identificador do sinal, para texto e auditoria.
SINAL_CRESCIMENTO = "crescimento_demanda"
SINAL_PARTICIPACAO = "peso_na_receita"
SINAL_GAP_PRECO = "gap_de_preco"


@dataclass(frozen=True, slots=True)
class SinalAscensao:
    """Um sinal medido que sustenta a oportunidade.

    ``valor`` guarda a fração medida (``0.12`` = 12%), não a forma exibida: o
    conjunto auditado é numérico, e a formatação é da apresentação.
    """

    nome: str
    valor: float
    descricao: str


@dataclass(frozen=True, slots=True)
class OportunidadeAscensao:
    """Alavanca de crescimento de um SKU de Curva B, com os sinais medidos."""

    sku_pai: str
    sku_filho: str | None
    nome_produto: str | None
    sinais: tuple[SinalAscensao, ...]
    #: Receita da janela, usada só para ordenar as oportunidades entre si.
    receita: float | None = None

    @property
    def identidade(self) -> str:
        return self.sku_filho or self.sku_pai

    @property
    def nomes_dos_sinais(self) -> tuple[str, ...]:
        return tuple(sinal.nome for sinal in self.sinais)


def _sinal_crescimento(variacao_navegacao: float | None) -> SinalAscensao | None:
    """Demanda em alta: variação de sessões acima do mínimo (D5)."""
    if variacao_navegacao is None or variacao_navegacao <= ASCENSAO_CRESCIMENTO_MINIMO:
        return None
    return SinalAscensao(
        nome=SINAL_CRESCIMENTO,
        valor=variacao_navegacao,
        descricao="a procura pelo item cresceu no período",
    )


def _sinal_participacao(participacao_receita: float | None) -> SinalAscensao | None:
    """Peso na receita: participação igual ou acima do mínimo (D5)."""
    participacao = valor_medido(participacao_receita)
    if participacao is None or participacao < ASCENSAO_PARTICIPACAO_MINIMA:
        return None
    return SinalAscensao(
        nome=SINAL_PARTICIPACAO,
        valor=participacao,
        descricao="o item já tem peso relevante na receita da loja",
    )


def _sinal_gap_preco(
    preco_praticado: float | None, preco_vencedor: float | None
) -> SinalAscensao | None:
    """Gap pequeno: pouco acima do vencedor, e positivo (D5).

    Gap zero não é oportunidade de preço: o item já está alinhado, e "subir"
    não vem de mexer no preço. Por isso o intervalo é aberto em zero.
    """
    delta = delta_percentual(preco_praticado, preco_vencedor)
    if delta is None or delta <= 0 or delta > ASCENSAO_GAP_MAXIMO:
        return None
    return SinalAscensao(
        nome=SINAL_GAP_PRECO,
        valor=delta,
        descricao="o preço está a um passo pequeno do vencedor",
    )


def _e_curva_b(consolidado: SkuFilhoConsolidado) -> bool:
    curva = consolidado.categoria_curva
    return curva is not None and curva.strip().upper() == "B"


def avaliar_ascensao(
    consolidado: SkuFilhoConsolidado,
    *,
    participacao_receita: float | None = None,
    variacao_navegacao: float | None = None,
) -> OportunidadeAscensao | None:
    """Oportunidade de ascensão do SKU, ou ``None`` quando não há (D5).

    Só Curva B com SKU filho avaliável concorre. O gargalo é verificado pelo
    chamador — quem já diagnosticou sabe se o SKU é saudável, e repetir a
    classificação aqui criaria um segundo caminho para o mesmo julgamento.
    """
    if not consolidado.exige_sku_filho:
        return None
    if not _e_curva_b(consolidado):
        return None

    sinais = tuple(
        sinal
        for sinal in (
            _sinal_crescimento(variacao_navegacao),
            _sinal_participacao(participacao_receita),
            _sinal_gap_preco(consolidado.preco_por, consolidado.winner_avg_price),
        )
        if sinal is not None
    )
    if len(sinais) < ASCENSAO_SINAIS_MINIMOS:
        return None

    return OportunidadeAscensao(
        sku_pai=consolidado.sku_pai,
        sku_filho=consolidado.sku_filho,
        nome_produto=consolidado.nome_produto,
        sinais=sinais,
        receita=valor_medido(consolidado.receita_faturada),
    )


def avaliar_ascensoes(
    consolidados: Iterable[SkuFilhoConsolidado],
    *,
    diagnosticos: Iterable = (),
    variacoes_navegacao: dict[str, float] | None = None,
    receita_total: float | None = None,
    limite: int | None = None,
) -> tuple[OportunidadeAscensao, ...]:
    """Oportunidades do catálogo, ordenadas por receita decrescente.

    ``diagnosticos`` são os ``DiagnosticoSKU`` já calculados: SKU com gargalo
    classificável está sendo corrigido, e ascensão é outra conversa. A
    participação vem de ``receita_total`` — a mesma régua da 014.
    """
    consolidados = tuple(consolidados)
    variacoes = variacoes_navegacao or {}
    com_gargalo = {
        (getattr(d, "sku_filho", None) or getattr(d, "sku_pai", ""))
        for d in diagnosticos
        if getattr(d, "gargalo", TipoGargalo.NENHUM)
        not in (TipoGargalo.NENHUM, TipoGargalo.NAO_AVALIAVEL)
    }

    total = valor_medido(receita_total)
    oportunidades: list[OportunidadeAscensao] = []
    for consolidado in consolidados:
        identidade = consolidado.sku_filho or consolidado.sku_pai
        if identidade in com_gargalo:
            continue
        receita = valor_medido(consolidado.receita_faturada)
        participacao = receita / total if receita is not None and total is not None else None
        oportunidade = avaliar_ascensao(
            consolidado,
            participacao_receita=participacao,
            variacao_navegacao=variacoes.get(identidade),
        )
        if oportunidade is not None:
            oportunidades.append(oportunidade)

    oportunidades.sort(
        key=lambda o: (-(o.receita if o.receita is not None else -1.0), o.sku_pai, o.identidade)
    )
    return tuple(oportunidades[:limite] if limite is not None else oportunidades)


__all__ = [
    "ASCENSAO_CRESCIMENTO_MINIMO",
    "ASCENSAO_GAP_MAXIMO",
    "ASCENSAO_PARTICIPACAO_MINIMA",
    "ASCENSAO_SINAIS_MINIMOS",
    "SINAL_CRESCIMENTO",
    "SINAL_GAP_PRECO",
    "SINAL_PARTICIPACAO",
    "OportunidadeAscensao",
    "SinalAscensao",
    "avaliar_ascensao",
    "avaliar_ascensoes",
]
