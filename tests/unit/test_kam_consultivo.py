"""Mentor comercial: ficha técnica, lentes silenciosas e caixa preta (010)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from kam_agent.adapters.llm_validation import (
    validar_numeros_da_redacao,
    validar_sem_vazamento,
)
from kam_agent.adapters.vertex_ai_adapter import MockLLMAdapter
from kam_agent.agents.graph import _skus_relevantes, executar
from kam_agent.agents.router import rotear
from kam_agent.domain.models import PerformanceSKU
from kam_agent.ports.llm_port import TurnoConversa
from kam_agent.ports.seller_data import DadosSeller

BASE = date(2026, 11, 27)


class _PortaFalsa:
    def __init__(self, registros: tuple[PerformanceSKU, ...]) -> None:
        self._registros = registros

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        return DadosSeller(seller=None, registros=self._registros)

    def ler_seller(self, id_seller: str):
        return None


class _LLMFixo:
    """Devolve um texto controlado, para exercitar o filtro de caixa preta."""

    def __init__(self, texto: str) -> None:
        self._texto = texto

    def interpretar(self, mensagem: str):
        from kam_agent.ports.llm_port import InterpretacaoMensagem

        return InterpretacaoMensagem(intencao="catalogo_sku", ferramenta="diagnosticar_catalogo")

    def redigir(self, contexto):
        from kam_agent.ports.llm_port import RedacaoResposta

        return RedacaoResposta(texto=self._texto)


def _registro(
    sku_filho: str,
    nome: str,
    receita: float,
    *,
    estoque: float = 50.0,
    tem_1p: bool = False,
    curva: str = "A",
    preco: float = 199.0,
    dia: int = 0,
) -> PerformanceSKU:
    return PerformanceSKU(
        data=BASE - timedelta(days=dia),
        id_seller="10026",
        sku_pai=sku_filho.rsplit("-", 1)[0],
        sku_filho=sku_filho,
        nome_produto=nome,
        categoria_curva=curva,
        cobertura=5.0,
        tem_1p=tem_1p,
        estoque=estoque,
        preco_por=preco,
        receita_faturada=receita,
        unidades_vendidas=3.0,
        margem=receita * 0.3,
        cliques=100.0,
        compras_faturadas=2.0,
        cancelamentos=0.0,
        prazo_medio_envio=3.0,
        winner_avg_prazo=3.0,
        preco_de=preco * 1.1,
        delta_preco=0.0,
        delta_prazo=0.0,
        custo_frete=12.0,
        buybox_win_rate=0.07,
        winner_avg_price=preco,
    )


@pytest.fixture()
def registros() -> tuple[PerformanceSKU, ...]:
    return (
        _registro("D41-0914-060-UN", "Caneca Térmica Inox Palmeiras 1200ml", 16218.0, estoque=2.0),
        _registro(
            "206-0358-026-P",
            "Conjunto Santos Infantil 3 Peças - P",
            4975.0,
            estoque=27.0,
            tem_1p=True,
        ),
        _registro("50D-3891-178-9", "Luva Penalty Se7e Training X - Tam 9", 15900.0, estoque=29.0),
    )


def _executar(registros, mensagem: str, *, llm=None, turnos=()):
    return executar(
        _PortaFalsa(registros),
        "10026",
        mensagem,
        "c1",
        BASE,
        llm=llm if llm is not None else MockLLMAdapter(),
        renderer=None,
        turnos=turnos,
    )


# --- Intenção -------------------------------------------------------------


@pytest.mark.parametrize(
    "mensagem",
    [
        "pode fazer uma ficha técnica desse produto?",
        "me dá um raio-x do produto",
        "me passa os detalhes dele",
        "quero os detalhes desse produto",
    ],
)
def test_pedido_de_ficha(mensagem: str) -> None:
    assert rotear(mensagem) == "ficha_tecnica"


def test_ficha_prevalece_sobre_catalogo() -> None:
    """'ficha técnica desse produto' casa as duas; a específica vence."""
    assert rotear("ficha técnica do SKU 206-0358-026-P") == "ficha_tecnica"


# --- Ficha técnica --------------------------------------------------------


def test_ficha_do_sku_citado(registros) -> None:
    resposta = _executar(registros, "faz uma ficha técnica do SKU 206-0358-026-P")["resposta"]
    assert "Conjunto Santos Infantil 3 Peças - P" in resposta
    assert "206-0358-026-P" in resposta
    assert "Ficha técnica" in resposta


def test_ficha_do_produto_do_turno_anterior(registros) -> None:
    """'desse produto' resolve para o SKU citado no turno anterior."""
    turnos = (
        TurnoConversa(papel="seller", texto="qual o nome do SKU 50D-3891-178-9?"),
        TurnoConversa(papel="agente", texto="É a Luva Penalty."),
    )
    resposta = _executar(registros, "pode fazer uma ficha técnica desse produto?", turnos=turnos)[
        "resposta"
    ]
    assert "Luva Penalty Se7e Training X" in resposta
    assert "50D-3891-178-9" in resposta


def test_ficha_traz_alerta_de_ruptura(registros) -> None:
    """Estoque 2 num item de R$ 16.218,00 vira alerta direto."""
    resposta = _executar(registros, "ficha técnica do SKU D41-0914-060-UN")["resposta"]
    assert "2 unidades" in resposta or "2 un." in resposta
    assert "Reponha" in resposta or "ruptura" in resposta


def test_ficha_nao_recomenda_preco_em_1p(registros) -> None:
    resposta = _executar(registros, "ficha técnica do SKU 206-0358-026-P")["resposta"]
    assert "1P" in resposta
    assert "redução de preço" in resposta or "reduzir o preço" in resposta


def test_ficha_sem_catalogo_pede_sku() -> None:
    resposta = _executar((), "ficha técnica desse produto")["resposta"]
    assert "SKU" in resposta
    assert "não encontrei" in resposta.lower()


def test_contexto_do_sku_tem_curva_e_rentabilidade(registros) -> None:
    estado = _executar(registros, "ficha técnica do SKU D41-0914-060-UN")
    sku = next(s for s in _skus_relevantes(estado) if s.sku == "D41-0914-060-UN")
    assert sku.categoria_curva == "A"
    assert sku.rentabilidade is not None
    assert sku.rentabilidade_formatada is not None
    assert sku.estoque == 2.0


# --- Caixa preta ----------------------------------------------------------


@pytest.mark.parametrize(
    "termo",
    ["BigQuery", "SQL", "JSON", "pipeline", "prompt", "fallback", "validador", "especialista"],
)
def test_filtro_reprova_termo_interno(termo: str) -> None:
    valido, termos = validar_sem_vazamento(f"O {termo} retornou os dados.")
    assert not valido
    assert termo.lower() in termos


def test_filtro_aceita_texto_comercial() -> None:
    texto = "Reponha o estoque da Caneca Térmica: restam 2 unidades."
    assert validar_sem_vazamento(texto)[0]


def test_filtro_nao_casa_substring() -> None:
    """'capital' contém 'api'? Não deve casar — correspondência é por palavra."""
    assert validar_sem_vazamento("Seu capital de giro melhora com o giro maior.")[0]


def test_filtro_reprova_bloco_de_codigo() -> None:
    assert not validar_sem_vazamento("```python\nprint(1)\n```")[0]


def test_redacao_com_vazamento_cai_no_fallback(registros) -> None:
    llm = _LLMFixo("O BigQuery mostrou que o estoque está baixo.")
    estado = _executar(registros, "qual meu principal produto?", llm=llm)
    assert "BigQuery" not in estado["resposta"]
    # O fallback de catálogo ainda responde com dado auditado.
    assert "Caneca" in estado["resposta"]


# --- Validação numérica dos campos do SKU --------------------------------


def test_validador_aceita_campos_do_sku(registros) -> None:
    """Estoque, unidades, preço, margem e impacto do SKU são valores auditados."""
    from kam_agent.agents.graph import _valores_auditados

    estado = _executar(registros, "ficha técnica do SKU D41-0914-060-UN")
    texto = (
        "A Caneca tem 2 unidades em estoque, vendeu 3 no período, "
        "preço de R$ 199,00 e receita de R$ 16.218,00."
    )
    valido, inventados = validar_numeros_da_redacao(
        texto,
        _valores_auditados(estado, ()),
        skus_auditados=frozenset(s.sku for s in _skus_relevantes(estado)),
    )
    assert valido, inventados
