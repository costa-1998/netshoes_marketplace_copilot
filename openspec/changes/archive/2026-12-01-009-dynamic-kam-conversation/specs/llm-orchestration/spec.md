# Spec Delta

## ADDED Requirements

### Requirement: Contexto de catálogo auditado para a redação

O contexto entregue ao modelo SHALL incluir os dados de catálogo e performance
dos SKUs do seller — código do SKU, nome do produto, GMV, unidades vendidas,
preço, estoque, margem e flag de estoque 1P — limitados aos SKUs mais relevantes
da janela e ao SKU citado na mensagem, quando houver.

Os valores monetários e percentuais SHALL aparecer formatados em pt-BR, e o
conjunto auditado SHALL conter tanto o valor bruto quanto o valor formatado, de
modo que a redação seja aceita ao citar qualquer das duas formas.

O contexto SHALL NOT incluir registros diários brutos nem identificador de
seller, preservando a fronteira existente.

#### Scenario: Pergunta sobre o produto de maior receita

- **WHEN** o seller pergunta qual é o seu principal produto
- **THEN** o contexto entregue ao modelo contém os SKUs com nome e receita
- **AND** o modelo pode nomear o produto de maior receita sem inventar dado

#### Scenario: Pergunta sobre o nome de um SKU

- **WHEN** o seller pergunta o nome de um SKU do seu catálogo
- **THEN** o contexto contém aquele SKU com o nome do produto
- **AND** a redação cita exatamente o nome auditado

#### Scenario: Valor formatado em pt-BR é aceito

- **WHEN** o contexto exibe um valor como `R$ 71.388,00` ou `1,89%`
- **THEN** a redação que cita essa forma é aceita pela validação numérica

#### Scenario: SKU fora do catálogo do seller

- **WHEN** o seller pergunta por um SKU que não está no seu catálogo
- **THEN** a resposta informa que não encontrou o SKU
- **AND** nenhum dado de produto é inventado

### Requirement: Extração numérica reconhece SKU puramente numérico

A validação numérica SHALL tratar como identificador — e não como valor — todo
código de SKU presente no contexto auditado, inclusive os formados apenas por
dígitos e separadores, como `206-0246-068-6`.

Códigos que não correspondem a SKU auditado SHALL continuar sujeitos à
validação como valores, para não abrir brecha para número inventado.

#### Scenario: SKU numérico ao lado de valor

- **WHEN** a redação cita `SKU 206-0246-068-6` e um impacto monetário
- **THEN** nenhum número é extraído do código do SKU
- **AND** apenas o impacto é validado

#### Scenario: Número inventado em formato de código

- **WHEN** a redação cita um código que não é SKU auditado, com valor fora do conjunto
- **THEN** a validação reprova a redação
- **AND** o valor é identificado como inventado

### Requirement: Redação responde à pergunta antes do template

A redação SHALL responder diretamente à pergunta do seller na primeira frase,
em linguagem natural e consultiva adequada ao WhatsApp. O formato de lista de
"Top recomendações" SHALL ser usado apenas quando a intenção for de diagnóstico
ou simulação e o seller não tiver feito pergunta pontual.

A redação SHALL preservar os guardrails: nunca citar número ou SKU fora do
contexto auditado, e nunca recomendar redução de preço em SKU com estoque 1P
ativo.

#### Scenario: Pergunta pontual não vira lista de recomendações

- **WHEN** o seller pergunta o nome de um SKU ou o seu produto mais vendido
- **THEN** a resposta começa respondendo o que foi perguntado
- **AND** não abre com "Top recomendações"

#### Scenario: Pergunta de diagnóstico mantém a lista

- **WHEN** o seller pergunta quais são os principais gargalos
- **THEN** a resposta pode apresentar as recomendações priorizadas
- **AND** cada item referencia o gargalo e o impacto auditados

#### Scenario: Guardrail de 1P preservado

- **WHEN** um SKU com estoque 1P ativo aparece no contexto
- **THEN** a redação não recomenda redução de preço para ele

### Requirement: Fallback determinístico por intenção

Quando o modelo está indisponível ou a redação é reprovada, a resposta SHALL
ser produzida por um texto determinístico adequado à intenção: consulta de
catálogo SHALL receber uma resposta de catálogo, saudação SHALL receber uma
resposta de conversa, e apenas diagnóstico e simulação SHALL receber o template
de Top recomendações.

#### Scenario: LLM falha em consulta de catálogo

- **WHEN** a intenção é consulta de catálogo e a redação do modelo falha ou é reprovada
- **THEN** a resposta traz informação de catálogo auditada
- **AND** não apresenta o template de Top recomendações

#### Scenario: LLM falha em saudação

- **WHEN** a intenção é conversa e a redação falha
- **THEN** a resposta cumprimenta ou responde a dúvida geral
- **AND** não apresenta recomendações nem card