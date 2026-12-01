# Spec Delta

## ADDED Requirements

### Requirement: Nome fantasia do seller com fallback

O cadastro do seller SHALL expor o nome fantasia da loja como campo opcional.

Quando a origem não fornece o nome fantasia, o cadastro SHALL expô-lo como
ausente, e a exibição SHALL recair no nome do seller. O sistema SHALL NOT
inventar nome fantasia a partir de outra coluna nem usar o identificador do
seller como nome de exibição.

A ausência da coluna na origem SHALL NOT impedir a leitura do cadastro.

#### Scenario: Origem com nome fantasia

- **WHEN** a origem fornece o nome fantasia do seller
- **THEN** o cadastro o expõe
- **AND** a exibição o usa

#### Scenario: Origem sem nome fantasia

- **WHEN** a origem não fornece o nome fantasia
- **THEN** o campo é exposto como ausente
- **AND** a exibição usa o nome do seller
- **AND** a leitura do cadastro não falha

#### Scenario: Origem sem nome fantasia nem nome do seller

- **WHEN** a origem não fornece nome fantasia nem nome do seller
- **THEN** a exibição usa um tratamento neutro
- **AND** o identificador do seller não é usado como nome