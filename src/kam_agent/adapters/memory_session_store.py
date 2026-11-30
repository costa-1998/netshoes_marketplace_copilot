"""Armazenamento de sessão em processo, com TTL desde a última escrita (D5).

Serve execução local, teste e o modo ``MEMORY_BACKEND=memory``. Não sobrevive
a restart nem é compartilhado entre instâncias — em produção use o Firestore.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

Estado = dict[str, Any]


class MemorySessionStore:
    """Implementação de ``SessionStorePort`` com relógio injetável.

    O relógio é monotônico por padrão (design D5): mede intervalo dentro de um
    processo e é imune a ajuste de relógio. O TTL persistido entre instâncias é
    responsabilidade do adapter remoto, que usa tempo de parede.
    """

    def __init__(
        self,
        ttl_segundos: int = 86400,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_segundos
        self._relogio = relogio
        #: Chave interna = ``(chave_sessao, id_seller)``. O ``sessao_id`` é
        #: opaco e fornecido pelo cliente, então dois sellers podem usar o mesmo
        #: valor sem colidir: cada um tem a sua sessão, e a de um nunca é
        #: sobrescrita pela do outro (design D2).
        self._estados: dict[tuple[str, str], tuple[float, Estado]] = {}

    def ler(self, chave_sessao: str, id_seller: str) -> Estado | None:
        interna = (chave_sessao, id_seller)
        entrada = self._estados.get(interna)
        if entrada is None:
            return None
        gravado_em, estado = entrada
        if self._relogio() - gravado_em >= self._ttl:
            self._estados.pop(interna, None)
            return None
        return dict(estado)

    def dono_da_sessao(self, chave_sessao: str) -> str | None:
        for (chave, dono), (gravado_em, _estado) in list(self._estados.items()):
            if chave != chave_sessao:
                continue
            if self._relogio() - gravado_em >= self._ttl:
                self._estados.pop((chave, dono), None)
                continue
            return dono
        return None

    def ler_ou_criar(self, chave_sessao: str, id_seller: str) -> Estado:
        existente = self.ler(chave_sessao, id_seller)
        if existente is not None:
            return existente
        novo: Estado = {"id_seller": id_seller}
        self.gravar(chave_sessao, id_seller, novo)
        return dict(novo)

    def gravar(self, chave_sessao: str, id_seller: str, estado: Estado) -> None:
        self._estados[(chave_sessao, id_seller)] = (self._relogio(), dict(estado))

    def apagar(self, chave_sessao: str) -> None:
        for interna in [c for c in self._estados if c[0] == chave_sessao]:
            self._estados.pop(interna, None)


__all__ = ["MemorySessionStore"]
