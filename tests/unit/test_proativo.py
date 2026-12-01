"""Plano, texto e escolha do contato proativo (change 013, design D2/D4/D5).

O que estes testes protegem: o plano gravado é suficiente para o turno
seguinte; a mensagem de abertura cita o nome da loja, no máximo três gargalos
e termina no gancho; e a escolha do seller é resolvida por regra, não por
adivinhação do modelo.
"""

from __future__ import annotations

from datetime import date

import pytest

from kam_agent.agents.proativo import (
    GANCHO_FINAL,
    LIMITE_CARACTERES_PROATIVO,
    MAX_GARGALOS_ABERTURA,
    gargalo_do_plano,
    gargalos_do_plano,
    montar_plano,
    reconstruir_do_plano,
    resolver_gargalo_proativo,
    texto_proativo,
    texto_proativo_deterministico,
    valores_auditados_do_plano,
)
from kam_agent.domain.aggregation import consolidar_janela
from kam_agent.domain.diagnostic_engine import diagnosticar_catalogo
from kam_agent.domain.enums import TipoGargalo, TipoRecomendacao
from kam_agent.domain.guardrails import consolidar_top3
from kam_agent.domain.models import PerformanceSKU, Recomendacao, SellerMaster

REFERENCIA = date(2026, 11, 27)


def _registro_ruptura(sku: str = "D41-0914-060-UN", nome: str = "Caneca Térmica Inox"):
    return PerformanceSKU(
        data=REFERENCIA,
        id_seller="10026",
        sku_pai="D41-0914-060",
        sku_filho=sku,
        nome_produto=nome,
        categoria_curva="A",
        cobertura=0.5,
        tem_1p=False,
        estoque=1.0,
        preco_por=89.9,
        receita_faturada=1200.0,
        unidades_vendidas=12.0,
        margem=400.0,
        cliques=300.0,
        compras_faturadas=12.0,
        cancelamentos=0.0,
    )


def _registro_logistica(sku: str = "206-0358-026-P", nome: str = "Conjunto Santos"):
    return PerformanceSKU(
        data=REFERENCIA,
        id_seller="10026",
        sku_pai="206-0358-026",
        sku_filho=sku,
        nome_produto=nome,
        categoria_curva="B",
        cobertura=9.0,
        tem_1p=False,
        estoque=40.0,
        preco_por=199.0,
        receita_faturada=5000.0,
        unidades_vendidas=25.0,
        margem=1200.0,
        cliques=900.0,
        compras_faturadas=25.0,
        cancelamentos=0.0,
        buybox_win_rate=0.05,
        winner_avg_price=199.0,
        delta_preco=0.0,
        delta_prazo=2.0,
        prazo_medio_envio=5.0,
        winner_avg_prazo=3.0,
    )


def _plano(registros) -> dict:
    consolidados = consolidar_janela(registros, janela_dias=14)
    diagnosticos = diagnosticar_catalogo(consolidados)
    recomendacoes = [
        Recomendacao(
            tipo=d.acao_recomendada,
            impacto_financeiro_estimado=d.impacto_mensal_estimado or 0.0,
            justificativa=d.motivo,
            sku_pai=d.sku_pai,
            sku_filho=d.sku_filho,
            gargalo=d.gargalo,
            guardrails=d.guardrails,
        )
        for d in diagnosticos
        if d.avaliado and d.acao_recomendada is not TipoRecomendacao.NENHUMA
    ]
    seller = SellerMaster(
        id_seller="10026", nome_seller="Futebol Shop Oficial", nome_fantasia="Futebol Shop"
    )
    return montar_plano(
        seller, consolidados, diagnosticos, consolidar_top3(recomendacoes), REFERENCIA
    )


@pytest.fixture()
def plano() -> dict:
    return _plano((_registro_ruptura(), _registro_logistica()))


# --- Plano ------------------------------------------------------------------


def test_plano_tem_gargalos_com_estrategia_e_auditoria(plano: dict) -> None:
    assert plano["gargalos"], "esperava ao menos um gargalo no plano"
    for gargalo in plano["gargalos"]:
        assert gargalo["estrategia"], "cada gargalo precisa de estratégia pré-computada"
        assert gargalo["diagnostico"]["sku_filho"]
        assert gargalo["recomendacao"]["tipo"]
    assert plano["valores_auditados"], "o plano precisa carregar os valores auditados"
    assert plano["mensagem_fallback"].strip()


def test_plano_usa_nome_fantasia_na_exibicao(plano: dict) -> None:
    assert plano["nome_exibicao"] == "Futebol Shop"


def test_plano_serializavel_para_armazenamento(plano: dict) -> None:
    """O plano precisa atravessar o armazenamento remoto sem objeto de domínio."""
    import json

    json.dumps(plano)  # levanta se houver tipo não serializável


def test_gargalos_do_plano_ordena_por_impacto(plano: dict) -> None:
    gargalos = gargalos_do_plano(plano)
    assert [g.ordem for g in gargalos] == list(range(1, len(gargalos) + 1))
    impactos = [g.impacto_estimado or 0.0 for g in gargalos]
    assert impactos == sorted(impactos, reverse=True)


# --- Texto determinístico ---------------------------------------------------


def test_texto_proativo_cita_nome_e_gancho(plano: dict) -> None:
    texto = texto_proativo("Futebol Shop", gargalos_do_plano(plano))
    assert "Futebol Shop" in texto
    assert texto.strip().endswith(GANCHO_FINAL)


def test_texto_proativo_limita_a_tres_gargalos() -> None:
    from kam_agent.agents.contexto import GargaloNoContexto

    gargalos = tuple(
        GargaloNoContexto(
            ordem=i,
            gargalo=TipoGargalo.RUPTURA_CURVA_A.value,
            produto=f"Produto {i}",
            impacto_formatado="R$ 1.000,00",
        )
        for i in range(1, 7)
    )
    texto = texto_proativo("Loja Teste", gargalos)
    assert len(texto) <= LIMITE_CARACTERES_PROATIVO
    assert texto.count("\n1.") + texto.count("\n2.") + texto.count("\n3.") <= MAX_GARGALOS_ABERTURA
    assert "4." not in texto
    assert texto.strip().endswith(GANCHO_FINAL)


def test_texto_proativo_sem_gargalos_nao_inventa() -> None:
    texto = texto_proativo("Loja Teste", ())
    assert "Loja Teste" in texto
    assert "gargalo" in texto.lower()
    assert "R$" not in texto


def test_fallback_vem_do_plano(plano: dict) -> None:
    assert texto_proativo_deterministico(plano) == plano["mensagem_fallback"]


def test_valores_auditados_reconhecem_formato_ptbr(plano: dict) -> None:
    valores = valores_auditados_do_plano(plano)
    impacto = plano["gargalos"][0]["impacto_mensal_estimado"]
    assert any(abs(v - impacto) < 0.01 for v in valores)


# --- Escolha do seller ------------------------------------------------------


def test_resolve_por_ordinal(plano: dict) -> None:
    assert resolver_gargalo_proativo("vamos focar no primeiro", plano) == 1
    assert resolver_gargalo_proativo("quero o segundo", plano) == 2


def test_resolve_por_tipo_de_gargalo(plano: dict) -> None:
    ordem = resolver_gargalo_proativo("me fala mais sobre o gargalo de estoque", plano)
    assert ordem is not None
    assert gargalo_do_plano(plano, ordem).gargalo == TipoGargalo.RUPTURA_CURVA_A.value


def test_resolve_por_produto(plano: dict) -> None:
    ordem = resolver_gargalo_proativo("quero resolver a ruptura da caneca", plano)
    assert ordem is not None
    assert "Caneca" in (gargalo_do_plano(plano, ordem).produto or "")


def test_escolha_nao_identificavel_devolve_none(plano: dict) -> None:
    assert resolver_gargalo_proativo("bom dia, tudo bem?", plano) is None


def test_sem_plano_nao_resolve() -> None:
    assert resolver_gargalo_proativo("o primeiro", None) is None


# --- Reconstrução do aprofundamento ----------------------------------------


def test_reconstrucao_devolve_diagnostico_e_estrategia(plano: dict) -> None:
    estado = {"proativo": plano, "gargalo_foco": 1}
    reconstruido = reconstruir_do_plano(estado)
    assert reconstruido["diagnosticos"]
    assert reconstruido["recomendacoes"]
    assert reconstruido["registros"] == (), "o aprofundamento não relê a origem"
    assert reconstruido["seller"] is not None


def test_reconstrucao_sem_gargalo_valido_e_vazia(plano: dict) -> None:
    assert reconstruir_do_plano({"proativo": plano, "gargalo_foco": 99}) == {}
    assert reconstruir_do_plano({"proativo": None, "gargalo_foco": 1}) == {}


# --- Fallback do aprofundamento --------------------------------------------


def test_fallback_do_aprofundamento_e_o_plano_do_gargalo(plano: dict) -> None:
    """Sem redação válida, a resposta é o plano do gargalo — não o Top 3."""
    from kam_agent.agents.graph import executar

    class _PortaProibida:
        def ler_performance(self, *args, **kwargs):
            raise AssertionError("o aprofundamento não pode reler a origem")

        def ler_seller(self, id_seller):
            raise AssertionError("o aprofundamento não pode reler a origem")

    estado = executar(
        porta=_PortaProibida(),
        id_seller="10026",
        mensagem="vamos focar no primeiro",
        correlation_id="c-fallback",
        data_referencia=REFERENCIA,
        proativo=plano,
    )
    texto = estado.get("resposta") or ""
    assert "Top recomendações" not in texto
    assert plano["gargalos"][0]["nome_produto"] in texto
