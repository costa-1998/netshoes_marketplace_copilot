"""Adapter BigQuery com cliente dublado (tasks 3.1–3.6)."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from kam_agent.adapters.bigquery_adapter import (
    BigQuerySellerAdapter,
    bigquery_disponivel,
    nome_qualificado,
    validar_identificador,
)
from kam_agent.domain.exceptions import FonteDeDadosIndisponivel, IdentificadorInvalido
from kam_agent.ports.seller_data import SellerDataPort

INICIO = date(2026, 11, 14)
FIM = date(2026, 11, 27)


class _QueryFalsa:
    """Registra a consulta e devolve as linhas da tabela consultada."""

    def __init__(self, linhas: list[dict[str, Any]], master: list[dict[str, Any]]) -> None:
        self._linhas = linhas
        self._master = master
        self._resposta: list[dict[str, Any]] = []
        self.consultas: list[tuple[str, Any]] = []

    def query(self, consulta: str, job_config: Any = None) -> _QueryFalsa:
        self.consultas.append((consulta, job_config))
        # O dublê roteia por tabela, como o BigQuery real faria.
        self._resposta = self._master if "seller_master" in consulta else self._linhas
        return self

    def result(self) -> list[dict[str, Any]]:
        return self._resposta


class _ClienteFalso:
    """Cliente que serve vendas e master conforme a tabela da consulta."""

    def __init__(
        self,
        linhas: list[dict[str, Any]] | None = None,
        master: list[dict[str, Any]] | None = None,
    ) -> None:
        self.query_falsa = _QueryFalsa(linhas or [], master or [])

    def query(self, consulta: str, job_config: Any = None):
        return self.query_falsa.query(consulta, job_config)


class _ClienteQueFalha:
    def __init__(self, erro: BaseException) -> None:
        self._erro = erro

    def query(self, consulta: str, job_config: Any = None):
        raise self._erro


def _adapter(cliente: Any | None = None) -> BigQuerySellerAdapter:
    return BigQuerySellerAdapter(
        project_id="pdia0024",
        dataset="netshoes_marketplace_copiloto",
        tabela_master="seller_master",
        tabela_sales="seller_sku_sales",
        client=cliente or _ClienteFalso(),
    )


def _linha(**extra: object) -> dict[str, Any]:
    base: dict[str, Any] = {
        "data": date(2026, 11, 14),
        "id_seller": "10024",
        "sku_pai": "C79-1588-010",
        "sku_filho": "C79-1588-010-38",
        "nome_produto": "Tênis MJ2000",
        "categoria_curva": "A",
        "receita_faturada": 2099.4,
        "tem_1p": False,
        "cobertura": 0.6,
    }
    base.update(extra)
    return base


# --- 3.1 porta e import tardio ---------------------------------------------


def test_satisfaz_a_porta() -> None:
    assert isinstance(_adapter(), SellerDataPort)


def test_construcao_sem_cliente_nao_importa_sdk() -> None:
    """O cliente é construído no primeiro uso, não no construtor (design D5)."""
    adapter = BigQuerySellerAdapter(
        project_id="p", dataset="d", tabela_master="m", tabela_sales="s"
    )
    assert adapter._client is None


# --- 3.2 validação de identificador ----------------------------------------


@pytest.mark.parametrize("valor", ["pdia0024", "netshoes_marketplace_copiloto", "seller_master"])
def test_identificador_valido_aceito(valor: str) -> None:
    assert validar_identificador("projeto", valor) == valor


@pytest.mark.parametrize(
    "valor",
    ["com espaço", "com.ponto", "com`backtick`", "com;drop", "", "com/barra"],
)
def test_identificador_invalido_rejeitado(valor: str) -> None:
    with pytest.raises(IdentificadorInvalido) as exc:
        validar_identificador("projeto", valor)
    assert "projeto" in str(exc.value)


def test_nome_qualificado_escapa_com_backtick() -> None:
    assert (
        nome_qualificado("pdia0024", "netshoes_marketplace_copiloto", "seller_master")
        == "`pdia0024.netshoes_marketplace_copiloto.seller_master`"
    )


def test_nome_qualificado_rejeita_parte_invalida() -> None:
    with pytest.raises(IdentificadorInvalido):
        nome_qualificado("pdia0024", "dataset; DROP TABLE x", "t")


def test_construcao_com_identificador_invalido_falha() -> None:
    with pytest.raises(IdentificadorInvalido):
        BigQuerySellerAdapter(project_id="p", dataset="d d", tabela_master="m", tabela_sales="s")


# --- 3.3 query parametrizada ------------------------------------------------


def test_query_usa_placeholders_e_nao_interpola_seller() -> None:
    cliente = _ClienteFalso([_linha()])
    adapter = _adapter(cliente)
    adapter.ler_performance("10024", INICIO, FIM)

    consulta, config = cliente.query_falsa.consultas[0]
    assert "seller_sku_sales" in consulta
    assert "id_seller = @seller_id" in consulta
    assert "data BETWEEN @data_inicio AND @data_fim" in consulta
    assert "10024" not in consulta, "o seller não pode aparecer no texto SQL"

    nomes = {p.name: p for p in config.query_parameters}
    assert nomes["seller_id"].type_ == "STRING"
    assert nomes["seller_id"].value == "10024"
    assert nomes["data_inicio"].type_ == "DATE"
    assert nomes["data_fim"].type_ == "DATE"
    assert nomes["data_inicio"].value == INICIO
    assert nomes["data_fim"].value == FIM


def test_query_usa_nome_qualificado_da_tabela_de_vendas() -> None:
    cliente = _ClienteFalso([])
    _adapter(cliente).ler_performance("10024", INICIO, FIM)
    consulta, _ = cliente.query_falsa.consultas[0]
    assert "`pdia0024.netshoes_marketplace_copiloto.seller_sku_sales`" in consulta


def test_janela_invertida_e_rejeitada_antes_da_consulta() -> None:
    cliente = _ClienteFalso([])
    with pytest.raises(ValueError):
        _adapter(cliente).ler_performance("10024", FIM, INICIO)
    assert cliente.query_falsa.consultas == []


def test_seller_vazio_e_rejeitado_antes_da_consulta() -> None:
    cliente = _ClienteFalso([])
    with pytest.raises(ValueError):
        _adapter(cliente).ler_performance("", INICIO, FIM)
    assert cliente.query_falsa.consultas == []


# --- 3.4 mapeamento de seller_sku_sales ------------------------------------


def test_mapeia_linha_para_performance_sku() -> None:
    adapter = _adapter(_ClienteFalso([_linha()]))
    dados = adapter.ler_performance("10024", INICIO, FIM)
    assert len(dados) == 1
    registro = dados.registros[0]
    assert registro.sku_filho == "C79-1588-010-38"
    assert registro.receita_faturada == pytest.approx(2099.4)
    assert registro.tem_1p is False
    assert registro.data == date(2026, 11, 14)


def test_granularidade_derivada_de_sku_filho() -> None:
    adapter = _adapter(_ClienteFalso([_linha(sku_filho=None)]))
    dados = adapter.ler_performance("10024", INICIO, FIM)
    assert dados.registros[0].granularidade.value == "sku_pai"


def test_registro_de_outro_seller_e_descartado() -> None:
    cliente = _ClienteFalso([_linha(id_seller="99999"), _linha(sku_filho="F2")])
    adapter = _adapter(cliente)
    dados = adapter.ler_performance("10024", INICIO, FIM)
    assert len(dados) == 1
    assert dados.registros[0].sku_filho == "F2"
    assert adapter.inconsistencias


def test_seller_sem_registros_devolve_colecao_vazia_sem_erro() -> None:
    """Contrato da porta: seller inexistente → vazio, sem erro (design D4)."""
    dados = _adapter(_ClienteFalso([])).ler_performance("10024", INICIO, FIM)
    assert dados.registros == ()


# --- 3.5 mapeamento de seller_master ---------------------------------------


def _linha_master() -> dict[str, Any]:
    return {
        "id_seller": "10024",
        "nome_seller": "Mary Jane Calçados",
        "nota_reputacao": 4.8,
        "contato_nome": "Mariana Silva",
        "contato_telefone": "5511998877665",
        "contato_email": "mariana@maryjane.com.br",
        "rentabilidade": 0.2932,
        "taxa_conversao": 0.0184,
        "percentual_de_comissao": 0.2,
    }


def test_ler_seller_mapeia_nove_colunas() -> None:
    seller = _adapter(_ClienteFalso(master=[_linha_master()])).ler_seller("10024")
    assert seller is not None
    assert seller.nome_seller == "Mary Jane Calçados"
    assert seller.nota_reputacao == pytest.approx(4.8)
    assert seller.contato_telefone == "5511998877665"


def test_ler_seller_inexistente_devolve_none() -> None:
    assert _adapter(_ClienteFalso()).ler_seller("10024") is None


def test_ler_performance_preenche_seller() -> None:
    cliente = _ClienteFalso([_linha()], master=[_linha_master()])
    dados = _adapter(cliente).ler_performance("10024", INICIO, FIM)
    assert dados.seller is not None
    assert dados.seller.nome_seller == "Mary Jane Calçados"


# --- 3.6 falhas traduzidas em erro de domínio ------------------------------


class Forbidden(Exception):
    """Dublê de google.api_core.exceptions.Forbidden."""


class NotFound(Exception):
    """Dublê de google.api_core.exceptions.NotFound."""


@pytest.mark.parametrize(
    ("erro", "natureza"),
    [
        (Forbidden("403"), "permissão negada"),
        (NotFound("tabela"), "tabela ausente"),
        (ConnectionError("rede"), "falha de acesso à origem"),
    ],
)
def test_falha_do_sdk_vira_erro_de_dominio(erro: BaseException, natureza: str) -> None:
    adapter = _adapter(_ClienteQueFalha(erro))
    with pytest.raises(FonteDeDadosIndisponivel) as exc:
        adapter.ler_performance("10024", INICIO, FIM)
    assert exc.value.natureza == natureza
    assert "netshoes_marketplace_copiloto" in str(exc.value)


def test_erro_de_dominio_nao_vaza_detalhe_do_sdk() -> None:
    segredo = "credencial super secreta 12345"
    adapter = _adapter(_ClienteQueFalha(RuntimeError(segredo)))
    with pytest.raises(FonteDeDadosIndisponivel) as exc:
        adapter.ler_performance("10024", INICIO, FIM)
    assert segredo not in str(exc.value)
    assert exc.value.detalhe == "RuntimeError"


# --- 5.1 health ------------------------------------------------------------


def test_bigquery_disponivel_quando_query_responde() -> None:
    from kam_agent.config import Settings

    ok, motivo = bigquery_disponivel(Settings(), client=_ClienteFalso([]))
    assert ok is True
    assert motivo is None


def test_bigquery_indisponivel_devolve_motivo_sem_levantar() -> None:
    from kam_agent.config import Settings

    ok, motivo = bigquery_disponivel(Settings(), client=_ClienteQueFalha(Forbidden("403")))
    assert ok is False
    assert motivo == "permissão negada"
