# Spec Delta

## MODIFIED Requirements

### Requirement: Normalização de ausência e ruído numérico

A camada de leitura SHALL normalizar valores antes de expor o registro: texto
vazio SHALL virar ausência, e resíduo de ponto flutuante próximo de zero SHALL
ser tratado como zero. A conversão de zero em ausência SHALL ser decidida por
coluna, nunca por tipo.

Nas colunas em que zero não é medição válida — preço, prazo e cobertura —, o
valor zero SHALL ser convertido em ausência, nas três origens. Nas colunas de
fluxo diário (receita, margem, unidades) e de contagem (estoque, etapas do
funil, cancelamentos), o zero SHALL ser preservado: ali zero é informação.

#### Scenario: Texto vazio

- **WHEN** uma coluna textual chega vazia
- **THEN** o campo correspondente é exposto como ausente
- **AND** não é exposto como string vazia

#### Scenario: Resíduo de ponto flutuante

- **WHEN** uma coluna numérica chega com valor cujo módulo é menor que `1e-9`
- **THEN** o valor é exposto como zero exato

#### Scenario: Zero com significado de ausência

- **WHEN** uma coluna cuja semântica de zero é "não medido" chega com valor zero
- **THEN** o campo correspondente é exposto como ausente

#### Scenario: Zero com significado de valor

- **WHEN** uma coluna monetária cuja semântica de zero é "dia sem venda" chega com valor zero
- **THEN** o valor zero é preservado

#### Scenario: Preço zerado na origem

- **WHEN** uma coluna de preço praticado ou de preço vencedor chega com valor zero
- **THEN** o campo correspondente é exposto como ausente
- **AND** nenhum gargalo de preço é derivado do zero

#### Scenario: Prazo ou cobertura zerados na origem

- **WHEN** uma coluna de prazo médio, prazo vencedor ou cobertura chega com valor zero
- **THEN** o campo correspondente é exposto como ausente
- **AND** nenhuma ruptura nem gargalo logístico é derivado do zero

#### Scenario: Contagem zerada na origem

- **WHEN** uma coluna de estoque, cancelamento ou etapa do funil chega com valor zero
- **THEN** o campo correspondente é exposto como zero
- **AND** o zero é tratado como medição pela análise

#### Scenario: Desvio zerado na origem

- **WHEN** uma coluna de desvio de preço ou de prazo chega com valor zero
- **THEN** o campo correspondente é exposto como zero
- **AND** o zero é lido como igualdade com a referência

## ADDED Requirements

### Requirement: Equivalência de zero como ausência entre origens

A conversão de zero em ausência para as colunas de preço, prazo e cobertura
SHALL ser a mesma nas origens `fixture`, `bigquery` e `view`: uma mesma linha
lógica com preço zerado SHALL produzir o mesmo campo ausente nas três.

A regra SHALL alcançar também os campos derivados de outra coluna, como o preço
vencedor derivado da view.

#### Scenario: Mesma linha em origens diferentes

- **WHEN** a mesma linha lógica é convertida pela origem de fixture e pela origem de view
- **THEN** os campos de preço, prazo e cobertura com valor zero resultam ausentes nas duas
- **AND** os campos de contagem com valor zero resultam zero nas duas

#### Scenario: Coluna derivada

- **WHEN** um campo é derivado de outra coluna, como o preço vencedor na view
- **THEN** a regra de zero como ausência se aplica também ao valor derivado
- **AND** o zero não é propagado como preço de referência