"""Defeitos que só aparecem com o catálogo real (change 017).

Os dois bugs abaixo passaram por toda a suíte porque as fixtures sintéticas não
têm as características que os disparam: nome de produto com dígito e nome
fantasia com razão social. Com a ``seller_sku_sales_V1``, os dois apareceram na
primeira mensagem enviada ao servidor real.
"""

from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from kam_agent.adapters.llm_validation import validar_numeros_da_redacao
from kam_agent.agents import graph
from kam_agent.agents.contexto import ContextoRedacao
from kam_agent.agents.outreach import _contexto_do_contato
from kam_agent.domain.enums import Granularidade, TipoGargalo, TipoRecomendacao
from kam_agent.domain.models import Recomendacao, SellerMaster, SkuFilhoConsolidado


def _consolidado(sku: str, nome: str, receita: float = 1000.0) -> SkuFilhoConsolidado:
    return SkuFilhoConsolidado(
        id_seller="7863",
        sku_pai=sku,
        sku_filho=sku,
        granularidade=Granularidade.SKU_FILHO,
        data_ultimo_snapshot=date(2026, 11, 30),
        dias_na_janela=1,
        nome_produto=nome,
        categoria_curva="B",
        receita_faturada=receita,
        unidades_vendidas=2.0,
        estoque=10.0,
    )


def _recomendacao(sku: str, impacto: float) -> Recomendacao:
    return Recomendacao(
        sku_pai=sku,
        sku_filho=sku,
        tipo=TipoRecomendacao.INVESTIGAR_CANCELAMENTO,
        gargalo=TipoGargalo.CANCELAMENTO_ALTO,
        impacto_financeiro_estimado=impacto,
        justificativa="cancelamentos acima do limite",
    )


# --- Dígito no nome do produto do Top 3 ------------------------------------


def test_numero_do_nome_do_produto_no_top3_e_auditado() -> None:
    """``Tênis Gel-Cumulus 28`` tem um 28 no nome, não uma estimativa.

    O bug: ``_valores_auditados`` só varria nomes dos SKUs mais relevantes por
    receita. Quando o SKU do Top 3 não estava nessa lista, o dígito do nome não
    entrava no conjunto auditado, e a redação que citava o produto era
    reprovada por "número inventado" — caindo no template determinístico.
    """
    sku = "SG4-01QN-172-43"
    consolidados = (_consolidado(sku, "Tênis Asics Gel-Cumulus 28 Masculino"),)
    top3 = (_recomendacao(sku, 16797.6),)
    estado = {
        "seller": SellerMaster(id_seller="7863", nome_seller="ATIVA ESPORTES"),
        "consolidados": consolidados,
        "diagnosticos": (),
        "registros": (),
        "kpis_auditados": {},
        "mensagem": "quais os gargalos?",
    }

    valores = graph._valores_auditados(estado, top3)
    assert any(abs(v - 28.0) < 0.01 for v in valores), (
        "o 28 do nome do produto precisa estar no conjunto auditado"
    )


def test_redacao_citando_o_produto_do_top3_e_aprovada() -> None:
    """A consequência do bug: redação correta era descartada."""
    sku = "SG4-01QN-172-43"
    consolidados = (_consolidado(sku, "Tênis Asics Gel-Cumulus 28 Masculino"),)
    top3 = (_recomendacao(sku, 16797.6),)
    estado = {
        "seller": SellerMaster(id_seller="7863", nome_seller="ATIVA ESPORTES"),
        "consolidados": consolidados,
        "diagnosticos": (),
        "registros": (),
        "kpis_auditados": {},
    }

    texto = (
        "Olha, Ativa Esportes: o **Tênis Asics Gel-Cumulus 28 Masculino "
        f"({sku})** está deixando **R$ 16.797,60**/mês na mesa."
    )
    valido, inventados = validar_numeros_da_redacao(
        texto,
        graph._valores_auditados(estado, top3),
        skus_auditados=graph._skus_auditados(estado),  # type: ignore[arg-type]
    )
    assert valido, f"números reprovados indevidamente: {inventados}"


def test_numero_inventado_continua_reprovado() -> None:
    """A correção não pode afrouxar a fronteira numérica."""
    sku = "SG4-01QN-172-43"
    consolidados = (_consolidado(sku, "Tênis Asics Gel-Cumulus 28 Masculino"),)
    top3 = (_recomendacao(sku, 16797.6),)
    estado = {
        "seller": None,
        "consolidados": consolidados,
        "diagnosticos": (),
        "registros": (),
        "kpis_auditados": {},
    }

    texto = "A receita subiu **47.289,58** no período."
    valido, inventados = validar_numeros_da_redacao(
        texto,
        graph._valores_auditados(estado, top3),
        skus_auditados=graph._skus_auditados(estado),  # type: ignore[arg-type]
    )
    assert not valido
    assert inventados


# --- Nome fantasia cru no contexto do LLM ----------------------------------


def test_contexto_da_redacao_nao_recebe_razao_social_nem_documento() -> None:
    """O modelo só vê o que pode escrever ao seller (design D3).

    O bug: ``ContextoRedacao.nome_fantasia`` recebia ``seller.nome_fantasia``
    cru. Com o cadastro real, o LLM recebia ``SHOPTENNIS COMERCIO DE ARTIGOS
    ESPORTIVOS LTDA`` e escrevia "Bora focar nos cancelamentos, SHOPTENNIS!".
    """
    seller = SellerMaster(
        id_seller="7863",
        nome_seller="ATIVA ESPORTES",
        nome_fantasia="SHOPTENNIS COMERCIO DE ARTIGOS ESPORTIVOS LTDA",
    )
    consolidados = (_consolidado("X1", "Produto"),)
    estado = {
        "seller": seller,
        "consolidados": consolidados,
        "diagnosticos": (),
        "registros": (),
        "kpis_auditados": {},
        "mensagem": "gargalos",
    }

    contexto = graph._contexto_redacao(estado, ())  # type: ignore[arg-type]
    assert contexto.nome_fantasia == "Ativa Esportes"
    assert "LTDA" not in (contexto.nome_fantasia or "")


def test_contexto_proativo_nao_recebe_documento() -> None:
    seller = SellerMaster(
        id_seller="1202",
        nome_seller="FIRST DOWN",
        nome_fantasia="SARAH DOS SANTOS MENDES 07749944958",
    )
    contexto = _contexto_do_contato({}, seller, "1202")
    assert contexto.nome_fantasia == "First Down"
    assert "07749944958" not in (contexto.nome_fantasia or "")


def test_plano_reconstroi_cadastro_com_nome_de_exibicao() -> None:
    """O aprofundamento do gargalo relê o nome do plano, não do cadastro."""
    from kam_agent.agents.proativo import _seller_do_plano

    plano = {
        "nome_exibicao": "Ativa Esportes",
        "nome_fantasia": "SHOPTENNIS COMERCIO DE ARTIGOS ESPORTIVOS LTDA",
        "nome_seller": "ATIVA ESPORTES",
    }
    seller = _seller_do_plano(plano)
    assert seller is not None
    assert seller.nome_fantasia is None or "LTDA" not in seller.nome_fantasia


def test_contexto_congela_os_campos_do_seller() -> None:
    """Contrato preservado: o DTO continua fechado (``extra="forbid"``)."""
    with pytest.raises(ValidationError):
        ContextoRedacao(id_seller="7863")  # type: ignore[call-arg]


def test_registro_do_seller_continua_sem_id_no_contexto() -> None:
    """Guardrail #7: o ``id_seller`` não chega ao modelo."""
    seller = SellerMaster(id_seller="7863", nome_seller="ATIVA ESPORTES")
    contexto = _contexto_do_contato({}, seller, "7863")
    assert "7863" not in contexto.model_dump_json()
