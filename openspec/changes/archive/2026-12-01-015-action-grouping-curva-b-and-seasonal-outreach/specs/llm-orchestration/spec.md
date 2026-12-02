# Spec Delta

## ADDED Requirements

### Requirement: Identificação do produto por nome e SKU

Toda referência a um produto — na redação consultiva, no fallback
determinístico, no contato proativo, na ficha técnica e no card — SHALL
identificá-lo no formato `Nome (SKU)`, usando o nome do produto e o código do
SKU filho, com o SKU pai como alternativa quando o filho não existir.

O produto SHALL NOT ser referido apenas pelo código do SKU, e o nome SHALL NOT
ser omitido quando o contexto o traz.

#### Scenario: Produto com nome e SKU

- **WHEN** o contexto traz nome e SKU de um produto
- **THEN** a referência é o nome seguido do SKU entre parênteses
- **AND** o código do SKU aparece

#### Scenario: Produto sem nome no contexto

- **WHEN** o contexto não traz o nome do produto
- **THEN** a referência usa o código do SKU entre parênteses
- **AND** nenhum nome é inventado

#### Scenario: Mesma identidade em todos os canais

- **WHEN** o mesmo produto aparece na ficha, na lista de catálogo e no card
- **THEN** a forma de identificação é a mesma nos três
- **AND** não há duas grafias para o mesmo SKU

### Requirement: Ênfase em informação crítica da redação

A redação SHALL destacar em negrito a identidade do produto, os percentuais, os
valores financeiros e a ação principal de cada orientação.

A ênfase SHALL NOT envolver trechos longos, frases inteiras nem substituir a
informação: o texto continua legível sem a marcação, e cada marcação recai
sobre o termo que o seller precisa reter — não sobre a linha toda.

#### Scenario: Orientação com valor e percentual

- **WHEN** a redação orienta uma ação que envolve valor em reais e percentual
- **THEN** o valor e o percentual aparecem em negrito
- **AND** a ação principal aparece em negrito

#### Scenario: Ênfase sem poluir

- **WHEN** uma linha da redação tem produto, valor e ação
- **THEN** a marcação recai sobre os termos decisórios, não sobre a linha inteira
- **AND** o texto continua legível sem ela

### Requirement: Redação da ação agrupada

Quando o contexto trouxer uma ação agrupada, a redação SHALL apresentá-la como
uma única orientação, nomeando todos os produtos do grupo no formato
`Nome (SKU)`, o impacto individual de cada um e o impacto combinado quando
disponível.

A redação SHALL NOT repetir a mesma orientação uma vez por produto do grupo.

#### Scenario: Dois produtos na mesma ação

- **WHEN** a ação agrupada envolve dois produtos
- **THEN** a redação emite uma única orientação para os dois
- **AND** cita o impacto individual de cada produto
- **AND** cita o impacto combinado do grupo

#### Scenario: Ação agrupada com impacto combinado ausente

- **WHEN** o impacto combinado do grupo não está disponível
- **THEN** a redação não inventa um total
- **AND** apresenta os impactos individuais que existirem

### Requirement: Alavanca de ascensão na redação

Quando o contexto trouxer uma oportunidade de ascensão de Curva B, a redação
SHALL apresentá-la como caminho de crescimento, nomeando os sinais medidos que
a sustentam, e SHALL NOT apresentá-la como gargalo nem lhe atribuir impacto
financeiro.

#### Scenario: Oportunidade apresentada como crescimento

- **WHEN** o contexto traz uma oportunidade de ascensão com dois sinais medidos
- **THEN** a redação a apresenta como alavanca de crescimento
- **AND** nomeia os sinais que a sustentam
- **AND** não cita impacto em reais para ela

#### Scenario: Oportunidade sem número inventado

- **WHEN** a oportunidade não traz impacto financeiro
- **THEN** a redação não estima ganho de receita
- **AND** usa apenas os percentuais auditados dos sinais

## MODIFIED Requirements

### Requirement: Fallback determinístico por intenção

Quando o modelo está indisponível ou a redação é reprovada, a resposta SHALL
ser produzida por um texto determinístico adequado à intenção: consulta de
catálogo SHALL receber uma resposta de catálogo, saudação SHALL receber uma
resposta de conversa, e apenas diagnóstico e simulação SHALL receber o template
de Top recomendações.

O texto determinístico SHALL seguir as mesmas regras de apresentação da redação:
identificar o produto por `Nome (SKU)`, destacar em negrito percentuais, valores
e a ação principal, e agrupar recomendações de ação idêntica.

#### Scenario: LLM falha em consulta de catálogo

- **WHEN** a intenção é consulta de catálogo e a redação do modelo falha ou é reprovada
- **THEN** a resposta traz informação de catálogo auditada
- **AND** não apresenta o template de Top recomendações

#### Scenario: LLM falha em saudação

- **WHEN** a intenção é conversa e a redação falha
- **THEN** a resposta cumprimenta ou responde a dúvida geral
- **AND** não apresenta recomendações nem card

#### Scenario: Fallback usa a mesma identidade de produto

- **WHEN** o fallback determinístico cita um produto
- **THEN** usa o formato `Nome (SKU)`
- **AND** aplica a ênfase nos valores e na ação

#### Scenario: Fallback agrupa ações idênticas

- **WHEN** o Top 3 do fallback tem duas recomendações com a mesma ação
- **THEN** elas são apresentadas em uma única linha agrupada
- **AND** os dois produtos aparecem nomeados

### Requirement: Ficha técnica do produto

A redação SHALL produzir uma ficha técnica estruturada quando a pergunta pedir
os detalhes de um produto. A ficha SHALL conter nome, SKU, curva, preço atual,
receita no período, unidades vendidas, estoque atual, participação do item na
receita do período e um diagnóstico comercial direto, usando apenas os campos
presentes no contexto auditado.

O título da ficha SHALL identificar o produto no formato `Nome (SKU)`.

A ficha SHALL NOT conter rentabilidade, margem nem status de estoque 1P.

Campo ausente no contexto SHALL ser omitido ou declarado como indisponível,
nunca preenchido com estimativa.

#### Scenario: Ficha de produto referenciado no turno anterior

- **WHEN** o seller pede a ficha técnica de "desse produto" após citar um SKU
- **THEN** a ficha é montada para o SKU do turno anterior
- **AND** contém os campos auditados disponíveis

#### Scenario: Ficha com alerta comercial

- **WHEN** o SKU da ficha tem estoque baixo e receita relevante
- **THEN** a ficha inclui um diagnóstico direto de risco de ruptura

#### Scenario: Campo indisponível

- **WHEN** um campo da ficha não existe no contexto
- **THEN** a resposta não inventa valor para ele
- **AND** a ficha continua sendo apresentada

#### Scenario: Referente sem SKU no contexto

- **WHEN** o seller pede a ficha e nenhum SKU do contexto pode ser identificado como referente
- **THEN** a resposta pede que o seller informe o SKU
- **AND** nenhum SKU é inventado

#### Scenario: Ficha de SKU com estoque próprio

- **WHEN** o SKU da ficha tem estoque próprio da Netshoes ativo
- **THEN** a ficha não exibe status de 1P
- **AND** orienta disponibilidade e prazo sem explicar a trava interna

#### Scenario: Título da ficha com nome e SKU

- **WHEN** a ficha é montada para um produto com nome no contexto
- **THEN** o título traz o nome seguido do SKU entre parênteses
- **AND** o SKU não aparece sozinho como identificação do produto