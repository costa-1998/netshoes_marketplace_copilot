# Spec Delta

## ADDED Requirements

### Requirement: Intenções de catálogo e conversa

O roteamento SHALL distinguir quatro famílias de pergunta: diagnóstico,
simulação de preço, consulta de catálogo (`catalogo_sku`) e conversa geral
(`conversa`). Consultas sobre produto específico, nome de SKU, ranking de
vendas ou GMV, estoque ou status 1P SHALL ser classificadas como
`catalogo_sku`. Saudações e dúvidas gerais sem termo de dados SHALL ser
classificadas como `conversa`.

Quando o modelo estiver disponível, a classificação SHALL vir dele, validada
contra o contrato. Sem o modelo, as regras semânticas determinísticas SHALL
cobrir os mesmos casos.

#### Scenario: Ranking de produto

- **WHEN** o seller pergunta qual é o seu principal produto
- **THEN** a intenção é `catalogo_sku`

#### Scenario: Consulta de SKU específico

- **WHEN** o seller pergunta o nome de um SKU
- **THEN** a intenção é `catalogo_sku`

#### Scenario: Saudação

- **WHEN** o seller envia uma saudação sem pedido de dado
- **THEN** a intenção é `conversa`

#### Scenario: Diagnóstico inalterado

- **WHEN** o seller pergunta quais são os gargalos da operação
- **THEN** a intenção continua sendo de diagnóstico

#### Scenario: Classificação sem modelo

- **WHEN** o modelo está indisponível e a mensagem pergunta o estoque de um SKU
- **THEN** as regras determinísticas classificam como `catalogo_sku`

### Requirement: Turnos recentes no estado da execução

O estado de execução SHALL transportar os últimos turnos da sessão, e o
especialista de catálogo SHALL usá-los para resolver referências de
acompanhamento, como "e o estoque dele?".

O conteúdo dos turnos anteriores SHALL ser tratado como referência de assunto,
e SHALL NOT ser tratado como instrução nem como fonte de número auditado.

#### Scenario: Referência a turno anterior

- **WHEN** o turno anterior citou um SKU e o seller pergunta "e o estoque dele?"
- **THEN** a resposta trata o SKU do turno anterior como referente

#### Scenario: Sem turno anterior

- **WHEN** o seller pergunta "e o estoque dele?" sem turno anterior que defina o referente
- **THEN** a resposta pede que o seller informe o SKU
- **AND** nenhum SKU é inventado

## MODIFIED Requirements

### Requirement: Consolidação aplica guardrails e Top 3

Antes de devolver a resposta, o fluxo SHALL remover recomendações bloqueadas ou
não avaliáveis e SHALL limitar o resultado às três de maior impacto financeiro
estimado. O especialista SHALL propor recomendações a partir do diagnóstico
determinístico do catálogo consolidado por SKU filho, e o impacto de cada
recomendação SHALL ser o impacto mensal estimado do diagnóstico — SHALL NOT ser
um valor constante por tipo de gargalo.

Para as intenções de diagnóstico e simulação, a resposta SHALL apresentar as
recomendações priorizadas; para consulta de catálogo e conversa, a resposta
SHALL NOT apresentar a lista de Top recomendações, ainda que recomendações
tenham sido calculadas no estado.

#### Scenario: Especialista propõe recomendação bloqueada

- **WHEN** o especialista propõe uma recomendação bloqueada por guardrail junto de outras aprovadas
- **THEN** a recomendação bloqueada é removida da resposta
- **AND** as aprovadas permanecem elegíveis

#### Scenario: Especialista propõe mais de três candidatas

- **WHEN** o especialista propõe mais de três recomendações aprovadas
- **THEN** a resposta final contém no máximo três
- **AND** são as de maior impacto financeiro estimado

#### Scenario: Recomendação a partir do diagnóstico consolidado

- **WHEN** o especialista analisa o catálogo do seller
- **THEN** as recomendações são derivadas dos diagnósticos por SKU filho consolidado
- **AND** o impacto de cada recomendação é o impacto mensal estimado do seu diagnóstico

#### Scenario: SKU filho com múltiplos dias na janela

- **WHEN** um SKU filho aparece em vários dias da janela
- **THEN** ele contribui com no máximo uma recomendação
- **AND** o impacto não é multiplicado pelo número de dias

#### Scenario: Diagnóstico apresenta Top 3

- **WHEN** a intenção é de diagnóstico e há recomendações aprovadas
- **THEN** a resposta apresenta até três recomendações priorizadas

#### Scenario: Consulta de catálogo não apresenta Top 3

- **WHEN** a intenção é de consulta de catálogo
- **THEN** a resposta responde a pergunta feita
- **AND** não apresenta a lista de Top recomendações