# Spec Delta

## MODIFIED Requirements

### Requirement: Endpoint de conversa

O serviço SHALL expor um endpoint de conversa que recebe a mensagem do seller e devolve a resposta consolidada. A mensagem vazia SHALL ser rejeitada com erro de validação. A resposta SHALL incluir, quando houver recomendações e a renderização estiver disponível, a imagem do card; a ausência do card SHALL ser representada como ausência e SHALL NOT impedir a resposta textual.

A resposta SHALL identificar a sessão conversacional em que a mensagem foi
processada, tanto no corpo quanto em cabeçalho de resposta, para que o cliente
consiga continuar o histórico no turno seguinte. Quando o cliente não envia
identificador de sessão, o identificador gerado SHALL ser devolvido na resposta
e SHALL corresponder à sessão efetivamente usada. Um identificador de sessão
enviado pelo cliente SHALL ser ecoado sem alteração.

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

#### Scenario: Sessão iniciada pelo servidor

- **WHEN** a requisição chega sem identificador de sessão e é processada com sucesso
- **THEN** a resposta identifica a sessão criada
- **AND** uma requisição seguinte que envie esse identificador reaproveita o mesmo seller

#### Scenario: Sessão informada pelo cliente

- **WHEN** a requisição chega com identificador de sessão válido
- **THEN** a resposta identifica a mesma sessão recebida
- **AND** o histórico daquela sessão é usado no processamento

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

O mesmo vale para o backend de sessão remoto: quando selecionado, ele SHALL ser
verificado e, em caso de falha, nomeado como dependência indisponível, sem
derrubar o serviço.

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

#### Scenario: Backend de sessão remoto inacessível

- **WHEN** o health check é consultado com o backend de sessão remoto e a verificação falha
- **THEN** o health reporta indisponibilidade nomeando a dependência de sessão
- **AND** o serviço continua no ar e respondendo ao health
- **AND** a falha não vaza credencial nem detalhe técnico