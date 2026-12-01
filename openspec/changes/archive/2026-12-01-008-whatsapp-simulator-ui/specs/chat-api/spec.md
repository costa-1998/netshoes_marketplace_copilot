# Spec Delta

## ADDED Requirements

### Requirement: Página do simulador servida pela API

O serviço SHALL servir uma página de simulador de conversa em `GET /simulador`,
entregue como documento HTML autocontido. A página SHALL ser servida pela mesma
origem do endpoint de conversa, sem dependência de recurso externo.

A adição da página SHALL NOT alterar o contrato nem o comportamento das rotas
existentes de saúde, conversa e documentação.

#### Scenario: Página do simulador disponível

- **WHEN** `GET /simulador` é requisitado
- **THEN** a resposta é um documento HTML com sucesso
- **AND** o documento é autocontido, sem carregar recurso de origem externa

#### Scenario: Raiz do serviço

- **WHEN** `GET /` é requisitado
- **THEN** a resposta redireciona para a página do simulador

#### Scenario: Rotas existentes preservadas

- **WHEN** a página do simulador é adicionada
- **THEN** `GET /health`, `POST /chat` e a documentação continuam respondendo como antes

## MODIFIED Requirements

Nenhum requisito existente é modificado; a página é aditiva.