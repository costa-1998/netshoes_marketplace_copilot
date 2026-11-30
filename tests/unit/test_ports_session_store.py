"""Contrato de ``SessionStorePort`` (change 006, design D1/D3)."""

from __future__ import annotations

from kam_agent.ports.session_store import SessionStorePort


class _StubConforme:
    def ler(self, chave_sessao: str, id_seller: str):
        return None

    def dono_da_sessao(self, chave_sessao: str):
        return None

    def ler_ou_criar(self, chave_sessao: str, id_seller: str):
        return {"id_seller": id_seller}

    def gravar(self, chave_sessao: str, id_seller: str, estado: dict) -> None:
        return None

    def apagar(self, chave_sessao: str) -> None:
        return None


class _StubIncompleto:
    def ler(self, chave_sessao: str, id_seller: str):
        return None


class _StubSemCriacao:
    """Sem ``ler_ou_criar``: o contrato novo exige o método (design D3)."""

    def ler(self, chave_sessao: str, id_seller: str):
        return None

    def gravar(self, chave_sessao: str, id_seller: str, estado: dict) -> None:
        return None

    def apagar(self, chave_sessao: str) -> None:
        return None


def test_stub_conforme_satisfaz_protocolo() -> None:
    assert isinstance(_StubConforme(), SessionStorePort)


def test_stub_incompleto_nao_satisfaz() -> None:
    assert not isinstance(_StubIncompleto(), SessionStorePort)


def test_stub_sem_leitura_ou_criacao_nao_satisfaz() -> None:
    assert not isinstance(_StubSemCriacao(), SessionStorePort)


def test_protocolo_cobre_cinco_metodos() -> None:
    for metodo in ("ler", "dono_da_sessao", "ler_ou_criar", "gravar", "apagar"):
        assert hasattr(SessionStorePort, metodo)
