# Spec Delta

## ADDED Requirements

### Requirement: Artefatos de renderização declarados no pacote

Os artefatos exigidos pela renderização de card SHALL estar declarados como
parte do pacote distribuído, e não incluídos por consequência do backend de
build. A ausência de um artefato declarado SHALL ser detectável sem executar a
aplicação.

#### Scenario: Artefato presente no pacote construído

- **WHEN** o pacote distribuído é construído
- **THEN** o artefato de template do card está presente dentro dele
- **AND** a presença é verificável sem iniciar a aplicação

#### Scenario: Troca do backend de build

- **WHEN** o backend de build do pacote é trocado
- **THEN** o artefato de template continua presente
- **AND** a garantia vem da declaração, não do comportamento do backend

### Requirement: Provisionamento idempotente do ambiente

O sistema SHALL oferecer um meio de provisionar o ambiente de execução que
habilite as APIs necessárias, crie os recursos de armazenamento e a identidade
de serviço com seus papéis mínimos, e que possa ser executado repetidamente sem
efeito colateral nem falha quando os recursos já existem.

#### Scenario: Primeira execução em ambiente vazio

- **WHEN** o provisionamento roda num projeto sem os recursos
- **THEN** as APIs necessárias são habilitadas
- **AND** os recursos de armazenamento e a identidade de serviço são criados com os papéis mínimos

#### Scenario: Reexecução em ambiente já provisionado

- **WHEN** o provisionamento roda novamente num projeto já provisionado
- **THEN** a execução conclui com sucesso
- **AND** nenhum recurso existente é recriado nem duplicado
- **AND** nenhuma configuração existente é removida

#### Scenario: Concessão de papéis ao operador

- **WHEN** o provisionamento é invocado indicando o operador de deploy
- **THEN** o operador recebe os papéis necessários para executar o deploy
- **AND** nenhum papel além dos de deploy é concedido ao operador

#### Scenario: Ambiente sem permissão de provisionamento

- **WHEN** o provisionamento é executado por uma identidade sem permissão para criar os recursos
- **THEN** a execução falha com mensagem que identifica a permissão faltante
- **AND** nenhum recurso é deixado em estado parcial silencioso

### Requirement: Pré-condição verificada antes do deploy

O deploy SHALL verificar, antes de iniciar a construção da imagem, que a
identidade de serviço exigida existe, e SHALL falhar com orientação explícita
quando ela não existe, em vez de falhar no meio da construção.

#### Scenario: Identidade de serviço ausente

- **WHEN** o deploy é solicitado num ambiente onde a identidade de serviço não existe
- **THEN** a execução falha antes de iniciar a construção
- **AND** a mensagem orienta o provisionamento do ambiente

#### Scenario: Identidade de serviço presente

- **WHEN** o deploy é solicitado num ambiente provisionado
- **THEN** a verificação conclui
- **AND** a construção da imagem prossegue