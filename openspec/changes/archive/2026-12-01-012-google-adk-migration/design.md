# Design

## Context

Ver `proposal.md` — Why. O que condiciona o desenho, verificado no código e por
protótipo contra `google-adk` 2.15.1:

- `agents/graph.py` importa de `langgraph.graph` apenas `END`, `START` e
  `StateGraph`. Nada mais do LangChain é usado em `src/` — os imports de
  `langchain*` não aparecem em lugar nenhum do código de aplicação.
- A rota chama `executar(porta, id_seller, mensagem, correlation_id,
  data_referencia, llm, renderer, turnos)` e lê `erro`, `resposta`,
  `especialista`, `recomendacoes` e `card_png_base64` do estado devolvido.
- `SessionStorePort` guarda o histórico em `estado["turnos"]`, limitado a
  `MAX_TURNOS_MEMORIA = 6` pares, e é o que sobrevive a restart com Firestore.
- O ADK 2.15.1 tem três primitivas que interessam, todas confirmadas por
  protótipo: `Workflow` com arestas declarativas e `DEFAULT_ROUTE`;
  `FunctionNode` cujo retorno vira `Event(output=...)` e cujo `ctx.state` vira
  delta persistido; `LlmAgent` com `instruction` aceitando callable, e
  `after_model_callback` podendo **substituir** a resposta.
- `Runner.run` é síncrono e roda em thread própria; `run_async` é o caminho
  nativo. A rota FastAPI é `def` (síncrona), então o caminho síncrono serve.

## Goals / Non-Goals

**Goals**

- Trocar LangGraph por ADK sem alterar contrato externo, portas, regras de
  negócio ou auditoria.
- Manter `LLM_BACKEND=mock` sem rede, exercitando o mesmo `Runner` e o mesmo
  `Workflow` do modo real.
- Deixar a auditoria numérica e a caixa preta aplicadas sobre a saída do
  modelo, dentro do próprio pipeline.

**Non-Goals**

- Ver proposal — Non-Goals.

## Decisions

### D1 — `Workflow` declarativo, não `SequentialAgent` de sub-agentes

**Decisão.** O fluxo é um `google.adk.workflow.Workflow` com arestas explícitas:
`START → validar → rotear → mapear → especialista → consolidar → redator →
renderizar`, com roteamento por mapa (`{"catalogo_sku": especialista,
DEFAULT_ROUTE: especialista}`).

**Racional.** `SequentialAgent` encadeia agentes, não etapas heterogêneas: não
expressa "esta etapa é uma função pura" nem "o caminho depende da intenção".
O `Workflow` faz as duas coisas e ainda valida o grafo na construção — nó
inalcançável, aresta duplicada e rota ausente falham na montagem, não na
primeira mensagem.

**Ponto de atenção.** O mesmo objeto de nó não pode ser reutilizado em duas
arestas por nome distinto; um `FunctionTool` instanciado duas vezes gera
"Duplicate node names". O nó é criado uma vez e referenciado.

### D2 — Etapas puras como `FunctionNode`, não como tools

**Decisão.** `validar`, `mapear`, `consolidar` e `renderizar` são
`FunctionNode`s — funções que recebem `(ctx, node_input)` e devolvem o valor
que vira o `Event` seguinte.

**Racional.** `FunctionTool` existe para ser *escolhida pelo modelo*: carrega
declaração de função, schema de argumentos e semântica de chamada. Estas etapas
nunca são escolhidas — são o esqueleto do fluxo. Usá-las como tool promete ao
modelo uma capacidade de invocação que ele não deve ter. O especialista é
`FunctionTool` justamente porque é o único ponto em que faz sentido o modelo
poder acionar uma ferramenta determinística.

### D3 — Especialista como `FunctionTool`, com seller do estado

**Decisão.** As ferramentas determinísticas (catálogo, diagnóstico, simulação de
preço, ficha técnica) são `FunctionTool`s registradas no pipeline. Elas leem o
`id_seller` do **estado da sessão**, nunca de argumento do modelo.

**Racional.** É a mesma garantia da spec `agent-orchestration`: o modelo escolhe
a ferramenta, não o dono dos dados. No ADK o estado da sessão chega via
`ToolContext`, então a assinatura da tool não expõe `id_seller` — a restrição
fica estrutural, não apenas por disciplina.

### D4 — Instruções por callable, não por template do ADK

**Decisão.** `LlmAgent(instruction=...)` recebe uma função que lê o estado e
devolve o texto já formatado com o `str.format` do loader de prompts.

**Racional.** O ADK interpola `{variavel}` contra o estado da sessão, mas o
nosso contexto auditado é **JSON com chaves**. Um JSON `{"sku": ...}` dentro do
texto seria interpretado como variável de template e levantaria `KeyError` —
comportamento confirmado por protótipo. Passar uma função que devolve o texto
final elimina a colisão: o ADK trata o retorno como instrução pronta e não
interpola nada.

### D5 — Auditoria no `after_model_callback`

**Decisão.** A redação passa por `after_model_callback`, que roda
`validar_sem_vazamento` e `validar_numeros_da_redacao` sobre o texto. Reprovado,
o callback devolve um `LlmResponse` novo com a resposta determinística da
intenção; o evento emitido é o substituto.

**Racional.** O ADK permite substituir a resposta no callback, então o texto
reprovado nunca é emitido — nem chega ao `output_key` do agente nem ao seller.
Fazer a checagem depois do `Runner` exigiria descartar um evento já emitido, que
é o modo de falha que a Change 009 já corrigiu uma vez (resposta do turno
anterior chegando ao seller). A fronteira numérica fica no ponto mais próximo
possível da origem do texto.

### D6 — Mock como `BaseLlm`, não como adapter de porta

**Decisão.** `LLM_BACKEND=mock` é um `BaseLlm` determinístico que devolve a
interpretação do roteador e a redação por template. Ele é passado ao `LlmAgent`
como `model=`, sem registro global.

**Racional.** O mock atual implementa `LLMPort` com `interpretar`/`redigir`, um
contrato que deixa de existir quando interpretação e redação viram agentes. Como
`BaseLlm`, o mock roda no **mesmo** `Workflow` e no **mesmo** `Runner` do modo
real: os testes offline exercitam o pipeline de verdade, não um caminho
paralelo que pode divergir. É o que evita a classe de bug em que o mock e o
caminho real respondem diferente.

### D7 — Sessão: ponte para o `SessionStorePort`, não `InMemorySessionService`

**Decisão.** Um `BaseSessionService` que lê e grava no `SessionStorePort`
existente, mantendo `turnos` no formato atual.

**Racional.** O `SessionStorePort` é o que sobrevive a restart (Firestore) e o
que isola a sessão por seller. `InMemorySessionService` perderia o histórico a
cada instância e não respeitaria o escopo por seller — trocaria uma garantia de
produção por conveniência de framework. A ponte mantém a garantia e ainda
deixa o `Runner` enxergar o histórico como eventos.

**Trade-off.** A ponte converte `turnos` em eventos de sessão a cada execução.
É trabalho O(6) por turno, irrelevante na prática, e mantém o formato de
armazenamento que o Firestore já usa.

### D8 — `executar` preservada como fachada

**Decisão.** `agents/graph.py` mantém `executar(...)` com a mesma assinatura e o
mesmo dicionário de retorno, agora delegando ao pipeline ADK.

**Racional.** A rota, os testes de integração e os testes de unidade chamam
`executar`. Reescrever a chamada em todos eles transformaria uma migração de
framework em uma refatoração de contrato interno, aumentando a superfície de
erro sem ganho. A fachada também deixa explícito o que o pipeline devolve.

### D9 — Remover `LLMPort` e seu teste

**Decisão.** `ports/llm_port.py` sai, junto com `tests/unit/test_ports_llm.py`;
os DTOs que continuam úteis (`ContextoRedacao`, `TurnoConversa`,
`SkuNoContexto`, `RedacaoResposta`, `InterpretacaoMensagem`) migram para um
módulo de contexto em `agents/`.

**Racional.** `LLMPort` existe para abstrair "interpretar/redigir". Com agentes
ADK, essa abstração é o `BaseLlm` — manter as duas seria manter um contrato sem
implementação. Os DTOs, porém, não são do LangGraph nem do ADK: são o formato do
contexto auditado, e continuam valendo.

## Risks / Trade-offs

- **`google-adk` traz dependências grandes** (`opentelemetry-sdk`,
  `jsonschema`, `graphviz`, `authlib`, `watchdog`). A imagem cresce e o
  `pip install` fica mais lento. Mitigado: são dependências do framework
  oficial, e o Dockerfile já instala Chromium.
- **Superfície de API nova.** `Workflow`, `FunctionNode` e os callbacks são
  recentes e podem mudar entre versões menores. Mitigado pelo pin de faixa
  (`>=2.15,<3`) e pelos testes de pipeline, que falham alto se a semântica
  mudar.
- **Comportamento de estado implícito.** `FunctionNode` persiste o que a função
  escreveu em `ctx.state`; um nó que esquece de gravar não falha, só não
  propaga. Mitigado por teste de pipeline que afirma os campos do estado final.
- **Diferença sutil de mensagem.** O ADK acrescenta ao system instruction uma
  linha própria ("You are an agent..."). É instrução do framework, não do
  projeto; o texto do projeto continua vindo dos `.txt`. Aceito e documentado.

## Migration Plan

1. Dependências: entra `google-adk`, saem `langgraph`, `langchain-core`,
   `langchain-google-vertexai`.
2. Pipeline ADK e tools determinísticas, mantendo `executar` como fachada.
3. Mock como `BaseLlm`; bridge de sessão; callback de auditoria.
4. Testes: os de grafo passam a exercitar o pipeline; os de porta de LLM saem.
5. Documentação e validação real com BigQuery + Vertex AI + Playwright.

Rollback: o histórico está no git e a change anterior (`011`) é o estado
imediatamente anterior. Reverter é `git revert` do commit da migração.

## Open Questions

Nenhuma. As três incertezas de API (instrução com chaves, curto-circuito do
callback, propagação de exceção) foram resolvidas por protótipo contra a versão
instalada antes de fechar este desenho.