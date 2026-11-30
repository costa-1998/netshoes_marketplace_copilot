# Spec Delta

## MODIFIED Requirements

### Requirement: Health check com diagnóstico de dependência

O serviço SHALL expor um endpoint de saúde que reporta os backends de dados, de
memória, de LLM e de renderização em uso. Quando uma dependência selecionada
não está operacional, o endpoint SHALL reportar indisponibilidade nomeando a
dependência.

Para o backend de dados remoto, a verificação SHALL ser uma consulta trivial
que confirme que a origem responde, executada sem tocar as tabelas de negócio.
Falha de credencial, permissão, rede ou tabela ausente SHALL degradar a
resposta do health, e SHALL NOT impedir a inicialização do serviço nem o
tratamento das demais rotas.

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

#### Scenario: Backend de dados remoto operacional

- **WHEN** o health check é consultado com o backend de dados remoto e a origem responde
- **THEN** o health reporta serviço disponível
- **AND** nenhuma dependência de dados é listada como indisponível

#### Scenario: Backend de dados remoto sem credencial

- **WHEN** o health check é consultado com o backend de dados remoto e a credencial está ausente ou inválida
- **THEN** o health reporta indisponibilidade nomeando a credencial
- **AND** o serviço continua no ar e respondendo ao health
- **AND** a falha não vaza detalhe técnico da credencial