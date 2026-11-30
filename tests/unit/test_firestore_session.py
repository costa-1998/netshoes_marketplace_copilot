"""Adapter Firestore de sessão com cliente dublado (change 006, design D2/D3/D6)."""

from __future__ import annotations

import pytest

from kam_agent.adapters.firestore_session import (
    FirestoreSessionStore,
    firestore_disponivel,
    validar_identificador,
)
from kam_agent.domain.exceptions import IdentificadorInvalido, SessaoIndisponivel
from kam_agent.ports.session_store import SessionStorePort

SELLER = "10024"
OUTRO = "20000"


class _Snapshot:
    def __init__(self, dados: dict | None, referencia=None) -> None:
        self._dados = dados
        self.exists = dados is not None
        self.reference = referencia

    def to_dict(self) -> dict | None:
        return dict(self._dados) if self._dados is not None else None


class _Documento:
    def __init__(self, banco: dict, chave: str) -> None:
        self._banco = banco
        self._chave = chave

    def get(self) -> _Snapshot:
        return _Snapshot(self._banco.get(self._chave), referencia=self)

    def set(self, dados: dict) -> None:
        self._banco[self._chave] = dict(dados)

    def delete(self) -> None:
        self._banco.pop(self._chave, None)


class _Consulta:
    def __init__(self, banco: dict, campo: str, valor: object) -> None:
        self._banco = banco
        self._campo = campo
        self._valor = valor

    def limit(self, _n: int) -> _Consulta:
        return self

    def stream(self):
        for chave, dados in list(self._banco.items()):
            if dados.get(self._campo) == self._valor:
                yield _Snapshot(dados, referencia=_Documento(self._banco, chave))


class _Colecao:
    def __init__(self, banco: dict) -> None:
        self._banco = banco

    def document(self, chave: str) -> _Documento:
        return _Documento(self._banco, chave)

    def where(self, campo: str, _op: str, valor: object) -> _Consulta:
        return _Consulta(self._banco, campo, valor)

    def limit(self, _n: int) -> _Consulta:
        return _Consulta(self._banco, "__sempre__", None)


class _ClienteFalso:
    def __init__(self) -> None:
        self.banco: dict[str, dict] = {}

    def collection(self, _nome: str) -> _Colecao:
        return _Colecao(self.banco)


class _ClienteQueFalha:
    def collection(self, _nome: str):
        raise PermissionError("permission denied for service account")


class _Relogio:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora

    def avancar(self, segundos: float) -> None:
        self.agora += segundos


def _store(ttl: int = 60, cliente=None) -> tuple[FirestoreSessionStore, _Relogio]:
    relogio = _Relogio()
    store = FirestoreSessionStore(
        project_id="pdia0024",
        colecao="sessoes",
        ttl_segundos=ttl,
        client=cliente or _ClienteFalso(),
        relogio=relogio,
    )
    return store, relogio


# --- construção e contrato -------------------------------------------------


def test_construcao_nao_importa_sdk() -> None:
    """O módulo importa sem ``google-cloud-firestore`` instalado (import tardio)."""
    store = FirestoreSessionStore(project_id="pdia0024", client=object())
    assert store._ttl == 86400


def test_satisfaz_o_protocolo() -> None:
    store, _ = _store()
    assert isinstance(store, SessionStorePort)


@pytest.mark.parametrize("invalido", ["com espaço", "com.ponto", "back`tick", ""])
def test_colecao_invalida_e_rejeitada(invalido: str) -> None:
    with pytest.raises(IdentificadorInvalido):
        FirestoreSessionStore(project_id="p", colecao=invalido, client=object())


def test_identificador_valido_passa() -> None:
    assert validar_identificador("coleção", "sessoes_v2") == "sessoes_v2"


# --- leitura, gravação e remoção -------------------------------------------


def test_gravar_e_ler() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"passo": 1})
    assert store.ler("s1", SELLER) == {"passo": 1}


def test_sessao_inexistente_devolve_none() -> None:
    store, _ = _store()
    assert store.ler("nunca", SELLER) is None


def test_apagar_remove() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"a": 1})
    store.apagar("s1")
    assert store.ler("s1", SELLER) is None


def test_apagar_inexistente_e_idempotente() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"a": 1})
    store.apagar("nunca")
    assert store.ler("s1", SELLER) == {"a": 1}


# --- isolamento por seller (design D2) -------------------------------------


def test_sessao_de_outro_seller_nao_e_servida() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"segredo": "x"})
    assert store.ler("s1", OUTRO) is None


def test_mesma_chave_de_sessoes_diferentes_nao_colide() -> None:
    """O ``sessao_id`` é opaco: dois sellers podem usar o mesmo valor."""
    store, _ = _store()
    store.gravar("s1", SELLER, {"dono": SELLER})
    store.gravar("s1", OUTRO, {"dono": OUTRO})
    assert store.ler("s1", SELLER) == {"dono": SELLER}
    assert store.ler("s1", OUTRO) == {"dono": OUTRO}


def test_dono_da_sessao() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"a": 1})
    assert store.dono_da_sessao("s1") == SELLER


def test_dono_da_sessao_inexistente() -> None:
    store, _ = _store()
    assert store.dono_da_sessao("nunca") is None


# --- leitura-ou-criação (design D3) ----------------------------------------


def test_ler_ou_criar_cria_associada_ao_seller() -> None:
    store, _ = _store()
    estado = store.ler_ou_criar("nova", SELLER)
    assert estado == {"id_seller": SELLER}
    assert store.ler("nova", SELLER) == {"id_seller": SELLER}


def test_ler_ou_criar_reaproveita_existente() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"historico": ["a"]})
    assert store.ler_ou_criar("s1", SELLER)["historico"] == ["a"]


def test_ler_ou_criar_de_outro_seller_nao_ve_estado_alheio() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"segredo": "x"})
    estado = store.ler_ou_criar("s1", OUTRO)
    assert estado == {"id_seller": OUTRO}
    assert store.ler("s1", SELLER) == {"segredo": "x"}


# --- TTL verificado na leitura (design D6) ---------------------------------


def test_documento_vencido_e_tratado_como_ausente() -> None:
    store, relogio = _store(ttl=60)
    store.gravar("s1", SELLER, {"a": 1})
    relogio.avancar(61)
    assert store.ler("s1", SELLER) is None


def test_documento_vencido_ainda_existe_fisicamente() -> None:
    """A expiração é verificada na leitura, não só pela política do Firestore."""
    store, relogio = _store(ttl=60)
    store.gravar("s1", SELLER, {"a": 1})
    relogio.avancar(61)
    assert store.ler("s1", SELLER) is None
    assert store.client.banco  # o documento continua lá
    assert store.dono_da_sessao("s1") is None


def test_escrita_renova_prazo() -> None:
    store, relogio = _store(ttl=60)
    store.gravar("s1", SELLER, {"a": 1})
    relogio.avancar(50)
    store.gravar("s1", SELLER, {"a": 2})
    relogio.avancar(50)
    assert store.ler("s1", SELLER) == {"a": 2}


# --- falhas do SDK viram erro de domínio sem vazar detalhe -----------------


def test_falha_do_sdk_vira_erro_de_dominio() -> None:
    store = FirestoreSessionStore(
        project_id="p", colecao="sessoes", client=_ClienteQueFalha(), relogio=_Relogio()
    )
    with pytest.raises(SessaoIndisponivel) as exc:
        store.ler("s1", SELLER)
    assert exc.value.origem == "firestore"
    assert "service account" not in str(exc.value)


def test_firestore_disponivel_com_cliente_que_responde() -> None:
    class _Settings:
        gcp_project_id = "pdia0024"
        firestore_collection = "sessoes"

    ok, motivo = firestore_disponivel(_Settings(), client=_ClienteFalso())
    assert (ok, motivo) == (True, None)


def test_firestore_disponivel_com_falha_nunca_levanta() -> None:
    class _Settings:
        gcp_project_id = "pdia0024"
        firestore_collection = "sessoes"

    ok, motivo = firestore_disponivel(_Settings(), client=_ClienteQueFalha())
    assert ok is False
    assert motivo
    assert "service account" not in motivo
