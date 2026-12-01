# Spec Delta

## ADDED Requirements

### Requirement: Endpoint de contato proativo

O serviço SHALL expor um endpoint de contato proativo que inicia a conversa
pelo copiloto para o seller do contexto autenticado, aceitando o identificador
de seller em cabeçalho e, opcionalmente, um identificador de sessão.

A resposta SHALL incluir o identificador da sessão em que o contato foi
gravado, o texto da mensagem proativa, o resumo dos gargalos apresentados e a
imagem do card quando ela tiver sido gerada. A ausência do card SHALL ser
representada como ausência e SHALL NOT impedir a resposta textual.

O endpoint SHALL reutilizar as regras de resolução de sessão do endpoint de
conversa, inclusive a recusa de sessão pertencente a outro seller, e SHALL NOT
alterar o contrato nem o comportamento do endpoint de conversa.

#### Scenario: Contato proativo disparado

- **WHEN** o endpoint recebe o identificador de um seller com gargalos
- **THEN** a resposta contém a mensagem proativa
- **AND** a resposta identifica a sessão criada
- **AND** a resposta lista o resumo dos gargalos apresentados

#### Scenario: Contato proativo sem seller

- **WHEN** o endpoint é chamado sem identificador de seller e sem sessão
- **THEN** a requisição é rejeitada
- **AND** nenhum diagnóstico é executado

#### Scenario: Contato proativo em sessão existente

- **WHEN** o endpoint recebe um identificador de sessão válido do mesmo seller
- **THEN** o plano é gravado naquela sessão
- **AND** o identificador devolvido é o mesmo recebido

#### Scenario: Contato proativo com card

- **WHEN** há recomendações e a renderização está disponível
- **THEN** a resposta inclui a imagem do card

#### Scenario: Contato proativo sem card

- **WHEN** não há recomendações ou a renderização não está disponível
- **THEN** a resposta não inclui card
- **AND** a mensagem textual é devolvida normalmente

#### Scenario: Erro sem vazamento no contato proativo

- **WHEN** uma falha não tratada ocorre durante o contato proativo
- **THEN** a resposta é um erro interno com identificador de correlação
- **AND** o corpo não contém stack trace, nome de tabela, caminho de arquivo ou credencial

### Requirement: Página do simulador oferece o disparo do contato proativo

A página do simulador SHALL oferecer um acionamento de contato proativo para o
seller selecionado, ao lado do acionamento de nova conversa.

O acionamento SHALL iniciar uma conversa nova — sem reutilizar o plano de uma
conversa anterior — e SHALL adotar a sessão devolvida pelo serviço para os
turnos seguintes, de modo que a resposta do seller encontre o plano gravado.

#### Scenario: Disparo do contato proativo

- **WHEN** o operador aciona o contato proativo com um seller selecionado
- **THEN** a mensagem proativa é exibida na conversa
- **AND** a sessão devolvida passa a ser usada nos turnos seguintes

#### Scenario: Contato proativo sem seller selecionado

- **WHEN** o operador aciona o contato proativo sem seller selecionado
- **THEN** a página informa que é preciso escolher um seller
- **AND** nenhuma chamada é feita

#### Scenario: Resposta do seller encontra o plano

- **WHEN** o operador responde escolhendo um gargalo após o contato proativo
- **THEN** a mensagem é enviada com a sessão do contato proativo
- **AND** a resposta aprofunda o gargalo escolhido