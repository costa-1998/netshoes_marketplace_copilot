"""Template do card e view model (tasks 3.2 e 3.3)."""

from __future__ import annotations

from kam_agent.adapters.card_renderer import montar_view_model, renderizar_html
from kam_agent.apresentacao import NOME_NEUTRO
from kam_agent.domain.diagnostic_engine import DiagnosticoSKU
from kam_agent.domain.enums import Severidade, TipoGargalo, TipoRecomendacao
from kam_agent.domain.models import Recomendacao, SellerMaster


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
    vm = montar_view_model(_estado())
    assert vm is not None
    assert [c.sku_filho for c in vm.recomendacoes] == ["F1", "F2"]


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
    assert "Impacto estimado" in html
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
    assert vm.recomendacoes[0].impacto_formatado == "R$ 1.000,00"


def test_seller_ausente_nao_inventa_dado() -> None:
    """Sem cadastro, o card usa o nome neutro — nunca o id do seller (013)."""
    vm = montar_view_model(_estado(seller=None))
    assert vm is not None
    assert vm.nome_seller == NOME_NEUTRO
    assert "10024" not in vm.nome_seller
    assert vm.reputacao is None
