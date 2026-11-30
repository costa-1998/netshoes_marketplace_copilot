# diagnostic-engine Specification

## Purpose
Transforma o registro consolidado de um SKU filho em um diagnóstico acionável e priorizável: qual é o gargalo, quão severo, o que fazer e quanto vale em reais por mês — com a conta declarada e reproduzível a partir dos dados da janela.

## Requirements

### Requirement: Diagnóstico por SKU filho consolidado

O motor SHALL avaliar cada SKU filho consolidado contra os guardrails vigentes e SHALL produzir um diagnóstico por SKU filho, contendo o gargalo primário, a severidade, a ação recomendada e o impacto financeiro mensal estimado. Um diagnóstico SHALL NOT combinar dois SKUs filho.

#### Scenario: SKU filho com dado suficiente

- **WHEN** o SKU filho consolidado tem os insumos exigidos pelas regras
- **THEN** o diagnóstico expõe gargalo primário, severidade, ação recomendada e impacto mensal estimado
- **AND** o diagnóstico referencia o SKU filho e o SKU pai de origem

#### Scenario: Vários SKUs filho no catálogo

- **WHEN** o catálogo consolidado tem mais de um SKU filho
- **THEN** o motor produz um diagnóstico para cada um
- **AND** o conjunto devolvido é determinístico para a mesma entrada

### Requirement: Gargalo primário segue a ordem de prioridade da constituição

O motor SHALL escolher o gargalo primário aplicando, nesta ordem: ruptura em Curva A, perda de Buy Box, cancelamento alto, atrito de checkout. A presença de 1P SHALL NOT suprimir o gargalo real.

#### Scenario: Ruptura em Curva A tem precedência

- **WHEN** o SKU filho é de Curva A com cobertura de três dias ou menos e também tem Buy Box baixa
- **THEN** o gargalo primário é ruptura em Curva A

#### Scenario: 1P ativo não mascara gargalo logístico

- **WHEN** o SKU filho tem 1P ativo e desvio positivo de prazo com Buy Box baixa
- **THEN** o gargalo primário é logístico
- **AND** a presença de 1P é registrada como trava da ação de preço, não como gargalo

### Requirement: Severidade é derivada dos insumos do gargalo

O diagnóstico SHALL classificar a severidade do gargalo em uma escala ordenada, derivada dos mesmos insumos que determinam o gargalo — cobertura de estoque na ruptura, taxa de vitória e desvio de prazo na Buy Box, taxa de cancelamento e queda de funil. Severidade SHALL NOT ser atribuída sem insumo.

#### Scenario: Severidade a partir da cobertura

- **WHEN** o SKU filho é de Curva A com cobertura de um dia
- **THEN** a severidade é a mais alta da escala

#### Scenario: Insumo ausente impede severidade

- **WHEN** o insumo que determina a severidade está ausente
- **THEN** a severidade é não avaliável

### Requirement: Ação recomendada respeita a trava 1P e a ruptura de Curva A

A ação recomendada SHALL ser redução de preço apenas quando o preço está acima do vencedor, o SKU não tem 1P ativo e não está em ruptura de Curva A. Quando houver 1P ativo ou ruptura em Curva A, a ação SHALL NOT ser redução de preço.

#### Scenario: Redução de preço permitida

- **WHEN** o preço está acima do vencedor, sem 1P ativo e sem ruptura em Curva A
- **THEN** a ação recomendada pode ser redução de preço

#### Scenario: 1P ativo proíbe redução de preço

- **WHEN** o SKU filho tem 1P ativo
- **THEN** a ação recomendada não é redução de preço
- **AND** o diagnóstico sinaliza a presença do 1P

#### Scenario: Ruptura em Curva A proíbe redução de preço

- **WHEN** o SKU filho é de Curva A com cobertura de três dias ou menos
- **THEN** a ação recomendada não é redução de preço
- **AND** a ação recomendada prioriza reposição de estoque

### Requirement: Impacto financeiro mensal estimado com fórmula declarada

O diagnóstico SHALL expor um impacto financeiro estimado em reais por 30 dias para o gargalo primário, calculado por uma fórmula declarada e determinística a partir dos dados da janela consolidada. O impacto SHALL NOT ser um valor constante por tipo de gargalo.

#### Scenario: Impacto derivado da janela

- **WHEN** dois SKUs filho têm o mesmo gargalo mas volumes diferentes na janela
- **THEN** os impactos estimados diferem proporcionalmente aos volumes

#### Scenario: Impacto reconstruível

- **WHEN** o impacto de um diagnóstico é auditado
- **THEN** os insumos usados no cálculo estão disponíveis no diagnóstico ou no consolidado
- **AND** a fórmula declarada reproduz o valor exposto

#### Scenario: Impacto indisponível

- **WHEN** faltam insumos para a fórmula do gargalo
- **THEN** o impacto é exposto como ausente
- **AND** nenhum valor é inventado

### Requirement: Diagnóstico degrada para não avaliável

Quando o registro é de granularidade `sku_pai` ou quando faltam insumos exigidos pelo guardrail, o diagnóstico SHALL ser marcado como não avaliável e SHALL NOT emitir ação recomendada nem impacto.

#### Scenario: Registro de SKU pai

- **WHEN** o consolidado é de granularidade `sku_pai`
- **THEN** o diagnóstico é não avaliável
- **AND** nenhuma ação ou impacto é emitido

#### Scenario: Insumo obrigatório ausente

- **WHEN** falta um insumo exigido pelo guardrail que decidiria o gargalo
- **THEN** o diagnóstico é não avaliável
- **AND** o motivo identifica o insumo ausente

### Requirement: Diagnóstico é auditável

Cada diagnóstico SHALL carregar os resultados de guardrail que o sustentam, com estado e motivo, de modo que a decisão possa ser reconstruída sem reexecutar o cálculo.

#### Scenario: Guardrails acompanham o diagnóstico

- **WHEN** um diagnóstico é consultado
- **THEN** os resultados de guardrail aplicados estão disponíveis
- **AND** cada um traz estado e motivo legível
