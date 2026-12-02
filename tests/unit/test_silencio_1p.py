"""Silêncio total sobre estoque próprio (change 014, design D2).

A trava anti-canibalização é regra de negócio correta e continua valendo: não se
reduz preço de SKU em que a própria Netshoes compete. O que estes testes
protegem é o **silêncio** — a operação interna da plataforma não vai para o
texto do seller, nem por fallback, nem por catálogo, nem por ficha, nem por
rótulo de gargalo, nem por redação do modelo.

Dois riscos opostos são testados juntos:

1. vazar a operação interna (o defeito que a change corrige);
2. silenciar demais, liberando a redução de preço (o que não pode acontecer).
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from kam_agent.adapters.adk_llm import redigir_por_template
from kam_agent.adapters.llm_validation import validar_sem_vazamento
from kam_agent.agents.contexto import ContextoRedacao, SkuNoContexto
from kam_agent.agents.graph import executar
from kam_agent.apresentacao import ROTULO_GARGALO, diagnostico_comercial, ficha_tecnica
from kam_agent.domain.aggregation import consolidar_janela
from kam_agent.domain.diagnostic_engine import diagnosticar_sku
from kam_agent.domain.enums import ResultadoGuardrail, TipoGargalo, TipoRecomendacao
from kam_agent.domain.guardrails import avaliar_trava_1p, guardrails_da_acao
from kam_agent.domain.models import PerformanceSKU, SellerMaster
from kam_agent.domain.price_simulation import simular_reducao_para_vencedor
from kam_agent.ports.seller_data import DadosSeller

BASE = date(2026, 11, 27)
TERMOS_VAZADOS = ("1P", "1p", "estoque próprio", "própria Netshoes", "canibaliz")


class _PortaFalsa:
    def __init__(self, registros: tuple[PerformanceSKU, ...]) -> None:
        self._registros = registros

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        return DadosSeller(seller=None, registros=self._registros)

    def ler_seller(self, id_seller: str):
        return SellerMaster(id_seller=id_seller, nome_seller="Futebol Shop Oficial")


def _registro(**extra: object) -> PerformanceSKU:
    base: dict[str, object] = {
        "data": BASE - timedelta(days=1),
        "id_seller": "10026",
        "sku_pai": "206-0358-026",
        "sku_filho": "206-0358-026-P",
        "nome_produto": "Conjunto Santos Infantil 3 Peças",
        "categoria_curva": "B",
        "cobertura": 20.0,
        "estoque": 40.0,
        "tem_1p": True,
        "preco_por": 100.0,
        "winner_avg_price": 90.0,
        "delta_preco": 10.0,
        "receita_faturada": 5000.0,
        "unidades_vendidas": 25.0,
        "margem": 1200.0,
        "percentual_de_comissao": 0.2,
        "buybox_win_rate": 0.9,
        "delta_prazo": 0.0,
    }
    base.update(extra)
    return PerformanceSKU(**base)


def _assert_sem_1p(texto: str) -> None:
    for termo in TERMOS_VAZADOS:
        assert termo not in texto, f"texto vazou '{termo}': {texto}"


# --- A trava continua bloqueando -------------------------------------------


def test_trava_continua_bloqueando_reducao_de_preco() -> None:
    """Silenciar não pode significar liberar: a regra de negócio é a mesma."""
    resultado = avaliar_trava_1p(_registro())
    assert resultado.resultado is ResultadoGuardrail.BLOQUEADO


def test_simulacao_continua_rejeitada_com_estoque_proprio() -> None:
    simulacao = simular_reducao_para_vencedor(_registro())
    assert simulacao.resultado is ResultadoGuardrail.BLOQUEADO


def test_reducao_de_preco_nao_entra_nas_guardrails_da_acao_quando_bloqueada() -> None:
    guardrails = guardrails_da_acao(_registro(), TipoRecomendacao.REDUCAO_PRECO)
    assert any(g.resultado is ResultadoGuardrail.BLOQUEADO for g in guardrails)


def test_sku_com_estoque_proprio_nao_recebe_reducao_de_preco() -> None:
    """O diagnóstico segue o gargalo real, mas a ação de preço fica proibida."""
    consolidado = consolidar_janela((_registro(),))[0]
    diagnostico = diagnosticar_sku(consolidado)
    assert diagnostico.gargalo is not TipoGargalo.TRAVA_1P
    assert diagnostico.acao_recomendada is not TipoRecomendacao.REDUCAO_PRECO


# --- E o texto não menciona nada disso -------------------------------------


def test_estoque_proprio_nao_e_tipo_de_gargalo() -> None:
    """Deixou de ser gargalo: como gargalo, vazava e estourava o motor."""
    assert "trava_1p" not in ROTULO_GARGALO
    for rotulo in ROTULO_GARGALO.values():
        _assert_sem_1p(rotulo)


def test_ficha_tecnica_nao_menciona_estoque_proprio() -> None:
    sku = SkuNoContexto(
        sku="206-0358-026-P",
        nome="Conjunto Santos Infantil",
        estoque=40.0,
        gmv=5000.0,
        gmv_formatado="R$ 5.000,00",
    )
    texto = ficha_tecnica(sku)
    _assert_sem_1p(texto)
    assert "Status" not in texto


def test_diagnostico_comercial_de_sku_com_estoque_proprio_nao_menciona_1p() -> None:
    sku = SkuNoContexto(sku="F1", nome="Conjunto Santos", estoque=40.0)
    _assert_sem_1p(diagnostico_comercial(sku))


def test_contexto_do_modelo_nao_carrega_flag_de_estoque_proprio() -> None:
    """O modelo não recebe a flag: sem ela, não há como citá-la."""
    sku = SkuNoContexto(sku="F1")
    assert not hasattr(sku, "tem_1p")


def test_fallback_do_catalogo_nao_estampa_selo() -> None:
    estado = executar(
        _PortaFalsa((_registro(),)),
        "10026",
        "qual meu produto mais vendido?",
        "c1",
        BASE,
    )
    _assert_sem_1p(estado["resposta"])


def test_fallback_de_diagnostico_nao_anexa_nota() -> None:
    estado = executar(
        _PortaFalsa((_registro(),)),
        "10026",
        "quais os principais gargalos?",
        "c1",
        BASE,
    )
    _assert_sem_1p(estado["resposta"])
    assert "Atenção:" not in estado["resposta"]


def test_redacao_do_mock_nao_menciona_estoque_proprio() -> None:
    contexto = ContextoRedacao(
        nome_seller="Futebol Shop",
        intencao="catalogo_sku",
        skus=(SkuNoContexto(sku="F1", nome="Conjunto Santos", gmv_formatado="R$ 5.000,00"),),
    )
    _assert_sem_1p(redigir_por_template(contexto))


# --- Validador --------------------------------------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        "Esse SKU tem estoque 1P ativo, então não mexa no preço.",
        "O item está com 1P ativo no momento.",
        "Não vamos disputar a Buy Box com a própria Netshoes.",
        "Há risco de canibalização nesse item.",
        "O estoque próprio da Netshoes já cobre esse SKU.",
    ],
)
def test_validador_reprova_mencao_a_estoque_proprio(texto: str) -> None:
    valido, termos = validar_sem_vazamento(texto)
    assert not valido
    assert termos


def test_validador_aceita_texto_sem_mencao() -> None:
    valido, termos = validar_sem_vazamento(
        "Reponha o estoque do SKU 206-0358-026-P: restam 4 unidades."
    )
    assert valido
    assert termos == ()
