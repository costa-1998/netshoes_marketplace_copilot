"""Texto determinístico: ação agrupada e ascensão de Curva B (change 015).

O fallback não é um caminho de segunda classe: quando a redação do modelo é
reprovada, é ele que o seller lê. Por isso ele segue as mesmas regras da
redação — identidade ``Nome (SKU)``, negrito, uma linha por ação agrupada — e
apresenta a oportunidade de Curva B como crescimento, nunca como gargalo.
"""

from __future__ import annotations

from datetime import date

from kam_agent.agents.graph import _texto_deterministico, no_especialista
from kam_agent.domain.enums import TipoGargalo, TipoRecomendacao
from kam_agent.domain.models import PerformanceSKU, Recomendacao
from kam_agent.ports.seller_data import DadosSeller

BASE = date(2026, 11, 27)


def _rec(
    sku: str,
    tipo: TipoRecomendacao,
    gargalo: TipoGargalo,
    impacto: float | None,
    *,
    sku_pai: str = "P1",
) -> Recomendacao:
    return Recomendacao(
        tipo=tipo,
        impacto_financeiro_estimado=impacto,
        justificativa="teste",
        sku_pai=sku_pai,
        sku_filho=sku,
        gargalo=gargalo,
        guardrails=(),
    )


def _estado(top3, **extra: object) -> dict:
    estado: dict = {
        "id_seller": "10024",
        "mensagem": "diagnostico",
        "correlation_id": "c1",
        "especialista": "diagnostico",
        "recomendacoes": top3,
    }
    estado.update(extra)
    return estado


def test_duas_acoes_iguais_viram_uma_linha() -> None:
    top3 = (
        _rec("F1", TipoRecomendacao.AJUSTE_FRETE_PRAZO, TipoGargalo.LOGISTICA_PRAZO_FRETE, 1000.0),
        _rec("F2", TipoRecomendacao.AJUSTE_FRETE_PRAZO, TipoGargalo.LOGISTICA_PRAZO_FRETE, 500.0),
    )
    texto = _texto_deterministico(_estado(top3), top3, 0)
    corpo = texto.split("Top recomendações:\n", 1)[1]
    assert corpo.count("Ajustar frete e prazo") == 1
    assert "Juntos" in corpo
    assert "**R$ 1.500,00**" in corpo


def test_acoes_distintas_ocupam_linhas_distintas() -> None:
    top3 = (
        _rec("F1", TipoRecomendacao.REPOSICAO_ESTOQUE, TipoGargalo.RUPTURA_CURVA_A, 1000.0),
        _rec("F2", TipoRecomendacao.REDUCAO_PRECO, TipoGargalo.PRECO_ACIMA_CONCORRENTE, 500.0),
    )
    texto = _texto_deterministico(_estado(top3), top3, 0)
    assert "Repor estoque" in texto
    assert "Reduzir preço" in texto
    assert texto.count("1. ") == 1 and texto.count("2. ") == 1


def test_produto_identificado_por_nome_e_sku_no_fallback() -> None:
    from datetime import timedelta

    from kam_agent.domain.aggregation import consolidar_janela

    consolidado = consolidar_janela(
        (
            PerformanceSKU(
                data=BASE - timedelta(days=1),
                id_seller="10024",
                sku_pai="P1",
                sku_filho="F1",
                nome_produto="Caneca Térmica Inox",
                categoria_curva="A",
                cobertura=1.0,
                tem_1p=False,
                receita_faturada=1000.0,
            ),
        ),
        janela_dias=14,
    )
    top3 = (_rec("F1", TipoRecomendacao.REPOSICAO_ESTOQUE, TipoGargalo.RUPTURA_CURVA_A, 1000.0),)
    texto = _texto_deterministico(_estado(top3, consolidados=consolidado), top3, 0)
    assert "Caneca Térmica Inox (F1)" in texto


def test_sem_nome_usa_sku_entre_parenteses() -> None:
    top3 = (_rec("F9", TipoRecomendacao.REPOSICAO_ESTOQUE, TipoGargalo.RUPTURA_CURVA_A, 10.0),)
    texto = _texto_deterministico(_estado(top3), top3, 0)
    assert "(F9)" in texto


def test_impacto_combinado_ausente_nao_inventa_total() -> None:
    top3 = (
        _rec("F1", TipoRecomendacao.REPOSICAO_ESTOQUE, TipoGargalo.RUPTURA_CURVA_A, 1000.0),
        _rec("F2", TipoRecomendacao.REPOSICAO_ESTOQUE, TipoGargalo.RUPTURA_CURVA_A, None),
    )
    texto = _texto_deterministico(_estado(top3), top3, 0)
    assert "Juntos" not in texto
    assert "impacto não estimado" in texto


# --- Ascensão de Curva B ---------------------------------------------------


class _PortaFalsa:
    def __init__(self, registros: tuple[PerformanceSKU, ...]) -> None:
        self._registros = registros

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        return DadosSeller(seller=None, registros=self._registros)

    def ler_seller(self, id_seller: str):
        return None


def _curva_b(dia: int, cliques: float, sku: str = "F1") -> PerformanceSKU:
    from datetime import timedelta

    return PerformanceSKU(
        data=BASE - timedelta(days=dia),
        id_seller="10024",
        sku_pai="P1",
        sku_filho=sku,
        nome_produto="Chuteira Campo",
        categoria_curva="B",
        cobertura=20.0,
        tem_1p=False,
        estoque=50.0,
        preco_por=199.0,
        receita_faturada=500.0,
        unidades_vendidas=5.0,
        cliques=cliques,
        compras_faturadas=5.0,
        cancelamentos=0.0,
        buybox_win_rate=0.5,
        winner_avg_price=193.0,
        winner_avg_prazo=3.0,
        prazo_medio_envio=3.0,
    )


def test_ascensao_aparece_como_oportunidade_e_nao_ocupa_o_top3() -> None:
    # Cliques dobram na segunda semana: crescimento medido, dois sinais possíveis.
    registros = (_curva_b(13, 100.0), _curva_b(1, 200.0))
    estado = no_especialista(_estado(()), _PortaFalsa(registros), BASE)
    ascensoes = estado.get("ascensoes") or ()
    assert ascensoes, "a Curva B com crescimento deveria gerar oportunidade"
    top3 = estado.get("recomendacoes") or ()
    assert not any(r.sku_filho == "F1" for r in top3), "ascensão não ocupa vaga de gargalo"


def _oportunidade(*descricoes: str):
    from kam_agent.domain.ascensao import OportunidadeAscensao, SinalAscensao

    return OportunidadeAscensao(
        sku_pai="P2",
        sku_filho="F2",
        nome_produto="Chuteira Campo",
        sinais=tuple(
            SinalAscensao(nome=f"s{i}", valor=0.1 * i, descricao=descricao)
            for i, descricao in enumerate(descricoes, start=1)
        ),
    )


def test_secao_de_oportunidades_vem_depois_do_top3() -> None:
    estado = _estado(
        (_rec("F1", TipoRecomendacao.REPOSICAO_ESTOQUE, TipoGargalo.RUPTURA_CURVA_A, 10.0),),
        ascensoes=(
            _oportunidade("crescimento de 100,0% na navegação", "5,0% da receita do período"),
        ),
    )
    texto = _texto_deterministico(estado, estado["recomendacoes"], 0)
    assert "Oportunidades de crescimento:" in texto
    assert "Chuteira Campo (F2)" in texto
    assert texto.index("Top recomendações") < texto.index("Oportunidades de crescimento")


def test_oportunidade_nao_cita_impacto_em_reais() -> None:
    estado = _estado(
        (),
        ascensoes=(_oportunidade("crescimento de 100,0% na navegação"),),
    )
    texto = _texto_deterministico(estado, (), 0)
    assert "R$" not in texto


# --- Fronteira numérica dos indicadores percentuais -------------------------


def test_variacao_de_navegacao_em_pontos_esta_no_auditado() -> None:
    """O contexto entrega ``-0.0334``; a redação escreve "3,34%".

    Sem a forma em pontos no conjunto auditado, toda redação que citasse a
    variação era reprovada por número inventado — e caía no template.
    """
    from datetime import timedelta

    from kam_agent.agents.graph import _valores_auditados
    from kam_agent.domain.models import PerformanceSKU

    registros = tuple(
        PerformanceSKU(
            data=BASE - timedelta(days=dia),
            id_seller="10024",
            sku_pai="P1",
            sku_filho="F1",
            categoria_curva="A",
            cobertura=10.0,
            tem_1p=False,
            receita_faturada=100.0,
            sessoes=100.0 if dia > 2 else 96.66,
        )
        for dia in (4, 3, 2, 1)
    )
    estado = _estado((), registros=registros)
    auditados = _valores_auditados(estado, ())

    variacao = next(valor for valor in auditados if abs(abs(valor) - 0.0334) < 0.005)
    # A forma em pontos (com e sem sinal) precisa estar no conjunto.
    assert any(abs(valor - variacao * 100) < 1e-6 for valor in auditados)
    assert any(abs(valor - abs(variacao) * 100) < 1e-6 for valor in auditados)


def test_redacao_que_cita_a_queda_em_percentual_nao_e_reprovada() -> None:
    from datetime import timedelta

    from kam_agent.adapters.llm_validation import validar_numeros_da_redacao
    from kam_agent.agents.graph import _valores_auditados
    from kam_agent.domain.models import PerformanceSKU

    registros = tuple(
        PerformanceSKU(
            data=BASE - timedelta(days=dia),
            id_seller="10024",
            sku_pai="P1",
            sku_filho="F1",
            categoria_curva="A",
            cobertura=10.0,
            tem_1p=False,
            receita_faturada=100.0,
            sessoes=100.0 if dia > 2 else 96.66,
        )
        for dia in (4, 3, 2, 1)
    )
    estado = _estado((), registros=registros)
    valido, inventados = validar_numeros_da_redacao(
        "A navegação caiu 3,34% no período.",
        _valores_auditados(estado, ()),
    )
    assert valido, f"números reprovados: {inventados}"
