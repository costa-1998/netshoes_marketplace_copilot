"""Carga das instruções de modelo a partir dos recursos do pacote (design D1–D3).

As instruções vivem em ``.txt`` ao lado deste módulo, não em constantes Python:
quem edita prompt não abre código, e o texto tem um lugar único para auditoria.

A leitura usa ``importlib.resources`` e não ``Path(__file__).parent``: a segunda
forma funciona no checkout e quebra em empacotamentos que não preservam o
sistema de arquivos (zipimport). O wheel é o artefato que roda em produção, e
é nele que a carga precisa valer.
"""

from __future__ import annotations

from collections.abc import Iterable
from importlib import resources

#: Pacote onde os ``.txt`` de instrução são distribuídos.
PACOTE_PROMPTS = "kam_agent.prompts"

#: Placeholders que cada arquivo precisa manter, porque o chamador os preenche
#: com ``str.format``. Remover um deles numa edição não pode virar ``KeyError``
#: na primeira mensagem do seller: a carga falha antes, nomeando o placeholder.
PLACEHOLDERS_ESPERADOS: dict[str, frozenset[str]] = {
    "router_instructions.txt": frozenset({"intencoes", "mensagem"}),
    "kam_consultative_instructions.txt": frozenset({"intencao", "pergunta", "contexto"}),
    # Contato proativo (change 013): abertura pelo nome fantasia, gargalos já
    # calculados e o contexto auditado do plano.
    "outreach_instructions.txt": frozenset({"nome_fantasia", "gargalos", "contexto"}),
}


class PromptIndisponivel(RuntimeError):
    """Instrução ausente, vazia ou sem um placeholder que o chamador preenche."""


def carregar(nome: str, *, esperados: Iterable[str] | None = None) -> str:
    """Devolve o texto da instrução ``nome``, validado antes de sair daqui.

    ``esperados`` sobrescreve a lista de placeholders obrigatórios; por padrão
    vem de :data:`PLACEHOLDERS_ESPERADOS`. Arquivo não declarado ali é aceito
    sem validação de placeholder, mas nunca vazio.
    """
    try:
        texto = resources.files(PACOTE_PROMPTS).joinpath(nome).read_text(encoding="utf-8")
    except (FileNotFoundError, ModuleNotFoundError, OSError) as exc:
        raise PromptIndisponivel(
            f"Instrução '{nome}' não encontrada em {PACOTE_PROMPTS}. "
            "Ela precisa estar declarada em `artifacts` no pyproject.toml."
        ) from exc

    if not texto.strip():
        raise PromptIndisponivel(
            f"Instrução '{nome}' está vazia em {PACOTE_PROMPTS}. Um prompt vazio "
            "não falha na hora: faz o modelo responder qualquer coisa."
        )

    obrigatorios = PLACEHOLDERS_ESPERADOS.get(nome, frozenset()) if esperados is None else esperados
    ausentes = sorted(p for p in obrigatorios if "{" + p + "}" not in texto)
    if ausentes:
        raise PromptIndisponivel(
            f"Instrução '{nome}' perdeu placeholder(s) obrigatório(s): {', '.join(ausentes)}."
        )

    return texto
