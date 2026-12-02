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

Os atalhos SHALL apontar para sellers que tenham dados de performance na base
usada pela demonstração, de modo que a conversa aberta por um atalho produza
diagnóstico em vez de ausência de dado.

Quando o seller escolhido tiver nome de loja conhecido, esse nome SHALL ser
exibido no cabeçalho do aparelho, junto do identificador usado na chamada.

#### Scenario: Seller escolhido por atalho

- **WHEN** o operador seleciona um dos sellers oferecidos
- **THEN** o identificador daquele seller passa a ser usado na conversa
- **AND** a seleção é visível na página

#### Scenario: Atalho aponta para seller com dados

- **WHEN** o operador seleciona um dos sellers oferecidos
- **THEN** aquele seller tem registros de performance na base da demonstração
- **AND** a conversa produz diagnóstico no período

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

As mensagens SHALL ser exibidas dentro da tela do aparelho, em balões com
indicação de autoria, sobre o fundo de conversa do aplicativo.

O indicador de espera SHALL identificar a agente pelo nome.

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

#### Scenario: Indicador nomeia a agente

- **WHEN** a página aguarda a resposta do serviço
- **THEN** o indicador de espera identifica a Nath como quem está digitando

#### Scenario: Mensagens dentro da tela do aparelho

- **WHEN** uma mensagem do seller ou do agente é exibida
- **THEN** ela aparece dentro da tela do aparelho
- **AND** o balão distingue autor e mantém a ênfase aplicada

### Requirement: Exibição do card visual

Quando a resposta do serviço incluir a imagem do card, a página SHALL exibi-la
dentro da conversa, e SHALL permitir abri-la em tamanho cheio. Quando a
resposta não incluir card, a página SHALL exibir a resposta textual normalmente.

A imagem do card SHALL ser exibida na largura útil da tela do aparelho, de modo
que o conteúdo do card seja legível sem abrir o tamanho cheio.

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

#### Scenario: Card na largura da tela do aparelho

- **WHEN** a resposta inclui a imagem do card e a conversa está dentro do aparelho
- **THEN** a imagem ocupa a largura útil do balão na tela
- **AND** não é cortada nem ultrapassa a moldura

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

### Requirement: Apresentação da conversa em mockup de smartphone

A página SHALL apresentar a conversa dentro de uma moldura de smartphone
centralizada, de proporção fixa, com bezel escuro, cantos arredondados, botões
físicos laterais decorativos, câmera frontal e barra de gesto inferior.

A moldura SHALL NOT ser deformada pelo conteúdo da conversa: a tela do aparelho
tem dimensão própria, e o conteúdo rola dentro dela.

A tela do aparelho SHALL conter uma barra de status com o horário corrente e
ícones de sinal, rede sem fio e bateria.

O cabeçalho do aplicativo dentro da tela SHALL identificar a agente pelo nome e
pelo cargo — **Nath**, Gerente de Contas da **Netshoes** — com avatar, selo de
verificação e ícones de chamada e menu, e SHALL exibir o nome da loja conectada
como subtítulo.

Quando o nome da loja não for conhecido, o subtítulo SHALL identificar o seller
pelo identificador, sem inventar nome de loja.

#### Scenario: Conversa exibida dentro do aparelho

- **WHEN** a página é carregada
- **THEN** a conversa é apresentada dentro da moldura de um smartphone
- **AND** a moldura tem proporção de aparelho, independente do conteúdo

#### Scenario: Barra de status com horário corrente

- **WHEN** a página é carregada
- **THEN** a barra de status exibe o horário do dispositivo
- **AND** exibe os ícones de sinal, rede sem fio e bateria

#### Scenario: Cabeçalho identifica a Nath

- **WHEN** a página é carregada
- **THEN** o cabeçalho da tela exibe o nome da Nath e o cargo de Gerente de Contas na Netshoes
- **AND** exibe avatar, selo de verificação e ícones de chamada e menu

#### Scenario: Loja conectada no cabeçalho

- **WHEN** o operador seleciona um seller cujo nome de loja é conhecido
- **THEN** o cabeçalho do aparelho exibe o nome da loja como subtítulo

#### Scenario: Seller sem nome de loja conhecido

- **WHEN** o operador informa um seller fora dos atalhos
- **THEN** o cabeçalho do aparelho identifica o seller pelo identificador
- **AND** nenhum nome de loja é inventado

#### Scenario: Conversa rola dentro da tela

- **WHEN** a conversa acumula mais mensagens do que cabem na tela do aparelho
- **THEN** a área de conversa rola dentro da moldura
- **AND** a moldura mantém a proporção e a barra de composição continua visível

### Requirement: Painel de controles de demonstração

Os controles de operação SHALL ser apresentados em um painel separado da tela do
aparelho, de modo que a tela do smartphone contenha apenas a conversa.

O painel SHALL reunir, em blocos identificados: a escolha do seller, o disparo
do contato proativo com a escolha da ocasião comercial, o reinício da conversa e
as sugestões de mensagem.

O painel SHALL poder ser recolhido e expandido pelo operador, e o estado de
recolhimento SHALL ser refletido de forma acessível.

O disparo do contato proativo SHALL ser apresentado como ação principal do
painel.

#### Scenario: Controles fora da tela do aparelho

- **WHEN** a página é carregada
- **THEN** os controles de seller, ocasião e disparo aparecem no painel
- **AND** a tela do aparelho contém apenas a conversa e a barra de mensagem

#### Scenario: Painel recolhido

- **WHEN** o operador recolhe o painel
- **THEN** os controles deixam de ocupar espaço ao lado do aparelho
- **AND** o estado de recolhimento é refletido de forma acessível

#### Scenario: Sugestões no painel

- **WHEN** o operador aciona uma sugestão do painel
- **THEN** a conversa é iniciada com aquela mensagem
- **AND** a mensagem aparece dentro da tela do aparelho

### Requirement: Layout responsivo da demonstração

Em telas largas, o painel e o aparelho SHALL ser dispostos lado a lado. Em telas
estreitas, SHALL ser empilhados, com o painel acima do aparelho e a proporção do
aparelho preservada.

A página SHALL NOT exigir rolagem horizontal em nenhuma das disposições.

#### Scenario: Tela larga

- **WHEN** a página é exibida em tela larga
- **THEN** o painel e o aparelho aparecem lado a lado
- **AND** o aparelho mantém a proporção

#### Scenario: Tela estreita

- **WHEN** a página é exibida em tela estreita
- **THEN** o painel e o aparelho são empilhados, com o painel acima
- **AND** a proporção do aparelho é preservada
- **AND** não há rolagem horizontal
