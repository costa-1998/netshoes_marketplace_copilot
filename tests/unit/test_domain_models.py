"""Testes dos contratos Pydantic do domínio (task 2.2)."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from kam_agent.domain.enums import Granularidade, ResultadoGuardrail, TipoRecomendacao
from kam_agent.domain.models import (
    CAMPOS_COMPARTILHADOS,
    PerformanceSKU,
    Recomendacao,
    ResultadoGuardrailDetalhado,
    SkuFilhoConsolidado,
)


def _base(**extra: object) -> dict[str, Any]:
    dados: dict[str, Any] = {
        "data": date(2026, 11, 14),
        "id_seller": "10024",
        "sku_pai": "C79-1588-010",
    }
    dados.update(extra)
    return dados


def test_sku_filho_sem_identificador_e_rejeitado() -> None:
    with pytest.raises(ValidationError):
        PerformanceSKU(**_base(granularidade="sku_filho"))


def test_sku_pai_sem_sku_filho_e_aceito() -> None:
    registro = PerformanceSKU(**_base(granularidade="sku_pai"))
    assert registro.granularidade is Granularidade.SKU_PAI
    assert registro.sku_filho is None
    assert registro.exige_sku_filho is False


def test_sku_filho_completo_e_aceito() -> None:
    registro = PerformanceSKU(**_base(sku_filho="C79-1588-010-38"))
    assert registro.granularidade is Granularidade.SKU_FILHO
    assert registro.exige_sku_filho is True


def test_metricas_sao_opcionais() -> None:
    registro = PerformanceSKU(**_base(sku_filho="X-1"))
    assert registro.preco_por is None
    assert registro.buybox_win_rate is None


def test_campo_desconhecido_e_rejeitado() -> None:
    with pytest.raises(ValidationError):
        PerformanceSKU(**_base(sku_filho="X-1", campo_inventado=1))


def _consolidado(**extra: Any) -> SkuFilhoConsolidado:
    dados: dict[str, Any] = {
        "id_seller": "10024",
        "sku_pai": "C79-1588-010",
        "sku_filho": "C79-1588-010-38",
        "data_ultimo_snapshot": date(2026, 11, 27),
        "dias_na_janela": 14,
    }
    dados.update(extra)
    return SkuFilhoConsolidado(**dados)


def test_consolidado_sku_filho_sem_identificador_e_rejeitado() -> None:
    with pytest.raises(ValidationError):
        _consolidado(granularidade="sku_filho", sku_filho=None)


def test_consolidado_sku_pai_sem_sku_filho_e_aceito() -> None:
    consolidado = _consolidado(granularidade="sku_pai", sku_filho=None)
    assert consolidado.granularidade is Granularidade.SKU_PAI
    assert consolidado.exige_sku_filho is False


def test_consolidado_rejeita_campo_desconhecido() -> None:
    with pytest.raises(ValidationError):
        _consolidado(campo_inventado=1)


def test_sintese_de_consolidado_mapeia_todos_os_campos_compartilhados() -> None:
    """Nenhum campo do consolidado pode ficar sem mapeamento (design D3)."""
    registro = PerformanceSKU.de_consolidado(_consolidado(estoque=3.0, receita_faturada=600.0))
    assert registro.data == date(2026, 11, 27)
    assert registro.estoque == 3.0
    assert registro.receita_faturada == 600.0
    assert registro.sku_filho == "C79-1588-010-38"
    assert "dias_na_janela" not in CAMPOS_COMPARTILHADOS
    assert "data_ultimo_snapshot" not in CAMPOS_COMPARTILHADOS


def test_sintese_nao_descarta_metricas_do_consolidado() -> None:
    """Todo campo de métrica do consolidado chega ao PerformanceSKU.

    ``taxa_cancelamento`` é derivada apenas no consolidado e não existe em
    ``PerformanceSKU``; é a única exceção declarada.
    """
    metricas = {
        nome
        for nome in SkuFilhoConsolidado.model_fields
        if nome not in {"data_ultimo_snapshot", "dias_na_janela", "taxa_cancelamento"}
    }
    assert metricas <= set(CAMPOS_COMPARTILHADOS)


def test_recomendacao_bloqueada_por_guardrail() -> None:
    aprovado = ResultadoGuardrailDetalhado(
        guardrail="granularidade",
        resultado=ResultadoGuardrail.APROVADO,
        motivo="ok",
    )
    bloqueado = ResultadoGuardrailDetalhado(
        guardrail="trava_1p",
        resultado=ResultadoGuardrail.BLOQUEADO,
        motivo="1P ativo",
    )
    recomendacao = Recomendacao(
        tipo=TipoRecomendacao.REDUCAO_PRECO,
        impacto_financeiro_estimado=100.0,
        justificativa="teste",
        sku_pai="P",
        guardrails=(aprovado, bloqueado),
    )
    assert recomendacao.bloqueada is True

    liberada = Recomendacao(
        tipo=TipoRecomendacao.REPOSICAO_ESTOQUE,
        impacto_financeiro_estimado=100.0,
        justificativa="teste",
        sku_pai="P",
        guardrails=(aprovado,),
    )
    assert liberada.bloqueada is False
