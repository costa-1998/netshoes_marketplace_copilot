"""Sigilo das métricas internas da plataforma (change 014, design D3/D5).

Rentabilidade, margem, comissão, taxa de conversão e volume absoluto de
navegação orientam a decisão do motor — e **só** isso. Eles não aparecem no
card, não entram no contexto do modelo e não compõem texto ao seller.

A defesa é em profundidade: o dado sai do contexto (o modelo não pode citar o
que não vê) e o validador reprova quem citar de qualquer forma.
"""

from __future__ import annotations

from datetime import date

import pytest

from kam_agent.adapters.card_renderer import montar_view_model, renderizar_html
from kam_agent.adapters.llm_validation import validar_sem_vazamento
from kam_agent.agents.contexto import ContextoRedacao, SkuNoContexto
from kam_agent.apresentacao import ficha_tecnica
from kam_agent.domain.diagnostic_engine import DiagnosticoSKU
from kam_agent.domain.enums import Severidade, TipoGargalo, TipoRecomendacao
from kam_agent.domain.models import Recomendacao, SellerMaster, SkuFilhoConsolidado

BASE = date(2026, 11, 27)

TERMOS_INTERNOS = (
    "rentabilidade",
    "margem",
    "comissão",
    "comissao",
    "take rate",
    "taxa de conversão",
    "taxa de conversao",
    "CVR",
    "conversão",
    "conversao",
    "visitas",
    "sessões",
    "sessoes",
)


@pytest.mark.parametrize("termo", TERMOS_INTERNOS)
def test_validador_reprova_metrica_interna(termo: str) -> None:
    texto = f"O indicador de {termo} da sua loja está baixo no período."
    valido, encontrados = validar_sem_vazamento(texto)
    assert not valido, f"validador deixou passar '{termo}'"
    assert encontrados


def test_validador_aceita_percentual_transparente() -> None:
    """Delta percentual e participação são o vocabulário permitido."""
    valido, _ = validar_sem_vazamento(
        "Seu preço está 8,5% acima do vencedor e o item responde por 14,5% da receita."
    )
    assert valido


def test_contexto_do_sku_nao_expoe_metrica_interna() -> None:
    sku = SkuNoContexto(sku="F1")
    for proibido in ("margem", "margem_formatada", "rentabilidade", "rentabilidade_formatada"):
        assert not hasattr(sku, proibido)


def test_ficha_tecnica_nao_expoe_rentabilidade() -> None:
    sku = SkuNoContexto(
        sku="F1",
        nome="Caneca Térmica",
        gmv_formatado="R$ 16.218,00",
        estoque=2.0,
        participacao_receita=0.145,
        participacao_receita_formatada="14,50%",
    )
    texto = ficha_tecnica(sku)
    assert "Rentabilidade" not in texto
    assert "Margem" not in texto
    assert "Participação na receita: 14,50%" in texto


def _estado_card() -> dict:
    consolidado = SkuFilhoConsolidado(
        id_seller="10024",
        sku_pai="P1",
        sku_filho="F1",
        data_ultimo_snapshot=BASE,
        dias_na_janela=14,
        receita_faturada=1000.0,
        unidades_vendidas=40.0,
        margem=300.0,
        rentabilidade=0.30,
        cliques=500.0,
        compras_faturadas=25.0,
    )
    recomendacao = Recomendacao(
        tipo=TipoRecomendacao.REPOSICAO_ESTOQUE,
        impacto_financeiro_estimado=500.0,
        justificativa="teste",
        sku_pai="P1",
        sku_filho="F1",
        gargalo=TipoGargalo.RUPTURA_CURVA_A,
    )
    diagnostico = DiagnosticoSKU(
        sku_pai="P1",
        sku_filho="F1",
        gargalo=TipoGargalo.RUPTURA_CURVA_A,
        severidade=Severidade.CRITICA,
        acao_recomendada=TipoRecomendacao.REPOSICAO_ESTOQUE,
        impacto_mensal_estimado=500.0,
        motivo="m",
    )
    return {
        "seller": SellerMaster(id_seller="10024", nome_seller="Mary Jane", nota_reputacao=4.8),
        "consolidados": (consolidado,),
        "recomendacoes": (recomendacao,),
        "diagnosticos": (diagnostico,),
    }


def test_card_nao_exibe_conversao_nem_rentabilidade() -> None:
    view_model = montar_view_model(_estado_card())
    assert view_model is not None
    assert not hasattr(view_model, "conversao_formatada")
    assert not hasattr(view_model, "rentabilidade_formatada")

    html = renderizar_html(view_model)
    for proibido in ("Conversão", "Rentabilidade", "Margem", "Comissão"):
        assert proibido not in html


def test_card_exibe_indicadores_transparentes() -> None:
    view_model = montar_view_model(_estado_card())
    assert view_model is not None
    assert view_model.gmv_formatado.startswith("R$")
    assert view_model.unidades_formatadas == "40"
    assert view_model.participacao_top3_formatada == "100,00%"


def test_contexto_de_redacao_so_tem_indicador_transparente() -> None:
    contexto = ContextoRedacao(intencao="diagnostico", kpis={"gmv": 1000.0, "unidades": 40.0})
    assert "conversao" not in contexto.kpis
    assert "rentabilidade" not in contexto.kpis


# --- Todo texto entregue ao seller passa pelo mesmo filtro -------------------


@pytest.mark.parametrize(
    "mensagem",
    [
        "quais os principais gargalos?",
        "qual meu produto mais vendido?",
        "ficha técnica do SKU F1",
        "meu preço está alto?",
        "como está meu funil?",
        "oi",
    ],
)
def test_fallback_deterministico_nao_vaza_metrica_interna(mensagem: str) -> None:
    """O fallback é o texto que chega ao seller quando a redação é reprovada.

    Se ele próprio vazasse, a última linha de defesa estaria aberta — por isso
    o teste roda o pipeline inteiro e aplica o mesmo filtro da auditoria.
    """
    from kam_agent.adapters.adk_llm import MockKamLlm
    from kam_agent.agents.graph import executar
    from kam_agent.domain.models import PerformanceSKU
    from kam_agent.ports.seller_data import DadosSeller

    class _Porta:
        def ler_performance(self, id_seller: str, data_inicio, data_fim):
            return DadosSeller(
                seller=None,
                registros=(
                    PerformanceSKU(
                        data=BASE,
                        id_seller="10024",
                        sku_pai="P1",
                        sku_filho="F1",
                        nome_produto="Caneca Térmica",
                        categoria_curva="A",
                        cobertura=1.0,
                        estoque=2.0,
                        tem_1p=True,
                        preco_por=100.0,
                        winner_avg_price=90.0,
                        delta_preco=10.0,
                        delta_prazo=0.0,
                        percentual_de_comissao=0.2,
                        margem=300.0,
                        rentabilidade=0.30,
                        unidades_vendidas=10.0,
                        receita_faturada=1000.0,
                        compras_faturadas=10.0,
                        cancelamentos=0.0,
                        cliques=100.0,
                        sessoes=120.0,
                    ),
                ),
            )

        def ler_seller(self, id_seller: str):
            return SellerMaster(id_seller=id_seller, nome_seller="Mary Jane")

    estado = executar(_Porta(), "10024", mensagem, "c1", BASE, llm=MockKamLlm())
    valido, termos = validar_sem_vazamento(estado["resposta"])
    assert valido, f"fallback vazou {termos} em {mensagem!r}: {estado['resposta']}"
