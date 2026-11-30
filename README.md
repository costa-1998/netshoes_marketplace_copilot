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
├── domain/          # enums, modelos Pydantic, guardrails puros, exceções,
│                    # aggregation (consolidação), diagnostic_engine, price_simulation
├── ports/           # SellerDataPort, SessionMemoryPort (Protocol)
├── adapters/        # schema_mapping, mock CSV, BigQuery stub, memória, factory
├── tools/           # ferramentas determinísticas (seller do estado, não do prompt):
│                    # seller_performance, gargalo, diagnostico, simulador
├── agents/          # estado, roteador, grafo LangGraph
└── api/             # schemas, dependências, rotas, app
```

O pacote `domain/` não importa `fastapi`, `langgraph`, `google.cloud` nem `pydantic_settings`
— há teste dedicado garantindo esse isolamento.