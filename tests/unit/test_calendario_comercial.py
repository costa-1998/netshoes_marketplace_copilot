"""Calendário comercial e produtos sazonais (change 015, design D6).

Duas perguntas, ambas determinísticas: que ocasião é esta data, e quais SKUs
têm aderência a ela. O que estes testes travam é a precedência (promocional
vence rotina) e a recusa em inventar aderência.
"""

from __future__ import annotations

from datetime import date

import pytest

from kam_agent.domain.calendario_comercial import (
    MAX_PRODUTOS_SAZONAIS,
    OcasaoComercial,
    ocasiao_para_data,
    produtos_sazonais,
    resolver_ocasiao,
)
from kam_agent.domain.models import SkuFilhoConsolidado

BASE = date(2026, 11, 27)


def _consolidado(**extra: object) -> SkuFilhoConsolidado:
    dados: dict[str, object] = {
        "id_seller": "10026",
        "sku_pai": "P1",
        "sku_filho": "F1",
        "data_ultimo_snapshot": BASE,
        "dias_na_janela": 14,
        "nome_produto": "Camiseta Elite Brasil Masculina - G",
        "categoria_do_produto": "Roupas",
        "receita_faturada": 1000.0,
    }
    dados.update(extra)
    return SkuFilhoConsolidado(**dados)


# --- Inferência por data ---------------------------------------------------


def test_segunda_feira_e_rotina_semanal() -> None:
    # 2026-06-15 é uma segunda-feira, fora de qualquer janela promocional.
    assert date(2026, 6, 15).weekday() == 0
    assert ocasiao_para_data(date(2026, 6, 15)) is OcasaoComercial.ROTINA_SEMANAL


def test_terca_feira_sem_data_comercial_nao_tem_ocasiao() -> None:
    assert date(2026, 6, 16).weekday() == 1
    assert ocasiao_para_data(date(2026, 6, 16)) is None


def test_data_dupla() -> None:
    assert ocasiao_para_data(date(2026, 11, 11)) is OcasaoComercial.DATA_DUPLA


def test_dia_do_consumidor() -> None:
    assert ocasiao_para_data(date(2027, 3, 15)) is OcasaoComercial.DIA_DO_CONSUMIDOR


def test_natal() -> None:
    assert ocasiao_para_data(date(2026, 12, 25)) is OcasaoComercial.NATAL


def test_dia_das_maes_e_o_segundo_domingo_de_maio() -> None:
    # Maio de 2027 começa num sábado: domingos 2 e 9 → segundo domingo = 9.
    assert date(2027, 5, 1).weekday() == 5
    assert ocasiao_para_data(date(2027, 5, 9)) is OcasaoComercial.DIA_DAS_MAES
    assert ocasiao_para_data(date(2027, 5, 2)) is None


def test_dia_dos_pais_e_o_segundo_domingo_de_agosto() -> None:
    # Agosto de 2026 começa num sábado: segundo domingo = 9.
    assert date(2026, 8, 1).weekday() == 5
    assert ocasiao_para_data(date(2026, 8, 9)) is OcasaoComercial.DIA_DOS_PAIS


def test_black_friday_na_janela() -> None:
    # Última sexta de novembro de 2026: 27/11.
    assert date(2026, 11, 27).weekday() == 4
    assert ocasiao_para_data(date(2026, 11, 27)) is OcasaoComercial.BLACK_FRIDAY
    assert ocasiao_para_data(date(2026, 11, 24)) is OcasaoComercial.BLACK_FRIDAY
    assert ocasiao_para_data(date(2026, 12, 2)) is OcasaoComercial.BLACK_FRIDAY


def test_fora_da_janela_da_black_friday() -> None:
    assert ocasiao_para_data(date(2026, 11, 10)) is not OcasaoComercial.BLACK_FRIDAY


def test_promocional_vence_rotina_semanal() -> None:
    """Uma Black Friday que cai na segunda é pico de demanda, não cadência."""
    # 2026-11-23 é segunda-feira e está a 4 dias da BF (27/11).
    assert date(2026, 11, 23).weekday() == 0
    assert ocasiao_para_data(date(2026, 11, 23)) is OcasaoComercial.BLACK_FRIDAY


# --- Ocasião explícita -----------------------------------------------------


def test_ocasiao_informada_prevalece() -> None:
    assert (
        resolver_ocasiao(date(2026, 6, 15), OcasaoComercial.BLACK_FRIDAY)
        is OcasaoComercial.BLACK_FRIDAY
    )


def test_sem_ocasiao_informada_infere_pela_data() -> None:
    assert resolver_ocasiao(date(2026, 6, 15)) is OcasaoComercial.ROTINA_SEMANAL


def test_cyber_monday_continua_na_janela_promocional() -> None:
    """A janela cobre a semana inteira da Black Friday, inclusive a segunda seguinte."""
    assert ocasiao_para_data(date(2026, 11, 30)) is OcasaoComercial.BLACK_FRIDAY


# --- Produtos sazonais -----------------------------------------------------


def test_dia_das_maes_destaca_produto_feminino() -> None:
    produtos = produtos_sazonais(
        (
            _consolidado(sku_filho="F1", nome_produto="Tênis Challenger Feminino Preto"),
            _consolidado(sku_filho="F2", nome_produto="Luva Penalty Training"),
        ),
        OcasaoComercial.DIA_DAS_MAES,
    )
    assert [p.identidade for p in produtos] == ["F1"]
    assert "feminino" in produtos[0].termos


def test_black_friday_destaca_esportivo() -> None:
    produtos = produtos_sazonais(
        (_consolidado(nome_produto="Chuteira Penalty Matis Kids"),),
        OcasaoComercial.BLACK_FRIDAY,
    )
    assert len(produtos) == 1


def test_produto_sem_aderencia_nao_e_destacado() -> None:
    produtos = produtos_sazonais(
        (
            _consolidado(
                nome_produto="Prancheta Tática Magnética", categoria_do_produto="Acessórios"
            ),
        ),
        OcasaoComercial.DIA_DAS_MAES,
    )
    assert produtos == ()


def test_ocasiao_sem_palavras_nao_destaca() -> None:
    """Rotina semanal não tem pico de categoria: destacar seria inventar."""
    assert produtos_sazonais((_consolidado(),), OcasaoComercial.ROTINA_SEMANAL) == ()
    assert produtos_sazonais((_consolidado(),), OcasaoComercial.DATA_DUPLA) == ()


def test_ocasiao_ausente_nao_destaca() -> None:
    assert produtos_sazonais((_consolidado(),), None) == ()


def test_produtos_sazonais_ordenados_por_receita() -> None:
    produtos = produtos_sazonais(
        (
            _consolidado(sku_filho="F1", nome_produto="Camiseta Esportiva", receita_faturada=100.0),
            _consolidado(sku_filho="F2", nome_produto="Tênis Esportivo", receita_faturada=900.0),
        ),
        OcasaoComercial.BLACK_FRIDAY,
    )
    assert [p.identidade for p in produtos] == ["F2", "F1"]


def test_produtos_sazonais_respeitam_limite() -> None:
    consolidados = tuple(
        _consolidado(sku_filho=f"F{i}", nome_produto=f"Tênis Esportivo {i}") for i in range(1, 8)
    )
    produtos = produtos_sazonais(consolidados, OcasaoComercial.BLACK_FRIDAY)
    assert len(produtos) == MAX_PRODUTOS_SAZONAIS


def test_acento_nao_impede_aderencia() -> None:
    """A comparação é sem acento: "Tênis" casa "tenis"."""
    produtos = produtos_sazonais(
        (_consolidado(nome_produto="Tênis Esportivo"),),
        OcasaoComercial.BLACK_FRIDAY,
    )
    assert len(produtos) == 1


@pytest.mark.parametrize(
    "ocasiao",
    [
        OcasaoComercial.DIA_DAS_MAES,
        OcasaoComercial.DIA_DOS_PAIS,
        OcasaoComercial.BLACK_FRIDAY,
        OcasaoComercial.NATAL,
        OcasaoComercial.DIA_DO_CONSUMIDOR,
    ],
)
def test_ocasiao_promocional_tem_palavras(ocasiao: OcasaoComercial) -> None:
    from kam_agent.domain.calendario_comercial import PALAVRAS_SAZONAIS

    assert PALAVRAS_SAZONAIS[ocasiao]
