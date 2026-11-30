# sku-aggregation Specification

## Purpose
Consolida uma janela histórica de registros diários por SKU filho em um único registro por seller e SKU filho, separando o que se acumula no tempo do que representa o estado mais recente, para que qualquer análise posterior opere sobre um registro estável e auditável.

## Requirements

### Requirement: Consolidação por seller e SKU filho na janela

A consolidação SHALL receber os registros de performance de uma janela histórica e SHALL produzir um único registro consolidado por par `(seller, sku_filho)` presente na janela. A janela SHALL ter tamanho configurável, com valor padrão de 14 dias.

#### Scenario: Janela com múltiplos dias para o mesmo SKU filho

- **WHEN** a janela contém registros diários de um mesmo SKU filho
- **THEN** a consolidação produz exatamente um registro consolidado para esse SKU filho
- **AND** o registro consolidado referencia o seller e o SKU filho de origem

#### Scenario: Vários SKUs filho na janela

- **WHEN** a janela contém registros de SKUs filho distintos
- **THEN** cada SKU filho produz seu próprio registro consolidado
- **AND** nenhum registro consolidado mistura métricas de SKUs filho diferentes

#### Scenario: Janela vazia

- **WHEN** a janela não contém registros
- **THEN** a consolidação devolve uma coleção vazia
- **AND** nenhum erro é levantado

### Requirement: Métricas de fluxo são somadas na janela

As métricas que representam volume ao longo do tempo — `unidades_vendidas`, `receita_captada`, `receita_faturada`, `valor_de_comissao`, `margem`, `sessoes`, `cliques`, `adicao_ao_carrinho`, `adicao_de_informacoes_de_envio`, `adicao_de_pagamento`, `compras_faturadas` e `cancelamentos` — SHALL ser somadas em todos os registros da janela do SKU filho.

#### Scenario: Soma de métricas de fluxo

- **WHEN** um SKU filho aparece em três dias com receita faturada de 100, 200 e 300
- **THEN** o registro consolidado expõe receita faturada de 600
- **AND** o mesmo critério de soma se aplica às demais métricas de fluxo

#### Scenario: Métrica de fluxo ausente em algum dia

- **WHEN** uma métrica de fluxo está ausente em um dos dias da janela
- **THEN** a ausência não é tratada como zero
- **AND** a consolidação expõe a métrica consolidada como ausente quando nenhum dia a fornece

### Requirement: Taxas derivadas são recalculadas sobre os totais

A consolidação SHALL recalcular `taxa_conversao` como `compras_faturadas / cliques`, `rentabilidade` como `margem / receita_faturada` e `taxa_cancelamento` como `cancelamentos / compras_faturadas`, sempre sobre os totais da janela. Quando o denominador for zero, a taxa SHALL ser exposta como ausente, exceto `rentabilidade`, que SHALL usar o valor do último snapshot da janela.

#### Scenario: Taxa de conversão recalculada sobre o total

- **WHEN** a janela soma 1.000 cliques e 20 compras faturadas
- **THEN** a taxa de conversão consolidada é 0,02

#### Scenario: Rentabilidade com receita faturada zero

- **WHEN** a receita faturada consolidada é zero
- **THEN** a rentabilidade consolidada é a do último snapshot da janela
- **AND** nenhuma divisão por zero é executada

#### Scenario: Taxa de cancelamento com compras faturadas zero

- **WHEN** as compras faturadas consolidadas são zero
- **THEN** a taxa de cancelamento consolidada é ausente

### Requirement: Métricas de estado vêm do último snapshot

As métricas que descrevem o estado do SKU em um instante — `estoque`, `cobertura`, `vmd`, `preco_de`, `preco_por`, `preco_1p`, `delta_preco`, `prazo_medio_envio`, `delta_prazo`, `custo_frete`, `tem_1p`, `buybox_win_rate`, `winner_avg_price`, `winner_avg_prazo` e `categoria_curva` — SHALL ser as do registro de maior `data` do SKU filho na janela, e SHALL NOT ser somadas nem calculadas como média.

#### Scenario: Estado do último dia prevalece

- **WHEN** o estoque é 100 no primeiro dia e 3 no último dia da janela
- **THEN** o estoque consolidado é 3
- **AND** a data do último snapshot fica registrada no consolidado

#### Scenario: Empate de data

- **WHEN** dois registros do mesmo SKU filho têm a mesma data
- **THEN** a consolidação escolhe um deles de forma determinística
- **AND** o resultado é estável entre execuções com os mesmos dados

### Requirement: Granularidade é preservada no consolidado

O registro consolidado SHALL declarar a granularidade da origem. Registros de granularidade `sku_pai` SHALL NOT ser combinados com registros de SKU filho no mesmo consolidado.

#### Scenario: Origem apenas em SKU pai

- **WHEN** a janela contém apenas registros de granularidade `sku_pai`
- **THEN** o consolidado declara granularidade `sku_pai`
- **AND** não declara identificador de SKU filho

#### Scenario: Origem em SKU filho

- **WHEN** a janela contém registros de granularidade `sku_filho`
- **THEN** o consolidado declara granularidade `sku_filho`
- **AND** expõe o identificador do SKU filho

### Requirement: Consolidação é determinística

A consolidação SHALL produzir o mesmo resultado para a mesma coleção de entrada, independentemente da ordem em que os registros chegam.

#### Scenario: Ordem de entrada irrelevante

- **WHEN** a mesma coleção é consolidada em ordem cronológica e em ordem inversa
- **THEN** os dois consolidados são iguais campo a campo
