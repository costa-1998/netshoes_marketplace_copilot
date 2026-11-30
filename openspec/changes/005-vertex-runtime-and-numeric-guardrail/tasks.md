# Tasks

## 1. Extrator numérico (design D1)

- [ ] 1.1 Estender `_PADRAO_NUMERO` em `src/kam_agent/adapters/llm_validation.py` para aceitar múltiplos grupos de milhar nos dois formatos (`142.304,12` e `142,304.12`), múltiplos grupos decimais (`0.018377065422352904`) e sufixo de expoente (`e[+-]?\d+`), preservando a ordem dos ramos (milhar antes do decimal simples) e a âncora de borda; verificar com `extrair_numeros` sobre os três formatos.
- [ ] 1.2 Confirmar que `_remover_identificadores` continua descartando SKUs ao lado de números válidos; verificar com `extrair_numeros("SKU C79-1588-010-38: R$ 1.234,56/mês") == [1234.56]`.
- [ ] 1.3 Adicionar a `tests/unit/test_llm_validacao_numerica.py` os testes de regressão: float de alta precisão como valor único, `142.304,12` e `142,304.12` ambos → `142304.12`, notação científica, SKU ao lado de valor e número inventado ao lado de SKU continuando reprovado.

## 2. Contexto de redação e conjunto auditado (design D2)

- [ ] 2.1 Limitar a precisão dos KPIs em `_contexto_redacao` (`src/kam_agent/agents/graph.py`) a 4 casas decimais para exibição, sem alterar o tipo de `ContextoRedacao.kpis`; verificar com teste que o contexto traz `0.0184` (e não `0.018377065422352904`) para a conversão real do seller 10024.
- [ ] 2.2 Acrescentar ao conjunto auditado de `_valores_auditados` o valor arredondado de cada agregado, mantendo o bruto; verificar com teste que tanto a citação do valor bruto quanto a do arredondado são aceitas por `validar_numeros_da_redacao`.
- [ ] 2.3 Criar `tests/unit/test_llm_contexto_redacao.py` cobrindo a composição "contexto produz KPI fracionário → redação repete o valor do contexto → validação aceita", para que o ponto cego entre os adapters fique coberto.

## 3. Default do modelo orquestrador (design D3)

- [ ] 3.1 Trocar `llm_model_orchestrator` de `gemini-2.5-pro` para `gemini-2.5-flash` em `src/kam_agent/config.py`, mantendo a variável `LLM_MODEL_ORCHESTRATOR` como override; verificar com teste em `tests/unit/test_config.py` cobrindo o default e a sobrescrita por ambiente.
- [ ] 3.2 Atualizar `.env.example` (`LLM_MODEL_ORCHESTRATOR=gemini-2.5-flash`) e `README.md` (a descrição do modo `vertexai` deixa de afirmar `gemini-2.5-pro`), incluindo a nota de que `models.list()` lista o catálogo e não o que o projeto tem liberado.
- [ ] 3.3 Atualizar `openspec/project.md` na seção de stack para refletir o orquestrador padrão e registrar que o tier Pro é opcional por configuração.

## 4. Fechamento e verificação de runtime

- [ ] 4.1 Rodar `ruff check .`, `ruff format --check .`, `pytest` e `openspec validate 005-vertex-runtime-and-numeric-guardrail --strict`; marcar os checkboxes `[x]`.
- [ ] 4.2 Rodar o smoke test com `DW_BACKEND=bigquery LLM_BACKEND=vertexai RENDERER_BACKEND=playwright` para o seller `10024` e conferir nos logs que a interpretação do orquestrador **e** a redação executam sem `Interpretação do LLM falhou` e sem `Redação citou números fora do auditado`.
- [ ] 4.3 Confirmar no log a ausência de `404 NOT_FOUND` para o modelo de orquestração e que a resposta devolvida não é o template determinístico (texto consultivo com saudação ao seller).