# Tasks

## 1. Extração dos prompts para `.txt` (design D1/D2/D3)

- [x] 1.1 Criar `src/kam_agent/prompts/__init__.py` e `router_instructions.txt` com o texto exato de `_INSTRUCAO_INTERPRETAR`, mantendo `{intencoes}` e `{mensagem}`.
- [x] 1.2 Criar `kam_consultative_instructions.txt` com o texto exato de `_INSTRUCAO_REDIGIR`, mantendo `{intencao}`, `{pergunta}` e `{contexto}`, e organizando as seções com separadores visuais.
- [x] 1.3 Implementar `src/kam_agent/prompts/loader.py` com `carregar(nome)`, `PromptIndisponivel`, validação de conteúdo não-vazio e de placeholders esperados.
- [x] 1.4 Substituir as constantes em `vertex_ai_adapter.py` pelo loader, sem alterar o texto nem o preenchimento dos placeholders.

## 2. Empacotamento (design D4)

- [x] 2.1 Declarar `src/kam_agent/prompts/*.txt` em `artifacts` no `pyproject.toml`, junto com os templates.
- [x] 2.2 Adicionar em `tests/unit/test_packaging.py` caso que constrói o wheel e afirma a presença dos dois `.txt`.
- [x] 2.3 Adicionar caso que reproduz exclusão por VCS com `*.txt` e prova que a declaração sustenta a presença.

## 3. Testes do loader

- [x] 3.1 Criar `tests/unit/test_prompts_loader.py`: carrega os dois arquivos, confere placeholders e conteúdo não-vazio.
- [x] 3.2 Cobrir falha para recurso inexistente, recurso vazio e placeholder ausente.
- [x] 3.3 Verificar que o adapter usa o texto carregado (o prompt enviado contém a persona e o contexto preenchido).

## 4. Documentação técnica (design D5)

- [x] 4.1 Inspecionar `src/kam_agent/`, `deploy/`, `openspec/specs/` e `pyproject.toml` e levantar nomes reais de classes, portas, adaptadores, rotas e variáveis.
- [x] 4.2 Escrever `docs/ARQUITETURA_TECNICA.md` com as sete seções: visão geral e princípios; fluxo end-to-end; portas e adaptadores; modelo de dados e regras determinísticas; prompts e guardrails; contratos HTTP; configuração, testes e implantação.
- [x] 4.3 Atualizar `README.md` com índice apontando para `docs/ARQUITETURA_TECNICA.md` e `src/kam_agent/prompts/*.txt`.

## 5. Fechamento

- [x] 5.1 Rodar `ruff check .`, `ruff format --check .`, `pytest` e `openspec validate 011-prompts-txt-and-technical-docs --strict`.
- [x] 5.2 Arquivar a change, validar `openspec validate --all --strict`, commitar e enviar para `origin/feat/011-prompts-txt-and-technical-docs`.