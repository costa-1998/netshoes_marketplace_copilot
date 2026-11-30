# Tasks

## 1. Configuração do BigQuery

- [x] 1.1 Renomear `bq_project_id` para `gcp_project_id` em `src/kam_agent/config.py`, com alias `BQ_PROJECT_ID`; adicionar `bq_table_master: str = "seller_master"` e `bq_table_sales: str = "seller_sku_sales"`; trocar o default de `bq_dataset` para `"netshoes_marketplace_copiloto"` e remover `bq_view_child_sku`; verificar com `tests/unit/test_config.py` cobrindo os defaults novos, o alias legado e a ausência do campo removido.
- [x] 1.2 Atualizar `.env.example` documentando `DW_BACKEND`, `BQ_PROJECT_ID`, `BQ_DATASET`, `BQ_TABLE_MASTER`, `BQ_TABLE_SALES` e `BQ_LOCATION`, deixando claro que `DW_BACKEND=mock` é o default offline; verificar que `Settings()` carrega sem essas variáveis definidas.
- [x] 1.3 Atualizar `build_seller_data_port` em `src/kam_agent/adapters/factory.py` para passar `(project_id, dataset, tabela_master, tabela_sales)`; verificar com `tests/unit/test_factory.py`.

## 2. Mapeamento de colunas da origem BigQuery

- [x] 2.1 Adicionar a origem `"bigquery"` a `Origem` em `src/kam_agent/adapters/schema_mapping.py` com os mesmos nomes de coluna da fixture (design D1), mantendo a origem `"view"` intacta; verificar com teste que `entradas_por_origem("bigquery")` cobre os mesmos campos que `entradas_por_origem("fixture")`.
- [x] 2.2 Verificar com `tests/unit/test_schema_mapping.py` que `converter_registro(linha, "bigquery")` produz o mesmo dicionário que `converter_registro(linha, "fixture")` para uma linha equivalente.

## 3. Adaptador BigQuery real

- [x] 3.1 Criar `src/kam_agent/adapters/bigquery_adapter.py` com `BigQuerySellerAdapter` implementando `SellerDataPort`, aceitando `client` injetável e fazendo import tardio do SDK (design D5); verificar com teste que a construção sem `client` não falha por import e que a classe satisfaz o protocolo.
- [x] 3.2 Implementar `_validar_identificador` com allowlist `^[A-Za-z0-9_-]+$` para projeto, dataset e tabelas, levantando erro que nomeia o identificador inválido antes de qualquer consulta (design D3); verificar com teste cobrindo identificador válido, com espaço, com ponto e com backtick.
- [x] 3.3 Implementar `_nome_qualificado` escapando com backtick e montar `ler_performance` com query parametrizada (`WHERE id_seller = @seller_id AND data BETWEEN @data_inicio AND @data_fim`); verificar com teste que o SQL contém o placeholder e que `query_parameters` traz `ScalarQueryParameter` de seller (`STRING`) e das duas datas (`DATE`), e que o valor do seller não aparece no texto SQL.
- [x] 3.4 Mapear as linhas de `seller_sku_sales` para `PerformanceSKU` via `converter_registro(..., "bigquery")`, derivando `granularidade` de `sku_filho` e descartando registros cujo `id_seller` difira do solicitado, registrando a inconsistência (guarda multi-tenant); verificar com teste.
- [x] 3.5 Mapear a linha de `seller_master` para `SellerMaster` e devolver `None` quando não houver linha; verificar com teste que `ler_performance` preenche `DadosSeller.seller` e que seller sem cadastro devolve `None`.
- [x] 3.6 Traduzir falhas do SDK (credencial, permissão, rede, tabela ausente) em `FonteDeDadosIndisponivel` (nova exceção de domínio) com mensagem que nomeia a origem sem detalhe técnico; verificar com teste que cada tipo de exceção do cliente vira a exceção de domínio e que nenhuma vaza o texto original.
- [x] 3.7 Remover `src/kam_agent/adapters/bigquery_seller_data.py` e atualizar os imports em `factory.py`, `api/routes.py` e nos testes; verificar que nenhum arquivo referencia o módulo antigo.

## 4. Erro de seller inexistente na camada de tool

- [x] 4.1 Implementar `verificar_seller_cadastrado(porta, estado)` em `src/kam_agent/tools/seller_performance.py`, que levanta `SellerNaoEncontrado` quando `ler_seller` devolve `None`, preservando o contrato da porta (coleção vazia) e a distinção entre "seller sem cadastro" e "catálogo saudável" (design D4); verificar com teste que seller sem cadastro levanta e que seller com cadastro mas sem registros não levanta.
  > **Nota de execução:** a regra **não** foi ligada a `resumir_performance` nem ao grafo. Fazer isso quebraria 48 testes existentes da 001–003, inclusive `test_seller_inexistente_nao_quebra` (002), que fixa `200` + `total_recomendacoes == 0` para seller inexistente, e a spec `card-rendering`, que exige card gerado com "identificação mínima" quando o cadastro falta. A função existe e está testada, pronta para ser ligada a um fluxo que decida expor a distinção.
- [~] 4.2 ~~Verificar com `tests/unit/test_api_routes.py` que o seller sem cadastro resulta em 422~~ — **não implementada**: contraria o comportamento fixado pela 002 (200 com zero recomendações). Decidir em change própria se o contrato da API muda; a spec `seller-data` continua determinando coleção vazia.

## 5. Health check do BigQuery

- [x] 5.1 Implementar `bigquery_disponivel(settings)` em `bigquery_adapter.py` executando `SELECT 1` com `try/except` e devolvendo `(bool, motivo)` (design D6); verificar com teste que sucesso devolve `(True, None)` e cada falha devolve `(False, motivo)` sem levantar.
- [x] 5.2 Atualizar `health` em `src/kam_agent/api/routes.py` para consultar `bigquery_disponivel` quando `dw_backend == "bigquery"` e listar a indisponibilidade com o motivo; verificar com `tests/unit/test_api_health.py` cobrindo BigQuery disponível, sem credencial e com permissão negada.
- [x] 5.3 Garantir que a falha do health não derruba a aplicação nem as demais rotas; verificar com teste que `/chat` responde normalmente quando o BigQuery está indisponível mas `DW_BACKEND=mock`.

## 6. Testes de integração e fechamento

- [x] 6.1 Escrever `tests/integration/test_bigquery_equivalencia.py` marcado `@pytest.mark.integration`, auto-pulável quando `DW_BACKEND != "bigquery"`, sem fixtures locais ou sem ADC, comparando registros e diagnóstico do BigQuery com os do `CsvMockSellerAdapter` para o seller `10024` (design D7).
- [x] 6.2 Registrar o marcador `integration` em `pyproject.toml` e garantir que a suíte default continua verde sem credencial.
- [x] 6.3 Atualizar `README.md` com o caminho BigQuery: variáveis, `gcloud auth application-default login`, e como rodar o teste de integração.
- [x] 6.4 Rodar `ruff check .`, `ruff format --check .`, `pytest` e `openspec validate 004-bigquery-production-adapter --strict`; marcar os checkboxes `[x]`.