"""Armazenamento de sessão em processo: TTL e isolamento (change 006)."""

from __future__ import annotations

from kam_agent.adapters.memory_session_store import MemorySessionStore

SELLER = "10024"
OUTRO = "20000"


class _Relogio:
    def __init__(self) -> None:
        self.agora = 0.0

    def __call__(self) -> float:
        return self.agora

    def avancar(self, segundos: float) -> None:
        self.agora += segundos


def _store(ttl: int = 60) -> tuple[MemorySessionStore, _Relogio]:
    relogio = _Relogio()
    return MemorySessionStore(ttl_segundos=ttl, relogio=relogio), relogio


# --- contrato de leitura/gravação ------------------------------------------


def test_leitura_da_propria_sessao() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"passo": 1})
    assert store.ler("s1", SELLER) == {"passo": 1}


def test_sessao_inexistente_devolve_none() -> None:
    store, _ = _store()
    assert store.ler("nunca", SELLER) is None


def test_leitura_cruzada_nao_vaza() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"segredo": "x"})
    assert store.ler("s2", SELLER) is None


def test_expira_apos_ttl() -> None:
    store, relogio = _store(ttl=60)
    store.gravar("s1", SELLER, {"a": 1})
    relogio.avancar(60)
    assert store.ler("s1", SELLER) is None


def test_escrita_renova_prazo() -> None:
    store, relogio = _store(ttl=60)
    store.gravar("s1", SELLER, {"a": 1})
    relogio.avancar(50)
    store.gravar("s1", SELLER, {"a": 2})
    relogio.avancar(50)
    assert store.ler("s1", SELLER) == {"a": 2}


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


def test_estado_retornado_e_copia() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"a": 1})
    lido = store.ler("s1", SELLER)
    assert lido is not None
    lido["a"] = 99
    assert store.ler("s1", SELLER) == {"a": 1}


# --- isolamento por seller (design D2) -------------------------------------


def test_sessao_de_outro_seller_nao_e_servida() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"segredo": "x"})
    assert store.ler("s1", OUTRO) is None


def test_sessao_original_permanece_integra_apos_consulta_alheia() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"segredo": "x"})
    store.ler("s1", OUTRO)
    assert store.ler("s1", SELLER) == {"segredo": "x"}


# --- leitura-ou-criação (design D3) ----------------------------------------


def test_ler_ou_criar_cria_sessao_nova() -> None:
    store, _ = _store()
    estado = store.ler_ou_criar("nova", SELLER)
    assert estado["id_seller"] == SELLER
    assert store.ler("nova", SELLER) == estado


def test_ler_ou_criar_reaproveita_sessao_existente() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"historico": ["a"]})
    estado = store.ler_ou_criar("s1", SELLER)
    assert estado["historico"] == ["a"]


def test_ler_ou_criar_nao_devolve_estado_de_outro_seller() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"segredo": "x"})
    estado = store.ler_ou_criar("s1", OUTRO)
    assert estado["id_seller"] == OUTRO
    assert "segredo" not in estado
    # A sessão original não foi sobrescrita.
    assert store.ler("s1", SELLER) == {"segredo": "x"}


def test_ler_ou_criar_recria_sessao_expirada() -> None:
    store, relogio = _store(ttl=60)
    store.gravar("s1", SELLER, {"a": 1})
    relogio.avancar(61)
    estado = store.ler_ou_criar("s1", SELLER)
    assert estado == {"id_seller": SELLER}


# --- descoberta do dono (turno que traz só o identificador de sessão) ------


def test_dono_da_sessao_devolve_o_seller() -> None:
    store, _ = _store()
    store.gravar("s1", SELLER, {"a": 1})
    assert store.dono_da_sessao("s1") == SELLER


def test_dono_da_sessao_inexistente_devolve_none() -> None:
    store, _ = _store()
    assert store.dono_da_sessao("nunca") is None


def test_dono_da_sessao_expirada_devolve_none() -> None:
    store, relogio = _store(ttl=60)
    store.gravar("s1", SELLER, {"a": 1})
    relogio.avancar(61)
    assert store.dono_da_sessao("s1") is None
