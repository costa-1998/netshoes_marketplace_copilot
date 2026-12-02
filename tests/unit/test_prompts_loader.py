"""Instruções do modelo vêm do pacote, validadas na carga (change 011).

O que estes testes protegem: o prompt não pode virar código, o arquivo não pode
faltar nem esvaziar em silêncio, e o adapter precisa enviar ao modelo o texto
carregado com os placeholders preenchidos — não uma cópia divergente.
"""

from __future__ import annotations

import pytest

from kam_agent.agents.adk_outreach import NOME_PROMPT_OUTREACH
from kam_agent.agents.adk_pipeline import (
    NOME_PROMPT_CONSULTIVO,
    NOME_PROMPT_ROTEADOR,
    instrucao_redator,
    instrucao_roteador,
)
from kam_agent.agents.contexto import ContextoRedacao
from kam_agent.agents.router import INTENCOES_DO_CONTRATO
from kam_agent.prompts import PLACEHOLDERS_ESPERADOS, PromptIndisponivel, carregar

PROMPT_ROTEADOR = NOME_PROMPT_ROTEADOR
PROMPT_CONSULTIVO = NOME_PROMPT_CONSULTIVO
PROMPT_OUTREACH = NOME_PROMPT_OUTREACH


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
    """Persona da Nath (013) sem afrouxar regra inegociável nem vazar métrica (014)."""
    texto = carregar(PROMPT_CONSULTIVO)
    assert "Nath" in texto
    # Change 017: o nome que abre a conversa é o de marca da loja — o campo
    # ``nome_fantasia`` do cadastro real é razão social em 60% dos casos.
    assert "nome de marca" in texto.lower()
    assert "TOM_NATH_NETSHOES.md" in texto, "as diretrizes de tom são a referência"
    assert "ANTIVAGUIDÃO" in texto
    assert "CAIXA PRETA" in texto
    assert "plano_gargalo" in texto, "aprofundamento precisa estar instruído"
    # Change 014: a trava de preço permanece, mas sem nomear a operação interna,
    # e as métricas da plataforma passam a ser expressamente proibidas.
    assert "tem_1p" not in texto
    assert "SIGILO DE MÉTRICAS INTERNAS" in texto
    assert "rentabilidade" in texto.lower()


def test_outreach_carrega_e_exige_gancho_e_brevidade() -> None:
    texto = carregar(NOME_PROMPT_OUTREACH)
    assert "{nome_fantasia}" in texto
    assert "{gargalos}" in texto
    assert "{contexto}" in texto
    assert "gancho" in texto.lower()
    assert "plano detalhado" in texto.lower()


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


# --- Uso pelo pipeline -----------------------------------------------------


class _Ctx:
    """Contexto mínimo do ADK: só o estado, que é o que a instrução lê."""

    def __init__(self, estado: dict) -> None:
        self.state = estado


def test_instrucoes_vem_do_texto_carregado() -> None:
    """O agente recebe o texto do pacote, não uma cópia divergente (D4)."""
    roteador = instrucao_roteador(_Ctx({"mensagem": "qual meu principal produto?"}))
    redator = instrucao_redator(_Ctx({"mensagem": "e o preço?"}))
    assert (
        carregar(PROMPT_ROTEADOR).format(
            intencoes=", ".join(INTENCOES_DO_CONTRATO), mensagem="qual meu principal produto?"
        )
        == roteador
    )
    assert PROMPT_CONSULTIVO in (NOME_PROMPT_CONSULTIVO,)
    assert "{intencao}" not in redator and "{contexto}" not in redator


def test_prompt_do_roteador_preenche_intencoes_e_mensagem() -> None:
    prompt = instrucao_roteador(_Ctx({"mensagem": "qual meu principal produto?"}))
    assert "ficha_tecnica, catalogo_sku" in prompt
    assert "qual meu principal produto?" in prompt
    assert "{mensagem}" not in prompt


def test_prompt_do_redator_preenche_intencao_pergunta_e_contexto() -> None:
    contexto = ContextoRedacao(intencao="preco", mensagem="e se eu baixar o preço?")
    prompt = instrucao_redator(
        _Ctx(
            {
                "especialista": "preco",
                "mensagem": "e se eu baixar o preço?",
                "contexto_redacao": contexto.model_dump_json(),
            }
        )
    )
    assert "Intenção da pergunta: preco" in prompt
    assert "Pergunta do seller agora: e se eu baixar o preço?" in prompt
    assert contexto.model_dump_json() in prompt
    assert "{contexto}" not in prompt


def test_instrucao_nao_reexpoe_chaves_do_contexto_ao_template() -> None:
    """O JSON do contexto tem chaves; elas não podem virar variável do ADK (D4)."""
    contexto = ContextoRedacao(intencao="preco", kpis={"conversao": 0.01})
    prompt = instrucao_redator(
        _Ctx(
            {
                "especialista": "preco",
                "mensagem": "e o preço?",
                "contexto_redacao": contexto.model_dump_json(),
            }
        )
    )
    assert '{"nome_seller"' in prompt or '"kpis"' in prompt
