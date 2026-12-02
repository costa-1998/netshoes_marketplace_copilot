"""Adapter de dados sobre BigQuery (design D2–D6 da change 004).

Lê as tabelas ``seller_master`` e ``seller_sku_sales`` do ambiente
provisionado. Duas defesas contra injeção de SQL, complementares:

1. **Valores** (seller, datas) vão sempre por ``ScalarQueryParameter`` —
   nunca interpolados no texto.
2. **Identificadores** (projeto, dataset, tabela) vêm de ``Settings`` e passam
   por allowlist de caracteres antes de compor o nome qualificado, porque o
   BigQuery não permite parametrizá-los.

O cliente é injetável, de modo que os testes unitários rodam sem GCP.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from datetime import date
from typing import Any

from kam_agent.adapters.schema_mapping import (
    COLUNAS_PERCENTUAIS,
    ESCALA_PONTOS_PARA_FRACAO,
    converter_registro,
)
from kam_agent.domain.exceptions import FonteDeDadosIndisponivel, IdentificadorInvalido
from kam_agent.domain.models import PerformanceSKU, SellerMaster
from kam_agent.ports.seller_data import DadosSeller

logger = logging.getLogger(__name__)

#: Caracteres aceitos em identificadores de origem (design D3).
PADRAO_IDENTIFICADOR = re.compile(r"^[A-Za-z0-9_-]+$")

#: Campos do master que são numéricos (os demais são texto).
_CAMPOS_NUMERICOS_MASTER = frozenset(
    {"nota_reputacao", "rentabilidade", "taxa_conversao", "percentual_de_comissao"}
)

#: Natureza da falha por tipo de exceção do SDK, para a mensagem ao cliente.
_NATUREZA_POR_TIPO: dict[str, str] = {
    "Forbidden": "permissão negada",
    "Unauthorized": "credencial inválida",
    "NotFound": "tabela ausente",
    "BadRequest": "consulta rejeitada",
    "ServiceUnavailable": "serviço indisponível",
    "InternalServerError": "falha interna do provedor",
    "DeadlineExceeded": "tempo esgotado",
}


def validar_identificador(rotulo: str, valor: str) -> str:
    """Valida um identificador de origem contra a allowlist (design D3)."""
    if not valor or not PADRAO_IDENTIFICADOR.match(valor):
        raise IdentificadorInvalido(rotulo, valor)
    return valor


def nome_qualificado(projeto: str, dataset: str, tabela: str) -> str:
    """Compõe ``projeto.dataset.tabela`` escapado, após validar cada parte."""
    validar_identificador("projeto", projeto)
    validar_identificador("dataset", dataset)
    validar_identificador("tabela", tabela)
    return f"`{projeto}.{dataset}.{tabela}`"


def _natureza_da_falha(exc: BaseException) -> str:
    """Traduz o tipo da exceção do SDK em natureza legível, sem vazar detalhe."""
    for classe in type(exc).__mro__:
        natureza = _NATUREZA_POR_TIPO.get(classe.__name__)
        if natureza is not None:
            return natureza
    return "falha de acesso à origem"


def _valor_coluna(linha: Mapping[str, Any], campo: str) -> Any:
    """Extrai um campo da linha, tolerando ``Row`` do BigQuery e dict."""
    try:
        return linha[campo]
    except (KeyError, IndexError, TypeError):
        return getattr(linha, campo, None)


class BigQuerySellerAdapter:
    """Implementação de ``SellerDataPort`` sobre as tabelas do BigQuery."""

    def __init__(
        self,
        project_id: str,
        dataset: str,
        tabela_master: str,
        tabela_sales: str,
        client: Any | None = None,
        localizacao: str | None = None,
    ) -> None:
        self.project_id = validar_identificador("projeto", project_id)
        self.dataset = validar_identificador("dataset", dataset)
        self.tabela_master = validar_identificador("tabela", tabela_master)
        self.tabela_sales = validar_identificador("tabela", tabela_sales)
        self.localizacao = localizacao
        self._client = client
        self.inconsistencias: list[str] = []

    # --- cliente -----------------------------------------------------------

    @property
    def client(self) -> Any:
        """Cliente BigQuery, construído no primeiro uso (import tardio)."""
        if self._client is None:
            from google.cloud import bigquery

            self._client = bigquery.Client(project=self.project_id, location=self.localizacao)
        return self._client

    # --- leitura -----------------------------------------------------------

    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date) -> DadosSeller:
        """Lê a janela inclusiva do seller, com seller e datas parametrizados."""
        self._validar_leitura(id_seller, data_inicio, data_fim)

        consulta = (
            f"SELECT * FROM {self._nome_sales()} "
            "WHERE id_seller = @seller_id "
            "AND data BETWEEN @data_inicio AND @data_fim "
            "ORDER BY data, sku_filho"
        )
        linhas = self._executar(consulta, id_seller, data_inicio, data_fim)

        registros: list[PerformanceSKU] = []
        for linha in linhas:
            registro = self._registro(linha, id_seller)
            if registro is not None:
                registros.append(registro)

        return DadosSeller(seller=self.ler_seller(id_seller), registros=tuple(registros))

    def ler_seller(self, id_seller: str) -> SellerMaster | None:
        """Cadastro do seller; ``None`` quando não existe (contrato da porta)."""
        if not id_seller or not str(id_seller).strip():
            raise ValueError("Leitura exige id_seller não vazio.")

        consulta = f"SELECT * FROM {self._nome_master()} WHERE id_seller = @seller_id LIMIT 1"
        linhas = self._executar(consulta, id_seller)
        if not linhas:
            return None
        return self._master(linhas[0])

    # --- internos ----------------------------------------------------------

    def _nome_sales(self) -> str:
        return nome_qualificado(self.project_id, self.dataset, self.tabela_sales)

    def _nome_master(self) -> str:
        return nome_qualificado(self.project_id, self.dataset, self.tabela_master)

    def _validar_leitura(self, id_seller: str, data_inicio: date, data_fim: date) -> None:
        if not id_seller or not str(id_seller).strip():
            raise ValueError("Leitura exige id_seller não vazio.")
        if data_inicio > data_fim:
            raise ValueError(f"Janela invertida: data_inicio {data_inicio} > data_fim {data_fim}.")

    def _executar(
        self,
        consulta: str,
        id_seller: str,
        data_inicio: date | None = None,
        data_fim: date | None = None,
    ) -> list[Any]:
        """Executa a consulta com parâmetros nomeados (design D3)."""
        from google.cloud import bigquery

        parametros: list[Any] = [
            bigquery.ScalarQueryParameter("seller_id", "STRING", str(id_seller))
        ]
        if data_inicio is not None:
            parametros.append(bigquery.ScalarQueryParameter("data_inicio", "DATE", data_inicio))
        if data_fim is not None:
            parametros.append(bigquery.ScalarQueryParameter("data_fim", "DATE", data_fim))

        config = bigquery.QueryJobConfig(query_parameters=parametros)
        try:
            resultado = self.client.query(consulta, job_config=config)
            return list(resultado.result())
        except Exception as exc:  # noqa: BLE001 - falha vira erro de domínio
            natureza = _natureza_da_falha(exc)
            logger.warning(
                "Falha ao consultar o BigQuery (origem=%s, natureza=%s): %s",
                self.dataset,
                natureza,
                exc,
            )
            raise FonteDeDadosIndisponivel(
                origem=f"{self.project_id}.{self.dataset}",
                natureza=natureza,
                detalhe=type(exc).__name__,
            ) from exc

    def _registro(self, linha: Mapping[str, Any], id_seller: str) -> PerformanceSKU | None:
        """Converte uma linha em ``PerformanceSKU``, descartando contaminação."""
        seller_da_linha = str(_valor_coluna(linha, "id_seller") or "").strip()
        if seller_da_linha != str(id_seller):
            mensagem = f"Registro de '{seller_da_linha}' descartado na leitura de '{id_seller}'."
            self.inconsistencias.append(mensagem)
            logger.warning("Contaminação multi-tenant descartada: %s", mensagem)
            return None

        colunas = {campo: _valor_coluna(linha, campo) for campo in _colunas_da_linha(linha)}
        campos = converter_registro(colunas, "bigquery")

        data_registro = _parse_data(campos.get("data"))
        if data_registro is None:
            self.inconsistencias.append(f"Data inválida para seller '{id_seller}'.")
            return None
        campos["data"] = data_registro
        campos["id_seller"] = str(id_seller)
        campos["granularidade"] = "sku_filho" if campos.get("sku_filho") else "sku_pai"
        return PerformanceSKU(**campos)

    def _master(self, linha: Mapping[str, Any]) -> SellerMaster:
        """Converte uma linha de ``seller_master_V1`` em ``SellerMaster``.

        As colunas percentuais do cadastro passam pela mesma escala dos
        registros de performance: a ``_V1`` entrega ``rentabilidade``,
        ``taxa_conversao`` e ``percentual_de_comissao`` em pontos, e o domínio
        lê fração (design D2 da 017).
        """
        campos: dict[str, Any] = {}
        for nome in SellerMaster.model_fields:
            valor = _valor_coluna(linha, nome)
            if nome in _CAMPOS_NUMERICOS_MASTER:
                if valor is None:
                    campos[nome] = None
                    continue
                numero = float(valor)
                if nome in COLUNAS_PERCENTUAIS:
                    numero *= ESCALA_PONTOS_PARA_FRACAO
                campos[nome] = numero
            else:
                texto = None if valor is None else str(valor).strip()
                campos[nome] = texto or None
        return SellerMaster(**campos)


def _parse_data(valor: Any) -> date | None:
    """Normaliza a coluna ``data`` (``date`` do BigQuery ou texto ISO)."""
    if valor is None:
        return None
    if isinstance(valor, date):
        return valor
    texto = str(valor).strip()
    if not texto:
        return None
    return date.fromisoformat(texto)


def _colunas_da_linha(linha: Mapping[str, Any]) -> list[str]:
    """Nomes de coluna disponíveis na linha (``Row`` do BigQuery ou dict)."""
    chaves = getattr(linha, "keys", None)
    if callable(chaves):
        return list(chaves())
    return [
        campo for campo in PerformanceSKU.model_fields if _valor_coluna(linha, campo) is not None
    ]


def bigquery_disponivel(
    settings: Any,
    client: Any | None = None,
) -> tuple[bool, str | None]:
    """Checagem leve do backend de dados remoto (design D6).

    Executa ``SELECT 1``, que não toca tabela alguma. Devolve ``(True, None)``
    quando a origem responde e ``(False, motivo)`` em qualquer falha — nunca
    levanta, porque o health precisa continuar respondendo.
    """
    try:
        from google.cloud import bigquery
    except ImportError:  # pragma: no cover - depende do ambiente
        return (False, "biblioteca google-cloud-bigquery ausente")

    try:
        cliente = client or bigquery.Client(
            project=settings.gcp_project_id, location=settings.bq_location
        )
        list(cliente.query("SELECT 1").result())
        return (True, None)
    except Exception as exc:  # noqa: BLE001 - health degrada, não quebra
        natureza = _natureza_da_falha(exc)
        logger.info("Health: BigQuery indisponível (%s): %s", natureza, exc)
        return (False, natureza)
