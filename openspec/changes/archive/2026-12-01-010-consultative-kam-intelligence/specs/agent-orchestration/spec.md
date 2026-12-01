# Spec Delta

## ADDED Requirements

### Requirement: Intenção de ficha técnica

O roteamento SHALL distinguir o pedido de detalhes de um produto — ficha
técnica, raio-x, "detalhes dele/desse produto" — como intenção própria, com
precedência sobre a consulta de catálogo genérica, já que "ficha técnica desse
produto" casa as duas.

O especialista da ficha SHALL resolver o SKU referido a partir do turno
anterior quando a mensagem não o nomear, e SHALL NOT inventar SKU quando não
houver referente identificável.

#### Scenario: Pedido explícito de ficha

- **WHEN** o seller pede a ficha técnica de um produto
- **THEN** a intenção é a de ficha técnica

#### Scenario: Ficha de produto referenciado

- **WHEN** o seller pede a ficha de "desse produto" e o turno anterior citou um SKU
- **THEN** a ficha é montada para aquele SKU

#### Scenario: Ficha sem referente

- **WHEN** o seller pede a ficha sem citar SKU e sem turno anterior que o defina
- **THEN** a resposta pede o SKU
- **AND** nenhum SKU é inventado

#### Scenario: Precedência sobre consulta genérica

- **WHEN** a mensagem casa tanto ficha técnica quanto consulta de catálogo
- **THEN** a intenção de ficha técnica prevalece