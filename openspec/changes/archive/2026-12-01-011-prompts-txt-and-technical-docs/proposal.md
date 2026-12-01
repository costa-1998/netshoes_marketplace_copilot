# Proposal: Prompts em Arquivos e Documentação Técnica

## Why

As duas system instructions do agente — a de classificação de intenção e a de
redação consultiva — vivem como constantes Python dentro de
`adapters/vertex_ai_adapter.py`. A de redação tem cerca de 60 linhas de
português corrido com persona, regra antivaguidão, lentes comerciais e formato
por intenção. Quem precisa revisar a voz do agente abre um arquivo de código
para editar texto, e qualquer ajuste de uma vírgula aparece no diff misturado
com lógica de adapter.

Ao mesmo tempo, o projeto acumulou dez changes sem documentação técnica
consolidada. O conhecimento está distribuído em `openspec/specs/` (o *que* deve
acontecer) e nos design.md arquivados (o *porquê* de cada decisão), mas não há
um documento que responda "como o sistema é hoje": fluxo end-to-end, portas,
adaptadores, modelo de dados, contratos HTTP, configuração e deploy. Quem chega
agora precisa ler dez changes para reconstruir o mapa.

## What Changes

1. **Prompts em `.txt`.** `src/kam_agent/prompts/` recebe
   `router_instructions.txt` e `kam_consultative_instructions.txt`, com o
   conteúdo exato hoje inline. Um loader com `importlib.resources` os carrega,
   valida que não estão vazios e mantém os placeholders dinâmicos
   (`{intencoes}`, `{mensagem}`, `{intencao}`, `{pergunta}`, `{contexto}`).
2. **Empacotamento declarado.** `src/kam_agent/prompts/*.txt` entra nos
   `artifacts` do `pyproject.toml`, com teste que constrói o wheel sob um VCS
   que ignora `*.txt` — o mesmo cenário que provou a garantia dos templates.
3. **Documentação técnica.** `docs/ARQUITETURA_TECNICA.md` cobre visão geral,
   fluxo end-to-end, catálogo de portas e adaptadores, modelo de dados e regras
   determinísticas, engenharia de prompts e guardrails, contratos HTTP e
   configuração/testes/deploy.
4. **README com índice.** Aponta para os prompts e para a documentação técnica.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `llm-orchestration`: as instruções do modelo passam a ser carregadas de
  arquivos declarados no pacote, com garantia de presença no wheel e falha
  explícita quando ausentes ou vazias.
- `deployment`: os artefatos de prompt passam a estar declarados no pacote,
  como já ocorre com os templates de card.

## Impact

- **Arquivos novos:** `src/kam_agent/prompts/{loader.py,router_instructions.txt,kam_consultative_instructions.txt}`,
  `docs/ARQUITETURA_TECNICA.md`, `tests/unit/test_prompts_loader.py`.
- **Arquivos alterados:** `adapters/vertex_ai_adapter.py` (remove as constantes,
  usa o loader), `pyproject.toml` (`artifacts`), `tests/unit/test_packaging.py`,
  `README.md`.
- **Sem mudança de comportamento:** o texto das instruções é preservado
  literalmente; os placeholders continuam os mesmos.
- **Sem dependência nova.**

## Non-Goals

- Reescrever ou melhorar o conteúdo dos prompts. O objetivo é extrair, não
  editar — qualquer mudança de texto seria outra change.
- Documentar decisões históricas change a change. A documentação descreve o
  estado atual; o histórico continua nos design.md arquivados.
- Traduzir os prompts para outro idioma.
- Gerar documentação automática a partir do código.