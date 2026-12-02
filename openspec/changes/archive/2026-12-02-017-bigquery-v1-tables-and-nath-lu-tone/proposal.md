# Proposal — 017 BigQuery V1 + tom da Nath

## Why

O copiloto lê hoje `seller_master` e `seller_sku_sales`, tabelas de 5 sellers e
1.050 linhas que existem para o protótipo. As tabelas oficiais são as `_V1`, no
dataset `netshoes_marketplace_copiloto`: 4.060 sellers e 107.159 linhas de
performance. Enquanto o copiloto não lê a V1, toda validação com dado real é
feita contra um conjunto que não representa o marketplace.

A troca não é só de nome de tabela. A inspeção das `_V1` encontrou três
diferenças que quebram o motor em silêncio se migradas ao pé da letra:

1. **Duas colunas renomeadas.** `prazo_medio_envio` → `prazo_medio_de_envio` e
   `taxa_conversao` → `taxa_de_conversao`. Sem mapeamento, o campo fica ausente
   e todo diagnóstico logístico vira `NAO_AVALIAVEL`.
2. **Percentuais em pontos, não em fração.** `percentual_de_comissao`,
   `rentabilidade`, `taxa_de_conversao` e `buybox_win_rate` vêm em 0–100; o
   domínio trabalha em 0–1. Verificado empiricamente:
   `valor_de_comissao / receita_captada × 100` reproduz a coluna.
3. **`nome_fantasia` não é o nome da loja.** 2.435 dos 4.060 valores são razão
   social (`... LTDA`, `EIRELI`, `ME`) e 408 carregam CPF no texto. O nome de
   marca está em `nome_seller`.

A consequência (2) é a mais grave e foi medida, não suposta. Com a comissão em
pontos, o custo unitário implícito fica negativo, o preço-piso cai para zero e
o guardrail de rentabilidade — que existe para impedir recomendação que destrói
margem — passa a aprovar tudo: dos 21 SKUs elegíveis do seller `7863`, 21 foram
aprovados e 20 com rentabilidade projetada acima de 100%. O mesmo erro desliga
o gargalo logístico: `buybox_win_rate < 0.50` lido com valor `7.14` significa
"714% de vitória", e só 183 das 107.159 linhas passam no teste.

Há ainda um segundo eixo nesta change: o tom. A Nath fala bem, mas o estilo
está descrito em dois prompts, sem documento de referência e sem verificação —
nada impede que uma edição futura reintroduza "infelizmente", "Sr." ou "vc".

## What Changes

**Leitura de dados**

- Defaults passam a apontar para `seller_master_V1` e `seller_sku_sales_V1` em
  `config.py`, `.env.example`, `deploy/cloudrun.yaml` e `deploy/deploy.sh`.
- O mapeamento ganha as duas colunas renomeadas da V1, sem perder as antigas: a
  fixture e a V1 continuam servindo o mesmo vocabulário de domínio.
- Uma normalização de unidade declarada por coluna converte percentual em
  fração na leitura, para que o domínio receba sempre a mesma escala.
- O cadastro do seller expõe `nome_fantasia` quando ele é nome de marca, e cai
  para `nome_seller` quando o valor é razão social ou carrega documento.

**Tom da Nath**

- `docs/TOM_NATH_NETSHOES.md` sintetiza as diretrizes: relacionamento,
  gramática, vocabulário usar/evitar, emojis e limites.
- Os dois prompts incorporam as diretrizes, mantendo íntegros os guardrails de
  sigilo de métricas, silêncio sobre 1P, agrupamento e auditoria numérica.
- O validador pós-modelo ganha uma checagem de tom, que reprova vocabulário
  proibido e abreviação informal.

**Demonstração**

- Os cinco presets do `/simulador` passam a apontar para sellers com volume real
  na V1, escolhidos por riqueza de gargalos.

## Capabilities

- `seller-data` (modificada): leitura da V1, unidade normalizada, nome de
  exibição sem razão social nem documento.
- `llm-orchestration` (modificada): tom da Nath verificável, com vocabulário
  proibido reprovado na auditoria.
- `whatsapp-simulator` (modificada): presets apontam para sellers reais da V1.
- `deployment` (modificada): configuração de deploy aponta para as tabelas V1.

## Impact

- **Código:** `config.py`, `adapters/schema_mapping.py`,
  `adapters/bigquery_adapter.py`, `apresentacao.py`, `adapters/llm_validation.py`,
  `agents/adk_outreach.py`, `agents/adk_pipeline.py`, `templates/whatsapp_simulator.html`,
  os dois prompts.
- **Dados:** as fixtures locais continuam válidas e não são alteradas; a
  migração é de origem remota.
- **Contratos preservados:** a regra de `0` e `NULL` da 014, o agrupamento da
  015, a apresentação da Nath na abertura e a auditoria numérica permanecem
  como estão. Nenhum campo do domínio muda de nome ou de tipo.
- **Risco de regressão:** a normalização de unidade altera o valor lido das
  colunas percentuais. Os testes de equivalência entre origens precisam passar
  a comparar depois da normalização, e não o valor bruto da origem.

## Non-Goals

- Não altera o motor de diagnóstico, as fórmulas de impacto nem os limites de
  guardrail: só garante que ele receba a unidade que espera.
- Não corrige o dado na origem. Razão social em `nome_fantasia` e CPF no
  cadastro continuam no BigQuery; o tratamento é na exibição.
- Não implementa memória conversacional nem altera o contrato dos endpoints.
- Não cria tabela, view ou job no BigQuery.