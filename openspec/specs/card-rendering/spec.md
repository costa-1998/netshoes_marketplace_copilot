# card-rendering Specification

## Purpose
Produz o card visual das recomendações, otimizado para leitura em WhatsApp, a partir do estado consolidado do seller — de modo que o diagnóstico auditado chegue ao seller em formato visual sem que o renderizador recalcule ou reinterprete número algum.

## Requirements

### Requirement: Card gerado a partir do estado auditado

A renderização SHALL consumir o estado já consolidado — seller, KPIs da janela e Top 3 — e SHALL NOT recalcular métricas nem reordenar recomendações. O card reflete exatamente o que o fluxo determinístico produziu.

#### Scenario: Card reflete o Top 3

- **WHEN** o estado contém três recomendações consolidadas
- **THEN** o card exibe essas três, na ordem consolidada
- **AND** nenhuma recomendação fora do Top 3 aparece

#### Scenario: Valores do card são os auditados

- **WHEN** o card exibe o impacto de uma recomendação
- **THEN** o valor corresponde ao impacto estimado do diagnóstico
- **AND** o renderizador não aplica arredondamento que altere o valor auditado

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

### Requirement: Formato adequado a WhatsApp

O card SHALL ser gerado como imagem PNG com largura otimizada para leitura em tela móvel, adequada ao envio em WhatsApp.

#### Scenario: Imagem gerada

- **WHEN** a renderização conclui com sucesso
- **THEN** o resultado é uma imagem PNG
- **AND** a largura é a definida para o layout móvel

#### Scenario: Falha de renderização não quebra a resposta

- **WHEN** a renderização falha
- **THEN** a resposta textual é devolvida normalmente
- **AND** a ausência do card é sinalizada como ausência, não como erro

### Requirement: Ausência de recomendações não gera card

O sistema SHALL NOT gerar card quando não há recomendações no Top 3.

#### Scenario: Sem recomendações

- **WHEN** o Top 3 está vazio
- **THEN** nenhum card é gerado
- **AND** a resposta indica a ausência de recomendações

### Requirement: Seleção de backend de renderização por configuração

O sistema SHALL selecionar a implementação de renderização a partir da configuração, aceitando apenas os valores suportados, e SHALL falhar na inicialização quando o valor está fora do conjunto aceito. Com o backend local, a renderização SHALL ocorrer sem depender de navegador headless.

#### Scenario: Backend local

- **WHEN** o backend de renderização está configurado como local
- **THEN** a renderização ocorre sem iniciar navegador headless

#### Scenario: Backend de navegador

- **WHEN** o backend de renderização está configurado para navegador headless
- **THEN** o card é gerado pelo navegador
- **AND** a dependência indisponível é reportada no health check

#### Scenario: Backend inválido

- **WHEN** a configuração indica um backend de renderização fora do conjunto aceito
- **THEN** a inicialização falha
- **AND** a mensagem lista os valores aceitos

### Requirement: Renderização não vaza dado de outro seller

O card SHALL ser gerado apenas com dados do seller da execução corrente.

#### Scenario: Isolamento por seller

- **WHEN** o card é gerado para um seller
- **THEN** todos os dados exibidos pertencem a esse seller
- **AND** nenhum dado de outro seller aparece no card

### Requirement: Card renderizado apenas para intenções analíticas

O card PNG SHALL ser renderizado somente quando a intenção da resposta for
diagnóstico de gargalos, simulação de preço ou resumo executivo de KPIs, e
houver recomendações elegíveis.

Consultas pontuais de catálogo — nome de SKU, estoque, status 1P, ranking
individual — e respostas de conversa SHALL NOT anexar card, mesmo que o estado
contenha recomendações calculadas.

#### Scenario: Diagnóstico gera card

- **WHEN** a intenção é de diagnóstico e há recomendações elegíveis
- **THEN** a resposta inclui o card PNG

#### Scenario: Simulação de preço gera card

- **WHEN** a intenção é de simulação de preço e há recomendações elegíveis
- **THEN** a resposta inclui o card PNG

#### Scenario: Consulta pontual de SKU não gera card

- **WHEN** o seller pergunta o nome ou o estoque de um SKU
- **THEN** a resposta não inclui card
- **AND** a resposta textual é devolvida normalmente

#### Scenario: Saudação não gera card

- **WHEN** o seller envia uma saudação
- **THEN** a resposta não inclui card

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
