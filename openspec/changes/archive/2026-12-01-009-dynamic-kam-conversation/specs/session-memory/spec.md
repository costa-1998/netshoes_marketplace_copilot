# Spec Delta

## ADDED Requirements

### Requirement: Sessão persiste os turnos da conversa

A sessão SHALL persistir os turnos da conversa — a mensagem do seller e a
resposta do agente — de modo que o turno seguinte disponha do contexto recente
da mesma sessão. A persistência SHALL respeitar o isolamento por seller já
existente: um turno gravado numa sessão SHALL NOT ser lido por sessão de outro
seller.

A sessão SHALL reter um número limitado de turnos, descartando os mais antigos,
para que o contexto não cresça sem limite.

#### Scenario: Turno seguinte recebe o contexto

- **WHEN** uma mensagem é processada com sucesso numa sessão
- **THEN** a pergunta e a resposta são gravadas na sessão
- **AND** o turno seguinte da mesma sessão as recebe como contexto recente

#### Scenario: Limite de turnos

- **WHEN** a sessão acumula mais turnos do que o limite
- **THEN** os turnos mais antigos são descartados
- **AND** os mais recentes permanecem disponíveis

#### Scenario: Sessão sem turnos

- **WHEN** a sessão é nova ou não tem turnos gravados
- **THEN** o processamento segue sem contexto anterior
- **AND** nenhum erro é levantado

#### Scenario: Isolamento entre sellers

- **WHEN** uma sessão de outro seller existe com turnos gravados
- **THEN** esses turnos não são lidos pela sessão do seller atual