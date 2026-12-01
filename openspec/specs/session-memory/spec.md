# session-memory Specification

## Purpose
Define como o copiloto mantém o estado conversacional de cada seller entre turnos, com isolamento entre sessões e expiração por inatividade, sem acoplar os chamadores a um armazenamento específico.

## Requirements

### Requirement: Isolamento entre sessões

O estado de uma sessão SHALL ser legível e gravável apenas pela própria chave de sessão. Uma leitura com chave diferente SHALL NOT retornar dados de outra sessão.

Uma sessão SHALL estar associada ao identificador do seller que a originou, e
o armazenamento SHALL recusar servir o estado de uma sessão a uma requisição de
outro seller, mesmo que a chave da sessão seja conhecida.

#### Scenario: Leitura da própria sessão

- **WHEN** um estado é gravado sob uma chave de sessão e lido com a mesma chave
- **THEN** o estado previamente gravado é retornado

#### Scenario: Leitura cruzada entre sessões

- **WHEN** um estado é gravado sob uma chave e lido com outra chave
- **THEN** a leitura indica ausência de estado
- **AND** nenhum dado da primeira sessão é exposto

#### Scenario: Sobrescrita da própria sessão

- **WHEN** um novo estado é gravado sob uma chave que já possui estado
- **THEN** a leitura subsequente retorna o estado mais recente

#### Scenario: Sessão consultada por outro seller

- **WHEN** uma sessão originada por um seller é consultada com o identificador de outro seller
- **THEN** a leitura indica ausência de estado
- **AND** nenhum dado da sessão original é exposto
- **AND** a sessão original permanece íntegra para o seu dono

### Requirement: Expiração por inatividade

O estado de uma sessão SHALL expirar após um intervalo configurável contado a partir da última escrita. Uma escrita SHALL renovar o prazo de expiração. A expiração SHALL ser aplicada pelo próprio armazenamento e SHALL ser verificada na leitura, de modo que um armazenamento com política de expiração própria não possa servir estado vencido.

#### Scenario: Sessão expirada

- **WHEN** o intervalo configurado transcorre desde a última escrita sem nova escrita
- **THEN** a leitura indica ausência de estado
- **AND** o estado expirado não é retornado

#### Scenario: Escrita renova o prazo

- **WHEN** uma nova escrita ocorre antes de o intervalo transcorrer
- **THEN** o prazo de expiração passa a contar da nova escrita
- **AND** a leitura dentro do novo prazo retorna o estado

#### Scenario: Estado vencido presente no armazenamento

- **WHEN** um estado vencido ainda existe fisicamente no armazenamento
- **THEN** a leitura o trata como ausente
- **AND** o estado vencido não é retornado ao chamador

### Requirement: Remoção explícita de sessão

O sistema SHALL permitir remover o estado de uma sessão por sua chave. Após a remoção, a leitura dessa chave SHALL indicar ausência de estado.

#### Scenario: Remoção de sessão existente

- **WHEN** a sessão é removida por sua chave
- **THEN** a leitura subsequente indica ausência de estado

#### Scenario: Remoção de sessão inexistente

- **WHEN** a remoção é solicitada para uma chave sem estado
- **THEN** a operação conclui sem erro
- **AND** nenhuma outra sessão é afetada

### Requirement: Ausência de estado é explícita

Uma leitura de sessão inexistente ou expirada SHALL retornar ausência explícita, distinguível de um estado vazio armazenado.

#### Scenario: Sessão nunca criada

- **WHEN** a leitura é feita para uma chave que nunca recebeu escrita
- **THEN** o resultado é ausência explícita
- **AND** o chamador consegue distinguir de um estado vazio

### Requirement: Leitura ou criação da sessão

O armazenamento SHALL oferecer a leitura-ou-criação de uma sessão a partir de
uma chave e do identificador do seller, devolvendo o estado existente quando a
sessão é válida e um estado novo associado ao seller quando ela não existe ou
expirou. A operação SHALL NOT devolver estado de sessão pertencente a outro
seller.

#### Scenario: Sessão inexistente é criada

- **WHEN** a leitura-ou-criação é chamada para uma chave sem estado
- **THEN** um estado novo é devolvido
- **AND** o estado novo está associado ao seller informado

#### Scenario: Sessão existente é reaproveitada

- **WHEN** a leitura-ou-criação é chamada para uma chave com estado válido do mesmo seller
- **THEN** o estado existente é devolvido
- **AND** nenhum estado novo é criado

#### Scenario: Chave de sessão de outro seller

- **WHEN** a leitura-ou-criação é chamada com a chave de uma sessão de outro seller
- **THEN** o estado da sessão original não é devolvido
- **AND** o chamador não recebe dados de outro seller

### Requirement: Seleção do armazenamento de sessão por configuração

O sistema SHALL selecionar a implementação de armazenamento de sessão a partir
da configuração, aceitando apenas os valores suportados, e SHALL falhar na
inicialização quando o valor configurado está fora do conjunto aceito. O valor
padrão SHALL ser o armazenamento em processo, para que execução local e testes
não dependam de serviço externo.

#### Scenario: Armazenamento em processo

- **WHEN** a configuração indica o armazenamento em processo
- **THEN** essa implementação é usada
- **AND** nenhum serviço externo é consultado

#### Scenario: Armazenamento remoto

- **WHEN** a configuração indica o armazenamento remoto
- **THEN** a implementação remota é usada

#### Scenario: Backend inválido

- **WHEN** a configuração indica um armazenamento fora do conjunto aceito
- **THEN** a inicialização falha
- **AND** a mensagem lista os valores aceitos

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

### Requirement: Sessão persiste o plano do contato proativo

A sessão SHALL persistir o plano produzido pelo contato proativo: o mapa dos
gargalos diagnosticados, a estratégia detalhada pré-computada de cada um, os
valores auditados e o turno inicial enviado.

O plano persistido SHALL respeitar o isolamento por seller já vigente: um plano
gravado numa sessão SHALL NOT ser lido por sessão de outro seller.

O plano SHALL ser armazenado em formato serializável, compatível com o
armazenamento remoto, e SHALL ser descartado junto da sessão quando ela expira
ou é removida.

#### Scenario: Plano gravado na sessão

- **WHEN** o contato proativo conclui para um seller
- **THEN** a sessão daquele seller contém o plano
- **AND** o turno seguinte da mesma sessão o recebe

#### Scenario: Plano de outro seller

- **WHEN** uma sessão de outro seller existe com plano gravado
- **THEN** o plano não é lido pela sessão do seller atual
- **AND** nenhum dado do plano é exposto

#### Scenario: Plano descartado com a sessão

- **WHEN** a sessão expira ou é removida
- **THEN** o plano deixa de estar disponível
- **AND** o turno seguinte segue sem plano

#### Scenario: Formato compatível com o armazenamento remoto

- **WHEN** o plano é gravado com o armazenamento remoto selecionado
- **THEN** a gravação conclui
- **AND** a leitura subsequente devolve o mesmo plano
