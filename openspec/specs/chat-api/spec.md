# chat-api Specification

## Purpose
Define a superfície HTTP pela qual o seller interage com o copiloto, garantindo contexto de sessão confiável, health check que distingue dependência indisponível e respostas de erro que não vazam detalhe interno.

## Requirements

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

### Requirement: Seller derivado do contexto da sessão

O serviço SHALL derivar o identificador do seller do contexto de sessão, e SHALL criar uma sessão quando não houver uma. Um identificador de seller presente no corpo da requisição SHALL NOT sobrescrever o valor da sessão.

#### Scenario: Sessão existente

- **WHEN** a requisição chega com uma sessão ativa
- **THEN** o seller da sessão é usado na análise

#### Scenario: Sessão ausente

- **WHEN** a requisição chega sem sessão ativa
- **THEN** uma sessão é criada
- **AND** o seller associado a ela é usado na análise

#### Scenario: Seller divergente no corpo da requisição

- **WHEN** o corpo da requisição contém um identificador de seller diferente do da sessão
- **THEN** o valor da sessão prevalece
- **AND** o valor do corpo é ignorado

### Requirement: Erros sem vazamento de detalhe interno

O serviço SHALL mapear erros de domínio para respostas de erro do cliente e falhas inesperadas para erro interno, sempre com um identificador de correlação e sem stack trace, nome de tabela, caminho de arquivo ou credencial no corpo da resposta.

#### Scenario: Erro de domínio

- **WHEN** uma requisição viola uma regra de domínio
- **THEN** a resposta é um erro de cliente
- **AND** a mensagem é legível e não expõe detalhe interno

#### Scenario: Falha inesperada

- **WHEN** uma falha não tratada ocorre durante a requisição
- **THEN** a resposta é um erro interno com identificador de correlação
- **AND** o corpo não contém stack trace, nome de tabela, caminho de arquivo ou credencial

### Requirement: Configuração inválida impede a inicialização

O serviço SHALL validar a configuração na criação e SHALL falhar ao iniciar quando um backend configurado está fora dos valores aceitos.

#### Scenario: Configuração válida

- **WHEN** o serviço é criado com backends válidos
- **THEN** a criação conclui
- **AND** o health check responde com sucesso

#### Scenario: Configuração inválida

- **WHEN** o serviço é criado com um backend fora dos valores aceitos
- **THEN** a criação falha
- **AND** a mensagem lista os valores aceitos

### Requirement: Portas resolvidas por configuração

As rotas SHALL obter as implementações de dados e de memória a partir da configuração, e SHALL NOT instanciá-las diretamente.

#### Scenario: Resolução por backend configurado

- **WHEN** o backend de dados está configurado como local
- **THEN** a rota usa a implementação local
- **AND** quando configurado como BigQuery, a rota usa a implementação correspondente

### Requirement: Página do simulador servida pela API

O serviço SHALL servir uma página de simulador de conversa em `GET /simulador`,
entregue como documento HTML autocontido. A página SHALL ser servida pela mesma
origem do endpoint de conversa, sem dependência de recurso externo.

A adição da página SHALL NOT alterar o contrato nem o comportamento das rotas
existentes de saúde, conversa e documentação.

#### Scenario: Página do simulador disponível

- **WHEN** `GET /simulador` é requisitado
- **THEN** a resposta é um documento HTML com sucesso
- **AND** o documento é autocontido, sem carregar recurso de origem externa

#### Scenario: Raiz do serviço

- **WHEN** `GET /` é requisitado
- **THEN** a resposta redireciona para a página do simulador

#### Scenario: Rotas existentes preservadas

- **WHEN** a página do simulador é adicionada
- **THEN** `GET /health`, `POST /chat` e a documentação continuam respondendo como antes

### Requirement: Endpoint de contato proativo

O serviço SHALL expor um endpoint de contato proativo que inicia a conversa
pelo copiloto para o seller do contexto autenticado, aceitando o identificador
de seller em cabeçalho e, opcionalmente, um identificador de sessão.

O endpoint SHALL aceitar, opcionalmente, a ocasião comercial do disparo no
corpo da requisição. Um corpo ausente SHALL preservar o comportamento anterior:
a ocasião é inferida pela data de referência. Uma ocasião fora do conjunto
aceito SHALL ser rejeitada com erro de validação, e SHALL NOT ser ignorada em
silêncio.

A resposta SHALL incluir o identificador da sessão em que o contato foi
gravado, o texto da mensagem proativa, o resumo dos gargalos apresentados, a
ocasião comercial aplicada e a imagem do card quando ela tiver sido gerada. A
ausência do card SHALL ser representada como ausência e SHALL NOT impedir a
resposta textual.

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

#### Scenario: Contato proativo com ocasião informada

- **WHEN** o corpo informa a ocasião comercial do disparo
- **THEN** a resposta informa a ocasião aplicada
- **AND** o plano é gravado com aquela ocasião

#### Scenario: Contato proativo sem corpo

- **WHEN** o endpoint é chamado sem corpo de requisição
- **THEN** o contato proativo é iniciado normalmente
- **AND** a ocasião é inferida pela data de referência

#### Scenario: Ocasião inválida no contato proativo

- **WHEN** o corpo informa uma ocasião fora do conjunto aceito
- **THEN** a requisição é rejeitada com erro de validação
- **AND** nenhum diagnóstico é executado nem sessão é criada

#### Scenario: Seller não vem do corpo

- **WHEN** o corpo da requisição informa um identificador de seller
- **THEN** o identificador é descartado
- **AND** o seller continua sendo o do contexto autenticado

### Requirement: Página do simulador oferece o disparo do contato proativo

A página do simulador SHALL oferecer um acionamento de contato proativo para o
seller selecionado, ao lado do acionamento de nova conversa.

A página SHALL permitir escolher a ocasião comercial do disparo, com a opção de
deixar a inferência por data, e SHALL enviar a ocasião escolhida no corpo da
requisição. A opção de inferência SHALL ser o estado inicial, e a requisição
SHALL ser enviada sem corpo nesse modo.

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

#### Scenario: Ocasião comercial escolhida

- **WHEN** o operador escolhe a ocasião Black Friday e aciona o contato proativo
- **THEN** a ocasião é enviada no corpo da requisição
- **AND** a mensagem proativa reflete aquela ocasião

#### Scenario: Ocasião em modo automático

- **WHEN** o operador aciona o contato proativo sem escolher ocasião
- **THEN** a requisição é enviada sem corpo
- **AND** o serviço infere a ocasião pela data

#### Scenario: Ocasião volta ao automático em nova conversa

- **WHEN** o operador inicia uma nova conversa
- **THEN** a ocasião escolhida volta ao modo automático
- **AND** o disparo seguinte é inferido pela data
