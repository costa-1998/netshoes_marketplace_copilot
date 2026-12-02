"""Unidade percentual normalizada na leitura (change 017, design D2).

A tabela ``_V1`` entrega percentual em pontos (``23.77``); o domínio trabalha em
fração (``0.2377``). O que estes testes travam é a consequência de não
normalizar, que não é cosmética: com a comissão em pontos, o custo implícito
fica negativo, o preço-piso cai para zero e o guardrail de rentabilidade passa
a aprovar qualquer redução. Medido no seller ``7863`` da base real: 21 SKUs
elegíveis, 21 aprovados, 20 com rentabilidade projetada acima de 100%.
"""

from __future__ import annotations

import pytest

from kam_agent.adapters.schema_mapping import (
    COLUNAS_PERCENTUAIS,
    ESCALA_PONTOS_PARA_FRACAO,
    converter_registro,
    entradas_por_origem,
)
from kam_agent.domain.enums import ResultadoGuardrail
from kam_agent.domain.guardrails import classificar_gargalo
from kam_agent.domain.models import PerformanceSKU
from kam_agent.domain.price_simulation import calcular_preco_piso, simular_reducao_para_vencedor

# --- Conversão na leitura ---------------------------------------------------


#: Campo do domínio → nome da coluna na ``_V1``. Só a conversão difere; as
#: demais colunas percentuais têm o mesmo nome nas duas origens.
_COLUNA_NA_V1 = {"taxa_conversao": "taxa_de_conversao"}


@pytest.mark.parametrize("campo", sorted(COLUNAS_PERCENTUAIS))
def test_percentual_da_v1_vira_fracao(campo: str) -> None:
    """``23.77`` em pontos é 23,77%, e o domínio recebe ``0.2377``."""
    convertidos = converter_registro({_COLUNA_NA_V1.get(campo, campo): "23.77"}, "bigquery")
    assert convertidos[campo] == pytest.approx(0.2377)


def test_percentual_da_fixture_nao_e_dividido() -> None:
    """A fixture já entrega fração; aplicar escala nela inverteria o erro."""
    assert converter_registro({"taxa_conversao": "0.0169"}, "fixture")[
        "taxa_conversao"
    ] == pytest.approx(0.0169)


def test_cem_por_cento_vira_um() -> None:
    """``100`` não pode ser tratado por heurística de valor: é 100%, fração 1.0."""
    convertidos = converter_registro({"buybox_win_rate": "100"}, "bigquery")
    assert convertidos["buybox_win_rate"] == pytest.approx(1.0)


def test_percentual_ausente_continua_ausente() -> None:
    convertidos = converter_registro({"taxa_conversao": None}, "bigquery")
    assert convertidos["taxa_conversao"] is None


def test_zero_percentual_continua_zero() -> None:
    """Comissão zerada é campo não preenchido, não "sem comissão" — mas o
    valor lido continua sendo zero, e quem decide o significado é o guardrail."""
    convertidos = converter_registro({"percentual_de_comissao": "0"}, "bigquery")
    assert convertidos["percentual_de_comissao"] == 0.0


def test_escala_e_declarada_por_coluna_nao_inferida_do_valor() -> None:
    """Só as colunas percentuais da origem bigquery carregam escala."""
    com_escala = {e.campo for e in entradas_por_origem("bigquery") if e.escala != 1.0}
    assert com_escala == COLUNAS_PERCENTUAIS


# --- Consequência no guardrail ---------------------------------------------


def _registro(**extra) -> PerformanceSKU:
    base = {
        "data": __import__("datetime").date(2026, 11, 30),
        "id_seller": "7863",
        "sku_pai": "P1",
        "sku_filho": "F1",
        "preco_por": 269.0,
        "winner_avg_price": 249.9,
        "unidades_vendidas": 2,
        "margem": 85.3,
        "receita_faturada": 359.8,
    }
    return PerformanceSKU(**{**base, **extra})


def test_piso_de_rentabilidade_operante_com_percentual_normalizado() -> None:
    """Com a comissão em fração, o preço-piso é positivo e finito.

    Era o defeito medido: com ``percentual_de_comissao`` em pontos, o custo
    implícito ficava negativo e ``calcular_preco_piso`` devolvia ``0.0`` — o
    guardrail aprovava qualquer redução.
    """
    piso = calcular_preco_piso(custo=100.0, comissao=0.2377)
    assert piso is not None
    assert piso > 0


def test_comissao_em_pontos_desligaria_o_piso() -> None:
    """Regressão do erro: ``23.77`` como comissão torna o piso inatingível.

    O teste existe para que a escala não volte a ser esquecida: se alguém
    remover a conversão, este cenário (comissão crua em pontos) produz o
    denominador negativo que desliga o guardrail.
    """
    assert calcular_preco_piso(custo=100.0, comissao=23.77) is None


def test_simulacao_reprova_reducao_que_destroi_margem() -> None:
    """Reduzir ao vencedor com margem apertada não passa do piso."""
    registro = _registro(percentual_de_comissao=0.30, margem=10.0, unidades_vendidas=1)
    resultado = simular_reducao_para_vencedor(registro)
    assert resultado.resultado is ResultadoGuardrail.BLOQUEADO


def test_gargalo_logistico_aparece_com_buybox_em_pontos_normalizado() -> None:
    """``7.14`` de vitória é 7,14%, não 714%: o gargalo é logístico.

    Sem a conversão, ``buybox_win_rate < 0.50`` lê "714% de vitória" e classifica
    como saudável — o gargalo logístico vira código morto.
    """
    convertidos = converter_registro(
        {
            "buybox_win_rate": "7.14",
            "preco_por": "269.0",
            "winner_avg_price": "269.0",
            "delta_preco": "0",
            "delta_prazo": "2.5",
            "categoria_curva": "B",
            "cobertura": "20",
            "compras_faturadas": "1",
            "cliques": "10",
            "cancelamentos": "0",
        },
        "bigquery",
    )
    registro = _registro(**{k: v for k, v in convertidos.items() if v is not None})
    assert registro.buybox_win_rate == pytest.approx(0.0714)
    assert classificar_gargalo(registro).value == "logistica_prazo_frete"


def test_escala_da_v1_e_a_declarada() -> None:
    assert ESCALA_PONTOS_PARA_FRACAO == 0.01
