# Tasks

## 1. Dependências (design D9, spec deployment)

- [x] 1.1 Em `pyproject.toml`, adicionar `google-adk>=2.15,<3` e remover `langgraph`, `langchain-core` e `langchain-google-vertexai`.
- [x] 1.2 Confirmar que `src/`, `tests/` e `scripts/` não importam `langgraph` nem `langchain*`.
- [x] 1.3 Atualizar `tests/unit/test_env_smoke.py` para importar `google.adk` no lugar de `langgraph`.
- [x] 1.4 Atualizar `PROIBIDOS` em `tests/unit/test_domain_isolation.py` para incluir `google.adk` e remover `langgraph`.

## 2. Contexto e ferramentas determinísticas (design D3)

- [x] 2.1 Mover `ContextoRedacao`, `SkuNoContexto`, `TurnoConversa`, `RedacaoResposta` e `InterpretacaoMensagem` de `ports/llm_port.py` para `agents/contexto.py`, sem alterar os modelos.
- [x] 2.2 Criar `agents/adk_tools.py` com as tools determinísticas que recebem `ToolContext`, leem o seller do estado e devolvem o resultado do diagnóstico.
- [x] 2.3 As tools SHALL gravar no estado da sessão os valores auditados, o contexto de redação e a resposta determinística da intenção.
- [x] 2.4 Remover `ports/llm_port.py` e `tests/unit/test_ports_llm.py`.

## 3. Modelos do framework (design D6)

- [x] 3.1 Criar `adapters/adk_llm.py` com `MockKamLlm(BaseLlm)` determinístico: interpretação por `rotear()` e redação por `_redigir_por_template`.
- [x] 3.2 Criar `VertexKamLlm(BaseLlm)` que delega ao cliente `google-genai` com o mesmo `response_schema` e `temperature=0.0` de hoje.
- [x] 3.3 Preservar `vertex_ai_disponivel()` e o contrato de `/health`.
- [x] 3.4 Atualizar `adapters/factory.py` para devolver o modelo do framework em vez de `LLMPort`.

## 4. Sessão (design D7)

- [x] 4.1 Criar `adapters/adk_session.py` com um `BaseSessionService` que lê e grava no `SessionStorePort`.
- [x] 4.2 Converter `turnos` no formato atual para eventos de sessão e de volta, respeitando `MAX_TURNOS_MEMORIA`.
- [x] 4.3 Manter o escopo por seller: sessão de outro seller não é servida.

## 5. Pipeline ADK (design D1/D2/D4/D5/D8)

- [x] 5.1 Criar `agents/adk_pipeline.py` montando o `Workflow` com `validar → rotear → mapear → especialista → consolidar → redator → renderizar`.
- [x] 5.2 `validar`, `mapear`, `consolidar` e `renderizar` como `FunctionNode`.
- [x] 5.3 `rotear` e `redator` como `LlmAgent`, com `instruction` por callable e `output_schema` no roteador.
- [x] 5.4 Roteamento por intenção com `DEFAULT_ROUTE` para o caminho padrão.
- [x] 5.5 `after_model_callback` aplicando `validar_sem_vazamento` e `validar_numeros_da_redacao`, substituindo a resposta reprovada pela determinística.
- [x] 5.6 `agents/graph.py` mantém `executar(...)` com a mesma assinatura e o mesmo dicionário de retorno, delegando ao pipeline.

## 6. Testes

- [x] 6.1 Criar `tests/unit/test_adk_pipeline.py`: pipeline executa as etapas, estado final tem resposta, especialista, recomendações e erro.
- [x] 6.2 Criar `tests/unit/test_adk_guardrails.py`: texto com número inventado e com termo interno é substituído antes de compor a resposta.
- [x] 6.3 Criar `tests/unit/test_adk_tools.py`: tools leem o seller do estado e não aceitam seller como argumento.
- [x] 6.4 Criar `tests/unit/test_adk_session.py`: histórico da sessão atravessa turnos e o isolamento por seller é respeitado.
- [x] 6.5 Adaptar os testes de grafo existentes ao pipeline ADK, preservando as asserções de comportamento.
- [x] 6.6 Criar teste que afirma a ausência de `langgraph`/`langchain` nas dependências e no código.

## 7. Documentação

- [x] 7.1 Atualizar `docs/ARQUITETURA_TECNICA.md` para descrever o fluxo ADK, as tools, a sessão e os callbacks.
- [x] 7.2 Atualizar `README.md` (diagrama de arquitetura, dependências, tabela de backends).

## 8. Fechamento

- [x] 8.1 Rodar `ruff check .`, `ruff format --check .`, `pytest` e `openspec validate 012-google-adk-migration --strict`.
- [x] 8.2 Teste real com BigQuery + ADK/Vertex AI + Playwright no projeto `pdia0024`.
- [x] 8.3 Arquivar a change, validar `openspec validate --all --strict`, commitar e enviar para `origin/feat/012-google-adk-migration`.