# whatsapp-simulator Specification

## Purpose
Oferecer uma interface de demonstração da conversa entre um seller e o Agente
KAM Virtual, servida pela própria API: escolha do seller, troca de mensagens
com reenvio do identificador de sessão, exibição do card visual de
recomendações e reinício de conversa. A página existe para tornar observável —
por humano e por navegador — o que o endpoint de conversa já devolve, sem
depender de ferramentas externas.

## Requirements

### Requirement: Configuração do seller

A página SHALL permitir escolher o seller cujo contexto a conversa usa,
oferecendo atalhos para os sellers presentes na base de dados e um campo de
entrada livre. A escolha SHALL ser enviada como identificador de seller em toda
mensagem.

#### Scenario: Seller escolhido por atalho

- **WHEN** o operador seleciona um dos sellers oferecidos
- **THEN** o identificador daquele seller passa a ser usado na conversa
- **AND** a seleção é visível na página

#### Scenario: Seller digitado manualmente

- **WHEN** o operador informa um identificador de seller fora dos atalhos
- **THEN** esse identificador passa a ser usado na conversa

### Requirement: Conversa multi-turno com continuidade de sessão

A página SHALL enviar cada mensagem ao endpoint de conversa e exibir a resposta
na mesma conversa, acumulando as mensagens no cliente. A página SHALL reter o
identificador de sessão devolvido pelo serviço e SHALL reenviá-lo nos turnos
seguintes, de modo que todos os turnos permaneçam na mesma sessão.

A página SHALL permitir iniciar uma nova conversa, de modo que a mensagem
seguinte não reutilize a sessão anterior.

Esta capability garante continuidade de **sessão** (mesmo identificador, mesmo
dono). Ela SHALL NOT ser interpretada como memória conversacional do agente: o
serviço processa cada mensagem isoladamente, e carregar o histórico no
raciocínio é fora do escopo desta change.

#### Scenario: Segundo turno na mesma sessão

- **WHEN** o operador envia uma segunda mensagem na mesma conversa
- **THEN** a mensagem é enviada com o identificador de sessão devolvido no turno anterior
- **AND** as mensagens anteriores continuam visíveis na página

#### Scenario: Nova conversa descarta a sessão

- **WHEN** o operador inicia uma nova conversa
- **THEN** a mensagem seguinte é enviada sem o identificador de sessão anterior
- **AND** a página deixa de exibir a conversa anterior

#### Scenario: Sessão atual visível

- **WHEN** o serviço devolve um identificador de sessão
- **THEN** a página exibe esse identificador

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

### Requirement: Exibição do card visual

Quando a resposta do serviço incluir a imagem do card, a página SHALL exibi-la
dentro da conversa, e SHALL permitir abri-la em tamanho cheio. Quando a
resposta não incluir card, a página SHALL exibir a resposta textual normalmente.

A página SHALL indicar o especialista que respondeu, quando informado.

#### Scenario: Resposta com card

- **WHEN** a resposta inclui a imagem do card
- **THEN** a imagem é exibida na conversa
- **AND** a imagem pode ser aberta em tamanho cheio

#### Scenario: Resposta sem card

- **WHEN** a resposta não inclui a imagem do card
- **THEN** apenas o texto é exibido
- **AND** nenhuma imagem quebrada é mostrada

#### Scenario: Especialista identificado

- **WHEN** a resposta informa o especialista que respondeu
- **THEN** a página exibe essa identificação de forma discreta

### Requirement: Sugestões de início de conversa

A página SHALL oferecer sugestões de mensagem que iniciem a conversa com um
único acionamento.

#### Scenario: Sugestão acionada

- **WHEN** o operador aciona uma sugestão
- **THEN** a conversa é iniciada com aquela mensagem

### Requirement: Conversa do simulador usa a memória do servidor

A página do simulador SHALL refletir a conversa com memória mantida pelo
servidor: ao reenviar a sessão, o turno seguinte SHALL poder se referir ao
turno anterior sem que a página reenvie o histórico como se fosse contexto
auditado.

A página SHALL exibir o card apenas quando a resposta o incluir; respostas de
consulta pontual de SKU ou saudação, que não trazem card, SHALL ser exibidas
apenas como texto.

#### Scenario: Pergunta de acompanhamento

- **WHEN** o operador pergunta o nome de um SKU e, no turno seguinte, pergunta "e o estoque dele?"
- **THEN** a página envia a segunda mensagem na mesma sessão
- **AND** a resposta trata o SKU do turno anterior

#### Scenario: Resposta sem card

- **WHEN** a resposta não inclui card
- **THEN** a página exibe apenas o texto
- **AND** nenhuma imagem quebrada é mostrada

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
