# Design

## Context

Ver `proposal.md` — Why. Restrições concretas levantadas na inspeção do código:

**Estado do adapter.** `adapters/bigquery_seller_data.py` é um stub que levanta
`NotImplementedError` em `ler_performance` e `ler_seller`. A factory o constrói
com `(project_id, dataset, view)`; `api/routes.py` o detecta por `isinstance`
para marcar o backend como indisponível no `/health`. Quatro testes o importam.

**Estado da porta.** `SellerDataPort` exige `ler_performance(id_seller,
data_inicio, data_fim) -> DadosSeller` e `ler_seller(id_seller) ->
SellerMaster | None`. A spec `seller-data` proíbe retornar coleção vazia quando
o backend não está implementado — daí o stub falhar alto em vez de devolver
vazio. A mesma spec determina que **seller inexistente devolve coleção vazia,
sem erro**.

**Estado do mapeamento.** `adapters/schema_mapping.py` já tem a tabela
`MAPEAMENTO` com duas origens: `"fixture"` (nomes do CSV) e `"view"` (nomes
históricos da view do DW). A origem `"view"` mapeia nomes como
`vlr_receita_liquida_nova_dia`, que **não existem** nas tabelas carregadas.

**Estado da configuração.** `Settings` tem `bq_project_id="pdia0024"`,
`bq_dataset="netshoes_kam_analytics"` e `bq_view_child_sku=
"vw_seller_performance_child_sku"`. Os dois últimos apontam para objetos que
não existem no projeto.

**Estado das tabelas (verificado por `bq show --schema`).**
`seller_master`: `id_seller:STRING`, `nome_seller:STRING`,
`nota_reputacao:FLOAT`, `contato_nome:STRING`, `contato_telefone:STRING`,
`contato_email:STRING`, `rentabilidade:FLOAT`, `taxa_conversao:FLOAT`,
`percentual_de_comissao:FLOAT`. `seller_sku_sales`: 36 colunas, com
`data:DATE`, `id_seller:STRING`, `sku_pai:STRING`, `sku_filho:STRING` e os
demais campos com os mesmos nomes do CSV.

## Goals / Non-Goals

**Goals:**

- Ler as tabelas reais sem que o domínio perceba diferença alguma em relação ao mock.
- Garantir por construção que nenhum input do usuário entra no SQL.
- Manter `DW_BACKEND=mock` como default, para o CI rodar sem credencial.
- Fazer o `/health` dizer a verdade sobre o BigQuery.

**Non-Goals:**

- Performance, cache, paginação. O volume por seller é de centenas de linhas.
- Refatorar `schema_mapping.py` além do necessário para a nova origem.
- Alterar `domain/`.

## Decisions

### D1. Nomes das colunas: a origem `"view"` é substituída por `"bigquery"`

As tabelas carregadas usam **os mesmos nomes de coluna do CSV** (conferido por
`bq show --schema`). A origem `"view"` do `schema_mapping.py` descreve um DW
histórico com nomes diferentes (`vlr_receita_liquida_nova_dia`,
`gap_preco_vs_menor_sku_pct`, `flag_1p_ativo_sku`…), que não existe.

**Decisão:** adicionar a origem `"bigquery"` ao mapeamento, com os mesmos
nomes de coluna da fixture. A origem `"view"` **permanece** no arquivo, porque
está coberta por testes e pode voltar a ser usada se a view for criada — mas
não é o caminho desta change.

**Alternativa rejeitada:** renomear as colunas na carga para casar com a
origem `"view"`. Exigiria recarregar 1.050 linhas e manter um vocabulário
que ninguém usa, só para reaproveitar uma tabela de mapeamento.

**Consequência:** o adapter BigQuery usa `converter_registro(linha,
"bigquery")`, e o teste de equivalência entre mock e BigQuery compara os
mesmos campos.

### D2. `gcp_project_id` substitui `bq_project_id`, com alias

O projeto já tem `google_cloud_project` (Vertex) e `bq_project_id`
(BigQuery) apontando para o mesmo valor. Manter dois nomes para o mesmo
projeto é o tipo de duplicação que diverge silenciosamente.

**Decisão:** renomear `bq_project_id` → `gcp_project_id`, aceitando
`BQ_PROJECT_ID` por alias para não quebrar `.env` existentes. `google_cloud_project`
fica como está: é a variável que o SDK do Vertex lê, e trocá-la seria escopo
de outra change.

**Alternativa rejeitada:** criar `gcp_project_id` ao lado de `bq_project_id`.
Passariam a existir três campos para o mesmo dado.

### D3. Validação de identificador por regex de allowlist, não por `sqlglot`

O guardrail #7 exige que nenhum input do usuário entre no SQL. Há duas
defesas complementares:

1. **Valores** (o `id_seller`, as datas) vão por **query parameters** —
   `ScalarQueryParameter`, nunca interpolação. O driver escapa.
2. **Identificadores** (projeto, dataset, tabela) não podem ser
   parametrizados no BigQuery. Vêm de `Settings`, não do usuário, mas ainda
   assim passam por allowlist `^[A-Za-z0-9_-]+$` antes de compor o nome
   qualificado, e são escapados com backtick.

**Por que não `sqlglot`:** `sqlglot` é um parser de AST, útil para *analisar*
SQL arbitrário. Aqui não há SQL arbitrário — há três identificadores de
configuração e dois parâmetros. Uma allowlist de regex é mais restrita e mais
fácil de provar correta do que um parse. `sqlglot` continua nas dependências
e no `project.md`; esta change simplesmente não precisa dele.

**Alternativa rejeitada:** interpolar identificadores e confiar em
`sqlglot` para validar depois. Validar *depois* de compor a string é mais
frágil do que recusar antes.

### D4. Seller inexistente: porta vazia, erro na camada de tool

A spec `seller-data` é explícita: seller inexistente devolve coleção vazia,
sem erro. Mas o seller precisa saber que o cadastro não existe — hoje ele
receberia "nenhuma recomendação elegível", indistinguível de um catálogo saudável.

**Decisão:** a porta obedece a spec (`ler_performance` → tupla vazia,
`ler_seller` → `None`). A distinção fica na **tool**: quando `ler_seller`
devolve `None` para um seller que foi pedido explicitamente, a tool levanta
`SellerNaoEncontrado` (exceção de domínio que a API já mapeia para 422).

**Alternativa rejeitada:** levantar no adapter. Exigiria MODIFIED Requirement
na spec canônica e quebraria o grafo, que hoje tolera seller sem registros
(o `/chat` responde "nenhuma recomendação" em vez de erro).

### D5. Cliente injetável, import tardio

O construtor aceita `client: bigquery.Client | None = None`. Quando `None`,
importa `google.cloud.bigquery` e constrói o cliente. Isso permite:

- testar toda a lógica sem GCP, passando um dublado;
- manter o import do SDK fora do caminho de import do módulo, para que o
  adapter seja importável em ambiente sem a lib.

**Alternativa rejeitada:** monkeypatch do módulo `google.cloud.bigquery` nos
testes. É mais frágil que injeção e esconde dependências.

### D6. Health: `SELECT 1` com degradação graciosa

Com `DW_BACKEND=bigquery`, o `/health` executa `SELECT 1` (uma query trivial,
sem tocar tabela) dentro de `try/except`. Qualquer falha — ADC ausente,
permissão negada, rede — vira uma entrada em `dependencias_indisponiveis`
com o motivo, e o status `degradado`. O servidor **não** cai: o `/chat`
continua respondendo pelo caminho que conseguir.

**Alternativa rejeitada:** checar `get_table` nas duas tabelas. Duas chamadas
de metadados por health check, mais lentas e com mais modos de falha, para
responder a mesma pergunta ("o BigQuery responde?").

**Consequência:** a checagem é feita por requisição ao `/health`. Um cliente
BigQuery é construído e descartado a cada chamada; aceitável para um endpoint
de diagnóstico, mas registrado como trade-off.

### D7. Teste de integração compara com as fixtures, não com números soltos

O teste de integração real roda o diagnóstico sobre o BigQuery e sobre o
`CsvMockSellerAdapter`, e compara os dois resultados **campo a campo** (GMV,
Top 3, impacto de cada recomendação). Comparar com constantes literais
(`154841.96`) provaria que o número não mudou, não que as duas fontes concordam.

**Decisão:** o teste se auto-pula quando `DW_BACKEND != "bigquery"`, quando as
fixtures estão ausentes, ou quando `google.auth.default()` falha.

**Consequência:** o CI continua verde sem credencial (o teste pula), e a
verificação real acontece na máquina de quem tem ADC.

## Risks / Trade-offs

- **[Credencial ADC não está no CI]** → O caminho real não é exercitado no CI.
  Mitigação: suíte unitária com cliente dublado cobre query, filtro, mapeamento
  e falhas; integração auto-pulável; `/health` nomeia a indisponibilidade.
- **[Nomes de coluna podem divergir se a tabela for recarregada com outro schema]**
  → O mapeamento `"bigquery"` assume os nomes atuais. Mitigação: teste de
  integração falha alto se um campo esperado vier `None` por coluna ausente.
- **[`contato_telefone` como STRING na tabela]** → já corrigido na carga; se
  alguém recarregar com autodetect, vira INTEGER e o mapeamento para `str`
  do domínio passa a converter. Não quebra, mas registra-se.
- **[Health constrói cliente por requisição]** → Latência de um handshake de
  ADC por chamada de `/health`. Mitigação: é endpoint de diagnóstico, não
  caminho quente.
- **[Divergência `netshoes_marketplace_copiloto` vs `netshoes_kam_analytics`]**
  → O default muda para o dataset que existe. Quem tinha `.env` apontando para
  o antigo continua funcionando por variável explícita, mas passa a apontar
  para um dataset vazio se não ajustar.

## Migration Plan

1. `Settings` ganha `gcp_project_id` com alias `BQ_PROJECT_ID` e os novos
   `bq_table_master`/`bq_table_sales`; `bq_view_child_sku` é removido.
2. `.env.example` documenta todas as variáveis do BigQuery.
3. Adapter novo entra; o stub sai. Factory e `routes.py` atualizados.
4. Rollback: reverter o merge restaura o stub e os defaults antigos. Nenhum
   dado é migrado, então não há estado a desfazer.

## Open Questions

Nenhuma que bloqueie as tasks. A decisão de manter a origem `"view"` no
`schema_mapping.py` (D1) pode ser revista quando/se a view for criada; hoje
ela é código coberto por teste que ninguém usa em produção.