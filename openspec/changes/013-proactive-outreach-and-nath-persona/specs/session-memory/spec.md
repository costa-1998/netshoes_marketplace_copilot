# Spec Delta

## ADDED Requirements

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