"""Diretrizes de tom da Nath e sua verificação (change 017, design D5/D6).

O guia existe como documento e os prompts o seguem. O validador cobre o que é
inequívoco — vocabulário proibido e abreviação informal — e a correspondência é
sensível a caixa de propósito: ``Pq`` e ``VC`` aparecem em nomes de produto do
catálogo real (``Camiseta Guess Triangulo Pq Preto``), e reprovar por eles
derrubaria redação correta.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from kam_agent.adapters.llm_validation import (
    TERMOS_FORA_DE_TOM,
    validar_tom_da_redacao,
)
from kam_agent.prompts.loader import carregar

RAIZ = Path(__file__).resolve().parents[2]
GUIA = RAIZ / "docs" / "TOM_NATH_NETSHOES.md"
PROMPT_CONSULTIVO = "kam_consultative_instructions.txt"
PROMPT_OUTREACH = "outreach_instructions.txt"


# --- O documento -----------------------------------------------------------


def test_guia_de_tom_existe_e_nao_esta_vazio() -> None:
    assert GUIA.exists(), "docs/TOM_NATH_NETSHOES.md é a referência das diretrizes"
    assert len(GUIA.read_text(encoding="utf-8").strip()) > 500


@pytest.mark.parametrize(
    "secao",
    (
        "Relacionamento e personalidade",
        "Gramática e estilo",
        "Vocabulário",
        "Emojis",
        "O que o tom não pode furar",
    ),
)
def test_guia_cobre_as_secoes_obrigatorias(secao: str) -> None:
    assert secao in GUIA.read_text(encoding="utf-8")


def test_guia_proibe_apelido_e_tratamento_formal() -> None:
    texto = GUIA.read_text(encoding="utf-8")
    for termo in ("amiga", "flor", "querida", "gata", "Sr.", "Sra."):
        assert termo in texto, termo


# --- Os prompts seguem o guia ---------------------------------------------


@pytest.mark.parametrize("nome", (PROMPT_CONSULTIVO, PROMPT_OUTREACH))
def test_prompt_referencia_o_guia(nome: str) -> None:
    assert "TOM_NATH_NETSHOES.md" in carregar(nome)


@pytest.mark.parametrize("nome", (PROMPT_CONSULTIVO, PROMPT_OUTREACH))
def test_prompt_lista_o_vocabulario_proibido(nome: str) -> None:
    texto = carregar(nome).lower()
    for termo in ("infelizmente", "vc", "pq", "mto", "qto", "bjo"):
        assert termo in texto, termo


def test_prompt_consultivo_preserva_os_guardrails_da_014() -> None:
    """O tom novo não pode afrouxar o sigilo de métrica nem o silêncio sobre 1P."""
    texto = carregar(PROMPT_CONSULTIVO)
    assert "SIGILO DE MÉTRICAS INTERNAS" in texto
    assert "estoque 1P" in texto
    assert "ANTIVAGUIDÃO" in texto


def test_prompt_outreach_preserva_a_apresentacao_na_primeira_linha() -> None:
    texto = " ".join(carregar(PROMPT_OUTREACH).split())
    assert "Gerente de Contas" in texto
    assert "primeira linha" in texto


# --- A verificação ---------------------------------------------------------


@pytest.mark.parametrize(
    "termo",
    ("infelizmente", "poxa", "Sr.", "Sra.", "vc", "pq", "mto", "qto", "bjo"),
)
def test_vocabulario_proibido_reprova(termo: str) -> None:
    valido, encontrados = validar_tom_da_redacao(f"Olha, {termo} o preço subiu.")
    assert not valido
    assert encontrados


def test_gerundio_de_espera_reprova() -> None:
    valido, encontrados = validar_tom_da_redacao("Vou estar verificando o estoque.")
    assert not valido
    assert "vou estar" in encontrados


def test_basta_e_pessoal_reprovam() -> None:
    assert not validar_tom_da_redacao("Basta ajustar o preço.")[0]
    assert not validar_tom_da_redacao("Pessoal, olha o estoque.")[0]


def test_texto_em_conformidade_aprova() -> None:
    texto = (
        "Oi, Ativa Esportes! Olha, o **Tênis Run Pro (117-1033-012-39)** está "
        "**8,5%** acima do preço vencedor. Ajuste para **R$ 249,90**."
    )
    assert validar_tom_da_redacao(texto) == (True, ())


def test_token_em_caixa_alta_dentro_de_nome_de_produto_nao_reprova() -> None:
    """``Pq`` e ``VC`` são nomes de produto auditados do catálogo real."""
    texto = (
        "Olha o **Camiseta Guess Triangulo Pq Preto (FBA-7419-002-42)** e o "
        "**Boné Rip Curl Wave Icon VC SB Cap Navy (FBA-3826-008-01)**."
    )
    assert validar_tom_da_redacao(texto) == (True, ())


def test_abreviacao_nao_casa_dentro_de_outra_palavra() -> None:
    """``vc`` não pode casar ``avc``; ``pq`` não pode casar ``pqs``."""
    assert validar_tom_da_redacao("O produto tem suporte para AVC.") == (True, ())


def test_verificar_e_checar_nao_reprovam() -> None:
    """Desaconselhados no guia, mas são verbos correntes: reprovar custaria caro."""
    assert validar_tom_da_redacao("Vou verificar o prazo e te respondo.") == (True, ())
    assert validar_tom_da_redacao("Deixa eu checar o estoque.") == (True, ())


def test_lista_de_termos_nao_esta_vazia_e_e_estavel() -> None:
    assert len(TERMOS_FORA_DE_TOM) >= 15
    assert "infelizmente" in TERMOS_FORA_DE_TOM
