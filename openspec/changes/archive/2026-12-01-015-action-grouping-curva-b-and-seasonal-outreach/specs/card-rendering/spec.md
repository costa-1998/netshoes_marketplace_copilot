# Spec Delta

## MODIFIED Requirements

### Requirement: Conteúdo do card

O card SHALL conter o cabeçalho do seller com nome e reputação, os indicadores
transparentes da janela — receita faturada (GMV), unidades vendidas e
participação do Top 3 na receita — e, para cada ação do Top 3, o badge de
severidade, o produto identificado por `Nome (SKU)`, o gargalo, a ação
recomendada e o impacto mensal em reais.

Quando dois ou mais itens compartilharem a mesma ação, o card SHALL apresentá-los
como uma única ação agrupada, listando os produtos, o impacto individual de cada
um e o impacto combinado do grupo.

O card SHALL destacar visualmente o nome do produto, o impacto e a ação.

O card SHALL NOT exibir taxa de conversão, rentabilidade, margem, percentual de
comissão nem contagem absoluta de sessões ou visitas.

#### Scenario: Card completo

- **WHEN** o card é gerado com seller e Top 3 preenchidos
- **THEN** o cabeçalho traz o nome do seller e a reputação
- **AND** receita, unidades vendidas e participação do Top 3 são exibidos
- **AND** cada ação traz severidade, produto com nome e SKU, gargalo, ação e impacto

#### Scenario: Dado do seller ausente

- **WHEN** o cadastro do seller não está disponível
- **THEN** o card é gerado com identificação mínima do seller
- **AND** nenhum dado é inventado para preencher o cabeçalho

#### Scenario: Métrica interna não aparece no card

- **WHEN** o card é gerado para um seller com receita, margem e conversão medidas
- **THEN** o card exibe receita, unidades vendidas e participação do Top 3
- **AND** o card não exibe conversão, rentabilidade, margem nem comissão

#### Scenario: Indicador sem base

- **WHEN** a janela não tem receita positiva ou não tem recomendações
- **THEN** o indicador dependente é exibido como indisponível
- **AND** nenhum valor é inventado nem exibido como zero

#### Scenario: Ação agrupada no card

- **WHEN** duas recomendações do Top 3 têm a mesma ação
- **THEN** o card exibe uma única entrada para a ação
- **AND** lista os dois produtos com o impacto individual
- **AND** exibe o impacto combinado do grupo

#### Scenario: Produto sem nome no card

- **WHEN** o consolidado de um item não traz o nome do produto
- **THEN** o card identifica o item pelo SKU entre parênteses
- **AND** nenhum nome é inventado

#### Scenario: Produto identificado por nome e SKU

- **WHEN** o card exibe um item com nome disponível
- **THEN** a identificação é o nome seguido do SKU entre parênteses
- **AND** o SKU não aparece sozinho como identificação do produto