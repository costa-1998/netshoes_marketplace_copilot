"""Smoke de dado real da origem V1 (change 017, design D7).

Este arquivo comparava fixture e BigQuery **campo a campo**, quando as duas
tabelas serviam a mesma base. Depois da 017 elas não servem mais: a
``seller_sku_sales_V1`` tem 107.159 linhas, 1.938 sellers e uma única data
(2026-11-30); a fixture tem 1.050 linhas, 5 sellers e 14 dias. Comparar as duas
produziria falha permanente ou, pior, seria afrouxada até não provar nada.

O que se verifica aqui são as **invariantes da leitura real** — as que a
migração precisa garantir e que, quando quebram, quebram em silêncio:

- percentual chega ao domínio em fração;
- nenhum diagnóstico tem impacto negativo (sinal de unidade invertida);
- o guardrail de rentabilidade reprova ao menos uma simulação (não está
  desligado pela escala);
- o gargalo logístico é classificável (não virou código morto).

Auto-pula quando ``DW_BACKEND`` não é ``bigquery`` ou quando não há ADC.
"""

from __future__ import annotations

import os
from datetime import date, timedelta

import pytest

from kam_agent.adapters.bigquery_adapter import BigQuerySellerAdapter
from kam_agent.domain.aggregation import JANELA_PADRAO_DIAS, consolidar_janela
from kam_agent.domain.diagnostic_engine import diagnosticar_catalogo
from kam_agent.domain.enums import ResultadoGuardrail
from kam_agent.domain.models import PerformanceSKU
from kam_agent.domain.price_simulation import simular_reducao_para_vencedor
from kam_agent.tools.diagnostico import diagnosticar_catalogo_do_seller

#: Seller com volume e gargalos variados na V1 (design D4).
SELLER = "7863"
#: Data do único snapshot da V1 no momento da change.
DATA_FIM = date(2026, 11, 30)
DATA_INICIO = DATA_FIM - timedelta(days=JANELA_PADRAO_DIAS)


def _adc_disponivel() -> bool:
    try:
        import google.auth
    except ImportError:  # pragma: no cover - depende do ambiente
        return False
    try:
        google.auth.default()
    except Exception:  # noqa: BLE001 - ausência de credencial é esperada
        return False
    return True


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("DW_BACKEND") != "bigquery",
        reason="defina DW_BACKEND=bigquery para exercitar a origem real",
    ),
    pytest.mark.skipif(not _adc_disponivel(), reason="Application Default Credentials ausente"),
]


@pytest.fixture(scope="module")
def adapter() -> BigQuerySellerAdapter:
    return BigQuerySellerAdapter(
        project_id="pdia0024",
        dataset="netshoes_marketplace_copiloto",
        tabela_master="seller_master_V1",
        tabela_sales="seller_sku_sales_V1",
    )


@pytest.fixture(scope="module")
def registros(adapter: BigQuerySellerAdapter) -> tuple[PerformanceSKU, ...]:
    return adapter.ler_performance(SELLER, DATA_INICIO, DATA_FIM).registros


# --- Leitura ---------------------------------------------------------------


def test_leitura_da_v1_traz_registros(registros: tuple[PerformanceSKU, ...]) -> None:
    assert len(registros) > 100


def test_leitura_isola_o_seller(adapter: BigQuerySellerAdapter) -> None:
    dados = adapter.ler_performance(SELLER, DATA_INICIO, DATA_FIM)
    assert {r.id_seller for r in dados.registros} == {SELLER}
    assert adapter.inconsistencias == []


def test_colunas_renomeadas_da_v1_chegam_preenchidas(registros: tuple[PerformanceSKU, ...]) -> None:
    """``prazo_medio_de_envio`` e ``taxa_de_conversao`` não podem ficar ausentes.

    Sem o mapeamento das colunas renomeadas, o campo fica ``None`` em todas as
    linhas e todo diagnóstico logístico vira não avaliável — sem erro nenhum.
    """
    assert any(r.prazo_medio_envio is not None for r in registros)
    assert any(r.taxa_conversao is not None for r in registros)


# --- Invariantes de unidade ------------------------------------------------


def test_percentuais_chegam_em_fracao(registros: tuple[PerformanceSKU, ...]) -> None:
    """A V1 entrega pontos; o domínio só pode ver fração (design D2).

    A verificação é de **magnitude**, não de sinal: ``rentabilidade`` negativa é
    prejuízo real (a base tem SKUs a -7,41%), e tratá-la como erro de unidade
    esconderia o caso que mais importa. O que a escala errada produz é valor
    acima de 1 em módulo — 23,77 em vez de 0,2377.
    """
    for registro in registros:
        for campo in ("percentual_de_comissao", "rentabilidade", "taxa_conversao"):
            valor = getattr(registro, campo)
            if valor is not None:
                assert abs(valor) <= 1.0, f"{campo}={valor} em {registro.sku_filho}"
        # Taxa de vitória é proporção: não tem versão negativa.
        if registro.buybox_win_rate is not None:
            assert 0.0 <= registro.buybox_win_rate <= 1.0, (
                f"buybox_win_rate={registro.buybox_win_rate} em {registro.sku_filho}"
            )


def test_cadastro_traz_nome_de_marca(adapter: BigQuerySellerAdapter) -> None:
    from kam_agent.apresentacao import contem_documento_fiscal, nome_exibicao

    seller = adapter.ler_seller(SELLER)
    assert seller is not None
    exibido = nome_exibicao(seller)
    assert exibido
    assert not contem_documento_fiscal(exibido)
    assert "LTDA" not in exibido.upper()


def test_nenhum_dos_4060_sellers_vaza_documento_ou_razao_social(
    adapter: BigQuerySellerAdapter,
) -> None:
    """Guardrail de propriedade sobre o cadastro inteiro (task 4.5).

    Testar três ou quatro nomes sintéticos não prova nada: o risco mora na
    cauda — os 379 fantasias mascarados (``65.188.028 Diogo Coelho da Cruz``) e
    o único ``nome_seller`` que carrega CPF (``53444522 GABRIEL ORTIZ
    TOLLER``). A varredura é sobre as 4.060 linhas reais.
    """
    from kam_agent.apresentacao import contem_documento_fiscal, nome_exibicao
    from kam_agent.domain.models import SellerMaster

    consulta = f"SELECT id_seller, nome_seller, nome_fantasia FROM {adapter._nome_master()}"
    linhas = list(adapter.client.query(consulta).result())
    assert len(linhas) >= 4000, "cadastro real mudou de tamanho; revisar o guardrail"

    vazamentos: list[str] = []
    for linha in linhas:
        seller = SellerMaster(
            id_seller=str(linha["id_seller"]),
            nome_seller=linha["nome_seller"],
            nome_fantasia=linha["nome_fantasia"],
        )
        exibido = nome_exibicao(seller)
        if contem_documento_fiscal(exibido):
            vazamentos.append(f"{seller.id_seller}: documento em {exibido!r}")

    assert vazamentos == [], f"{len(vazamentos)} nome(s) de exibição com documento fiscal"


# --- Invariantes do motor --------------------------------------------------


def test_nenhum_diagnostico_tem_impacto_negativo(adapter: BigQuerySellerAdapter) -> None:
    """Impacto negativo é sinal de unidade invertida, não de perda real."""
    consolidados = consolidar_janela(
        adapter.ler_performance(SELLER, DATA_INICIO, DATA_FIM).registros,
        janela_dias=JANELA_PADRAO_DIAS,
    )
    negativos = [
        (d.sku_filho, d.gargalo.value, d.impacto_mensal_estimado)
        for d in diagnosticar_catalogo(consolidados)
        if d.impacto_mensal_estimado is not None and d.impacto_mensal_estimado < 0
    ]
    assert negativos == []


def test_guardrail_de_rentabilidade_nao_esta_desligado(
    adapter: BigQuerySellerAdapter,
) -> None:
    """Com a comissão em pontos, todo preço-piso cai a zero e o guardrail aprova tudo.

    O teste exige que ao menos uma simulação seja reprovada ou não avaliável —
    se todas passarem, a unidade está errada, não o negócio.
    """
    consolidados = consolidar_janela(
        adapter.ler_performance(SELLER, DATA_INICIO, DATA_FIM).registros,
        janela_dias=JANELA_PADRAO_DIAS,
    )
    alvos = [
        c
        for c in consolidados
        if c.preco_por
        and c.winner_avg_price
        and c.preco_por > c.winner_avg_price
        and c.percentual_de_comissao
    ]
    assert alvos, "sem SKU elegível para exercitar o guardrail"

    resultados = [
        simular_reducao_para_vencedor(PerformanceSKU.de_consolidado(c)).resultado for c in alvos
    ]
    assert any(r is not ResultadoGuardrail.APROVADO for r in resultados), (
        "todas as simulações aprovadas: o piso de rentabilidade está inoperante"
    )


def test_gargalo_logistico_e_classificavel(adapter: BigQuerySellerAdapter) -> None:
    """Sem normalização, ``buybox_win_rate < 0.50`` lê "714% de vitória"."""
    diagnosticos = diagnosticar_catalogo_do_seller(adapter, {"id_seller": SELLER}, DATA_FIM)
    gargalos = {d.gargalo.value for d in diagnosticos}
    assert "logistica_prazo_frete" in gargalos


def test_diagnosticos_nao_vazios(adapter: BigQuerySellerAdapter) -> None:
    assert diagnosticar_catalogo_do_seller(adapter, {"id_seller": SELLER}, DATA_FIM)
