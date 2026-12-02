# Spec Delta

## MODIFIED Requirements

### Requirement: Apresentação da conversa

A página SHALL apresentar as mensagens do seller e do agente de forma
distinguível, aplicar formatação básica de quebras de linha e ênfase ao texto
do agente, e indicar que o agente está respondendo enquanto a chamada ao
endpoint de conversa está em curso.

A ênfase SHALL reconhecer a marcação `**texto**` — dois asteriscos de cada lado
— e renderizá-la como negrito, sem deixar asterisco visível no balão.

O texto recebido do agente SHALL ser tratado como conteúdo não confiável: a
formatação aplicada SHALL NOT permitir a execução de marcação arbitrária
presente na resposta.

#### Scenario: Indicador durante a espera

- **WHEN** uma mensagem é enviada e a resposta ainda não chegou
- **THEN** a página indica que o agente está respondendo
- **AND** o indicador desaparece quando a resposta chega ou a chamada falha

#### Scenario: Falha na chamada

- **WHEN** a chamada ao endpoint de conversa falha
- **THEN** a página informa o erro na conversa
- **AND** a página permanece utilizável para o turno seguinte

#### Scenario: Texto com marcação

- **WHEN** a resposta do agente contém marcação HTML
- **THEN** a marcação é exibida como texto
- **AND** nenhum script presente na resposta é executado

#### Scenario: Texto com negrito em asteriscos duplos

- **WHEN** a resposta do agente contém `**7,5%**`
- **THEN** o trecho é exibido em negrito
- **AND** nenhum asterisco aparece no balão

#### Scenario: Asterisco isolado não vira negrito

- **WHEN** a resposta do agente contém um único asterisco sem par
- **THEN** o asterisco é exibido como texto
- **AND** nenhuma marcação é aberta

## ADDED Requirements

### Requirement: Escolha da ocasião comercial no simulador

A página SHALL permitir escolher a ocasião comercial do disparo proativo, com a
opção de deixar a inferência por data, e SHALL enviar a ocasião escolhida ao
serviço.

A ocasião escolhida SHALL ser visível na página antes do disparo, e a opção de
inferência SHALL ser o estado inicial.

#### Scenario: Ocasião comercial escolhida

- **WHEN** o operador escolhe a ocasião Black Friday e aciona o contato proativo
- **THEN** a ocasião é enviada ao serviço
- **AND** a mensagem exibida reflete aquela ocasião

#### Scenario: Ocasião deixada em automático

- **WHEN** o operador não escolhe ocasião e aciona o contato proativo
- **THEN** o serviço recebe o disparo sem ocasião
- **AND** a ocasião é inferida pela data

#### Scenario: Ocasião escolhida não sobrevive ao reinício

- **WHEN** o operador inicia uma nova conversa
- **THEN** a ocasião volta ao modo automático
- **AND** o disparo seguinte é inferido pela data