# Spec Delta

## ADDED Requirements

### Requirement: Dependências de orquestração declaradas

O pacote SHALL declarar o framework oficial de orquestração de agentes do Google
como dependência, e SHALL NOT declarar frameworks de orquestração que tenham sido
substituídos.

A ausência de um framework de orquestração substituído SHALL ser verificável sem
executar a aplicação.

#### Scenario: Framework oficial declarado

- **WHEN** as dependências do projeto são inspecionadas
- **THEN** o framework oficial de orquestração está declarado
- **AND** o framework substituído não está declarado

#### Scenario: Import de framework removido

- **WHEN** o código de aplicação é inspecionado
- **THEN** nenhum módulo importa o framework de orquestração substituído
- **AND** a suíte de testes passa sem ele instalado

#### Scenario: Imagem constrói com as dependências novas

- **WHEN** a imagem é construída a partir do pacote
- **THEN** a instalação conclui
- **AND** a aplicação inicia e responde ao endpoint de saúde