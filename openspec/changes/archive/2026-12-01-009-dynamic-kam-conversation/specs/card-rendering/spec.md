# Spec Delta

## ADDED Requirements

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