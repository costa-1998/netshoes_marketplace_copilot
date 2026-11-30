# Proposal: BigQuery Production Adapter

## Why

O `BigQuerySellerAdapter` é o único stub que resta no projeto: levanta
`NotImplementedError` em toda leitura, e por isso o `/health` com
`DW_BACKEND=bigquery` reporta `degradado` e o copiloto só funciona sobre as
fixtures CSV. Enquanto isso, as tabelas já existem e estão carregadas no
ambiente provisionado:

- `pdia0024.netshoes_marketplace_copiloto.seller_master` — 5 linhas, 9 colunas
- `pdia0024.netshoes_marketplace_copiloto.seller_sku_sales` — 1.050 linhas, 36 colunas

Os schemas foram conferidos contra as fixtures: os números batem exatamente
(GMV do seller `10024` = R$ 154.841,96; 210 linhas; 15 SKUs filhos; janela de
14 a 27/11). Ou seja, a fonte de produção já está pronta; falta o código que a lê.

Além disso, a configuração atual aponta para um lugar que não existe:

| Campo | Default atual | Realidade |
| :--- | :--- | :--- |
| `bq_dataset` | `netshoes_kam_analytics` | os dados estão em `netshoes_marketplace_copiloto` |
| `bq_view_child_sku` | `vw_seller_performance_child_sku` | não existe; as tabelas são `seller_sku_sales` e `seller_master` |

## What Changes

1. **Configuração** — defaults do BigQuery passam a refletir o ambiente
   provisionado (`bq_project_id` → `gcp_project_id`, dataset
   `netshoes_marketplace_copiloto`, `bq_table_master`, `bq_table_sales`),
   substituindo `bq_view_child_sku`/`vw_seller_performance_child_sku`.
   `DW_BACKEND` continua `mock` por default, para CI e execução offline.
2. **Adapter real** — `adapters/bigquery_adapter.py` implementa
   `SellerDataPort` sobre `google-cloud-bigquery`, com cliente injetável,
   identificadores validados por regex, queries parametrizadas e mapeamento
   Pydantic das 9/36 colunas.
3. **Health check** — com `DW_BACKEND=bigquery`, o `/health` faz uma checagem
   leve (`SELECT 1`) e reporta o estado real, degradando sem derrubar o servidor.
4. **Testes** — suíte unitária com cliente dublado (sem GCP) e um teste de
   integração real auto-pulável que compara o diagnóstico do BigQuery com o
   das fixtures.

## Impact

- **Specs afetadas:** `seller-data` (MODIFIED — fonte real e falha de origem),
  `chat-api` (MODIFIED — health passa a refletir o BigQuery real).
- **Arquivos novos:** `adapters/bigquery_adapter.py`, testes.
- **Arquivos removidos:** `adapters/bigquery_seller_data.py` (substituído).
- **Arquivos alterados:** `config.py`, `.env.example`, `adapters/factory.py`,
  `api/routes.py`, `README.md`, testes que importam o adapter.
- **Sem migração de dados:** as tabelas já estão carregadas e com o schema certo.
- **Sem quebra de contrato:** `DW_BACKEND=mock` continua sendo o default e o
  caminho dos testes; nenhum campo de `Settings` some sem alias.

## Non-Goals

- Implementar a `vw_seller_performance_child_sku` ou qualquer view: a change
  lê as tabelas físicas que existem.
- Cache, paginação ou streaming de resultados: a janela é de 14 dias e o
  volume por seller é de centenas de linhas.
- Escrever no BigQuery: o copiloto é somente leitura.
- Migrar a memória de sessão para Redis.
- Trocar `sqlglot` por outro validador: a validação de identificador desta
  change é por regex de allowlist, mais restrita que AST, e não precisa de
  parser (ver design D3).