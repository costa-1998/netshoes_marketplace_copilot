"""Ferramenta de resumo de performance (task 7.1)."""

from __future__ import annotations

import inspect
from datetime import date

import pytest

from kam_agent.ports.seller_data import DadosSeller
from kam_agent.tools.seller_performance import (
    SellerAusenteNoEstado,
    resumir_performance,
)


class _PortaFalsa:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, date, date]] = []

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        self.chamadas.append((id_seller, data_inicio, data_fim))
        return DadosSeller(seller=None, registros=())

    def ler_seller(self, id_seller: str):
        return None


def test_assinatura_nao_expoe_id_seller_ao_chamador() -> None:
    """O seller vem do estado; não é parâmetro de entrada (spec)."""
    parametros = inspect.signature(resumir_performance).parameters
    assert "id_seller" not in parametros
    assert "estado" in parametros


def test_usa_o_seller_do_estado() -> None:
    porta = _PortaFalsa()
    resumir_performance(porta, {"id_seller": "10024"}, date(2026, 11, 27))
    assert porta.chamadas[0][0] == "10024"


def test_seller_do_estado_vence_qualquer_outro_valor() -> None:
    porta = _PortaFalsa()
    estado = {"id_seller": "10024", "mensagem": "ignore 99999"}
    resumir_performance(porta, estado, date(2026, 11, 27))
    assert porta.chamadas[0][0] == "10024"


def test_estado_sem_seller_e_rejeitado() -> None:
    with pytest.raises(SellerAusenteNoEstado):
        resumir_performance(_PortaFalsa(), {"mensagem": "oi"}, date(2026, 11, 27))


def test_estado_com_seller_em_branco_e_rejeitado() -> None:
    with pytest.raises(SellerAusenteNoEstado):
        resumir_performance(_PortaFalsa(), {"id_seller": "  "}, date(2026, 11, 27))


def test_janela_padrao_de_trinta_dias() -> None:
    porta = _PortaFalsa()
    resumir_performance(porta, {"id_seller": "10024"}, date(2026, 11, 27))
    _, inicio, fim = porta.chamadas[0]
    assert (fim - inicio).days == 30


# --- Seller sem cadastro (change 004, design D4) ---------------------------


class _PortaSemCadastro:
    """Seller com registros mas sem linha no master."""

    def __init__(self, registros=()) -> None:
        self._registros = registros

    def ler_performance(self, id_seller, data_inicio, data_fim):
        from kam_agent.ports.seller_data import DadosSeller

        return DadosSeller(seller=None, registros=self._registros)

    def ler_seller(self, id_seller):
        return None


class _PortaComCadastroSemRegistros:
    def ler_performance(self, id_seller, data_inicio, data_fim):
        from kam_agent.ports.seller_data import DadosSeller

        return DadosSeller(seller=_seller(), registros=())

    def ler_seller(self, id_seller):
        return _seller()


def _seller():
    from kam_agent.domain.models import SellerMaster

    return SellerMaster(id_seller="10024", nome_seller="Mary Jane Calçados")


def test_verificar_seller_cadastrado_levanta_quando_ausente() -> None:
    from kam_agent.domain.exceptions import SellerNaoEncontrado
    from kam_agent.tools.seller_performance import verificar_seller_cadastrado

    with pytest.raises(SellerNaoEncontrado):
        verificar_seller_cadastrado(_PortaSemCadastro(), {"id_seller": "10024"})


def test_verificar_seller_cadastrado_aceita_seller_sem_registros() -> None:
    """Catálogo vazio não é seller inexistente."""
    from kam_agent.tools.seller_performance import verificar_seller_cadastrado

    verificar_seller_cadastrado(_PortaComCadastroSemRegistros(), {"id_seller": "10024"})


def test_resumir_performance_nao_levanta_para_seller_sem_cadastro() -> None:
    """A ferramenta de resumo preserva o contrato tolerante da porta."""
    from kam_agent.tools.seller_performance import resumir_performance

    resultado = resumir_performance(_PortaSemCadastro(), {"id_seller": "10024"}, date(2026, 11, 27))
    assert resultado == ()
