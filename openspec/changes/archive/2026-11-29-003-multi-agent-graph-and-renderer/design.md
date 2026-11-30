# Design

## Context

Ver `proposal.md` — Why. Restrições concretas levantadas na inspeção do código da 002, que moldam as decisões abaixo.

**Estado do grafo.** `construir_grafo` monta `validar → rotear → especialista → consolidar`. `no_rotear` chama `rotear(mensagem)` (palavra-chave, determinístico). `no_especialista` lê a janela, consolida com `consolidar_janela`, diagnostica com `diagnosticar_catalogo` e converte cada diagnóstico em `Recomendacao` via `_recomendar_do_diagnostico`. `no_consolidar` aplica `consolidar_top3` e monta a resposta por template. Nenhum nó chama rede.

**Estado do estado.** `EstadoAgente` é `TypedDict` com `id_seller`, `mensagem`, `correlation_id` obrigatórios e `registros`, `diagnosticos`, `recomendacoes`, `guardrails`, `resposta`, `erro` opcionais.

**Estado da API.** `RespostaChat` tem `resposta`, `correlation_id`, `id_seller`, `especialista`, `total_recomendacoes`. `create_app` faz `dependency_overrides[obter_settings]`, então a configuração da instância é a fonte de verdade. `health` nomeia dependência indisponível quando o adapter é o stub de BigQuery.

**Estado da configuração.** `Settings` valida `dw_backend` e `memory_backend` por `Literal`. `.env.example` já declara `LLM_PROVIDER=vertexai`, `LLM_MODEL_ORCHESTRATOR=gemini-2.5-pro` e `LLM_MODEL_SPECIALISTS=gemini-2.5-flash`, mas nada consome esses valores.

**Dependências instaladas.** `langchain-google-vertexai`, `google-genai`, `jinja2` e `playwright` estão no ambiente. O binário do Chromium **não** é instalado por `pip install -e .` — só por `playwright install chromium`. O CI atual roda apenas `pytest`.

**Isolamento.** `tests/unit/test_domain_isolation.py` proíbe `fastapi`, `langgraph`, `google.cloud` e `pydantic_settings` dentro de `domain/`. Os módulos novos desta change vivem em `ports/` e `adapters/`, fora dessa restrição.

## Goals / Non-Goals

**Goals:**

- Tornar a fronteira "LLM redige, motor calcula" verificável por teste, não por convenção.
- Manter o caminho determinístico completo como fallback: com `LLM_BACKEND=mock` a aplicação se comporta como na 002.
- Manter o CI verde sem credencial GCP e sem Chromium.
- Adicionar o card sem quebrar nenhum contrato da 001/002.

**Non-Goals:**

- Prompt engineering fino, avaliação de qualidade de texto, ou escolha de modelo por custo. O modelo é configuração.
- Renderização assíncrona, fila ou cache de PNG. O card é gerado no caminho da requisição quando habilitado.
- Persistir cards ou servir imagens por URL.
- Alterar `domain/`. Os motores permanecem intocados.

## Decisions

### D1. A fronteira do LLM é de dados, não de instrução de prompt

O modelo recebe um objeto Pydantic imutável com o resultado auditado e devolve outro objeto Pydantic: `InterpretacaoMensagem` (intenção, ferramenta, justificativa curta) e `RedacaoResposta` (texto). O texto é validado contra uma regra que confere se **todo número citado** existe no conjunto de valores auditados; um número inventado reprova a redação e o fluxo cai para o template determinístico.

**Alternativa rejeitada:** confiar em instrução de prompt ("não invente números"). Instrução é pedido, não garantia; o teste não teria como provar.

**Consequência:** o validador numérico precisa extrair números do texto em português (formatos `R$ 1.234,56` e `1234.56`). É heurística e pode ter falso positivo em texto legítimo; por isso a falha degrada para o template, nunca para erro.

### D2. Dois pontos de injeção, um contrato

`LLMPort` expõe `interpretar(mensagem) -> InterpretacaoMensagem` e `redigir(contexto) -> RedacaoResposta`. `MockLLMAdapter` devolve interpretação por palavra-chave (reusa `rotear`) e redação por template — comportamento idêntico ao da 002. `VertexAIAdapter` usa `gemini-2.5-pro` para interpretar e `gemini-2.5-flash` para redigir, com `with_structured_output`.

**Alternativa rejeitada:** um método único `responder(mensagem) -> str`. Colapsaria interpretação e redação, e o fallback por etapa deixaria de ser possível.

### D3. Fallback por etapa, não por execução inteira

Se `interpretar` falha, só a seleção de especialista cai para `rotear`. Se `redigir` falha, só a redação cai para o template. O diagnóstico e o Top 3 nunca são refeitos por causa de falha de LLM — eles já aconteceram antes.

**Alternativa rejeitada:** try/except envolvendo o grafo inteiro. Perderia o trabalho determinístico já feito e mascararia a origem da falha.

### D4. O card é gerado depois da consolidação, a partir do estado

Um nó `renderizar` é adicionado entre `consolidar` e `END`. Ele lê `recomendacoes`, `diagnosticos` e o `SellerMaster` do seller, e devolve `card_png_base64`. Se `RENDERER_BACKEND=mock`, o nó devolve `None` sem tocar em Chromium.

**Alternativa rejeitada:** gerar o card na rota. Colocaria lógica de apresentação fora do grafo e duplicaria a leitura do seller.

### D5. Template único, dados preparados no adapter

`templates/recommendation_card.html` recebe um `CardViewModel` já achatado (strings formatadas, cores por severidade) montado em `card_renderer.py`. O template não faz cálculo nem condicional de negócio — só itera e formata o que recebe.

**Alternativa rejeitada:** Jinja2 calculando somas e percentuais. Espalharia regra de apresentação no template e dificultaria testar o HTML sem renderizar.

### D6. Playwright com largura fixa de 600px e teste auto-pulável

O PNG é gerado com viewport de 600px de largura e `device_scale_factor=2` para nitidez em tela móvel. O teste de PNG real é marcado com `skipif` quando `playwright` não consegue lançar o Chromium. O teste de HTML (Jinja2 puro) roda sempre.

**Alternativa rejeitada:** adicionar `playwright install chromium` ao CI. Aumentaria o tempo do job e a fragilidade por um teste que já tem cobertura equivalente no HTML; a verificação do PNG real fica local e auto-pulável.

### D7. `card_png_base64` é campo opcional e aditivo

`RespostaChat` ganha `card_png_base64: str | None = None`. Nenhum campo existente muda de tipo ou obrigatoriedade. Os testes da 001/002 que leem a resposta continuam válidos porque `None` serializa como `null` e não quebra asserções sobre campos presentes.

**Alternativa rejeitada:** endpoint separado `POST /chat/card`. Exigiria o cliente fazer duas chamadas e reenviar a mensagem; o card é derivado da mesma execução.

### D8. `LLM_BACKEND` e `RENDERER_BACKEND` validados por `Literal`

Ambos entram em `Settings` como `Literal["mock", "vertexai"]` e `Literal["mock", "playwright"]`, com default `mock`. A factory ganha `build_llm_port` e `build_renderer_port`. `health` passa a reportar os quatro backends e nomeia indisponibilidade quando o backend remoto não pode ser inicializado.

**Alternativa rejeitada:** detectar credencial e escolher automaticamente. Configuração implícita é difícil de auditar e faz o comportamento mudar entre máquinas.

### D9. O LLM não recebe `id_seller` nem o CSV bruto

O contexto passado a `redigir` contém apenas o que a resposta precisa: nome do seller, KPIs agregados e os três diagnósticos. Registros diários brutos e `id_seller` ficam fora — reduz superfície de vazamento e de alucinação.

**Alternativa rejeitada:** passar a janela inteira para o modelo "ter mais contexto". Aumentaria custo, latência e risco sem melhorar a redação, já que os números já estão nos diagnósticos.

### D10. Intenção `preco` aciona o simulador; as demais usam o diagnóstico

`diagnosticar_catalogo` é o fluxo geral e roda sempre. Quando a intenção roteada é `preco`, o subagente aciona também `simular_preco_sku` para o SKU mencionado na mensagem — ou, quando nenhum SKU é mencionado, o SKU de maior impacto de preço do catálogo (`PRECO_ACIMA_CONCORRENTE` com maior `impacto_mensal_estimado`). O resultado da simulação entra no contexto da redação, de modo que a resposta de preço possa dizer "não desça abaixo de R$ X" com o preço-piso auditado.

**Alternativa rejeitada:** acionar o simulador para todo SKU do catálogo. Multiplicaria a leitura por SKU sem que o seller tenha perguntado sobre um item específico.

**Extração do SKU da mensagem:** heurística determinística — o primeiro token que casa com um `sku_filho` ou `sku_pai` presente no catálogo consolidado. Sem match, cai para o maior impacto de preço. A heurística é testada; o LLM não escolhe o SKU (só a intenção), para não reintroduzir a fonte de número no modelo.

### D11. Implementação: desvios registrados durante a execução

Três decisões tomadas na implementação, com o motivo:

- **Structured Output via `google-genai` nativo, não `with_structured_output`.** O
  `ChatVertexAI` do `langchain-google-vertexai` está depreciado em favor de
  `langchain-google-genai`, que não está nas dependências; o SDK nativo já está e suporta
  `response_schema`. O contrato é o mesmo: Pydantic entra, Pydantic sai, e saída fora do
  schema levanta `ValueError` tratável (D1 preservado).
- **O validador numérico ignora códigos de SKU.** `extrair_numeros` descarta tokens que
  misturam letra e dígito (`C79-1588-010-38`, `F1`): são identificadores já auditados no
  estado, não valores. Sem esse descarte, a própria redação determinística era reprovada por
  citar o código do SKU — falso positivo que a degradação para template transformava em
  "LLM sempre falha".
- **`/health` também nomeia a ausência de credencial do Vertex.** `vertex_ai_disponivel()`
  resolve a Application Default Credentials sem abrir conexão. Com `LLM_BACKEND=vertexai` sem
  ADC, o health responde `degradado` nomeando a dependência, em vez de falhar só na primeira
  requisição.

### D12. Teste unitário não pode depender das fixtures em disco

O PR #3 falhou no CI com `FileNotFoundError: tests/fixtures/seller_sku_sales.csv`. A causa não
era dependência faltando: `test_health_nomeia_chromium_ausente` fazia `POST /chat` com o
`Settings` default (`dw_backend="mock"`), que resolve o `CsvMockSellerAdapter` apontando para
as fixtures — que estão no `.gitignore`. Localmente passava; no ambiente limpo, 500.

A correção injeta uma porta em memória via `dependency_overrides` e uma guarda
(`tests/unit/test_unit_tests_sem_fixtures.py`) reprova qualquer teste unitário que cite
`tests/fixtures`. Teste que precisa de CSV constrói o arquivo em `tmp_path`.

**Regra derivada:** um teste unitário só pode depender de recurso versionado. Se o teste passa
só na máquina de quem tem o dado, ele não testa o código — testa o ambiente.

## Risks / Trade-offs

- **[Validação numérica tem falso positivo]** → Texto legítimo que cite um número fora do conjunto auditado (ex.: "três recomendações") pode reprovar. Mitigação: a lista de números permitidos inclui contagens estruturais (1, 2, 3) e a falha degrada para o template, nunca para erro.
- **[Chromium não está no CI]** → O caminho PNG real não é exercitado no CI. Mitigação: teste de HTML sempre roda; teste de PNG auto-pulado; `health` nomeia a dependência indisponível.
- **[Latência do LLM remoto]** → Com `LLM_BACKEND=vertexai`, cada `/chat` faz duas chamadas. Mitigação: default `mock`; a troca é decisão explícita de configuração.
- **[Fallback silencioso]** → Se o LLM sempre falhar, o sistema parece funcionar mas nunca usa o modelo. Mitigação: falha de LLM é registrada em log com `correlation_id` e o estado carrega o motivo da degradação.
- **[Card em base64 infla a resposta]** → Um PNG de 600px pode passar de 100 KB. Mitigação: campo opcional, default desligado; a resposta textual nunca depende dele.

## Migration Plan

Sem migração de dados. `Settings` ganha dois campos com default, então nenhum `.env` existente quebra. `RespostaChat` ganha campo opcional, então nenhum cliente existente quebra. `EstadoAgente` ganha chaves opcionais. Rollback: reverter o merge remove os módulos e restaura o grafo de quatro nós.

## Open Questions

Nenhuma que bloqueie as tasks. A escolha de modelo por etapa (`pro` para interpretar, `flash` para redigir) vem do `.env.example` já existente e é configuração, não decisão de design. Se o custo do `pro` por requisição se mostrar alto, trocar o modelo é mudança de variável, não de código.