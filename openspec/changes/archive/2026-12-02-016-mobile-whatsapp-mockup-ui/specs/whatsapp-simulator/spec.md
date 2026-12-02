# Spec Delta

## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: Configuração do seller

A página SHALL permitir escolher o seller cujo contexto a conversa usa,
oferecendo atalhos para os sellers presentes na base de dados e um campo de
entrada livre. A escolha SHALL ser enviada como identificador de seller em toda
mensagem.

Quando o seller escolhido tiver nome de loja conhecido, esse nome SHALL ser
exibido no cabeçalho do aparelho, junto do identificador usado na chamada.

#### Scenario: Seller escolhido por atalho

- **WHEN** o operador seleciona um dos sellers oferecidos
- **THEN** o identificador daquele seller passa a ser usado na conversa
- **AND** a seleção é visível na página

#### Scenario: Seller digitado manualmente

- **WHEN** o operador informa um identificador de seller fora dos atalhos
- **THEN** esse identificador passa a ser usado na conversa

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