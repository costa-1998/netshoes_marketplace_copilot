# Spec Delta

## MODIFIED Requirements

### Requirement: Endpoint de conversa

O serviço SHALL expor um endpoint de conversa que recebe a mensagem do seller e devolve a resposta consolidada. A mensagem vazia SHALL ser rejeitada com erro de validação. A resposta SHALL incluir, quando houver recomendações e a renderização estiver disponível, a imagem do card; a ausência do card SHALL ser representada como ausência e SHALL NOT impedir a resposta textual.

#### Scenario: Mensagem válida

- **WHEN** o endpoint recebe uma mensagem não vazia
- **THEN** a resposta contém a resposta do copiloto
- **AND** a resposta respeita o limite de três recomendações

#### Scenario: Mensagem vazia

- **WHEN** o endpoint recebe mensagem vazia
- **THEN** a requisição é rejeitada com erro de validação
- **AND** o fluxo de análise não é executado

#### Scenario: Resposta com card

- **WHEN** existem recomendações e a renderização está disponível
- **THEN** a resposta inclui a imagem do card
- **AND** os campos existentes da resposta permanecem inalterados

#### Scenario: Resposta sem card

- **WHEN** não há recomendações ou a renderização não está disponível
- **THEN** a resposta não inclui card
- **AND** a resposta textual é devolvida normalmente

### Requirement: Health check com diagnóstico de dependência

O serviço SHALL expor um endpoint de saúde que reporta os backends de dados, de memória, de LLM e de renderização em uso. Quando uma dependência selecionada não está operacional, o endpoint SHALL reportar indisponibilidade nomeando a dependência.

#### Scenario: Serviço saudável

- **WHEN** o health check é consultado com todos os backends operacionais
- **THEN** a resposta indica serviço disponível
- **AND** os backends em uso são reportados

#### Scenario: Dependência selecionada indisponível

- **WHEN** o health check é consultado com um backend selecionado que não está implementado
- **THEN** a resposta indica indisponibilidade
- **AND** a dependência indisponível é nomeada

#### Scenario: Backend de renderização sem navegador

- **WHEN** o backend de renderização está configurado para navegador headless e o navegador não está disponível
- **THEN** o health check nomeia a dependência indisponível
- **AND** a resposta textual do chat continua operante