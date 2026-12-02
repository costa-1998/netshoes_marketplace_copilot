# Spec Delta

## MODIFIED Requirements

### Requirement: Conteúdo do card

O card SHALL conter o cabeçalho do seller com nome e reputação, os indicadores
transparentes da janela — receita faturada (GMV), unidades vendidas e
participação do Top 3 na receita — e, para cada recomendação do Top 3, o badge
de severidade, o SKU filho, o gargalo, a ação recomendada e o impacto mensal em
reais.

O card SHALL NOT exibir taxa de conversão, rentabilidade, margem, percentual de
comissão nem contagem absoluta de sessões ou visitas.

#### Scenario: Card completo

- **WHEN** o card é gerado com seller e Top 3 preenchidos
- **THEN** o cabeçalho traz o nome do seller e a reputação
- **AND** receita, unidades vendidas e participação do Top 3 são exibidos
- **AND** cada card de recomendação traz severidade, SKU filho, gargalo, ação e impacto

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

## ADDED Requirements

### Requirement: Participação do Top 3 no faturamento

O card SHALL exibir a participação percentual das recomendações consolidadas na
receita faturada da janela, para que o seller entenda o peso do que está sendo
priorizado.

A participação SHALL ser calculada sobre a receita dos SKUs do Top 3 dividida
pela receita da janela, e SHALL ser exibida como percentual pt-BR. Quando a
receita da janela não for positiva, o indicador SHALL ser exibido como
indisponível.

#### Scenario: Top 3 com receita relevante

- **WHEN** os SKUs do Top 3 somam 3.200 de receita e a janela soma 10.000
- **THEN** o card exibe a participação do Top 3 como 32,00%

#### Scenario: Receita da janela zerada

- **WHEN** a receita da janela é zero
- **THEN** o card exibe o indicador como indisponível
- **AND** nenhuma divisão por zero é executada

### Requirement: Card não expõe métrica interna da plataforma

O view model do card SHALL NOT carregar campo de conversão, rentabilidade,
margem, comissão ou contagem absoluta de navegação, e o template SHALL NOT
renderizar rótulo dessas métricas.

#### Scenario: View model sem métrica interna

- **WHEN** o view model do card é construído a partir do estado consolidado
- **THEN** ele não expõe conversão nem rentabilidade
- **AND** o HTML renderizado não contém esses rótulos