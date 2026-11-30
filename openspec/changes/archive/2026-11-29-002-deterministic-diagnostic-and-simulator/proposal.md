# Proposal

## Why

A change 001 entregou contratos, guardrails como funções puras e um especialista substituto que apenas atribui impacto fixo por tipo de gargalo — números inventados, não derivados do dado. O grafo analisa registro a registro, então um SKU com 14 linhas diárias pode virar 14 recomendações distintas e o "impacto" não tem relação com a receita real do seller. Sem consolidação temporal e sem um motor que calcule impacto a partir da janela, o Top 3 não é auditável: não se consegue reconstruir por que um SKU ficou em primeiro.

Esta change fecha essa lacuna com três motores determinísticos — consolidação temporal, diagnóstico com impacto financeiro em R$/30 dias e simulador de preço com preço-piso — e liga o resultado ao grafo, ainda sem chamada ao Vertex AI.

## What Changes

- **Novo `src/kam_agent/domain/aggregation.py`**: consolida a janela histórica (default 14 dias) de `PerformanceSKU` por `(id_seller, sku_filho)` em `SkuFilhoConsolidado` — soma métricas de fluxo, recalcula taxas (`taxa_conversao`, `rentabilidade`, `taxa_cancelamento`) e preserva as métricas de estado do último snapshot.
- **Novo `src/kam_agent/domain/diagnostic_engine.py`**: avalia cada `SkuFilhoConsolidado` contra todos os guardrails da 001 e produz `DiagnosticoSKU` com gargalo primário, severidade, ação recomendada e `impacto_mensal_estimado` em R$/30 dias, com fórmula declarada por gargalo. Degrada para `NAO_AVALIAVEL` quando a granularidade é `sku_pai` ou faltam insumos.
- **`src/kam_agent/domain/price_simulation.py` (estendido)**: além do piso de rentabilidade já existente, calcula o custo unitário implícito, simula a redução de `preco_por` até `winner_avg_price`, calcula o preço-piso que sustenta `rentabilidade > 0.05` e bloqueia a simulação por piso, por `tem_1p` ativo ou por ruptura em Curva A.
- **Novos `src/kam_agent/tools/diagnostico.py` e `src/kam_agent/tools/simulador.py`**: `diagnosticar_catalogo` e `simular_preco_sku` recebem o seller **apenas do estado do grafo**, nunca como parâmetro do chamador.
- **`src/kam_agent/agents/graph.py` (modificado)**: o nó especialista passa a executar `diagnosticar_catalogo`, e a consolidação aplica `consolidar_top3` sobre os diagnósticos — as Top 3 recomendações passam a carregar impacto derivado da janela. Continua sem LLM.
- **Testes**: unitários dos três motores com dados sintéticos, das ferramentas (seller vindo do estado) e do grafo; teste de integração auto-pulável sobre as 1.050 linhas locais.

Fora de escopo nesta change: chamada real ao Vertex AI, execução de SQL em BigQuery, renderização de card PNG, integração WhatsApp e autenticação real de seller.

## Capabilities

### New Capabilities

- `sku-aggregation`: consolidação de uma janela histórica de registros diários por SKU filho em um registro único por `(seller, sku_filho)`, separando métricas de fluxo (somadas) de métricas de estado (último snapshot) e recalculando as taxas derivadas com regra explícita para denominador zero.
- `diagnostic-engine`: diagnóstico determinístico por SKU filho que aplica os guardrails vigentes e estima impacto financeiro mensal em R$/30 dias com fórmula declarada por gargalo, degradando para não avaliável quando a granularidade ou os insumos não permitem decidir.

### Modified Capabilities

- `guardrails`: a simulação de preço passa a calcular o preço-piso que sustenta o piso de rentabilidade e a bloquear a redução quando o SKU tem 1P ativo ou está em ruptura de Curva A — comportamento além do piso de rentabilidade já especificado.
- `agent-orchestration`: o especialista deixa de propor recomendações por registro e passa a propor recomendações a partir do diagnóstico determinístico do catálogo consolidado, mantendo a consolidação Top 3 no fim do fluxo.

## Impact

- **Código**: cria `domain/aggregation.py`, `domain/diagnostic_engine.py`, `tools/diagnostico.py` e `tools/simulador.py`; estende `domain/models.py` (novos contratos), `domain/enums.py` (severidade), `domain/price_simulation.py` e `agents/graph.py`. `domain/` continua sem dependência de GCP, FastAPI ou LangGraph.
- **Dependências**: nenhuma nova. `pyproject.toml` não muda.
- **Configuração**: nenhuma variável nova. A janela default (14 dias) é parâmetro da função, não de `Settings`.
- **Dados**: as fixtures locais (`seller_sku_sales.csv`, 1.050 linhas, 14 dias de 2026-11-14 a 2026-11-27; `seller_master.csv`, 5 sellers) exercitam a janela default completa. As fixtures permanecem no `.gitignore`; os testes unitários usam dados sintéticos e o de integração se auto-pula sem elas.
- **Contratos existentes preservados**: `PerformanceSKU`, `Recomendacao` e `ResultadoGuardrailDetalhado` não têm campos removidos; `_recomendar` e os testes da 001 continuam válidos.
- **Riscos e premissas conhecidas**:
  - As estimativas de impacto são heurísticas determinísticas em R$/30 dias, não previsões. Cada fórmula é declarada no design e testada; o número é reconstruível a partir da janela consolidada.
  - A fixture é monotônica no funil, então o atrito de checkout continua sendo exercitado por dados sintéticos.
  - Registros de granularidade `sku_pai` não entram na consolidação por SKU filho; eles são consolidados por SKU pai e o diagnóstico os marca como `NAO_AVALIAVEL`.