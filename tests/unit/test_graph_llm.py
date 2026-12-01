"""LLM no grafo: roteamento e redação com fallback determinístico (4.2/4.5)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from kam_agent.agents.graph import executar, no_consolidar, no_especialista, no_rotear
from kam_agent.agents.state import EstadoAgente
from kam_agent.domain.enums import TipoRecomendacao
from kam_agent.domain.models import PerformanceSKU, Recomendacao
from kam_agent.ports.llm_port import ContextoRedacao, InterpretacaoMensagem, RedacaoResposta
from kam_agent.ports.seller_data import DadosSeller

BASE = date(2026, 11, 27)


class _PortaFalsa:
    def __init__(self, registros: tuple[PerformanceSKU, ...] = ()) -> None:
        self._registros = registros

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        return DadosSeller(seller=None, registros=self._registros)

    def ler_seller(self, id_seller: str):
        return None


class _LLMFixo:
    """LLM de teste com interpretação e redação controladas pelo caso."""

    def __init__(
        self,
        interpretacao: object = None,
        texto: str = "Resposta redigida pelo modelo.",
    ) -> None:
        self._interpretacao = interpretacao
        self._texto = texto
        self.contextos: list[ContextoRedacao] = []

    def interpretar(self, mensagem: str) -> InterpretacaoMensagem:
        if isinstance(self._interpretacao, Exception):
            raise self._interpretacao
        return self._interpretacao  # type: ignore[return-value]

    def redigir(self, contexto: ContextoRedacao) -> RedacaoResposta:
        if isinstance(self._texto, Exception):  # type: ignore[comparison-overlap]
            raise self._texto
        self.contextos.append(contexto)
        return RedacaoResposta(texto=self._texto)


class _LLMQueFalha:
    def interpretar(self, mensagem: str) -> InterpretacaoMensagem:
        raise RuntimeError("provedor indisponível")

    def redigir(self, contexto: ContextoRedacao) -> RedacaoResposta:
        raise RuntimeError("provedor indisponível")


def _registro(dia: int = 0, sku_filho: str = "F1", **extra: object) -> PerformanceSKU:
    dados: dict[str, object] = {
        "data": BASE - timedelta(days=dia),
        "id_seller": "10024",
        "sku_pai": "P1",
        "sku_filho": sku_filho,
        "categoria_curva": "A",
        "cobertura": 1.0,
        "tem_1p": False,
        "receita_faturada": 100.0,
    }
    dados.update(extra)
    return PerformanceSKU(**dados)


def _estado(mensagem: str = "diagnostico", **extra: object) -> EstadoAgente:
    estado: EstadoAgente = {
        "id_seller": "10024",
        "mensagem": mensagem,
        "correlation_id": "c1",
    }
    estado.update(extra)  # type: ignore[typeddict-item]
    return estado


# --- 4.2 Roteamento --------------------------------------------------------


def test_interpretacao_valida_define_especialista() -> None:
    llm = _LLMFixo(InterpretacaoMensagem(intencao="funil", ferramenta="diagnosticar_catalogo"))
    resultado = no_rotear(_estado("algo sobre funil", llm=llm))
    assert resultado["especialista"] == "funil"
    assert resultado["ferramenta"] == "diagnosticar_catalogo"
    assert "degradacao_llm" not in resultado


def test_interpretacao_invalida_cai_no_deterministico() -> None:
    llm = _LLMFixo(InterpretacaoMensagem(intencao="preco", ferramenta="ferramenta_inventada"))
    resultado = no_rotear(_estado("meu estoque esta baixo", llm=llm))
    assert resultado["especialista"] == "estoque"
    assert resultado["ferramenta"] is None
    assert resultado["degradacao_llm"] == "llm_interpretacao_invalida"


def test_interpretacao_com_intencao_desconhecida_cai_no_deterministico() -> None:
    """Intenção fora do contrato recai no roteador; "oi" agora é ``conversa``."""
    llm = _LLMFixo(InterpretacaoMensagem(intencao="financeiro", ferramenta="diagnosticar_catalogo"))
    resultado = no_rotear(_estado("oi", llm=llm))
    assert resultado["especialista"] == "conversa"
    assert resultado["degradacao_llm"] == "llm_interpretacao_invalida"


def test_falha_do_provedor_cai_no_deterministico() -> None:
    resultado = no_rotear(_estado("meu preco esta alto", llm=_LLMQueFalha()))
    assert resultado["especialista"] == "preco"
    assert resultado["degradacao_llm"] == "llm_interpretacao_falhou"


def test_sem_llm_usa_roteador() -> None:
    assert no_rotear(_estado("funil"))["especialista"] == "funil"
    assert "degradacao_llm" not in no_rotear(_estado("funil"))


def test_erro_previo_nao_roteia() -> None:
    assert no_rotear(_estado(erro="falhou")) == {}


# --- 4.5 Redação ----------------------------------------------------------


def _top3() -> tuple[Recomendacao, ...]:
    return (
        Recomendacao(
            tipo=TipoRecomendacao.REPOSICAO_ESTOQUE,
            impacto_financeiro_estimado=1234.56,
            justificativa="teste",
            sku_pai="P1",
            sku_filho="F1",
        ),
    )


def test_redacao_valida_substitui_template() -> None:
    estado = _estado(llm=_LLMFixo(texto="Reponha o SKU F1: impacto de R$ 1.234,56/mês."))
    resultado = no_consolidar({**estado, "recomendacoes": _top3()})
    assert resultado["resposta"].startswith("Reponha o SKU F1")


def test_redacao_com_numero_inventado_cai_no_template() -> None:
    estado = _estado(llm=_LLMFixo(texto="Reponha o SKU F1: impacto de R$ 9.999,99/mês."))
    resultado = no_consolidar({**estado, "recomendacoes": _top3()})
    assert "9.999,99" not in resultado["resposta"]
    assert "Top recomendações" in resultado["resposta"]
    assert "1.234,56" in resultado["resposta"]


def test_falha_de_redacao_mantem_template() -> None:
    estado = _estado(llm=_LLMQueFalha())
    resultado = no_consolidar({**estado, "recomendacoes": _top3()})
    assert "Top recomendações" in resultado["resposta"]


def test_sem_llm_resposta_e_o_template() -> None:
    resultado = no_consolidar({**_estado(), "recomendacoes": _top3()})
    assert "Top recomendações" in resultado["resposta"]


def test_contexto_de_redacao_nao_carrega_seller_nem_registros() -> None:
    llm = _LLMFixo(texto="ok")
    estado = _estado(llm=llm, registros=(_registro(),))
    no_consolidar({**estado, "recomendacoes": _top3()})
    contexto = llm.contextos[0]
    assert "id_seller" not in contexto.model_dump()
    assert "registros" not in contexto.model_dump()


# --- 4.3 LLM nunca é fonte de número --------------------------------------


def test_llm_divergente_nao_altera_recomendacoes_nem_diagnosticos() -> None:
    interpretacao = InterpretacaoMensagem(
        intencao="diagnostico", ferramenta="diagnosticar_catalogo"
    )
    llm = _LLMFixo(interpretacao=interpretacao, texto="Impacto de R$ 9.999,99/mês no SKU F1.")
    estado = executar(
        _PortaFalsa((_registro(),)),
        "10024",
        "diagnostico",
        "c1",
        BASE,
        llm=llm,
    )
    assert estado.get("erro") is None
    impacto = estado["recomendacoes"][0].impacto_financeiro_estimado
    assert impacto != 9999.99
    # O número inventado não chega ao seller: a redação foi descartada.
    assert "9.999,99" not in (estado.get("resposta") or "")


def test_recomendacoes_vem_da_ferramenta_mesmo_com_llm() -> None:
    interpretacao = InterpretacaoMensagem(
        intencao="diagnostico", ferramenta="diagnosticar_catalogo"
    )
    llm = _LLMFixo(interpretacao=interpretacao)
    estado = executar(_PortaFalsa((_registro(),)), "10024", "diagnostico", "c1", BASE, llm=llm)
    assert len(estado["diagnosticos"]) == 1
    assert estado["diagnosticos"][0].sku_filho == "F1"


@pytest.mark.parametrize("mensagem", ["diagnostico", "preco", "estoque", "funil", "oi"])
def test_redacao_do_mock_nao_introduz_numero_inventado(mensagem: str) -> None:
    from kam_agent.adapters.vertex_ai_adapter import MockLLMAdapter

    estado = executar(
        _PortaFalsa((_registro(),)),
        "10024",
        mensagem,
        "c1",
        BASE,
        llm=MockLLMAdapter(),
    )
    assert estado.get("erro") is None
    assert estado.get("resposta")


def test_no_especialista_ignora_llm_ausente() -> None:
    resultado = no_especialista(_estado(), _PortaFalsa((_registro(),)), BASE)
    assert len(resultado["recomendacoes"]) == 1


def test_redacao_do_mock_nao_duplica_numeracao() -> None:
    """O contexto já é numerado pelo template; numerar de novo gerava '1. 1. ...'."""
    from kam_agent.adapters.vertex_ai_adapter import MockLLMAdapter

    estado = executar(
        _PortaFalsa((_registro(),)),
        "10024",
        "diagnostico",
        "c1",
        BASE,
        llm=MockLLMAdapter(),
    )
    resposta = estado.get("resposta") or ""
    assert "1. 1." not in resposta
    assert "2. 2." not in resposta
    assert resposta.count("1. ") == 1


def test_contexto_recebe_descricao_sem_numeracao() -> None:
    """A numeração é do apresentador, não do contexto auditado."""
    llm = _LLMFixo(texto="ok")
    estado = _estado(llm=llm)
    no_consolidar({**estado, "recomendacoes": _top3()})
    contexto = llm.contextos[0]
    assert contexto.recomendacoes
    assert not contexto.recomendacoes[0].startswith("1.")
