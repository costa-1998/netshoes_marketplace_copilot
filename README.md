# netshoes_marketplace_copilot

Agente KAM Virtual para sellers Long Tail da Netshoes: diagnostica gargalos no nível de SKU
filho, simula impacto financeiro de ajuste de preço e devolve no máximo três recomendações
priorizadas.

A constituição do projeto (regras de negócio inegociáveis, stack travada, arquitetura) está em
`openspec/project.md`. A change que criou esta fundação está em
`openspec/changes/001-core-contracts-and-skeleton/`.

## Índice de leitura

| O que você procura | Onde está |
| :--- | :--- |
| Como o sistema é montado, do HTTP ao card (fluxo, portas, regras, prompts, deploy) | [`docs/ARQUITETURA_TECNICA.md`](docs/ARQUITETURA_TECNICA.md) |
| Instrução do orquestrador (classificação de intenção) | [`src/kam_agent/prompts/router_instructions.txt`](src/kam_agent/prompts/router_instructions.txt) |
| Instrução do redator (persona Nath, antivaguidão, lentes, caixa preta) | [`src/kam_agent/prompts/kam_consultative_instructions.txt`](src/kam_agent/prompts/kam_consultative_instructions.txt) |
| Instrução do contato proativo (abertura curta com gancho) | [`src/kam_agent/prompts/outreach_instructions.txt`](src/kam_agent/prompts/outreach_instructions.txt) |
| Regras de negócio inegociáveis | [`openspec/project.md`](openspec/project.md) |
| Contratos por capacidade | [`openspec/specs/`](openspec/specs/) |
| Dicionário de dados da origem | [`docs/reference/dicionario_de_dados_copiloto_seller_sku_diario.md`](docs/reference/dicionario_de_dados_copiloto_seller_sku_diario.md) |

As instruções do modelo são arquivos `.txt` do pacote, carregados por
`kam_agent.prompts.carregar` (`src/kam_agent/prompts/loader.py`). Editar um
prompt não exige tocar em Python; os placeholders (`{intencao}`, `{contexto}`,
etc.) são validados na carga. Os arquivos viajam no wheel porque estão
declarados em `artifacts` no `pyproject.toml`.

## Requisitos

- Python 3.11–3.13
- Dependências de `pyproject.toml`

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

## Execução offline (sem credencial GCP)

O backend `mock` lê as fixtures CSV locais e não faz nenhuma chamada de rede. É o caminho
usado pelos testes.

```bash
cp .env.example .env
# no .env, ajuste:
#   DW_BACKEND=mock
```

As fixtures vivem em `tests/fixtures/` e **estão no `.gitignore`** — não são versionadas. Para
regenerá-las:

```bash
.venv/bin/python scripts/generate_synthetic_data.py
```

## Subir a API

```bash
DW_BACKEND=mock .venv/bin/uvicorn kam_agent.api.app:app --reload
```

Endpoints:

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `GET` | `/health` | Backends em uso e dependências indisponíveis |
| `POST` | `/chat` | Conversa com o copiloto |
| `POST` | `/outreach` | Contato proativo: a Nath abre a conversa |
| `GET` | `/simulador` | Demo em mockup de smartphone, com painel de controles |
| `GET` | `/simulador` | Página de demonstração (com o botão "Contato proativo") |

O `POST /chat` recebe `{"mensagem": "..."}`. O seller **nunca** vem do corpo: use o header
`X-Seller-Id` (ou `X-Sessao` para reaproveitar uma sessão).

A resposta traz `sessao_id` no corpo **e** no header `X-Sessao`. Quem inicia a conversa sem
enviar `X-Sessao` recebe o identificador gerado e pode continuar o histórico no turno seguinte
mandando só esse valor — sem reenviar `X-Seller-Id`:

```bash
curl -s http://127.0.0.1:8000/health

# Contato proativo: diagnóstico, plano na sessão e mensagem de abertura.
# O corpo é opcional: {"ocasiao": "black_friday"} força a ocasião comercial;
# sem corpo, ela é inferida pela data.
SESSAO=$(curl -s -X POST http://127.0.0.1:8000/outreach \
  -H 'X-Seller-Id: 10026' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["sessao_id"])')

# O turno seguinte aprofunda o gargalo escolhido, sem reler a origem.
curl -s -X POST http://127.0.0.1:8000/chat \
  -H 'Content-Type: application/json' -H "X-Sessao: $SESSAO" \
  -d '{"mensagem":"vamos focar no primeiro"}'

curl -s -X POST http://127.0.0.1:8000/chat \
  -H 'Content-Type: application/json' \
  -H 'X-Seller-Id: 10024' \
  -d '{"mensagem": "quero ver meu diagnostico"}'
```

```bash
# Primeiro turno sem X-Sessao: a resposta traz o identificador.
SESSAO=$(curl -s -X POST http://127.0.0.1:8000/chat \
  -H 'Content-Type: application/json' -H 'X-Seller-Id: 10024' \
  -d '{"mensagem":"quais minhas oportunidades?"}' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["sessao_id"])')

# Segundo turno: só a sessão basta.
curl -s -X POST http://127.0.0.1:8000/chat \
  -H 'Content-Type: application/json' -H "X-Sessao: $SESSAO" \
  -d '{"mensagem":"e o preco do C79-160B-004-39?"}'
```

## Backend de dados: BigQuery

As tabelas do ambiente provisionado são:

- `pdia0024.netshoes_marketplace_copiloto.seller_master_V1` (10 colunas, 4.060 sellers)
- `pdia0024.netshoes_marketplace_copiloto.seller_sku_sales_V1` (36 colunas, 107.159 linhas)

A `_V1` é a tabela publicada e é a origem padrão desde a change 017. Ela difere
das tabelas de protótipo em três pontos, todos tratados no mapeamento:
`prazo_medio_envio` → `prazo_medio_de_envio`, `taxa_conversao` →
`taxa_de_conversao`, e as colunas percentuais (`percentual_de_comissao`,
`rentabilidade`, `taxa_de_conversao`, `buybox_win_rate`) vêm em pontos e são
normalizadas para fração na leitura.

Configuração (defaults já apontam para elas):

```bash
DW_BACKEND=bigquery
GCP_PROJECT_ID=pdia0024          # BQ_PROJECT_ID ainda é aceito como alias
BQ_DATASET=netshoes_marketplace_copiloto
BQ_TABLE_MASTER=seller_master_V1
BQ_TABLE_SALES=seller_sku_sales_V1
BQ_LOCATION=US
```

Credencial (uma vez por máquina, interativo):

```bash
gcloud auth application-default login
```

Subir a API lendo do BigQuery:

```bash
DW_BACKEND=bigquery .venv/bin/uvicorn kam_agent.api.app:create_app --factory --port 8000
```

O `/health` executa um `SELECT 1` e reporta o estado real do BigQuery. Sem
credencial ele responde `status: degradado` nomeando o motivo, sem derrubar o
serviço.

### Teste de integração real

Verifica as invariantes da leitura real da `_V1` para o seller `7863`:
percentual chega ao domínio em fração, nenhum diagnóstico tem impacto negativo,
o guardrail de rentabilidade reprova ao menos uma simulação (prova que não está
desligado pela escala) e o gargalo logístico é classificável. Pula sozinho
quando `DW_BACKEND` não é `bigquery` ou quando não há ADC:

```bash
DW_BACKEND=bigquery .venv/bin/pytest tests/integration/test_bigquery_equivalencia.py -v
```

> **Atenção ao valor de GMV.** A API usa `date.today()` como fim da janela de
> 14 dias. As fixtures terminam em 2026-11-27, então o GMV depende do dia em
> que se roda: `data_fim=2026-11-27` dá R$ 165.013,94; `2026-11-29` dá
> R$ 154.841,96; `2026-11-30` dá R$ 142.304,12. O teste de integração fixa
> `DATA_FIM = 2026-11-27` justamente para ser reproduzível.

## Backends de LLM e de renderização

Dois backends são escolhidos por variável de ambiente, ambos com default `mock` para rodar
offline (é o que o CI usa):

| Variável | Valores | Default | O que exige |
| :--- | :--- | :--- | :--- |
| `LLM_BACKEND` | `mock`, `vertexai` | `mock` | `mock`: nada. `vertexai`: Application Default Credentials e `GOOGLE_CLOUD_PROJECT`. |
| `RENDERER_BACKEND` | `mock`, `playwright` | `mock` | `mock`: nada (não gera imagem). `playwright`: Chromium instalado. |

- **`LLM_BACKEND=mock`** usa um `BaseLlm` determinístico (`MockKamLlm`): interpreta pelo
  roteador e redige por template. Não abre socket. Roda no **mesmo** `Workflow` e no **mesmo**
  `Runner` do Google ADK que o modo real — o mock não é um caminho paralelo.
- **`LLM_BACKEND=vertexai`** usa `gemini-2.5-flash` (via `google.adk.models.Gemini`) tanto para
  interpretar quanto para redigir, com Structured Output. O modelo escolhe a intenção e a
  ferramenta; **números, guardrails e o Top 3 vêm sempre das ferramentas determinísticas**. A
  redação é descartada no `after_model_callback` se citar número fora do conjunto auditado ou
  termo interno.

  O orquestrador é configurável por `LLM_MODEL_ORCHESTRATOR`. O default é `gemini-2.5-flash`
  porque `gemini-2.5-pro` responde `404 NOT_FOUND` em `us-central1` no projeto provisionado;
  sobrescreva apenas se o tier Pro estiver habilitado no seu projeto. Atenção: `models.list()`
  do SDK lista o **catálogo** de modelos, não o que o projeto tem liberado — a checagem tem de
  ser uma chamada real.
- **`RENDERER_BACKEND=mock`** devolve `card_png_base64: null` — sem Chromium, sem PNG.
- **`RENDERER_BACKEND=playwright`** gera o card PNG de 600px com Chromium headless.

Instalar o Chromium (só uma vez por máquina):

```bash
.venv/bin/playwright install chromium
```

Trocar os backends:

```bash
# LLM remoto, card local
LLM_BACKEND=vertexai RENDERER_BACKEND=mock .venv/bin/uvicorn kam_agent.api.app:app

# Card real: exige Chromium instalado
RENDERER_BACKEND=playwright .venv/bin/uvicorn kam_agent.api.app:app
```

O `GET /health` reporta `llm_backend` e `renderer_backend` e nomeia a dependência
indisponível quando o backend remoto não pode ser inicializado — por exemplo
`renderer_backend=playwright (Chromium ausente; rode 'playwright install chromium')` ou
`llm_backend=vertexai (Application Default Credentials ausente; ...)`. A resposta textual do
`/chat` continua operante nesses casos.

Com `RENDERER_BACKEND=playwright` e Chromium presente, o `POST /chat` inclui
`card_png_base64` (PNG em base64) quando há recomendações. Sem recomendações, ou com o
renderer `mock`, o campo é `null`. O card exibe receita (GMV), unidades vendidas e a
participação do Top 3 na receita — nunca conversão, rentabilidade, margem ou comissão.

## Sessão: memória do processo ou Firestore

| `MEMORY_BACKEND` | Onde guarda | Quando usar |
| :--- | :--- | :--- |
| `memory` (default) | Dicionário do processo | Execução local, testes, CI. Não sobrevive a restart. |
| `firestore` | Coleção do Firestore | Produção. Sobrevive a restart e é compartilhado entre instâncias. |

O `memory` **não serve em produção**: o Cloud Run escala horizontalmente e recicla instâncias,
então o turno 2 pode cair numa instância que nunca viu o turno 1 — o seller perde o fio da
conversa sem receber erro.

O isolamento é por seller: a sessão pertence ao seller que a originou e o armazenamento recusa
servi-la a outro, mesmo que o `sessao_id` seja conhecido. A chave interna compõe
`id_seller + sessao_id`, então dois sellers podem usar o mesmo identificador sem colidir.

## Deploy no Cloud Run

O `Dockerfile` é multi-stage e traz o Chromium do Playwright com as bibliotecas de sistema —
`playwright install --with-deps` roda **antes** do `USER app`, porque precisa de root. O
processo roda como usuário sem privilégio (UID 1000) e escuta em `PORT` (default 8080).

```bash
# Build e execução local do contêiner
docker build -t kam-copiloto .
docker run --rm -p 8080:8080 \
  -e DW_BACKEND=mock -e LLM_BACKEND=mock -e RENDERER_BACKEND=playwright \
  kam-copiloto
curl -s http://127.0.0.1:8080/health
```

Deploy em dois passos, com responsabilidades e permissões distintas:

```bash
# 1. Provisionar o ambiente (uma vez por projeto). Exige roles/owner.
deploy/provision.sh --operator-email pessoa@empresa.com

# 2. Deploy. Exige apenas os papéis de deploy.
deploy/deploy.sh
```

**`deploy/provision.sh`** é idempotente — pode rodar quantas vezes for preciso. Ele habilita
as 6 APIs (`run`, `cloudbuild`, `artifactregistry`, `firestore`, `bigquery`, `aiplatform`),
cria o banco Firestore Native `(default)` em `us-central1`, o repositório do Artifact Registry
e a service account `kam-copiloto@<projeto>.iam.gserviceaccount.com` com os papéis mínimos
(`datastore.user`, `bigquery.dataViewer`, `bigquery.jobUser`, `aiplatform.user`). Com
`--operator-email`, concede a essa pessoa os papéis de deploy (`run.admin`,
`cloudbuild.builds.editor`, `iam.serviceAccountUser`, `artifactregistry.writer`,
`datastore.user`).

| Variável | Default | Para quê |
| :--- | :--- | :--- |
| `GCP_PROJECT_ID` | `pdia0024` | Projeto dos recursos |
| `GCP_REGION` | `us-central1` | Região do banco e do repositório |
| `SERVICE_ACCOUNT_NAME` | `kam-copiloto` | Nome da service account |

**`deploy/deploy.sh`** verifica antes de tudo se a service account existe, e aborta com a
instrução de rodar `provision.sh` quando não existe — falhando em segundos em vez de no meio
do Cloud Build. Depois usa `gcloud run deploy --source .`, que constrói a imagem a partir do
`Dockerfile` via Cloud Build, e valida o `/health` ao final.

`deploy/cloudrun.yaml` documenta cada variável de ambiente, os limites de recurso e as
permissões necessárias.

## Rodar os testes

```bash
.venv/bin/pytest
```

- Testes unitários: `tests/unit/` — não dependem das fixtures; constroem CSVs sintéticos em
  diretório temporário.
- Teste de integração: `tests/integration/` — usa as fixtures reais e **se auto-pula** quando
  elas estão ausentes (caso do CI).

## Consolidar e diagnosticar offline

Os motores determinísticos da change 002 rodam sobre as fixtures, sem GCP e sem LLM:

```bash
PYTHONPATH=src .venv/bin/python -c "
from datetime import date
from kam_agent.adapters.mock_seller_data import CsvMockSellerAdapter
from kam_agent.tools.diagnostico import diagnosticar_catalogo_do_seller

porta = CsvMockSellerAdapter(
    caminho_dados='tests/fixtures/seller_sku_sales.csv',
    caminho_master='tests/fixtures/seller_master.csv',
)
for d in diagnosticar_catalogo_do_seller(porta, {'id_seller': '10024'}, date(2026, 11, 27)):
    print(d.sku_filho, d.gargalo.value, d.severidade.value, d.impacto_mensal_estimado)
"
```

- `domain/aggregation.py` — `consolidar_janela` soma as **métricas de fluxo** (unidades,
  receita, funil) e lê as **métricas de estado** (estoque, cobertura, preço, Buy Box) do último
  snapshot da janela.
- `domain/diagnostic_engine.py` — `diagnosticar_catalogo` transforma cada SKU consolidado em
  gargalo, severidade, ação e **impacto mensal em R$/30 dias** com fórmula declarada por
  gargalo, além do **delta percentual** frente ao vencedor da Buy Box e da **participação do
  SKU na receita**. A simulação de preço (`domain/price_simulation.py`) calcula o preço-piso
  que sustenta a rentabilidade mínima e bloqueia redução com estoque próprio ativo ou ruptura
  de Curva A.
- **Zero e nulo não são medição** (change 014) — em preço, prazo, cobertura e receita, valor
  ausente, zero ou negativo é dado não preenchido e a regra resulta em *não avaliável*. Em
  contagem (estoque, cancelamentos, funil) e em diferença (desvio de preço e de prazo), zero
  continua sendo informação.
- **Sigilo das métricas da plataforma** — rentabilidade, margem, comissão, conversão e volume
  absoluto de navegação orientam a decisão e não aparecem no card, no contexto do modelo nem
  no texto. A orientação usa delta percentual, variação percentual e participação na receita.
  O estoque próprio da Netshoes trava a ação de preço em silêncio: a razão nunca é explicada
  ao seller.

### Identidade, agrupamento e crescimento (change 015)

- **Todo produto é citado como `Nome (SKU)`** — no chat, na ficha técnica, na abertura
  proativa e no card PNG. Sem o nome no contexto, a referência é `(SKU)`, nunca o código nu:
  `apresentacao.identidade_produto` é a única função que monta essa forma.
- **Agrupamento de ações idênticas** — `domain/agrupamento.py` é camada de apresentação sobre
  o Top 3: três SKUs que pedem o mesmo ajuste viram **uma** ação, com o impacto individual de
  cada um e o combinado. O impacto combinado fica ausente quando algum item não foi medido, e
  o limite de três recomendações não muda.
- **Percentual exato de ajuste** — `apresentacao.frase_ajuste_percentual` transforma o delta
  já auditado na frase de competitividade ("reduza o preço em **7,5%** para igualar a oferta
  vencedora"). Só aparece quando a simulação de preço aprova o corte.
- **Ascensão de Curva B** — `domain/ascensao.py` avalia SKUs de Curva B **sem gargalo** que
  reúnam dois de três sinais medidos (crescimento de navegação, participação na receita, gap
  de preço até o vencedor). A oportunidade aparece como alavanca de crescimento, em seção
  separada do Top 3, **sem impacto em reais**.
- **Calendário comercial** — `domain/calendario_comercial.py` infere a ocasião pela data
  (rotina de segunda, 11/11, Dia das Mães, Dia dos Pais, Black Friday, Natal, Dia do
  Consumidor) e cruza categoria e nome dos SKUs para destacar os produtos com maior potencial
  no pico de procura. `POST /outreach` aceita `{"ocasiao": "..."}` opcional, que prevalece
  sobre a data.

### Dados reais e tom da Nath (change 017)

- **Origem é a tabela publicada** — `seller_master_V1` e `seller_sku_sales_V1` (4.060 sellers,
  107.159 linhas). Duas colunas mudam de nome na V1 e são mapeadas explicitamente:
  `prazo_medio_de_envio` e `taxa_de_conversao`.
- **Unidade percentual normalizada na leitura** — a V1 entrega percentual em pontos; o domínio
  trabalha em fração. A escala é declarada por coluna (`EntradaMapeamento.escala`), nunca
  inferida do valor. Sem isso, o piso de rentabilidade fica inoperante e o gargalo logístico
  deixa de disparar.
- **Nome da loja é marca, nunca razão social nem documento** — `apresentacao.nome_exibicao`
  prefere o nome fantasia quando ele é nome de marca, rejeita documento fiscal (contando
  dígitos, para pegar o mascarado) e marcador societário, e cai para o nome do seller. Nos
  4.060 sellers reais, nenhum nome exibido traz documento ou razão social.
- **Tom da Nath documentado e verificado** — `docs/TOM_NATH_NETSHOES.md` é a referência;
  `validar_tom_da_redacao` reprova vocabulário proibido e abreviação informal na saída do
  modelo, com correspondência sensível a caixa para não colidir com nome de produto.
- **Presets do simulador com dado real** — `10024`, `7863`, `1202`, `14272` e `17036`.

## Qualidade

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
```

## Arquitetura

```
src/kam_agent/
├── config.py        # Settings (pydantic-settings), backends validados
├── apresentacao.py  # formatação pt-BR e KPIs agregados (card e redação)
├── domain/          # enums, modelos Pydantic, guardrails puros, exceções,
│                    # aggregation (consolidação), diagnostic_engine, price_simulation,
│                    # agrupamento (ações idênticas), ascensao (Curva B),
│                    # calendario_comercial (ocasião + produtos sazonais)
├── ports/           # SellerDataPort, SessionStorePort, RendererPort
├── adapters/        # schema_mapping, mock CSV, bigquery_adapter, sessão, factory,
│                    # adk_llm (MockKamLlm + Gemini), adk_session, llm_validation,
│                    # card_renderer
├── prompts/         # instruções do modelo em .txt + loader (importlib.resources)
├── templates/       # recommendation_card.html (card de 600px), whatsapp_simulator.html
├── tools/           # ferramentas determinísticas (seller do estado, não do prompt):
│                    # seller_performance, gargalo, diagnostico, simulador
├── agents/          # estado, roteador, contexto, adk_pipeline (Google ADK:
│                    # validar→rotear→especialista→consolidar→redigir→renderizar),
│                    # adk_tools (tools determinísticas), graph (etapas puras + fachada)
└── api/             # schemas, dependências, rotas, app
```

O pacote `domain/` não importa `fastapi`, `google.adk`, `google.cloud` nem `pydantic_settings`
— há teste dedicado garantindo esse isolamento.

A orquestração é um `Workflow` do **Google ADK** (`google-adk`), com os agentes
`LlmAgent` (`rotear`, `redigir`), as tools determinísticas `FunctionTool` e a
auditoria anti-alucinação no `after_model_callback`. O modo `LLM_BACKEND=mock`
usa um `BaseLlm` determinístico no mesmo `Runner`, e a sessão é uma ponte para
o `SessionStorePort` — não um `InMemorySessionService`.