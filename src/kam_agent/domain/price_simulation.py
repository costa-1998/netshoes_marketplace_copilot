"""Simulação de preço com piso de rentabilidade (guardrail #6, design D6/D7).

Recalcula a rentabilidade projetada ao reduzir ``preco_por`` para
``winner_avg_price``, mantendo o custo unitário e o percentual de comissão
vigentes. Rejeita a simulação quando a rentabilidade projetada não permanece
acima de 5%, quando o SKU tem 1P ativo ou quando está em ruptura de Curva A.
"""

from __future__ import annotations

from kam_agent.domain.enums import ResultadoGuardrail
from kam_agent.domain.guardrails import PISO_RENTABILIDADE, valor_medido
from kam_agent.domain.models import PerformanceSKU, ResultadoGuardrailDetalhado


class ResultadoSimulacaoPreco(ResultadoGuardrailDetalhado):
    """Resultado de guardrail acrescido dos números projetados."""

    preco_projetado: float | None = None
    rentabilidade_projetada: float | None = None
    margem_projetada: float | None = None
    preco_piso: float | None = None


def custo_unitario_implicito(registro: PerformanceSKU) -> float | None:
    """Custo unitário implícito, derivado do estado atual do registro.

    ``custo = preco_por * (1 - comissao) - margem / unidades``

    Preço e comissão são medições (D1/014): comissão zero não é "sem
    comissão", é percentual que a origem não preencheu — e derivar custo com
    ela produziria um preço-piso falso. Margem e unidades são contagem/valor da
    janela: zero ali é informação, e a fórmula só exige que existam.
    """
    preco = valor_medido(registro.preco_por)
    comissao = valor_medido(registro.percentual_de_comissao)
    margem = registro.margem
    unidades = registro.unidades_vendidas
    if preco is None or comissao is None or margem is None or not unidades:
        return None
    return preco * (1 - comissao) - margem / unidades


def calcular_preco_piso(
    custo: float,
    comissao: float,
    piso: float = PISO_RENTABILIDADE,
) -> float | None:
    """Menor preço que sustenta ``rentabilidade > piso`` (design D6).

    A rentabilidade projetada é ``(preco * (1 - comissao) - custo) / preco``.
    Resolvendo ``> piso``: ``preco_piso = custo / (1 - comissao - piso)``.
    Devolve ``None`` quando o denominador não é positivo — o piso é
    inatingível para qualquer preço.
    """
    denominador = 1 - comissao - piso
    if denominador <= 0:
        return None
    if custo < 0:
        return 0.0
    return custo / denominador


def _margem_total(preco: float, custo: float, comissao: float, unidades: float) -> float:
    return (preco * (1 - comissao) - custo) * unidades


def _bloqueio_por_guardrail(registro: PerformanceSKU) -> str | None:
    """Motivo de bloqueio por 1P ou ruptura de Curva A, se houver (design D7)."""
    from kam_agent.domain.guardrails import avaliar_ruptura_curva_a

    if registro.tem_1p:
        # O motivo é auditável internamente, mas não compõe texto ao seller
        # (D2/014): a redação é reprovada se mencionar 1P.
        return "SKU filho com 1P ativo: redução de preço proibida pela trava 1P."

    ruptura = avaliar_ruptura_curva_a(registro)
    if ruptura.resultado is ResultadoGuardrail.BLOQUEADO:
        return f"SKU filho em ruptura de Curva A: {ruptura.motivo}"

    return None


def simular_reducao_para_vencedor(
    registro: PerformanceSKU,
) -> ResultadoSimulacaoPreco:
    """Simula reduzir o preço praticado ao preço de referência vencedor."""
    guardrail = "rentabilidade_simulacao_preco"

    # Preços são medições (D1/014): zero não é preço, é campo não preenchido.
    preco_praticado = valor_medido(registro.preco_por)
    preco_alvo = valor_medido(registro.winner_avg_price)
    if preco_praticado is None or preco_alvo is None:
        return ResultadoSimulacaoPreco(
            guardrail=guardrail,
            resultado=ResultadoGuardrail.NAO_AVALIAVEL,
            motivo="Preço praticado ou preço vencedor não medido.",
        )

    if preco_alvo >= preco_praticado:
        return ResultadoSimulacaoPreco(
            guardrail=guardrail,
            resultado=ResultadoGuardrail.APROVADO,
            motivo="Preço praticado já é menor ou igual ao vencedor; sem redução.",
            preco_projetado=preco_praticado,
        )

    bloqueio = _bloqueio_por_guardrail(registro)
    if bloqueio is not None:
        return ResultadoSimulacaoPreco(
            guardrail=guardrail,
            resultado=ResultadoGuardrail.BLOQUEADO,
            motivo=bloqueio,
            preco_projetado=preco_alvo,
        )

    # Comissão é percentual da plataforma: ausente ou zero não sustenta
    # projeção — zero ali significa "não veio", não "sem comissão".
    comissao = valor_medido(registro.percentual_de_comissao)
    if comissao is None:
        return ResultadoSimulacaoPreco(
            guardrail=guardrail,
            resultado=ResultadoGuardrail.NAO_AVALIAVEL,
            motivo="Percentual de comissão não medido.",
            preco_projetado=preco_alvo,
        )

    custo = custo_unitario_implicito(registro)
    if custo is None:
        return ResultadoSimulacaoPreco(
            guardrail=guardrail,
            resultado=ResultadoGuardrail.NAO_AVALIAVEL,
            motivo="Margem ou unidades vendidas ausentes para derivar o custo.",
            preco_projetado=preco_alvo,
        )

    unidades = registro.unidades_vendidas or 0
    receita_projetada = preco_alvo * unidades
    if receita_projetada <= 0:
        return ResultadoSimulacaoPreco(
            guardrail=guardrail,
            resultado=ResultadoGuardrail.NAO_AVALIAVEL,
            motivo="Receita projetada não positiva.",
            preco_projetado=preco_alvo,
        )

    margem_projetada = _margem_total(preco_alvo, custo, comissao, unidades)
    rentabilidade_projetada = margem_projetada / receita_projetada
    preco_piso = calcular_preco_piso(custo, comissao)

    if rentabilidade_projetada <= PISO_RENTABILIDADE:
        return ResultadoSimulacaoPreco(
            guardrail=guardrail,
            resultado=ResultadoGuardrail.BLOQUEADO,
            motivo=(
                f"Rentabilidade projetada de {rentabilidade_projetada:.2%} "
                f"não supera o piso de {PISO_RENTABILIDADE:.0%}."
            ),
            preco_projetado=preco_alvo,
            rentabilidade_projetada=rentabilidade_projetada,
            margem_projetada=margem_projetada,
            preco_piso=preco_piso,
        )

    return ResultadoSimulacaoPreco(
        guardrail=guardrail,
        resultado=ResultadoGuardrail.APROVADO,
        motivo=(
            f"Rentabilidade projetada de {rentabilidade_projetada:.2%} "
            f"supera o piso de {PISO_RENTABILIDADE:.0%}."
        ),
        preco_projetado=preco_alvo,
        rentabilidade_projetada=rentabilidade_projetada,
        margem_projetada=margem_projetada,
        preco_piso=preco_piso,
    )
