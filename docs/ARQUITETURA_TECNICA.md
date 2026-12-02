# Arquitetura Técnica — Agente KAM Virtual (Netshoes Marketplace)

Documento de referência do estado atual do sistema. Todo nome de classe,
arquivo, rota e variável citado aqui existe no código; quando o comportamento
depende de uma constante, ela é nomeada. Onde a documentação e o código
divergirem, o código vence — e este documento precisa ser corrigido.

- Constituição do projeto (regras inegociáveis, stack travada):
  [`openspec/project.md`](../openspec/project.md).
- Instruções do modelo: [`src/kam_agent/prompts/`](../src/kam_agent/prompts/).
- Especificações por capacidade: [`openspec/specs/`](../openspec/specs/).

---

## 1. Visão geral e princípios arquiteturais

O sistema é um agente conversacional que atende sellers Long Tail da Netshoes
pelo WhatsApp (ou por API). Ele lê a performance diária por SKU filho,
identifica gargalos, calcula o impacto financeiro mensal de cada um, seleciona
no máximo três recomendações e responde em texto consultivo — opcionalmente
com um card PNG.

### 1.1 Os dois modos de trabalho

A decisão estrutural do projeto é separar **o que é cálculo** do **o que é
texto**:

| Camada | Responsabilidade | Determinística? | Onde |
| :--- | :--- | :--- | :--- |
| Diagnóstico | gargalo, severidade, ação, impacto em R$/mês | **sim** | `domain/` |
| Seleção | Top 3 por impacto, com guardrails | **sim** | `domain/guardrails.py` |
| Interpretação | qual intenção a mensagem tem | não (LLM) | `agents/adk_pipeline.py` (`rotear`) |
| Redação | como dizer isso ao seller | não (LLM) | `agents/adk_pipeline.py` (`redigir`) |

O LLM nunca calcula número. Ele escolhe uma intenção e escreve um texto sobre
um contexto que já vem auditado. Toda aritmética — GMV, impacto, preço-piso,
delta percentual — acontece em código puro, e o texto gerado é rejeitado se
citar um número que não exista no conjunto auditado (§5.4).

O contexto entregue ao modelo contém **apenas métricas transparentes ao
seller** (§4.8): receita, unidades, preço, estoque, participação na receita e
delta percentual. Rentabilidade, margem, comissão e taxa de conversão orientam
a decisão do motor e não compõem material de redação — enquanto o número está
no contexto, o modelo o repete.

### 1.2 Arquitetura hexagonal (Ports & Adapters)

`src/kam_agent/` é organizado em camadas com dependência apontando para dentro:

```
api/  →  agents/  →  tools/  →  domain/          (regras puras)
                        ↑
                 ports/  (Protocols)
                        ↑
                 adapters/  (implementações: mock, BigQuery, Vertex, Firestore, Playwright)
```

- `domain/` não importa `fastapi`, `google.adk`, `google.cloud` nem
  `pydantic_settings` — há teste dedicado (`tests/unit/test_domain_isolation.py`)
  garantindo o isolamento.
- `ports/` define contratos com `Protocol`; `adapters/` os implementa.
- `api/` nunca instancia adapter diretamente: usa `adapters/factory.py`.

### 1.3 Princípio da degradação explícita

Nenhuma dependência externa pode derrubar o serviço em silêncio. Ausência de
credencial, Chromium ausente ou modelo indisponível degradam a resposta, mas
não a anulam:

- falha na interpretação do LLM → `on_model_error_callback` devolve a
  interpretação do roteador determinístico (`ao_falhar_modelo_roteador` em
  `agents/adk_pipeline.py`), e o mapeamento valida contra o contrato;
- falha na redação → `on_model_error_callback` devolve o texto determinístico
  por intenção (`ao_falhar_modelo_redator`);
- falha na renderização → resposta textual segue sem PNG (`no_renderizar`);
- backend indisponível → `/health` responde `status: degradado` nomeando o
  motivo (`_dependencias_indisponiveis` em `api/routes.py`).

O mesmo princípio vale para dados: ausência de campo nunca vira aprovação
silenciosa. `ResultadoGuardrail` tem três estados — `APROVADO`, `BLOQUEADO`,
`NAO_AVALIAVEL` — e o terceiro não é um "sim" disfarçado.

---

## 2. Fluxo end-to-end

### 2.1 Diagrama

```
┌──────────┐   POST /chat    ┌──────────────┐
│ Cliente  │ ──────────────► │  api/routes  │  resolve sessão e seller
│ WhatsApp │  X-Seller-Id    │    .chat     │  (header, nunca o corpo)
│ / curl   │  X-Sessao       └──────┬───────┘
└──────────┘                        │ executar(...)
                                    ▼
┌──────────────────────────────────────────────────────────────────────┐
│ Google ADK Workflow (agents/adk_pipeline.py — construir_pipeline)    │
│                                                                      │
│  START → [validar] ─erro?─► [consolidar] ─► [redigir] ─► [renderizar]│
│              │                                                       │
│              └─ok─► [rotear] ─► [mapear] ─┬─preco─► [simular_preco]  │
│                       │                   └─padrão► [diagnosticar]   │
│                       │ LLM:                         │               │
│                       │ LlmAgent                     │ FunctionTool  │
│                       │ output_schema=               │ tools lêem o  │
│                       │ InterpretacaoMensagem        │ seller do     │
│                       │                              │ estado        │
│                       ▼                              ▼               │
│                  Vertex AI / Gemini          domain/ (cálculo puro)  │
│                                                                      │
│  [consolidar] ─► grava ContextoRedacao e o texto determinístico      │
│  [redigir]    ─► LlmAgent com after_model_callback:                  │
│                  validar_sem_vazamento + validar_numeros_da_redacao  │
│                  reprovado ⇒ o callback SUBSTITUI a resposta        │
│  [renderizar] ─► montar_view_model ─► Playwright ─► PNG base64       │
└──────────────────────────────────────────────────────────────────────┘
```

### 2.2 Nós do `Workflow`

`construir_pipeline(porta, data_referencia, settings, renderer)` monta o
`google.adk.workflow.Workflow` com as arestas declarativas em
`agents/adk_pipeline.py`:

```python
Workflow(
    name="kam_copiloto",
    edges=[
        (START, validar, roteador, mapear),
        (mapear, {"preco": simulador, DEFAULT_ROUTE: diagnostico}),
        (diagnostico, consolidar),
        (simulador, consolidar),
        (consolidar, redator, renderizar),
    ],
)
```

1. **`validar`** (`FunctionNode` → `no_validar_adk`) — confere
   `CAMPOS_OBRIGATORIOS` (`id_seller`, `mensagem`, `correlation_id`). Falha →
   `erro` no estado, e `consolidar`/`renderizar` saem cedo.
2. **`rotear`** (`LlmAgent`) — decide a intenção. `output_schema=`
   `InterpretacaoMensagem`, `output_key="interpretacao"`. Com
   `LLM_BACKEND=vertexai` o modelo é o `Gemini` do ADK; com `mock`, é o
   `MockKamLlm` — o **mesmo** `Workflow` e o **mesmo** `Runner`. Falha do
   provedor → `on_model_error_callback` devolve a interpretação determinística.
3. **`mapear`** (`FunctionNode` → `no_mapear`) — valida intenção e ferramenta
   contra `INTENCOES_DO_CONTRATO` / `FERRAMENTAS_CONHECIDAS`; fora do contrato,
   cai em `rotear()` e registra `degradacao_llm`. Emite a rota em `ctx.route`,
   que seleciona a aresta (`preco` → simulador, `DEFAULT_ROUTE` → diagnóstico).
4. **`diagnosticar_catalogo` / `simular_preco_sku`** (`FunctionTool`) — leem o
   `id_seller` do **estado da sessão** (`ToolContext`), nunca de argumento do
   modelo. Chamam `no_especialista`, que usa `resumir_performance`,
   `consolidar_janela` e `diagnosticar_catalogo`.
5. **`consolidar`** (`FunctionNode` → `no_consolidar_adk`) — aplica
   `consolidar_top3`, remove bloqueadas, e grava no estado o `ContextoRedacao`
   auditado (`contexto_redacao`) e o texto determinístico
   (`texto_deterministico`), que é o fallback do turno.
6. **`redigir`** (`LlmAgent`) — `output_schema=` `RedacaoResposta`,
   `output_key="redacao"`, `instruction` por callable com o prompt do pacote e o
   contexto auditado. O `after_model_callback` (`auditar_redacao`) roda
   `validar_sem_vazamento` e `validar_numeros_da_redacao`; reprovado, devolve um
   `LlmResponse` novo com o texto determinístico — o texto reprovado não é
   emitido.
7. **`renderizar`** (`FunctionNode` → `no_renderizar_adk`) — publica a redação
   auditada em `resposta` e gera o card PNG quando a intenção está em
   `INTENCOES_COM_CARD`.

A fachada `executar(...)` em `agents/graph.py` mantém a assinatura e o
dicionário de retorno da versão anterior: monta a sessão efêmera, roda o
`Runner` e devolve o estado final.

### 2.3 Contato proativo e aprofundamento (change 013)

O fluxo reativo acima só existe quando o seller fala primeiro. O contato
proativo inverte a ordem: o copiloto abre a conversa.

```
POST /outreach   X-Seller-Id / X-Sessao
      │
      ▼
api/routes.outreach ─► _resolver_sessao (as mesmas 4 regras do /chat)
      │
      ▼
agents/outreach.iniciar_contato_proativo
      │
      ├─1─ resumir_performance → consolidar_janela → diagnosticar_catalogo
      │      → consolidar_top3                       (mesmas etapas do reativo)
      ├─2─ agents/proativo.montar_plano              (gargalos + estratégia)
      ├─3─ agents/adk_outreach: Workflow START → [redigir_proativo]
      │      LlmAgent + outreach_instructions.txt
      │      after_model_callback: comprimento, gancho, caixa preta, números
      ├─4─ no_renderizar                             (card PNG, opcional)
      └─5─ sessao.gravar: plano + turno inicial
      │
      ▼
RespostaOutreach: id_sessao, resposta, gargalos_resumo, card_png_base64
```

O plano gravado em `estado["proativo"]` é um dicionário serializável (Firestore
compatível): por gargalo, o diagnóstico, a recomendação, o consolidado de
origem, a simulação de preço e a **estratégia pré-computada**; mais os KPIs da
janela e os valores auditados. É o que dispensa reler o BigQuery no turno
seguinte.

No `POST /chat` seguinte, `_resolver_sessao` acha a mesma sessão, a rota lê o
plano (`ler_plano_da_sessao`) e a fachada `executar(...)` resolve a escolha do
seller de forma determinística (`resolver_gargalo_proativo`): posição
("o primeiro"), tipo de gargalo ("o de estoque") ou produto ("a caneca"). Com
gargalo escolhido, `no_mapear` roteia para o especialista daquele tipo e
`no_especialista` **reconstrói** o diagnóstico do plano — sem tocar a porta de
dados. A redação passa pelo mesmo `after_model_callback` do turno reativo.

**Por que não reler a origem.** O seller escolheu um gargalo de um diagnóstico
que já foi feito. Reler poderia trazer números diferentes dos que a mensagem
proativa citou, e a conversa contradiria a si mesma.

**`nome_fantasia` (change 017).** A `seller_master_V1` **tem** a coluna, e o
conteúdo dela não é o nome da loja: 2.435 dos 4.060 valores são razão social
(`... LTDA`, `EIRELI`, `ME`) e 794 carregam documento fiscal — 408 em sequência
contígua e 379 mascarados (`65.188.028 Diogo Coelho da Cruz`). O nome de marca
está em `nome_seller`.

A exibição usa `nome_exibicao()` (`apresentacao.py`): nome fantasia **quando ele
é nome de marca** → nome do seller → `"sua loja"`; nunca o `id_seller`. A
aceitação rejeita documento (8+ dígitos, contados sobre a projeção só de
dígitos, para pegar o mascarado) e marcador societário (`LTDA`, `EIRELI`, `ME`,
`EPP`, `S/A`, `COMERCIO`, `INDUSTRIA`...). O guardrail de documento vale para o
**resultado**: existe seller cujo `nome_seller` é `53444522 GABRIEL ORTIZ
TOLLER`, e ele cai no tratamento neutro.

Nome todo em caixa alta é apresentado em caixa amigável (`ATIVA ESPORTES` →
`Ativa Esportes`), preservando siglas de até 2 letras (`JK`) e tokens com dígito
(`10K`), e rebaixando conectivos (`Jessica de Almeida Morais`).

Resultado medido sobre os 4.060 sellers reais: **zero** nomes exibidos com
documento, **zero** com razão social, 156 no tratamento neutro.

### 2.4 Janela temporal

A leitura usa `JANELA_PADRAO_DIAS = 14` (`domain/aggregation.py`). O fim da
janela é `date.today()` na rota e `data_referencia` nos testes. As fixtures
terminam em **2026-11-27**; o GMV varia conforme o dia de execução — por isso
os testes de integração fixam a data.

---

## 3. Portas e adaptadores

### 3.1 Catálogo

| Porta (`ports/`) | Métodos | Adapters (`adapters/`) | Selecionado por |
| :--- | :--- | :--- | :--- |
| `SellerDataPort` (`seller_data.py`) | `ler_performance`, `ler_seller` | `CsvMockSellerAdapter` (`mock_seller_data.py`), `BigQuerySellerAdapter` (`bigquery_adapter.py`) | `DW_BACKEND` |
| — (modelo do framework) | `BaseLlm.generate_content_async` | `MockKamLlm` (`adapters/adk_llm.py`), `Gemini` do ADK | `LLM_BACKEND` |
| `RendererPort` (`renderer_port.py`) | `renderizar` | `MockRenderer`, `JinjaCardRenderer`, `PlaywrightCardRenderer` (`card_renderer.py`) | `RENDERER_BACKEND` |
| `SessionStorePort` (`session_store.py`) | `ler`, `dono_da_sessao`, `ler_ou_criar`, `gravar`, `apagar` | `MemorySessionStore`, `FirestoreSessionStore` | `MEMORY_BACKEND` |

A resolução fica em `adapters/factory.py` (`build_seller_data_port`,
`build_llm_model`, `build_renderer_port`, `build_session_store_port`). Valor
inválido de variável derruba a inicialização com a lista de opções aceitas.

O modelo de linguagem não é mais uma porta: com o Google ADK ele é um
`BaseLlm`, resolvido por `build_llm_model` em `adapters/adk_llm.py`.

### 3.2 Modos de execução

Cada porta tem dois modos: um local/determinístico e um real.

**`DW_BACKEND`**
- `mock` — `CsvMockSellerAdapter` lê `MOCK_DATA_PATH` e `MOCK_SELLER_MASTER_PATH`
  (default `tests/fixtures/`), sem rede.
- `bigquery` (default) — `BigQuerySellerAdapter` consulta
  `{project}.{dataset}.seller_sku_sales_V1` e `...seller_master_V1` com
  `SELECT *` parametrizado por `id_seller` e janela inclusiva.

**`LLM_BACKEND`**
- `mock` — `MockKamLlm` (`BaseLlm`): interpreta por `rotear()` e redige por
  `redigir_por_template` (texto por intenção, sem rede). Roda no mesmo
  `Workflow` e no mesmo `Runner` do modo real.
- `vertexai` — `google.adk.models.Gemini` com `client_kwargs` apontando para
  `GOOGLE_CLOUD_PROJECT`/`GCP_LOCATION`; o `output_schema` do `LlmAgent` vira
  Structured Output no `google-genai`.

**`RENDERER_BACKEND`**
- `mock` — `MockRenderer` devolve `None`; `card_png_base64` fica `null`.
- `playwright` — `PlaywrightCardRenderer` renderiza o HTML via Jinja2 e
  fotografa com Chromium headless (600px, `device_scale_factor=2`).

**`MEMORY_BACKEND`**
- `memory` (default) — dicionário do processo; não sobrevive a restart.
- `firestore` — coleção `FIRESTORE_COLLECTION`, com TTL `SESSION_TTL_SECONDS`.
  Obrigatório em produção: o Cloud Run recicla instâncias.

### 3.3 Duas fronteiras de contrato

**Identidade do seller.** Nenhuma porta aceita `id_seller` vindo do prompt ou
do corpo HTTP. `SellerDataPort.ler_performance(id_seller, ...)` recebe o
identificador resolvido pela rota a partir do header `X-Seller-Id` ou da
sessão. `ContextoRedacao` (o que o LLM enxerga) **não** carrega `id_seller`.

**Sessão escopada.** `SessionStorePort.ler` exige `(chave_sessao, id_seller)` e
recusa servir a sessão a outro seller. `dono_da_sessao` existe para o turno
que traz só `X-Sessao`, sem ampliar acesso.

---

## 4. Modelo de dados e regras determinísticas

### 4.1 Esquema de origem

Duas tabelas no BigQuery (`BQ_DATASET`, default
`netshoes_marketplace_copiloto`). Desde a change 017 a origem são as tabelas
**`_V1`**, publicadas: 4.060 sellers e 107.159 linhas de performance, contra os
5 sellers e 1.050 linhas do conjunto de protótipo.

- **`seller_master_V1`** (10 colunas): as 9 de antes mais `nome_fantasia`.
  `nota_reputacao` é 1,0–5,0; `rentabilidade`, `taxa_conversao` e
  `percentual_de_comissao` vêm em **pontos percentuais** e são normalizados na
  leitura.
- **`seller_sku_sales_V1`** (36 colunas, grão `data + id_seller + sku_filho`).
  Difere da tabela antiga em três pontos, todos tratados no mapeamento:
  `prazo_medio_envio` → **`prazo_medio_de_envio`**; `taxa_conversao` →
  **`taxa_de_conversao`**; e as colunas percentuais (`percentual_de_comissao`,
  `rentabilidade`, `taxa_de_conversao`, `buybox_win_rate`) em **pontos**, não
  em fração. Colunas:
  identificação (`sku_pai`, `sku_filho`, `nome_produto`, `categoria_do_produto`,
  `categoria_curva`), estoque e giro (`vmd`, `estoque`, `cobertura`), receita e
  margem (`unidades_vendidas`, `receita_captada`, `receita_faturada`,
  `percentual_de_comissao`, `valor_de_comissao`, `margem`, `rentabilidade`),
  preço e competitividade (`preco_de`, `preco_por`, `preco_1p`, `delta_preco`,
  `prazo_medio_envio`, `delta_prazo`, `custo_frete`, `tem_1p`,
  `buybox_win_rate`, `winner_avg_price`, `winner_avg_prazo`) e o funil completo
  (`sessoes`, `cliques`, `adicao_ao_carrinho`, `adicao_de_informacoes_de_envio`,
  `adicao_de_pagamento`, `compras_faturadas`, `cancelamentos`,
  `taxa_conversao`).

A tradução coluna → campo do domínio é declarada, não inferida, em
`adapters/schema_mapping.py` (`MAPEAMENTO`, `EntradaMapeamento`). Campo sem
origem permanece `None` e o guardrail que o exige degrada para
`NAO_AVALIAVEL`.

### 4.2 Consolidação da janela

`consolidar_janela` (`domain/aggregation.py`) agrupa por
`(seller, granularidade, sku)` e, por grupo, `consolidar_grupo`:

- **métricas de fluxo** (`CAMPOS_FLUXO`) são **somadas** na janela;
- **métricas de estado** (`CAMPOS_ESTADO`: estoque, cobertura, preço, Buy Box)
  são lidas do **último snapshot** (`_ultimo_snapshot`);
- derivados recalculados: `taxa_conversao = compras_faturadas / cliques`,
  `rentabilidade = margem / receita_faturada`, `taxa_cancelamento =
  cancelamentos / compras_faturadas`.

### 4.3 Classificação de gargalo

`classificar_gargalo` (`domain/guardrails.py`) devolve o gargalo dominante na
ordem da constituição:

1. `RUPTURA_CURVA_A` — Curva A com cobertura ≤ `COBERTURA_MINIMA_CURVA_A` (3 dias).
2. `LOGISTICA_PRAZO_FRETE` — Buy Box bloqueado por preço competitivo + prazo
   pior que o vencedor.
3. `PRECO_ACIMA_CONCORRENTE` — preço praticado acima do vencedor, com Buy Box
   saudável.
4. `CANCELAMENTO_ALTO` — taxa > `TAXA_CANCELAMENTO_LIMITE` (15%).
5. `ATRITO_CHECKOUT` — queda ≥ `QUEDA_FUNIL_ACENTUADA` (30%) entre etapas de
   checkout.
6. `NENHUM` / `NAO_AVALIAVEL`.

A presença de estoque próprio da Netshoes **não** é gargalo (change 014): ela é
trava da ação de preço, resolvida em `avaliar_trava_1p` e em
`guardrails_da_acao`. Como gargalo, ela vazava a operação interna ao seller e
não tinha fórmula de impacto.

**Gargalo só a partir de insumo medido.** `medido(valor)` /
`valor_medido(valor)` (`domain/guardrails.py`) definem a regra: em preço,
duração e receita, `None`, zero e negativo são **dado não preenchido**, e a
regra que depende deles resulta em `NAO_AVALIAVEL`. Em contagem (estoque,
cancelamentos, etapas do funil) e em diferença (`delta_preco`, `delta_prazo`),
zero é informação e continua sendo medição.

### 4.4 Guardrails como três estados

Cada regra devolve `ResultadoGuardrailDetalhado(guardrail, resultado, motivo)`.
Regras principais (`domain/guardrails.py`):

- `avaliar_granularidade` — análise exige SKU filho.
- `avaliar_trava_1p` — 1P ativo com preço acima do vencedor bloqueia redução
  de preço.
- `avaliar_buybox_preco_vs_logistica` — Buy Box < `BUYBOX_WIN_RATE_MINIMO`
  (50%) com preço competitivo bloqueia redução de preço.
- `avaliar_ruptura_curva_a` — cobertura baixa em Curva A bloqueia preço e
  prioriza reposição.
- `diagnosticar_funil` / `diagnosticar_cancelamento` — atrito e cancelamento.
- `_avaliar_piso_rentabilidade` — usa `simular_reducao_para_vencedor`.
- `medido` / `valor_medido` — zero, nulo e negativo em preço, duração e receita
  não são medição (change 014).

`guardrails_da_acao(registro, tipo)` decide **quais** regras governam cada
ação: uma ação que resolve um gargalo não é bloqueada por ele. Reposição de
estoque só exige granularidade; redução de preço exige trava 1P, Buy Box,
ruptura e piso de rentabilidade.

### 4.5 Simulação de preço e piso de rentabilidade

`domain/price_simulation.py`:

- `custo_unitario_implicito` — `preco_por * (1 - comissao) - margem / unidades`.
- `calcular_preco_piso(custo, comissao, piso=0.05)` —
  `preco_piso = custo / (1 - comissao - piso)`; `None` quando o piso é
  inatingível.
- `simular_reducao_para_vencedor` — simula reduzir `preco_por` a
  `winner_avg_price`, recalcula a rentabilidade projetada e **bloqueia** se ela
  não superar `PISO_RENTABILIDADE = 0.05`, se houver 1P ativo ou se o SKU
  estiver em ruptura de Curva A.

### 4.6 Impacto financeiro (R$/mês)

`domain/diagnostic_engine.py` — `FUNCOES_IMPACTO`, uma fórmula declarada por
gargalo, sobre `_receita_diaria_media = receita_faturada / dias_na_janela`:

| Gargalo | Fórmula | Constante |
| :--- | :--- | :--- |
| Ruptura Curva A | `diaria × (3 − cobertura)` — dias descobertos, sem mensalizar | `COBERTURA_MINIMA_CURVA_A` |
| Logística | `diaria × 30 × (1 − win_rate) × 0.5` | `GANHO_RECUPERACAO_BUYBOX` |
| Cancelamento | `diaria × 30 × (taxa − 0.15)` | `TAXA_CANCELAMENTO_LIMITE` |
| Atrito checkout | `diaria × 30 × queda × 0.25` | `TAXA_RECUPERACAO_ATRITO` |
| Preço | `margem_projetada × 30 / dias_na_janela` | — |

Severidade é função do indicador: cobertura ≤1 dia é `CRITICA`; win rate <20%
é `CRITICA`; cancelamento >30% é `CRITICA`; queda de funil ≥60% é `CRITICA`;
`delta_preco` ≥20 é `CRITICA`.

### 4.7 Top 3 e ordem estável

`consolidar_top3(recomendacoes, limite=3)` mantém só as não bloqueadas e
ordena por `(-impacto, sku_pai, sku_filho, tipo)`. O desempate é
lexicográfico, então a mesma entrada produz sempre o mesmo Top 3.

Impacto não medido (`None`) ordena por último — antes, o `or 0.0` da conversão
do diagnóstico em recomendação transformava "não medido" em "zero" e o item
subia na fila como se não valesse nada (change 014/015).

### 4.8 Agrupamento de ações idênticas (change 015)

`domain/agrupamento.py` é **camada de apresentação**, aplicada depois do Top 3:
`agrupar_recomendacoes` devolve de uma a três `AcaoAgrupada`. O limite de três
é guardrail de negócio e não muda — agrupar é apresentar melhor o que já foi
escolhido, nunca recomendar mais.

- **A chave é o tipo de ação, não o gargalo.** Dois SKUs com
  `AJUSTE_FRETE_PRAZO` vão juntos ainda que um seja gargalo logístico e o outro,
  atrito de checkout rebaixado: o que o seller executa é a mesma coisa.
- **Impacto combinado ausente quando algum item não tem impacto medido.**
  Somar `None` como zero repetiria, numa camada nova, o defeito que a 014
  corrigiu no motor.
- **Severidade do grupo é a mais grave entre os itens** (`severidade_do_grupo`):
  usar a do primeiro faria a ação parecer mais leve do que o pior caso.

O texto determinístico emite **uma linha por ação**, e o card, **um bloco por
ação** com a lista de produtos e o impacto combinado.

### 4.9 Ascensão de Curva B (change 015)

`domain/ascensao.py` responde a outra metade do diagnóstico: um SKU de **Curva
B sem gargalo** que reúne sinais medidos de ascensão vira alavanca de
crescimento. A regra é conservadora em dois sentidos:

- **Dois de três sinais.** Crescimento percentual de navegação acima de
  `ASCENSAO_CRESCIMENTO_MINIMO` (10%), participação na receita acima de
  `ASCENSAO_PARTICIPACAO_MINIMA` (5%) ou gap percentual de preço até
  `ASCENSAO_GAP_MAXIMO` (5%) frente ao vencedor. Um sinal só transformaria
  qualquer SKU B saudável em "oportunidade"; os três deixariam a alavanca
  quase invisível.
- **Nenhum impacto em reais.** Não existe fórmula declarada para "quanto se
  ganha subindo de curva"; estimar seria inventar — o mesmo raciocínio que a
  014 aplicou ao impacto `R$ 0,00`.

Ascensão **não ocupa vaga no Top 3**: SKU com gargalo classificado é excluído,
e as oportunidades aparecem numa seção separada ("Oportunidades de
crescimento"), ordenadas por receita. A variação de navegação é calculada **por
SKU**, não da loja: usar o agregado atribuiria a um item o movimento de outro.

### 4.10 Calendário comercial e produtos sazonais (change 015)

`domain/calendario_comercial.py` responde duas perguntas, ambas determinísticas:

- `ocasiao_para_data(data)` — tabela local, sem serviço externo: rotina semanal
  (segunda-feira), 11/11, Dia do Consumidor, Natal, Dia das Mães e Dia dos Pais
  (segundo domingo de maio e de agosto) e Black Friday (última sexta de
  novembro, com janela de `JANELA_BLACK_FRIDAY_DIAS` = 7 dias antes e depois).
  **Promocional vence rotina**: uma Black Friday que cai numa segunda é pico de
  demanda, não cadência.
- `produtos_sazonais(consolidados, ocasiao)` — cruzamento por categoria e nome
  com `PALAVRAS_SAZONAIS`, sem acento, ordenado por receita e limitado a
  `MAX_PRODUTOS_SAZONAIS` (3). Ocasião sem palavras-chave (rotina semanal,
  11/11) não destaca produto: a cadência da semana não tem pico de categoria, e
  sugerir um item qualquer seria aderência inventada.

`resolver_ocasiao` faz a ocasião **informada** vencer a inferida — é o que
permite ao operador do simulador testar Black Friday em junho.

### 4.11 Unidade percentual na leitura (change 017)

O domínio trabalha com percentual em **fração** (`0.2377` = 23,77%): é a unidade
que `PISO_RENTABILIDADE = 0.05`, `BUYBOX_WIN_RATE_MINIMO = 0.50`,
`TAXA_CANCELAMENTO_LIMITE = 0.15` e `delta_percentual` esperam. A
`seller_sku_sales_V1` entrega essas colunas em **pontos**.

A conversão acontece na leitura, em `converter_registro`
(`adapters/schema_mapping.py`), declarada por coluna em
`EntradaMapeamento.escala` e nunca inferida do valor:

```
COLUNAS_PERCENTUAIS = {percentual_de_comissao, rentabilidade,
                       taxa_conversao, buybox_win_rate}
ESCALA_PONTOS_PARA_FRACAO = 0.01
```

**Por que não heurística.** "Se o valor for maior que 1, divide por 100" não
distingue 100% (fração `1.0`) de 1% em pontos, e adivinhar escala é o mesmo erro
que a 014 proíbe para `0`/`NULL`.

**O que a escala errada custava, medido.** Com a comissão em pontos
(`23.77` em vez de `0.2377`), `custo_unitario_implicito` fica negativo,
`calcular_preco_piso` devolve `0.0` e o guardrail de rentabilidade passa a
aprovar qualquer redução: dos 21 SKUs elegíveis do seller `7863`, **21 aprovados
e 20 com rentabilidade projetada acima de 100%**. O mesmo erro lê
`buybox_win_rate = 7.14` como "714% de vitória", e o gargalo logístico — que
depende de `buybox_win_rate < 0.50` — deixa de disparar em 106.976 das 107.159
linhas.

A regra de `0`/`NULL` da 014 é preservada: a escala é aplicada **antes** da
decisão de zero-como-ausência, de modo que a coluna já está na unidade do
domínio quando a regra decide se o zero é medição.

---

## 5. Engenharia de prompts e guardrails de auditoria

### 5.1 Onde vivem as instruções

As instruções do modelo são arquivos de texto do pacote, não constantes
Python:

| Arquivo | Usado por | Placeholders |
| :--- | :--- | :--- |
| `src/kam_agent/prompts/router_instructions.txt` | `LlmAgent` `rotear` | `{intencoes}`, `{mensagem}` |
| `src/kam_agent/prompts/kam_consultative_instructions.txt` | `LlmAgent` `redigir` | `{intencao}`, `{pergunta}`, `{contexto}` |
| `src/kam_agent/prompts/outreach_instructions.txt` | `LlmAgent` `redigir_proativo` (change 013) | `{nome_fantasia}`, `{gargalos}`, `{contexto}` |

A carga é feita por `kam_agent.prompts.carregar` (`prompts/loader.py`), que usa
`importlib.resources.files("kam_agent.prompts")` — funciona igual no checkout,
na instalação editável e dentro do wheel. `PLACEHOLDERS_ESPERADOS` declara os
placeholders obrigatórios de cada arquivo; `carregar` levanta
`PromptIndisponivel` quando o recurso não existe, está vazio ou perdeu um
placeholder. O adapter acessa os textos por `instrucao_interpretar()` e
`instrucao_redigir()` (com `lru_cache`), e a construção do `VertexAIAdapter`
força a carga para falhar cedo.

Os `.txt` viajam no pacote porque estão declarados em `artifacts` no
`pyproject.toml`, junto com os templates — a declaração vence a exclusão por
regra de VCS, e há teste de wheel provando isso.

### 5.2 Persona, tom e regra antivaguidão

`kam_consultative_instructions.txt` define a **Nath da Netshoes** (change
013): próxima, leve, esportiva, natural de WhatsApp, que cumprimenta a loja
pelo nome de marca. A **regra antivaguidão** continua inegociável — proíbe
"poderia analisar", "recomenda-se avaliar", "seria interessante", "talvez" etc.
e exige comando comercial embasado nos números do contexto. O tom muda; o
rigor não: as seções de lentes, formatos e regras invioláveis (caixa preta,
trava 1P) permanecem íntegras.

`outreach_instructions.txt` governa a **abertura proativa**: mensagem curta
(até 700 caracteres de corpo, sem contar a apresentação), no máximo três
gargalos com produto em `Nome (SKU)` e impacto resumido, sem o plano de ação
detalhado, terminando obrigatoriamente no gancho de escolha. A Nath se
apresenta pelo nome e cargo na primeira linha (change 015), e a ocasião
comercial, quando houver produto aderente, entra como gancho antes dos
gargalos. A auditoria dessa mensagem é própria (`auditar_contato_proativo` em
`agents/adk_outreach.py`): além de caixa preta e números, ela reprova texto
longo e texto sem pergunta final, substituindo pelo fallback determinístico do
plano.

**Diretrizes de tom (change 017).** O estilo da Nath é documentado em
`docs/TOM_NATH_NETSHOES.md` — relacionamento, gramática, tabela usar/evitar,
emojis e os limites que o tom não fura. Os dois prompts citam o guia e listam o
vocabulário proibido; o guia é a fonte, o prompt é a aplicação.

A verificação automática (`validar_tom_da_redacao` em
`adapters/llm_validation.py`) roda nos dois caminhos de redação, depois do
vazamento e antes dos números, e reprova a redação — o fallback determinístico
assume. Duas famílias, com regras de correspondência diferentes:

- **abreviações** (`vc`, `pq`, `mto`, `qto`, `bjo`) casam só em minúsculas.
  `Pq` e `VC` são tokens de nomes de produto auditados do catálogo real
  (`Camiseta Guess Triangulo Pq Preto`), e reprovar por eles derrubaria redação
  correta.
- **palavras e expressões** (`infelizmente`, `Sr.`, `Basta`, `vou estar`) casam
  em qualquer caixa: aparecem capitalizadas no começo da frase, e exigir
  minúscula deixaria passar o caso mais comum.

`verificar` e `checar` ficam fora do bloqueio, embora o guia os desaconselhe:
são verbos correntes, e barrá-los reprovaria redação legítima com frequência.

### 5.3 Lentes comerciais silenciosas

O bloco "COMO LER O DADO" lista critérios de leitura (alta receita com estoque
baixo, item que não pode receber corte de preço, gargalo logístico, estoque alto
com baixa saída, peso na receita). Eles são critério interno, **nunca
vocabulário**: o prompt proíbe explicitamente citar os nomes das lentes ao
seller.

A trava de estoque próprio é o caso extremo dessa regra (change 014): a ação de
preço continua proibida, mas a razão nunca é explicada. O texto orienta
disponibilidade, prazo ou giro, e o validador reprova qualquer menção a 1P,
estoque próprio ou disputa de Buy Box contra a própria Netshoes.

### 5.3.1 Métricas internas e deltas percentuais

Rentabilidade, margem, comissão (`take_rate`), taxa de conversão (`CVR`) e
volume absoluto de visitas/sessões orientam a decisão e **não** aparecem no
card, no contexto do modelo nem no texto. No lugar delas:

- **delta percentual** frente ao vencedor da Buy Box — `8,5% acima do preço
  vencedor`, `25,0% acima do prazo vencedor`;
- **variação percentual** de navegação contra o período anterior (as duas
  metades da janela), sem número absoluto;
- **participação percentual** do SKU na receita — `14,5% da receita do
  período`.

O card PNG exibe `RECEITA (GMV)`, `UNIDADES VENDIDAS` e `PARTICIPAÇÃO TOP 3`;
`CONVERSÃO` e `RENTABILIDADE` saíram.

### 5.3.2 Identidade do produto e ênfase (change 015)

`apresentacao.identidade_produto(nome, sku)` é a forma única de citar produto —
`Nome (SKU)`, `(SKU)` quando o nome falta, nunca o código nu. Ficha técnica,
lista de catálogo, recomendações, contato proativo e card usam a **mesma**
função: antes, três sítios escreviam o identificador de três maneiras.

`apresentacao.enfatizar(texto)` marca `**...**` — o mesmo marcador que o
simulador converte em `<strong>` (`whatsapp_simulator.html`, regex
`\*\*([^*\n]+)\*\*`). Texto vazio não vira `****`, que apareceria como
asteriscos soltos no balão.

`frase_ajuste_percentual(delta, autorizado)` transforma o `delta_percentual` já
auditado no percentual exato de ajuste ("reduza o preço em **7,5%** para
igualar a oferta vencedora"). Três casos: delta positivo e ajuste autorizado
emite a frase; delta zero diz que o preço já está alinhado; delta ausente ou
ajuste não autorizado não emite nada. A frase descreve o **tamanho** do ajuste
— quem autoriza o corte continua sendo o guardrail.

### 5.4 Fronteira numérica

`adapters/llm_validation.py` implementa a garantia estrutural: instrução de
prompt não é verificável, comparação de números é.

- `validar_numeros_da_redacao(texto, valores_permitidos, skus_auditados)` —
  todo número citado precisa existir no conjunto auditado (valores brutos e
  formatados do contexto, KPIs, impacto, nomes de produto), com tolerância para
  arredondamento de centavos.
- `skus_auditados` descarta códigos de SKU (inclusive puramente numéricos, como
  `206-0246-068-6`) para que o validador não os leia como valores.
- `validar_sem_vazamento(texto)` rejeita três famílias de termo e blocos de
  código: vocabulário de arquitetura (`_TERMOS_INTERNOS`: BigQuery, SQL, JSON,
  pipeline, prompt, fallback, validador, especialista, ADK), **métricas
  internas da plataforma** (`_TERMOS_PROIBIDOS`: rentabilidade, margem,
  comissão, take rate, conversão, CVR, visitas, sessões) e a **operação de
  estoque próprio** (`_EXPRESSOES_PROIBIDAS` e o token `1P`), introduzidas na
  change 014.

A redação que viola qualquer uma das duas checagens é descartada e substituída
pelo texto determinístico da intenção. A checagem roda no
`after_model_callback` (`auditar_redacao` em `agents/adk_pipeline.py`), que
devolve um `LlmResponse` novo: o texto reprovado não é emitido nem
parcialmente.

### 5.5 Memória multi-turno

A rota mantém os últimos `MAX_TURNOS_MEMORIA = 6` pares pergunta/resposta na
sessão (chave `turnos`). `ContextoRedacao.turnos` os leva ao modelo como
**referência de assunto**, não instrução. Para resolver "desse produto", o
pipeline usa:

- `MAX_SKUS_CONTEXTO = 15` — os SKUs de maior GMV mais qualquer SKU citado na
  mensagem atual ou nos turnos recentes (`_skus_relevantes`);
- `sku_foco` — SKU sobre o qual a pergunta incide, resolvido por
  `_sku_da_ficha` (do turno mais recente para o mais antigo);
- `mensagem` — a pergunta atual, para o modelo não responder à anterior.

### 5.6 Guardrails da caixa preta

O prompt proíbe mencionar como o agente funciona — armazenamento, consultas,
formatos de dados, componentes, instruções internas, nomes de tecnologia — e
proíbe gerar código, script, comando ou tabela técnica. `validar_sem_vazamento`
é a contraparte verificável dessa instrução.

---

## 6. Contratos HTTP e simulador de WhatsApp

### 6.1 Rotas

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `GET` | `/health` | Backends em uso e dependências indisponíveis |
| `POST` | `/chat` | Executa o pipeline ADK para o seller da sessão |
| `POST` | `/outreach` | Contato proativo: diagnóstico, plano na sessão e abertura |
| `GET` | `/` | 307 para `/simulador` |
| `GET` | `/simulador` | Página HTML do simulador de WhatsApp |

### 6.2 `POST /chat`

Headers:

- `X-Seller-Id` — identifica o seller. **O seller nunca vem do corpo**;
  qualquer `id_seller` no corpo é descartado (`RequisicaoChat` tem
  `extra="ignore"`).
- `X-Sessao` — opcional; reaproveita uma sessão existente.
- `X-Correlation-Id` — opcional; vai para log e para a resposta.

Corpo (`RequisicaoChat`): `{"mensagem": "..."}` (1–4000 caracteres, não vazia)
e `correlation_id` opcional.

Resposta (`RespostaChat`):

```json
{
  "resposta": "…",
  "correlation_id": "…",
  "id_seller": "10024",
  "sessao_id": "…",
  "especialista": "diagnostico",
  "total_recomendacoes": 3,
  "card_png_base64": "iVBORw0…"
}
```

`sessao_id` volta no corpo **e** no header `X-Sessao`. Quem começa sem enviar
`X-Sessao` recebe o identificador e pode continuar o histórico no turno
seguinte mandando só ele (`_resolver_sessao` em `api/routes.py` cobre os quatro
casos: chave+seller, só chave, só seller, nenhum).

### 6.2.1 `POST /outreach` (change 013, corpo opcional na 015)

Headers: os mesmos do `/chat` — `X-Seller-Id` e, opcionalmente, `X-Sessao`. A
resolução de sessão é a **mesma** função do chat, então a recusa de sessão de
outro seller vale igual.

Corpo (`RequisicaoOutreach`, opcional): `{"ocasiao": "black_friday"}`. Os
valores aceitos são `rotina_semanal`, `data_dupla`, `dia_das_maes`,
`dia_dos_pais`, `black_friday`, `natal` e `dia_do_consumidor`. Ausente, a
ocasião é inferida pela data; fora do conjunto, a requisição é **rejeitada com
422** e nenhum contato é iniciado. O `id_seller` continua vindo da sessão.

Resposta (`RespostaOutreach`):

```json
{
  "resposta": "Oi, Futebol Shop Oficial! … Em qual desses gargalos você quer focar primeiro?",
  "correlation_id": "…",
  "id_seller": "10026",
  "sessao_id": "…",
  "gargalos_resumo": [
    {"ordem": 1, "gargalo": "logistica_prazo_frete",
     "sku": "206-0358-026-P", "nome_produto": "Conjunto Santos Infantil 3 Peças - P",
     "impacto_formatado": "R$ 6.309,20"}
  ],
  "card_png_base64": null,
  "ocasiao": "black_friday"
}
```

`ocasiao` é aditiva (change 015) e informa a ocasião **efetivamente aplicada**,
inclusive quando inferida pela data. O plano completo (estratégias, guardrails,
valores auditados, ocasião e produtos sazonais) fica **na sessão**, não na
resposta: quem continua a conversa pelo `POST /chat` com o
`sessao_id` recebe o aprofundamento do gargalo escolhido.

### 6.3 `GET /health`

Resposta (`RespostaHealth`): `status` (`ok` | `degradado`), `dw_backend`,
`memory_backend`, `llm_backend`, `renderer_backend` e
`dependencias_indisponiveis` (lista de strings com o motivo acionável). O
`status` é `degradado` quando qualquer backend selecionado não responde —
`bigquery_disponivel`, `firestore_disponivel`, `vertex_ai_disponivel`,
`chromium_disponivel`.

### 6.4 Códigos de erro

| Situação | Status | Corpo |
| :--- | :--- | :--- |
| `DomainError` (ex.: `SellerNaoEncontrado`) | `422` | `{"erro": "...", "correlation_id": "..."}` |
| Falha interna (`FalhaInterna` / exceção) | `500` | `{"erro": "Falha interna ao processar a solicitação.", "correlation_id": "..."}` |

O handler global em `api/app.py` garante que nenhum detalhe interno vaze na
resposta 500.

### 6.5 Simulador

`GET /simulador` serve `src/kam_agent/templates/whatsapp_simulator.html`, uma
página autocontida que chama `POST /chat` com `X-Seller-Id` e `X-Sessao`,
guarda o `sessao_id` e mostra o card quando há `card_png_base64`. Os presets de
seller na página são `10024`, `7863`, `1202`, `14272` e `17036` — desde a
change 017 apontam para lojas com volume real na `seller_sku_sales_V1` (1.960,
1.518, 1.385 e 1.470 SKUs). `11562` e `14861` saíram por não terem nenhuma
linha na tabela publicada, e `10024` ficou por ser o seller canônico dos testes
de integração e da documentação.

Desde a change 013 há o botão **"Contato proativo"**, ao lado de "Nova
conversa": ele limpa a sessão, chama `POST /outreach` com o seller selecionado,
exibe a mensagem da Nath na conversa e adota o `sessao_id` devolvido — é o que
faz a resposta seguinte ("vamos focar no primeiro") encontrar o plano gravado.

Desde a change 015 há também o seletor **"ocasião"**, com "automático (pela
data)" como padrão. Escolhida uma ocasião, ela vai no corpo do `POST /outreach`;
em automático o corpo é omitido e o serviço infere pela data. Os balões
renderizam `**negrito**` como `<strong>`, que é o marcador que a redação usa.

Desde a change 016 a conversa vive dentro de um **mockup de smartphone**: a
página é um palco com o aparelho (chassi em CSS, proporção fixa, botões físicos
decorativos, câmera, barra de gesto) e um **painel lateral recolhível** com os
controles de demonstração. A tela do aparelho contém a barra de status (relógio
do dispositivo, sinal, Wi-Fi, bateria), o cabeçalho do WhatsApp Business com a
Nath (`Nath · Netshoes`, selo de verificação e o nome da loja conectada como
subtítulo), a conversa e o compositor. Os controles — presets de seller, campo
livre, ocasião, "Simular contato proativo", "Nova conversa" e as perguntas
rápidas — ficam no painel, para não competir com a conversa na projeção.

A moldura é **CSS puro**: nenhuma imagem, nenhum CDN, nenhum build — a página
continua autocontida, e há teste garantindo isso. Todos os ids e seletores do
simulador foram preservados, de modo que os testes de contrato da 008/015
seguem valendo sem alteração. O nome da loja no cabeçalho vem do atributo
`data-nome` dos presets; seller digitado à mão é identificado pelo id, porque
inventar um nome seria pior que dizer que é um seller por id.

---

## 7. Configuração, testes e implantação no GCP

### 7.1 Variáveis de ambiente

Todas em `Settings` (`config.py`), espelhando `.env.example`. Backends são
validados de forma fechada.

| Variável | Valores / default | Efeito |
| :--- | :--- | :--- |
| `DW_BACKEND` | `mock` \| `bigquery` (default) | origem dos dados |
| `LLM_BACKEND` | `mock` (default) \| `vertexai` | interpretação e redação |
| `RENDERER_BACKEND` | `mock` (default) \| `playwright` | geração do card |
| `MEMORY_BACKEND` | `memory` (default) \| `firestore` | armazenamento de sessão |
| `GCP_PROJECT_ID` | `pdia0024` (alias `BQ_PROJECT_ID`) | projeto do BigQuery |
| `BQ_DATASET` | `netshoes_marketplace_copiloto` | dataset |
| `BQ_TABLE_MASTER` / `BQ_TABLE_SALES` | `seller_master_V1` / `seller_sku_sales_V1` | tabelas |
| `BQ_LOCATION` | `US` | localização do BigQuery |
| `GOOGLE_CLOUD_PROJECT` | `pdia0024` | projeto do Vertex AI |
| `GCP_LOCATION` | `us-central1` | região do Vertex AI |
| `LLM_MODEL_ORCHESTRATOR` / `LLM_MODEL_SPECIALISTS` | `gemini-2.5-flash` | modelos |
| `SESSION_TTL_SECONDS` | `86400` | TTL da sessão |
| `FIRESTORE_COLLECTION` | `sessoes` | coleção do Firestore |
| `MOCK_DATA_PATH` / `MOCK_SELLER_MASTER_PATH` | `tests/fixtures/...` | fixtures do modo mock |

Nota sobre o modelo: `gemini-2.5-pro` responde `404 NOT_FOUND` em `us-central1`
no projeto `pdia0024`; o default é `gemini-2.5-flash`. `models.list()` lista o
catálogo, não o que o projeto tem liberado — a checagem precisa ser uma chamada
real.

### 7.2 Suíte de testes

- `tests/unit/` — não dependem das fixtures; constroem CSVs sintéticos em
  diretório temporário. Cobrem domínio (guardrails, agregação, diagnóstico,
  simulação), portas, adapters, pipeline ADK, prompts, empacotamento e API.
- `tests/integration/` — usam as fixtures reais e **se auto-pulam** quando
  elas faltam ou quando não há ADC (`DW_BACKEND=bigquery`). Compara BigQuery ×
  fixtures campo a campo e exercita o chat com card.

Marcador `integration` está registrado em `pyproject.toml`.

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/pytest
```

### 7.3 Empacotamento

`pyproject.toml` declara em `[tool.hatch.build.targets.wheel]`:

```toml
artifacts = ["src/kam_agent/templates/*.html", "src/kam_agent/prompts/*.txt"]
```

`artifacts` (e não `force-include`) marca os arquivos como parte do pacote e os
exime do filtro de VCS. O `Dockerfile` é multi-stage; o estágio de runtime traz
o Chromium do Playwright (`playwright install --with-deps`, antes do `USER app`)
e escuta em `PORT` (default 8080).

### 7.4 Deploy

Dois passos, com permissões distintas:

1. **`deploy/provision.sh`** (idempotente, exige `roles/owner`) — habilita as 6
   APIs (`run`, `cloudbuild`, `artifactregistry`, `firestore`, `bigquery`,
   `aiplatform`), cria o Firestore Native, o repositório do Artifact Registry e
   a service account `kam-copiloto@<projeto>.iam.gserviceaccount.com` com
   `datastore.user`, `bigquery.dataViewer`, `bigquery.jobUser`,
   `aiplatform.user`. Com `--operator-email`, concede os papéis de deploy.
2. **`deploy/deploy.sh`** — pré-checa a service account (falha em segundos se
   ela não existe) e usa `gcloud run deploy --source .` (Cloud Build constrói a
   imagem do `Dockerfile`), com as variáveis de `deploy/cloudrun.yaml`
   (`DW_BACKEND=bigquery`, `LLM_BACKEND=vertexai`, `RENDERER_BACKEND=playwright`,
   `MEMORY_BACKEND=firestore`). Ao final valida `GET /health`.

`deploy/cloudrun.yaml` documenta limites de recurso (1 GiB, 1 CPU, concorrência
8, timeout 120 s, mínimo 1 instância para evitar cold start de Chromium) e as
permissões necessárias.