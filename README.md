# netshoes_marketplace_copilot

Agente KAM Virtual para sellers Long Tail da Netshoes: diagnostica gargalos no nível de SKU
filho, simula impacto financeiro de ajuste de preço e devolve no máximo três recomendações
priorizadas.

A constituição do projeto (regras de negócio inegociáveis, stack travada, arquitetura) está em
`openspec/project.md`. A change que criou esta fundação está em
`openspec/changes/001-core-contracts-and-skeleton/`.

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

O `POST /chat` recebe `{"mensagem": "..."}`. O seller **nunca** vem do corpo: use o header
`X-Seller-Id` (ou `X-Sessao` para reaproveitar uma sessão).

```bash
curl -s http://127.0.0.1:8000/health

curl -s -X POST http://127.0.0.1:8000/chat \
  -H 'Content-Type: application/json' \
  -H 'X-Seller-Id: 10024' \
  -d '{"mensagem": "quero ver meu diagnostico"}'
```

Com `DW_BACKEND=bigquery`, o `/health` responde `status: degradado` nomeando o adapter
BigQuery, que é um stub explícito nesta change e levanta `NotImplementedError`.

## Backend de dados: BigQuery

As tabelas do ambiente provisionado são:

- `pdia0024.netshoes_marketplace_copiloto.seller_master` (9 colunas)
- `pdia0024.netshoes_marketplace_copiloto.seller_sku_sales` (36 colunas)

Configuração (defaults já apontam para elas):

```bash
DW_BACKEND=bigquery
GCP_PROJECT_ID=pdia0024          # BQ_PROJECT_ID ainda é aceito como alias
BQ_DATASET=netshoes_marketplace_copiloto
BQ_TABLE_MASTER=seller_master
BQ_TABLE_SALES=seller_sku_sales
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

Compara as duas origens campo a campo (registros, `seller_master`,
diagnóstico consolidado e Top 3) para o seller `10024`. Pula sozinho quando
`DW_BACKEND` não é `bigquery`, quando faltam as fixtures ou quando não há ADC:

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

- **`LLM_BACKEND=mock`** interpreta a mensagem pelo roteador determinístico e redige por
  template. Não abre socket. O comportamento é idêntico ao da change 002.
- **`LLM_BACKEND=vertexai`** usa `gemini-2.5-flash` tanto para interpretar quanto para redigir,
  via Structured Output. O modelo escolhe a intenção e a ferramenta; **números, guardrails e o
  Top 3 vêm sempre das ferramentas determinísticas**. A redação é descartada se citar número
  fora do conjunto auditado.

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
renderer `mock`, o campo é `null`.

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
  gargalo. A simulação de preço (`domain/price_simulation.py`) calcula o preço-piso que
  sustenta `rentabilidade > 0.05` e bloqueia redução com 1P ativo ou ruptura de Curva A.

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
│                    # aggregation (consolidação), diagnostic_engine, price_simulation
├── ports/           # SellerDataPort, SessionMemoryPort, LLMPort, RendererPort
├── adapters/        # schema_mapping, mock CSV, bigquery_adapter, memória, factory,
│                    # vertex_ai_adapter (+ mock), llm_validation, card_renderer
├── templates/       # recommendation_card.html (card de 600px)
├── tools/           # ferramentas determinísticas (seller do estado, não do prompt):
│                    # seller_performance, gargalo, diagnostico, simulador
├── agents/          # estado, roteador, grafo LangGraph (validar→rotear→especialista→
│                    # consolidar→renderizar)
└── api/             # schemas, dependências, rotas, app
```

O pacote `domain/` não importa `fastapi`, `langgraph`, `google.cloud` nem `pydantic_settings`
— há teste dedicado garantindo esse isolamento.