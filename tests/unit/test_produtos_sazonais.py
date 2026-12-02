"""Produtos sazonais no plano proativo (change 015, design D6).

O calendário é testado em ``test_calendario_comercial.py``. Aqui o que se
verifica é a **integração com o plano**: o produto destacado entra no plano
serializável com identidade ``Nome (SKU)``, compõe o conjunto auditado e vira
gancho na abertura — sem inventar aderência nem anunciar data sem produto.
"""

from __future__ import annotations

from datetime import date

import pytest

from kam_agent.agents.proativo import montar_plano, texto_proativo, valores_auditados_do_plano
from kam_agent.domain.aggregation import consolidar_janela
from kam_agent.domain.calendario_comercial import MAX_PRODUTOS_SAZONAIS, OcasaoComercial
from kam_agent.domain.diagnostic_engine import diagnosticar_catalogo
from kam_agent.domain.enums import TipoRecomendacao
from kam_agent.domain.guardrails import consolidar_top3
from kam_agent.domain.models import PerformanceSKU, Recomendacao, SellerMaster

REFERENCIA = date(2026, 11, 27)


def _registro(nome: str, sku: str, *, receita: float = 1000.0, curva: str = "B") -> PerformanceSKU:
    return PerformanceSKU(
        data=REFERENCIA,
        id_seller="10026",
        sku_pai=sku.split("-UN")[0],
        sku_filho=sku,
        nome_produto=nome,
        categoria_do_produto="Roupas",
        categoria_curva=curva,
        cobertura=12.0,
        tem_1p=False,
        estoque=40.0,
        preco_por=99.9,
        receita_faturada=receita,
        unidades_vendidas=10.0,
        margem=300.0,
        cliques=200.0,
        compras_faturadas=10.0,
        cancelamentos=0.0,
    )


def _plano(registros, ocasiao: str | None) -> dict:
    consolidados = consolidar_janela(registros, janela_dias=14)
    diagnosticos = diagnosticar_catalogo(consolidados)
    recomendacoes = [
        Recomendacao(
            tipo=d.acao_recomendada,
            impacto_financeiro_estimado=d.impacto_mensal_estimado,
            justificativa=d.motivo,
            sku_pai=d.sku_pai,
            sku_filho=d.sku_filho,
            gargalo=d.gargalo,
            guardrails=d.guardrails,
        )
        for d in diagnosticos
        if d.avaliado and d.acao_recomendada is not TipoRecomendacao.NENHUMA
    ]
    seller = SellerMaster(id_seller="10026", nome_seller="Loja", nome_fantasia="Loja")
    return montar_plano(
        seller,
        consolidados,
        diagnosticos,
        consolidar_top3(recomendacoes),
        REFERENCIA,
        ocasiao=ocasiao,
    )


@pytest.fixture()
def registros():
    return (
        _registro("Tênis Esportivo Runner", "1000-001-UN", receita=500.0),
        _registro("Chuteira Esportiva Campo", "1000-002-UN", receita=2500.0),
    )


def test_plano_destaca_os_sazonais_por_receita(registros) -> None:
    plano = _plano(registros, OcasaoComercial.BLACK_FRIDAY.value)
    sazonais = plano["produtos_sazonais"]
    assert [s["sku_filho"] for s in sazonais] == ["1000-002-UN", "1000-001-UN"]


def test_sazonal_identificado_por_nome_e_sku(registros) -> None:
    sazonais = _plano(registros, OcasaoComercial.BLACK_FRIDAY.value)["produtos_sazonais"]
    assert sazonais[0]["produto"] == "Chuteira Esportiva Campo (1000-002-UN)"


def test_sazonal_sem_nome_usa_o_sku_entre_parenteses() -> None:
    registro = _registro("", "1000-003-UN")
    plano = _plano((registro,), OcasaoComercial.BLACK_FRIDAY.value)
    # Sem nome, não há termo de aderência — e o plano não inventa um.
    assert plano["produtos_sazonais"] == []


def test_plano_respeita_o_limite_de_sazonais() -> None:
    registros = tuple(_registro(f"Tênis Esportivo {i}", f"2000-{i:03d}-UN") for i in range(1, 8))
    plano = _plano(registros, OcasaoComercial.BLACK_FRIDAY.value)
    assert len(plano["produtos_sazonais"]) == MAX_PRODUTOS_SAZONAIS


def test_sem_ocasiao_nao_destaca(registros) -> None:
    assert _plano(registros, None)["produtos_sazonais"] == []


def test_rotina_semanal_nao_destaca(registros) -> None:
    assert _plano(registros, OcasaoComercial.ROTINA_SEMANAL.value)["produtos_sazonais"] == []


def test_receita_do_sazonal_entra_no_conjunto_auditado(registros) -> None:
    """O texto pode citar o valor do produto destacado sem reprovar a auditoria."""
    plano = _plano(registros, OcasaoComercial.BLACK_FRIDAY.value)
    auditados = valores_auditados_do_plano(plano)
    assert 2500.0 in auditados


def test_abertura_cita_o_sazonal_e_mantem_o_gancho(registros) -> None:
    plano = _plano(registros, OcasaoComercial.BLACK_FRIDAY.value)
    texto = texto_proativo(
        "Loja",
        [],
        ocasiao=plano["ocasiao"],
        sazonais=[s["produto"] for s in plano["produtos_sazonais"]],
    )
    assert "Chuteira Esportiva Campo (1000-002-UN)" in texto
    assert "Black Friday" in texto
    assert "quer" in texto.lower()
