"""Roteamento determinístico (task 8.2)."""

from __future__ import annotations

import pytest

from kam_agent.agents.router import ESPECIALISTA_PADRAO, rotear


@pytest.mark.parametrize(
    ("mensagem", "esperado"),
    [
        ("me ajuda com o diagnostico", "diagnostico"),
        ("meu preco esta alto", "preco"),
        ("estou com ruptura de estoque", "estoque"),
        ("muita gente abandona o checkout", "funil"),
    ],
)
def test_intencao_suportada(mensagem: str, esperado: str) -> None:
    assert rotear(mensagem) == esperado


def test_saudacao_e_conversa() -> None:
    """Saudação tem intenção própria desde a 009 — não é ``padrao``."""
    assert rotear("bom dia, tudo bem?") == "conversa"


def test_intencao_nao_reconhecida_usa_padrao() -> None:
    assert rotear("xyz") == ESPECIALISTA_PADRAO


def test_determinismo() -> None:
    mensagem = "meu preco e meu estoque"
    assert len({rotear(mensagem) for _ in range(20)}) == 1


def test_case_insensitive() -> None:
    assert rotear("DIAGNOSTICO") == rotear("diagnostico")


def test_mensagem_vazia_usa_padrao() -> None:
    assert rotear("") == ESPECIALISTA_PADRAO


# --- Change 009: catálogo e conversa -------------------------------------


@pytest.mark.parametrize(
    ("mensagem", "esperado"),
    [
        ("qual meu principal produto?", "catalogo_sku"),
        ("qual o nome do sku SKU 206-0358-026-P", "catalogo_sku"),
        ("qual produto mais vendido do meu catálogo", "catalogo_sku"),
        ("e quanto tenho em estoque dele?", "catalogo_sku"),
        ("qual o estoque do SKU C79-1588-010-38", "catalogo_sku"),
        ("meu SKU 206-0246-068-6 tem estoque 1P?", "catalogo_sku"),
        ("oi", "conversa"),
        ("obrigado!", "conversa"),
        ("o que você faz?", "conversa"),
        ("estou com ruptura de estoque", "estoque"),
        ("quais os principais gargalos?", "diagnostico"),
    ],
)
def test_intencoes_da_009(mensagem: str, esperado: str) -> None:
    assert rotear(mensagem) == esperado


def test_codigo_de_sku_numerico_dispara_catalogo() -> None:
    """``206-0246-068-6`` não tem letra; ainda assim é código de SKU."""
    assert rotear("206-0246-068-6") == "catalogo_sku"


def test_catalogo_e_conversa_nao_investigam_gargalo() -> None:
    from kam_agent.agents.router import gargalos_por_especialista

    assert gargalos_por_especialista("catalogo_sku") == ()
    assert gargalos_por_especialista("conversa") == ()
