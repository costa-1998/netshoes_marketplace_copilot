"""Porta de armazenamento de sessão conversacional (design D1/D3 da change 006).

O contrato é independente do armazenamento: memória do processo para execução
local e teste, Firestore para produção. O nome descreve o contrato, não a
implementação — por isso "store" e não "memory".
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

Estado = dict[str, Any]


@runtime_checkable
class SessionStorePort(Protocol):
    """Contrato de estado de sessão com expiração e dono.

    Uma leitura de sessão inexistente ou expirada devolve ``None`` — ausência
    explícita, distinguível de um estado vazio armazenado.

    Toda operação é escopada pelo ``id_seller``: uma sessão pertence ao seller
    que a originou, e o armazenamento recusa servi-la a outro (design D2).
    """

    def ler(self, chave_sessao: str, id_seller: str) -> Estado | None:
        """Estado da sessão, ou ``None`` se ausente, expirada ou de outro seller."""
        ...

    def dono_da_sessao(self, chave_sessao: str) -> str | None:
        """Seller que originou a sessão, ou ``None`` se ausente ou expirada.

        Existe para o turno que traz apenas o identificador de sessão: sem
        isso não há como descobrir de quem é a sessão, já que a leitura exige
        o seller. Não amplia acesso — o ``id_seller`` não é segredo e o
        chamador já o recebe no header autenticado.
        """
        ...

    def ler_ou_criar(self, chave_sessao: str, id_seller: str) -> Estado:
        """Estado existente da sessão, ou um novo associado ao seller (design D3)."""
        ...

    def gravar(self, chave_sessao: str, id_seller: str, estado: Estado) -> None:
        """Grava o estado e renova o prazo de expiração."""
        ...

    def apagar(self, chave_sessao: str) -> None:
        """Remove a sessão. Remover chave inexistente não é erro."""
        ...


__all__ = ["SessionStorePort"]
