"""Template do card e view model (tasks 3.2 e 3.3)."""

from __future__ import annotations

from datetime import date

from kam_agent.adapters.card_renderer import montar_view_model, renderizar_html
from kam_agent.apresentacao import NOME_NEUTRO
from kam_agent.domain.diagnostic_engine import DiagnosticoSKU
from kam_agent.domain.enums import Severidade, TipoGargalo, TipoRecomendacao
from kam_agent.domain.models import Recomendacao, SellerMaster, SkuFilhoConsolidado


def _rec(sku: str, impacto: float, gargalo=TipoGargalo.RUPTURA_CURVA_A) -> Recomendacao:
    return Recomendacao(
        tipo=TipoRecomendacao.REPOSICAO_ESTOQUE,
        impacto_financeiro_estimado=impacto,
        justificativa="teste",
        sku_pai="P1",
        sku_filho=sku,
        gargalo=gargalo,
        guardrails=(),
    )


def _diag(sku: str, severidade=Severidade.CRITICA) -> DiagnosticoSKU:
    return DiagnosticoSKU(
        sku_pai="P1",
        sku_filho=sku,
        gargalo=TipoGargalo.RUPTURA_CURVA_A,
        severidade=severidade,
        acao_recomendada=TipoRecomendacao.REPOSICAO_ESTOQUE,
        impacto_mensal_estimado=100.0,
        motivo="m",
    )


def _estado(**extra: object) -> dict:
    base = {
        "id_seller": "10024",
        "seller": SellerMaster(
            id_seller="10024",
            nome_seller="Mary Jane Calçados",
            nota_reputacao=4.8,
        ),
        "recomendacoes": (_rec("F1", 1000.0), _rec("F2", 500.0)),
        "diagnosticos": (_diag("F1"), _diag("F2", Severidade.MEDIA)),
        "consolidados": (),
    }
    base.update(extra)
    return base


def test_view_model_tem_cabecalho_e_kpis() -> None:
    vm = montar_view_model(_estado())
    assert vm is not None
    assert vm.nome_seller == "Mary Jane Calçados"
    assert vm.reputacao == "4.8"
    assert vm.gmv_formatado.startswith("R$")


def test_view_model_preserva_ordem_do_top3() -> None:
    """Duas recomendações do mesmo tipo viram uma ação com dois itens (015)."""
    vm = montar_view_model(_estado())
    assert vm is not None
    assert len(vm.acoes) == 1
    assert [item.sku for item in vm.acoes[0].itens] == ["F1", "F2"]


def test_view_model_sem_recomendacoes_e_none() -> None:
    assert montar_view_model(_estado(recomendacoes=())) is None


def test_html_contem_todos_os_elementos() -> None:
    vm = montar_view_model(_estado())
    assert vm is not None
    html = renderizar_html(vm)
    assert "Mary Jane Calçados" in html
    assert "4.8" in html
    assert "Receita (GMV)" in html
    assert "Unidades vendidas" in html and "Participação Top 3" in html
    assert "F1" in html and "F2" in html
    assert "CRITICA" in html or "MEDIA" in html
    assert "Impacto combinado" in html
    assert "R$" in html


def test_card_nao_exibe_metrica_interna() -> None:
    """Conversão e rentabilidade são réguas da plataforma, não do seller (014)."""
    vm = montar_view_model(_estado())
    assert vm is not None
    html = renderizar_html(vm)
    for proibido in ("Conversão", "Rentabilidade", "Margem", "Comissão"):
        assert proibido not in html


def test_valores_do_view_model_sao_os_auditados() -> None:
    vm = montar_view_model(_estado())
    assert vm is not None
    assert vm.acoes[0].itens[0].impacto_formatado == "R$ 1.000,00"
    assert vm.acoes[0].impacto_combinado_formatado == "R$ 1.500,00"


def test_seller_ausente_nao_inventa_dado() -> None:
    """Sem cadastro, o card usa o nome neutro — nunca o id do seller (013)."""
    vm = montar_view_model(_estado(seller=None))
    assert vm is not None
    assert vm.nome_seller == NOME_NEUTRO
    assert "10024" not in vm.nome_seller
    assert vm.reputacao is None


def _consolidado(sku: str, nome: str | None, receita: float = 100.0) -> SkuFilhoConsolidado:
    return SkuFilhoConsolidado(
        id_seller="10024",
        sku_pai="P1",
        sku_filho=sku,
        data_ultimo_snapshot=date(2026, 11, 30),
        dias_na_janela=14,
        nome_produto=nome,
        receita_faturada=receita,
    )


def test_card_agrupa_acao_identica() -> None:
    """Duas recomendações da mesma ação viram um bloco com dois itens (D3/015)."""
    vm = montar_view_model(_estado())
    assert vm is not None
    assert len(vm.acoes) == 1
    acao = vm.acoes[0]
    assert acao.acao == "Repor estoque"
    assert len(acao.itens) == 2
    assert acao.impacto_combinado_formatado == "R$ 1.500,00"


def test_card_acoes_distintas_ficam_separadas() -> None:
    ajuste = Recomendacao(
        tipo=TipoRecomendacao.REDUCAO_PRECO,
        impacto_financeiro_estimado=200.0,
        justificativa="teste",
        sku_pai="P1",
        sku_filho="F3",
        gargalo=TipoGargalo.PRECO_ACIMA_CONCORRENTE,
        guardrails=(),
    )
    vm = montar_view_model(_estado(recomendacoes=(_rec("F1", 1000.0), ajuste)))
    assert vm is not None
    assert [acao.acao for acao in vm.acoes] == ["Repor estoque", "Reduzir preço"]


def test_card_identifica_produto_por_nome_e_sku() -> None:
    vm = montar_view_model(
        _estado(
            consolidados=(
                _consolidado("F1", "Caneca Térmica Inox Palmeiras 1200ml"),
                _consolidado("F2", None),
            )
        )
    )
    assert vm is not None
    itens = vm.acoes[0].itens
    assert itens[0].produto == "Caneca Térmica Inox Palmeiras 1200ml (F1)"
    assert itens[0].sku == "F1"
    # Sem nome, a identidade é o SKU entre parênteses — nunca o código nu.
    assert itens[1].produto == "(F2)"


def test_card_impacto_combinado_ausente_quando_item_nao_medido() -> None:
    """Somar o não medido como zero apresentaria um total que o dado não sustenta."""
    sem_impacto = Recomendacao(
        tipo=TipoRecomendacao.REPOSICAO_ESTOQUE,
        impacto_financeiro_estimado=None,
        justificativa="teste",
        sku_pai="P1",
        sku_filho="F2",
        gargalo=TipoGargalo.RUPTURA_CURVA_A,
        guardrails=(),
    )
    vm = montar_view_model(_estado(recomendacoes=(_rec("F1", 1000.0), sem_impacto)))
    assert vm is not None
    assert vm.acoes[0].impacto_combinado_formatado is None
    assert vm.acoes[0].itens[1].impacto_formatado == "—"


def test_card_nao_rotula_combinado_para_item_unico() -> None:
    """Com um item só não há soma: repetir o valor como "combinado" sugeriria
    uma agregação que não existe."""
    ajuste = Recomendacao(
        tipo=TipoRecomendacao.REDUCAO_PRECO,
        impacto_financeiro_estimado=200.0,
        justificativa="teste",
        sku_pai="P1",
        sku_filho="F3",
        gargalo=TipoGargalo.PRECO_ACIMA_CONCORRENTE,
        guardrails=(),
    )
    vm = montar_view_model(_estado(recomendacoes=(ajuste,)))
    assert vm is not None
    assert vm.acoes[0].impacto_combinado_formatado == "R$ 200,00"
    html = renderizar_html(vm)
    assert "Impacto combinado" not in html
    assert "R$ 200,00" in html
