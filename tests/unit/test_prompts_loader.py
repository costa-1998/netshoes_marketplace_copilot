"""Instruções do modelo vêm do pacote, validadas na carga (change 011).

O que estes testes protegem: o prompt não pode virar código, o arquivo não pode
faltar nem esvaziar em silêncio, e o adapter precisa enviar ao modelo o texto
carregado com os placeholders preenchidos — não uma cópia divergente.
"""

from __future__ import annotations

import pytest

from kam_agent.adapters.vertex_ai_adapter import (
    INTENCOES_DO_CONTRATO,
    instrucao_interpretar,
    instrucao_redigir,
)
from kam_agent.ports.llm_port import ContextoRedacao
from kam_agent.prompts import PLACEHOLDERS_ESPERADOS, PromptIndisponivel, carregar

PROMPT_ROTEADOR = "router_instructions.txt"
PROMPT_CONSULTIVO = "kam_consultative_instructions.txt"


# --- Carga -----------------------------------------------------------------


@pytest.mark.parametrize("nome", [PROMPT_ROTEADOR, PROMPT_CONSULTIVO])
def test_carrega_prompt_do_pacote(nome: str) -> None:
    texto = carregar(nome)
    assert texto.strip()
    assert len(texto) > 200, "prompt curto demais para ser instrução real"


@pytest.mark.parametrize("nome", sorted(PLACEHOLDERS_ESPERADOS))
def test_placeholders_esperados_presentes(nome: str) -> None:
    texto = carregar(nome)
    for placeholder in PLACEHOLDERS_ESPERADOS[nome]:
        assert "{" + placeholder + "}" in texto


def test_roteador_lista_as_intencoes_do_contrato() -> None:
    """O texto enumera as intenções; quem enumera de fato é o contrato."""
    texto = carregar(PROMPT_ROTEADOR)
    assert "{intencoes}" in texto
    assert "diagnosticar_catalogo" in texto


def test_consultivo_mantem_persona_e_guardrails() -> None:
    texto = carregar(PROMPT_CONSULTIVO)
    assert "KAM Sênior" in texto
    assert "ANTIVAGUIDÃO" in texto
    assert "CAIXA PRETA" in texto
    assert "tem_1p" in texto


def test_consultivo_organizado_em_secoes() -> None:
    """Seções legíveis são o motivo de existir o `.txt` (design D3)."""
    texto = carregar(PROMPT_CONSULTIVO)
    assert texto.count("=" * 70) >= 8, "seções deveriam usar separadores visuais"


# --- Falhas nomeadas -------------------------------------------------------


def test_recurso_ausente_falha_nomeando_o_arquivo() -> None:
    with pytest.raises(PromptIndisponivel) as exc:
        carregar("instrucao_que_nao_existe.txt")
    assert "instrucao_que_nao_existe.txt" in str(exc.value)


def test_recurso_vazio_falha_nomeando_o_arquivo(tmp_path, monkeypatch) -> None:
    """Um prompt só com espaços é indistinguível de prompt ausente na prática."""
    (tmp_path / "vazio.txt").write_text("   \n\n\t\n", encoding="utf-8")

    import kam_agent.prompts.loader as loader

    monkeypatch.setattr(loader.resources, "files", lambda _pacote: tmp_path)
    with pytest.raises(PromptIndisponivel) as exc:
        carregar("vazio.txt")
    assert "vazia" in str(exc.value)


def test_placeholder_ausente_falha_nomeando_o_placeholder(tmp_path, monkeypatch) -> None:
    """Editar o texto e perder `{contexto}` não pode virar KeyError em produção."""
    (tmp_path / PROMPT_CONSULTIVO).write_text(
        "Você é o KAM. Intenção {intencao}, pergunta {pergunta}.", encoding="utf-8"
    )

    import kam_agent.prompts.loader as loader

    monkeypatch.setattr(loader.resources, "files", lambda _pacote: tmp_path)
    with pytest.raises(PromptIndisponivel) as exc:
        carregar(PROMPT_CONSULTIVO)
    assert "contexto" in str(exc.value)


def test_placeholders_explicitos_substituem_o_padrao() -> None:
    texto = carregar(PROMPT_ROTEADOR, esperados={"mensagem"})
    assert "{mensagem}" in texto


# --- Uso pelo adapter ------------------------------------------------------


def test_adapter_usa_texto_carregado() -> None:
    assert instrucao_interpretar() == carregar(PROMPT_ROTEADOR)
    assert instrucao_redigir() == carregar(PROMPT_CONSULTIVO)


def test_prompt_do_roteador_preenche_intencoes_e_mensagem() -> None:
    prompt = instrucao_interpretar().format(
        intencoes=", ".join(INTENCOES_DO_CONTRATO), mensagem="qual meu principal produto?"
    )
    assert "ficha_tecnica, catalogo_sku" in prompt
    assert "qual meu principal produto?" in prompt
    assert "{mensagem}" not in prompt


def test_prompt_do_redator_preenche_intencao_pergunta_e_contexto() -> None:
    contexto = ContextoRedacao(intencao="preco", mensagem="e se eu baixar o preço?")
    prompt = instrucao_redigir().format(
        intencao=contexto.intencao,
        pergunta=contexto.mensagem,
        contexto=contexto.model_dump_json(),
    )
    assert "Intenção da pergunta: preco" in prompt
    assert "Pergunta do seller agora: e se eu baixar o preço?" in prompt
    assert contexto.model_dump_json() in prompt
    assert "{contexto}" not in prompt
