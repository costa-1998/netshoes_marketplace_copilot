# Proposal: Migração da Orquestração para Google ADK

## Why

A orquestração do copiloto usa LangGraph: um `StateGraph` de cinco nós em
`agents/graph.py`, com o estado tipado em `EstadoAgente` e as arestas montadas
à mão em `construir_grafo`. O framework funciona, mas três custos aparecem
agora que o projeto vai para o ambiente oficial do Google:

1. **LangGraph não é o framework da plataforma.** O stack travado na
   constituição é Google Cloud (Vertex AI, BigQuery, Firestore, Cloud Run).
   Orquestração de agentes no Google tem primitiva oficial — `google-adk` — com
   `LlmAgent`, `FunctionTool`, `Workflow`/`Runner` e serviços de sessão. Manter
   LangGraph significa manter duas abstrações concorrentes para a mesma
   responsabilidade, e três dependências (`langgraph`, `langchain-core`,
   `langchain-google-vertexai`) das quais o código usa **uma linha**: o import
   de `END`, `START` e `StateGraph`.

2. **O grafo não é observável pela plataforma.** O `StateGraph` executado
   dentro de uma rota FastAPI não emite os eventos que o ADK emite por
   construção: cada passo vira um `Event` com autor, saída e delta de estado.
   Isso é o que permite inspecionar e depurar um turno sem instrumentar código
   próprio.

3. **O prompt já foi externalizado e o LLM já é acessado pelo SDK nativo.**
   Desde a Change 011 as instruções vivem em `.txt`, e desde a 005 o
   `VertexAIAdapter` chama `google-genai` direto, justamente porque
   `ChatVertexAI` está depreciado. Ou seja: a única coisa que ainda amarra o
   projeto ao LangChain é a camada de orquestração — e ela é substituível.

A migração tem um risco central: **os contratos externos não podem mudar.** As
rotas `POST /chat`, `GET /health` e `GET /simulador` respondem hoje com um
contrato que os testes e o simulador consomem; as portas
(`SellerDataPort`, `RendererPort`, `SessionStorePort`) isolam dados, render e
sessão; as regras determinísticas de negócio e a auditoria numérica são o que
impede o modelo de inventar número. Nada disso pode depender de qual framework
executa o fluxo.

## What Changes

1. **Dependências.** `google-adk` entra; `langgraph`, `langchain-core` e
   `langchain-google-vertexai` saem. `google-genai` continua — é o SDK que o
   ADK usa por baixo e que o adapter já consome.

2. **Orquestração em ADK.** O fluxo `validar → rotear → especialista →
   consolidar → renderizar` passa a ser um `google.adk.workflow.Workflow`:
   - `validar`, `mapear`, `consolidar` e `renderizar` como `FunctionNode`s
     (funções puras sobre o estado da sessão);
   - `rotear` e a redação como `LlmAgent`s, com as instruções carregadas de
     `src/kam_agent/prompts/*.txt` e `output_schema` para a saída estruturada;
   - o especialista como `FunctionTool` que lê via `SellerDataPort` e registra
     no estado da sessão os valores auditados e o contexto de redação;
   - roteamento condicional por intenção com `DEFAULT_ROUTE` para o caminho
     padrão.

3. **Guardrails pós-modelo no ADK.** A redação passa por
   `after_model_callback`: o texto é validado por `validar_sem_vazamento` e
   `validar_numeros_da_redacao`, e uma resposta reprovada é **substituída** pela
   resposta determinística da intenção dentro do próprio evento — o texto
   descartado não chega ao seller.

4. **Modo `LLM_BACKEND=mock` preservado.** O mock deixa de ser um adapter com
   `interpretar`/`redigir` e passa a ser um `BaseLlm` determinístico, registrado
   no `LLMRegistry` do ADK: o mesmo `Runner` e o mesmo `Workflow` rodam nos dois
   modos, sem chamada de rede no modo local.

5. **Sessão.** O `SessionStorePort` continua sendo a fonte de verdade do
   histórico de conversa (é ele que sobrevive a restart com Firestore). O ADK
   recebe um `BaseSessionService` que delega ao port, de modo que o
   `Runner` enxerga o histórico da mesma sessão que a rota já gerencia.

6. **Documentação.** `docs/ARQUITETURA_TECNICA.md` e `README.md` passam a
   descrever o fluxo ADK, sem referência a LangGraph como framework em uso.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `agent-orchestration`: a execução do fluxo passa a ser feita pelas primitivas
  do Google ADK (`Workflow`, `Runner`, `LlmAgent`, `FunctionTool`,
  `BaseSessionService`), com o mesmo estado de execução, o mesmo roteamento por
  intenção e a mesma consolidação de Top 3.
- `llm-orchestration`: interpretação e redação passam a rodar como agentes ADK,
  com as instruções externas, o validador numérico e os guardrails aplicados no
  callback pós-modelo, preservando o fallback determinístico.
- `deployment`: a imagem passa a empacotar `google-adk` no lugar do LangGraph,
  sem mudança no contrato de execução.

## Impact

- **Arquivos novos:** `src/kam_agent/agents/adk_pipeline.py` (montagem do
  `Workflow`), `src/kam_agent/agents/adk_tools.py` (tools determinísticas),
  `src/kam_agent/adapters/adk_llm.py` (mock e Vertex AI como `BaseLlm`),
  `src/kam_agent/adapters/adk_session.py` (ponte `BaseSessionService` ↔
  `SessionStorePort`), testes correspondentes.
- **Arquivos alterados:** `agents/graph.py` (deixa de usar LangGraph e passa a
  delegar ao pipeline ADK, preservando a assinatura pública `executar`),
  `pyproject.toml`, `adapters/factory.py`, `docs/ARQUITETURA_TECNICA.md`,
  `README.md`, `tests/unit/test_env_smoke.py`, `tests/unit/test_domain_isolation.py`.
- **Contratos externos inalterados:** `POST /chat`, `GET /health`,
  `GET /simulador` e o formato de `RespostaChat` não mudam.
- **Portas inalteradas:** `SellerDataPort`, `RendererPort`, `SessionStorePort`
  mantêm as assinaturas; `LLMPort` deixa de ser usada pelo fluxo e é removida
  junto com seu teste, já que a interpretação e a redação passam a ser agentes.
- **Regras de negócio inalteradas:** `domain/` não é tocado, e
  `adapters/llm_validation.py` continua sendo a fronteira numérica.
- **Risco aceito:** o `google-adk` é um pacote grande, com dependências
  próprias (`opentelemetry-sdk`, `jsonschema`, `graphviz`, `authlib`). A imagem
  cresce.

## Non-Goals

- Mudar o comportamento conversacional: as intenções, a persona, os formatos de
  resposta e o Top 3 continuam exatamente os mesmos.
- Migrar para o `Agent Development Kit` como serviço gerenciado (Agent Engine).
  O deploy continua sendo Cloud Run com FastAPI.
- Reescrever as regras determinísticas de negócio.
- Usar `sub_agents`/`transfer_to_agent` como mecanismo de roteamento. A
  intenção já é classificada de forma estruturada e o roteamento continua
  determinístico depois da classificação.
- Adotar `InMemorySessionService` em produção: a sessão continua vindo do
  `SessionStorePort`, que é o que sobrevive a restart.