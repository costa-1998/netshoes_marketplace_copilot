"""Armazenamento de sessão em Firestore (design D2/D3/D6 da change 006).

Sobrevive a restart e é compartilhado entre instâncias do Cloud Run — que é o
motivo de existir: com ``MemorySessionStore`` o turno 2 pode cair numa
instância que nunca viu o turno 1.

O SDK é importado tardiamente: o módulo importa sem a dependência instalada e
sem credencial, e o cliente pode ser injetado em teste.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from typing import Any

from kam_agent.domain.exceptions import IdentificadorInvalido, SessaoIndisponivel

logger = logging.getLogger(__name__)

Estado = dict[str, Any]

#: Allowlist do nome da coleção: ele compõe um caminho de documento.
PADRAO_IDENTIFICADOR = re.compile(r"^[A-Za-z0-9_-]+$")

#: Natureza legível por tipo de falha do SDK, no mesmo padrão do BigQuery.
_NATUREZA_POR_TIPO: dict[str, str] = {
    "Forbidden": "permissão negada",
    "Unauthorized": "credencial inválida",
    "PermissionDenied": "permissão negada",
    "Unauthenticated": "credencial inválida",
    "NotFound": "coleção ausente",
    "ServiceUnavailable": "serviço indisponível",
    "DeadlineExceeded": "tempo esgotado",
    "InternalServerError": "falha interna do provedor",
}

ORIGEM = "firestore"


def validar_identificador(rotulo: str, valor: str) -> str:
    """Allowlist antes de compor qualquer caminho de documento."""
    if not valor or not PADRAO_IDENTIFICADOR.fullmatch(valor):
        raise IdentificadorInvalido(rotulo, valor)
    return valor


def _natureza(exc: BaseException) -> str:
    return _NATUREZA_POR_TIPO.get(type(exc).__name__, "falha ao acessar o armazenamento")


class FirestoreSessionStore:
    """Implementação de ``SessionStorePort`` sobre Firestore.

    A chave do documento é ``{colecao}/{id_seller}__{chave_sessao}``: compor
    pelo seller garante que a sessão de um nunca sobrescreva a de outro, já que
    o ``sessao_id`` é opaco e pode ser igual entre sellers (design D2). O campo
    ``seller_id`` é gravado e conferido na leitura como segunda barreira.
    """

    def __init__(
        self,
        project_id: str,
        colecao: str = "sessoes",
        ttl_segundos: int = 86400,
        client: Any | None = None,
        relogio: Callable[[], float] = time.time,
    ) -> None:
        self._project_id = project_id
        self._colecao = validar_identificador("coleção", colecao)
        self._ttl = ttl_segundos
        self._client = client
        self._relogio = relogio

    @property
    def client(self) -> Any:
        """Cliente Firestore, criado no primeiro uso (import tardio)."""
        if self._client is None:
            from google.cloud import firestore

            self._client = firestore.Client(project=self._project_id)
        return self._client

    def _documento(self, chave_sessao: str, id_seller: str) -> Any:
        return self.client.collection(self._colecao).document(f"{id_seller}__{chave_sessao}")

    def _vivo(self, dados: dict[str, Any] | None) -> bool:
        if not dados:
            return False
        expira_em = dados.get("expira_em")
        if expira_em is None:
            return False
        return float(expira_em) > self._relogio()

    def _ler(self, chave_sessao: str, id_seller: str) -> Estado | None:
        try:
            snapshot = self._documento(chave_sessao, id_seller).get()
        except Exception as exc:  # noqa: BLE001 - qualquer falha vira erro de domínio
            raise SessaoIndisponivel(ORIGEM, _natureza(exc), type(exc).__name__) from exc

        dados = snapshot.to_dict() if snapshot.exists else None
        if not self._vivo(dados):
            return None
        if dados is None or dados.get("seller_id") != id_seller:
            return None
        estado = dados.get("estado")
        return dict(estado) if isinstance(estado, dict) else None

    def ler(self, chave_sessao: str, id_seller: str) -> Estado | None:
        return self._ler(chave_sessao, id_seller)

    def dono_da_sessao(self, chave_sessao: str) -> str | None:
        """Descobre o seller dono da sessão.

        O documento tem o seller na chave, então não há busca por campo: a
        consulta é restrita à coleção e devolve no máximo um documento por
        seller com aquela chave.
        """
        try:
            consulta = (
                self.client.collection(self._colecao)
                .where("chave_sessao", "==", chave_sessao)
                .limit(1)
                .stream()
            )
            for documento in consulta:
                dados = documento.to_dict() or {}
                if self._vivo(dados):
                    return dados.get("seller_id")
        except Exception as exc:  # noqa: BLE001 - qualquer falha vira erro de domínio
            raise SessaoIndisponivel(ORIGEM, _natureza(exc), type(exc).__name__) from exc
        return None

    def ler_ou_criar(self, chave_sessao: str, id_seller: str) -> Estado:
        existente = self._ler(chave_sessao, id_seller)
        if existente is not None:
            return existente
        novo: Estado = {"id_seller": id_seller}
        self.gravar(chave_sessao, id_seller, novo)
        return dict(novo)

    def gravar(self, chave_sessao: str, id_seller: str, estado: Estado) -> None:
        documento = {
            "chave_sessao": chave_sessao,
            "seller_id": id_seller,
            "estado": dict(estado),
            "expira_em": self._relogio() + self._ttl,
        }
        try:
            self._documento(chave_sessao, id_seller).set(documento)
        except Exception as exc:  # noqa: BLE001 - qualquer falha vira erro de domínio
            raise SessaoIndisponivel(ORIGEM, _natureza(exc), type(exc).__name__) from exc

    def apagar(self, chave_sessao: str) -> None:
        """Remove as sessões daquela chave, de qualquer seller.

        A chave do documento inclui o seller, então não há como apagar uma
        chave sem conhecer o dono; a consulta resolve os documentos e os
        remove um a um.
        """
        try:
            documentos = list(
                self.client.collection(self._colecao)
                .where("chave_sessao", "==", chave_sessao)
                .stream()
            )
            for documento in documentos:
                documento.reference.delete()
        except Exception as exc:  # noqa: BLE001 - qualquer falha vira erro de domínio
            raise SessaoIndisponivel(ORIGEM, _natureza(exc), type(exc).__name__) from exc


def firestore_disponivel(settings: Any, client: Any | None = None) -> tuple[bool, str | None]:
    """``(True, None)`` quando o Firestore responde; nunca levanta.

    Usado pelo ``/health`` para nomear a indisponibilidade (design D8). A
    verificação é uma leitura trivial da coleção, não uma operação de negócio.
    """
    try:
        if client is None:
            from google.cloud import firestore

            client = firestore.Client(project=settings.gcp_project_id)
        colecao = validar_identificador("coleção", settings.firestore_collection)
        next(iter(client.collection(colecao).limit(1).stream()), None)
        return True, None
    except ImportError:
        return False, "biblioteca google-cloud-firestore ausente"
    except IdentificadorInvalido as exc:
        return False, str(exc)
    except Exception as exc:  # noqa: BLE001 - qualquer falha significa indisponível
        return False, _natureza(exc)


__all__ = [
    "FirestoreSessionStore",
    "firestore_disponivel",
    "validar_identificador",
]
