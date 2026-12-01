"""Conversa dinâmica: catálogo, memória e card sob demanda (change 009).

Cobre o que motivou a change: as perguntas de catálogo não podem cair no
template de Top recomendações, o SKU citado precisa entrar no contexto mesmo
fora do topo por GMV, e o card só sai nas intenções analíticas.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from kam_agent.adapters.adk_llm import MockKamLlm
from kam_agent.agents.contexto import RedacaoResposta, TurnoConversa
from kam_agent.agents.graph import (
    MAX_SKUS_CONTEXTO,
    _skus_relevantes,
    executar,
)
from kam_agent.domain.models import PerformanceSKU
from kam_agent.ports.seller_data import DadosSeller

BASE = date(2026, 11, 27)


class _PortaFalsa:
    def __init__(self, registros: tuple[PerformanceSKU, ...]) -> None:
        self._registros = registros

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        return DadosSeller(seller=None, registros=self._registros)

    def ler_seller(self, id_seller: str):
        return None


class _RendererFalso:
    def __init__(self) -> None:
        self.chamadas = 0

    def renderizar(self, view_model):
        self.chamadas += 1
        return b"\x89PNG\r\n\x1a\nfake"


def _registro(
    sku_filho: str,
    nome: str,
    receita: float,
    *,
    estoque: float = 10.0,
    tem_1p: bool = False,
    dia: int = 0,
) -> PerformanceSKU:
    return PerformanceSKU(
        data=BASE - timedelta(days=dia),
        id_seller="10026",
        sku_pai=sku_filho.rsplit("-", 1)[0],
        sku_filho=sku_filho,
        nome_produto=nome,
        categoria_curva="A",
        cobertura=5.0,
        tem_1p=tem_1p,
        estoque=estoque,
        preco_por=199.0,
        receita_faturada=receita,
        unidades_vendidas=3.0,
        margem=receita * 0.3,
        cliques=100.0,
        compras_faturadas=2.0,
        cancelamentos=0.0,
        prazo_medio_envio=3.0,
        winner_avg_prazo=3.0,
        preco_de=219.9,
        delta_preco=0.0,
        delta_prazo=0.0,
        custo_frete=12.0,
        buybox_win_rate=0.07,
        winner_avg_price=199.0,
    )


@pytest.fixture()
def registros() -> tuple[PerformanceSKU, ...]:
    return (
        _registro("206-0358-026-P", "Conjunto Santos Infantil 3 Peças - P", 900.0),
        _registro("206-0246-068-6", "Camisa Futebol Oficial", 500.0),
        _registro("D41-0914-060-42", "Bicicleta Aro 29", 100.0),
    )


def _executar(registros, mensagem: str, *, llm=None, renderer=None, turnos=()):
    return executar(
        _PortaFalsa(registros),
        "10026",
        mensagem,
        "c1",
        BASE,
        llm=llm or MockKamLlm(),
        renderer=renderer,
        turnos=turnos,
    )


# --- Roteamento e resposta ------------------------------------------------


def test_principal_produto_vai_para_catalogo(registros) -> None:
    estado = _executar(registros, "qual meu principal produto?")
    assert estado["especialista"] == "catalogo_sku"


def test_nome_do_sku_vai_para_catalogo(registros) -> None:
    estado = _executar(registros, "qual o nome do sku SKU 206-0358-026-P")
    assert estado["especialista"] == "catalogo_sku"


def test_consulta_de_catalogo_nao_usa_template_de_top3(registros) -> None:
    for mensagem in (
        "qual meu principal produto?",
        "qual o nome do sku SKU 206-0358-026-P",
    ):
        resposta = _executar(registros, mensagem)["resposta"]
        assert "Top recomendações" not in resposta


def test_fallback_de_catalogo_lista_produtos(registros) -> None:
    """Sem LLM, a resposta de catálogo ainda traz dado auditado."""
    estado = _executar(registros, "qual meu principal produto?", llm=None)
    resposta = estado["resposta"]
    assert "Conjunto Santos Infantil" in resposta
    assert "Top recomendações" not in resposta


def test_saudacao_nao_recebe_recomendacoes(registros) -> None:
    estado = _executar(registros, "oi, tudo bem?")
    assert estado["especialista"] == "conversa"
    assert "Top recomendações" not in estado["resposta"]


def test_diagnostico_continua_apresentando_recomendacoes(registros) -> None:
    """Diagnóstico segue listando recomendações — o que muda é só catálogo/conversa."""
    estado = _executar(registros, "quais os principais gargalos?")
    assert estado["especialista"] == "diagnostico"
    assert "recomendações prioritárias" in estado["resposta"]
    assert estado["recomendacoes"]


# --- Contexto de catálogo -------------------------------------------------


def test_contexto_inclui_nome_e_receita_formatada(registros) -> None:
    estado = _executar(registros, "qual meu principal produto?")
    skus = _skus_relevantes(estado)
    assert skus
    principal = skus[0]
    assert principal.sku == "206-0358-026-P"
    assert principal.nome == "Conjunto Santos Infantil 3 Peças - P"
    assert principal.gmv_formatado and principal.gmv_formatado.startswith("R$ ")


def test_sku_citado_entra_mesmo_fora_do_topo() -> None:
    """O referente de uma pergunta pontual não pode ficar de fora por GMV."""
    muitos = tuple(
        _registro(f"X{i:03d}-000-000-00", f"Produto {i}", float(1000 - i))
        for i in range(MAX_SKUS_CONTEXTO + 5)
    ) + (_registro("Z-999-999-99", "Item Citado", 1.0),)
    estado = _executar(muitos, "qual o nome do SKU Z-999-999-99")
    skus = _skus_relevantes(estado)
    assert any(s.sku == "Z-999-999-99" for s in skus)


def test_contexto_respeita_o_limite(registros) -> None:
    muitos = tuple(
        _registro(f"Y{i:03d}-000-000-00", f"Produto {i}", float(1000 - i))
        for i in range(MAX_SKUS_CONTEXTO + 10)
    )
    estado = _executar(muitos, "ranking dos meus produtos")
    assert len(_skus_relevantes(estado)) == MAX_SKUS_CONTEXTO


def test_turno_anterior_traz_o_sku_para_o_contexto() -> None:
    """O SKU citado no turno anterior conta como citado (memória)."""
    muitos = tuple(
        _registro(f"W{i:03d}-000-000-00", f"Produto {i}", float(1000 - i))
        for i in range(MAX_SKUS_CONTEXTO + 5)
    ) + (_registro("Q-111-111-11", "Item do Turno", 1.0),)
    turnos = (
        TurnoConversa(papel="seller", texto="qual o nome do SKU Q-111-111-11?"),
        TurnoConversa(papel="agente", texto="É o Item do Turno."),
    )
    estado = _executar(muitos, "e quanto tenho em estoque dele?", turnos=turnos)
    assert any(s.sku == "Q-111-111-11" for s in _skus_relevantes(estado))


# --- Card sob demanda -----------------------------------------------------


@pytest.mark.parametrize(
    "mensagem",
    ["qual meu principal produto?", "qual o nome do sku SKU 206-0358-026-P", "oi"],
)
def test_consulta_pontual_e_conversa_nao_geram_card(registros, mensagem: str) -> None:
    renderer = _RendererFalso()
    estado = _executar(registros, mensagem, renderer=renderer)
    assert estado.get("card_png_base64") is None
    assert renderer.chamadas == 0


def test_diagnostico_gera_card(registros) -> None:
    renderer = _RendererFalso()
    estado = _executar(registros, "quais os principais gargalos?", renderer=renderer)
    # O card depende de haver recomendação elegível; se houver, o renderer roda.
    if estado.get("recomendacoes"):
        assert renderer.chamadas == 1
        assert estado.get("card_png_base64")


# --- Memória e isolamento -------------------------------------------------


def test_estado_carrega_os_turnos_recebidos(registros) -> None:
    turnos = (TurnoConversa(papel="seller", texto="oi"),)
    estado = _executar(registros, "qual meu principal produto?", turnos=turnos)
    assert estado["turnos"] == turnos


def test_contexto_de_redacao_recebe_turnos(registros) -> None:
    capturado: list = []

    class _MockCaptura(MockKamLlm):
        def _payload(self, llm_request):
            if llm_request.config.response_schema is RedacaoResposta:
                capturado.append(self.contexto.contexto)
            return super()._payload(llm_request)

    turnos = (TurnoConversa(papel="seller", texto="falei do SKU 206-0358-026-P"),)
    _executar(registros, "qual meu principal produto?", llm=_MockCaptura(), turnos=turnos)
    assert capturado[0].turnos == turnos
    assert capturado[0].intencao == "catalogo_sku"


def test_contexto_carrega_a_pergunta_atual(registros) -> None:
    """Regressão: sem a mensagem atual, o modelo responde a pergunta anterior.

    O contexto levava só os turnos; o último texto que o modelo via era a
    pergunta do turno anterior, e a resposta saía defasada em um turno.
    """
    capturado: list = []

    class _MockCaptura(MockKamLlm):
        def _payload(self, llm_request):
            if llm_request.config.response_schema is RedacaoResposta:
                capturado.append(self.contexto.contexto)
            return super()._payload(llm_request)

    pergunta = "qual o nome do sku SKU 206-0358-026-P"
    _executar(
        registros,
        pergunta,
        llm=_MockCaptura(),
        turnos=(TurnoConversa(papel="seller", texto="qual meu principal produto?"),),
    )
    assert capturado[0].mensagem == pergunta
    assert capturado[0].turnos[0].texto == "qual meu principal produto?"


def test_numeros_no_nome_do_produto_nao_reprovam_a_redacao(registros) -> None:
    """``3 Peças`` no nome não pode derrubar a redação que cita o produto."""
    from kam_agent.adapters.llm_validation import validar_numeros_da_redacao
    from kam_agent.agents.graph import _skus_relevantes, _valores_auditados

    estado = _executar(registros, "qual meu principal produto?")
    texto = "Seu principal produto é o Conjunto Santos Infantil 3 Peças - P."
    valido, inventados = validar_numeros_da_redacao(
        texto,
        _valores_auditados(estado, ()),
        skus_auditados=frozenset(s.sku for s in _skus_relevantes(estado)),
    )
    assert valido, inventados


def test_consulta_de_catalogo_nao_anexa_nota_1p(registros) -> None:
    """A nota de 1P explica recomendação de preço; não pertence a consulta pontual."""
    resposta = _executar(registros, "qual o nome do sku SKU 206-0358-026-P")["resposta"]
    assert "não recebem recomendação de preço" not in resposta
