# agent-orchestration Specification

## Purpose
Define como o copiloto encadeia roteamento, análise especializada e consolidação em um fluxo único, mantendo o seller do contexto em todas as etapas e permanecendo executável sem dependência de rede.

## Requirements

### Requirement: Estado de execução com seller obrigatório

O fluxo SHALL transportar um estado tipado que inclui o identificador do seller,
a mensagem do usuário, o especialista selecionado, as recomendações propostas,
os resultados de guardrail, a resposta final, o erro e um identificador de
correlação. O identificador do seller SHALL ser obrigatório para iniciar a
execução.

O estado SHALL residir no estado de sessão do framework de orquestração, e
SHALL NOT depender de variável global, de contexto de thread ou de atributo do
processo para atravessar as etapas.

#### Scenario: Execução com seller presente

- **WHEN** o fluxo inicia com identificador de seller no estado
- **THEN** a execução prossegue
- **AND** o identificador do seller permanece disponível em todas as etapas

#### Scenario: Execução sem seller

- **WHEN** o fluxo inicia sem identificador de seller
- **THEN** a execução é interrompida
- **AND** nenhuma consulta de dados é realizada

#### Scenario: Estado não atravessa execuções

- **WHEN** duas execuções concorrentes de sellers distintos rodam no mesmo processo
- **THEN** cada uma enxerga apenas o próprio estado
- **AND** nenhum valor de uma execução aparece na outra

### Requirement: Roteamento determinístico por intenção

O fluxo SHALL selecionar o especialista a partir da intenção da mensagem. Com o
backend de LLM local, a seleção SHALL ser por regra determinística, sem chamada
a modelo de linguagem; com o backend de LLM remoto, a seleção SHALL usar a
interpretação estruturada do modelo e SHALL recair na regra determinística
quando a interpretação falhar ou não satisfizer o contrato. Uma intenção não
reconhecida SHALL ser encaminhada para um caminho explícito de resposta padrão,
não para erro.

O encaminhamento por intenção SHALL ser declarado no grafo de orquestração, e
SHALL NOT depender de o modelo escolher o próximo passo.

#### Scenario: Intenção reconhecida

- **WHEN** a mensagem corresponde a uma intenção suportada
- **THEN** o especialista correspondente é selecionado
- **AND** a mesma mensagem sempre seleciona o mesmo especialista

#### Scenario: Intenção não reconhecida

- **WHEN** a mensagem não corresponde a nenhuma intenção suportada
- **THEN** o fluxo segue o caminho de resposta padrão
- **AND** a execução não falha

#### Scenario: Interpretação remota falha

- **WHEN** o backend de LLM remoto devolve saída inválida ou falha
- **THEN** a seleção recai na regra determinística
- **AND** a execução não falha

#### Scenario: Rota não prevista no grafo

- **WHEN** a intenção classificada não corresponde a nenhuma rota declarada
- **THEN** o fluxo segue a rota padrão
- **AND** a execução conclui com resposta válida

### Requirement: Ferramentas recebem seller do estado

Ferramentas determinísticas SHALL receber o identificador do seller do estado da
execução e SHALL NOT aceitá-lo como parâmetro fornecido pelo modelo ou pelo
texto do usuário.

#### Scenario: Chamada de ferramenta pelo fluxo

- **WHEN** o fluxo invoca uma ferramenta de análise
- **THEN** o identificador do seller é fornecido pelo estado
- **AND** a assinatura da ferramenta não expõe o identificador do seller como entrada do chamador

#### Scenario: Modelo tenta informar o seller

- **WHEN** a saída do modelo menciona um identificador de seller
- **THEN** esse valor é ignorado
- **AND** a leitura usa o seller do estado da execução

### Requirement: Execução completa sem dependência de rede

O fluxo SHALL concluir de ponta a ponta produzindo resposta e estado final sem
realizar chamada a serviço externo quando os backends de LLM e de dados estão
configurados como locais. Com backends remotos configurados, a chamada externa é
permitida, mas a falha de rede SHALL NOT impedir a resposta.

O modo local SHALL executar o mesmo fluxo de orquestração do modo remoto, e SHALL
NOT usar um caminho alternativo que contorne as etapas do pipeline.

#### Scenario: Execução offline

- **WHEN** o fluxo é executado com os backends locais de dados e de LLM
- **THEN** a execução conclui com resposta preenchida
- **AND** nenhuma chamada de rede é realizada

#### Scenario: Falha de rede com backend remoto

- **WHEN** o backend remoto de LLM falha durante a execução
- **THEN** o fluxo conclui pelo caminho determinístico
- **AND** o chamador recebe resposta válida

#### Scenario: Modo local usa o mesmo pipeline

- **WHEN** o backend de LLM está configurado como local
- **THEN** as etapas de validação, roteamento, análise, consolidação e renderização são executadas
- **AND** o estado final é produzido pelas mesmas etapas do modo remoto

### Requirement: Falha em etapa é registrada no estado

Quando uma etapa do fluxo levanta erro, o fluxo SHALL registrar a falha no estado
e SHALL devolver uma resposta de erro controlada, sem propagar a exceção bruta ao
chamador.

#### Scenario: Erro em etapa de análise

- **WHEN** uma etapa levanta erro durante a execução
- **THEN** o estado final registra a falha
- **AND** o chamador recebe resposta de erro controlada
- **AND** o identificador de correlação permite localizar a falha no log

### Requirement: Consolidação aplica guardrails e Top 3

Antes de devolver a resposta, o fluxo SHALL remover recomendações bloqueadas ou
não avaliáveis e SHALL limitar o resultado às três de maior impacto financeiro
estimado. O especialista SHALL propor recomendações a partir do diagnóstico
determinístico do catálogo consolidado por SKU filho, e o impacto de cada
recomendação SHALL ser o impacto mensal estimado do diagnóstico — SHALL NOT ser
um valor constante por tipo de gargalo.

Para as intenções de diagnóstico e simulação, a resposta SHALL apresentar as
recomendações priorizadas; para consulta de catálogo e conversa, a resposta
SHALL NOT apresentar a lista de Top recomendações, ainda que recomendações
tenham sido calculadas no estado.

#### Scenario: Especialista propõe recomendação bloqueada

- **WHEN** o especialista propõe uma recomendação bloqueada por guardrail junto de outras aprovadas
- **THEN** a recomendação bloqueada é removida da resposta
- **AND** as aprovadas permanecem elegíveis

#### Scenario: Especialista propõe mais de três candidatas

- **WHEN** o especialista propõe mais de três recomendações aprovadas
- **THEN** a resposta final contém no máximo três
- **AND** são as de maior impacto financeiro estimado

#### Scenario: Recomendação a partir do diagnóstico consolidado

- **WHEN** o especialista analisa o catálogo do seller
- **THEN** as recomendações são derivadas dos diagnósticos por SKU filho consolidado
- **AND** o impacto de cada recomendação é o impacto mensal estimado do seu diagnóstico

#### Scenario: SKU filho com múltiplos dias na janela

- **WHEN** um SKU filho aparece em vários dias da janela
- **THEN** ele contribui com no máximo uma recomendação
- **AND** o impacto não é multiplicado pelo número de dias

#### Scenario: Diagnóstico apresenta Top 3

- **WHEN** a intenção é de diagnóstico e há recomendações aprovadas
- **THEN** a resposta apresenta até três recomendações priorizadas

#### Scenario: Consulta de catálogo não apresenta Top 3

- **WHEN** a intenção é de consulta de catálogo
- **THEN** a resposta responde a pergunta feita
- **AND** não apresenta a lista de Top recomendações

### Requirement: Subagentes consomem apenas resultados auditados

Os subagentes especialistas SHALL obter recomendações, valores e ordenação
exclusivamente das ferramentas determinísticas de diagnóstico e de simulação. O
modelo de linguagem SHALL NOT ser fonte de número, guardrail ou posição no Top 3.

#### Scenario: Especialista executa ferramenta determinística

- **WHEN** um subagente especialista é acionado
- **THEN** ele consome o resultado de uma ferramenta determinística
- **AND** as recomendações propostas carregam os valores auditados

#### Scenario: Modelo tenta propor valor próprio

- **WHEN** a saída do modelo sugere um valor divergente do auditado
- **THEN** o valor do modelo é descartado
- **AND** prevalece o valor determinístico

### Requirement: Estado transporta o card renderizado

O estado final SHALL poder transportar o card renderizado da execução, sem afetar
os demais campos nem a resposta textual.

#### Scenario: Card no estado final

- **WHEN** há recomendações e a renderização está habilitada
- **THEN** o estado final carrega o card renderizado
- **AND** a resposta textual permanece preenchida

#### Scenario: Renderização desabilitada

- **WHEN** a renderização está configurada como local sem geração de imagem
- **THEN** o estado final não carrega card
- **AND** a execução conclui normalmente

### Requirement: Intenções de catálogo e conversa

O roteamento SHALL distinguir quatro famílias de pergunta: diagnóstico, simulação
de preço, consulta de catálogo (`catalogo_sku`) e conversa geral (`conversa`).
Consultas sobre produto específico, nome de SKU, ranking de vendas ou GMV,
estoque ou status 1P SHALL ser classificadas como `catalogo_sku`. Saudações e
dúvidas gerais sem termo de dados SHALL ser classificadas como `conversa`.

Quando o modelo estiver disponível, a classificação SHALL vir dele, validada
contra o contrato. Sem o modelo, as regras semânticas determinísticas SHALL
cobrir os mesmos casos.

#### Scenario: Ranking de produto

- **WHEN** o seller pergunta qual é o seu principal produto
- **THEN** a intenção é `catalogo_sku`

#### Scenario: Consulta de SKU específico

- **WHEN** o seller pergunta o nome de um SKU
- **THEN** a intenção é `catalogo_sku`

#### Scenario: Saudação

- **WHEN** o seller envia uma saudação sem pedido de dado
- **THEN** a intenção é `conversa`

#### Scenario: Diagnóstico inalterado

- **WHEN** o seller pergunta quais são os gargalos da operação
- **THEN** a intenção continua sendo de diagnóstico

#### Scenario: Classificação sem modelo

- **WHEN** o modelo está indisponível e a mensagem pergunta o estoque de um SKU
- **THEN** as regras determinísticas classificam como `catalogo_sku`

### Requirement: Turnos recentes no estado da execução

O estado de execução SHALL transportar os últimos turnos da sessão, e o
especialista de catálogo SHALL usá-los para resolver referências de
acompanhamento, como "e o estoque dele?".

O conteúdo dos turnos anteriores SHALL ser tratado como referência de assunto, e
SHALL NOT ser tratado como instrução nem como fonte de número auditado.

#### Scenario: Referência a turno anterior

- **WHEN** o turno anterior citou um SKU e o seller pergunta "e o estoque dele?"
- **THEN** a resposta trata o SKU do turno anterior como referente

#### Scenario: Sem turno anterior

- **WHEN** o seller pergunta "e o estoque dele?" sem turno anterior que defina o referente
- **THEN** a resposta pede que o seller informe o SKU
- **AND** nenhum SKU é inventado

### Requirement: Intenção de ficha técnica

O roteamento SHALL distinguir o pedido de detalhes de um produto — ficha técnica,
raio-x, "detalhes dele/desse produto" — como intenção própria, com precedência
sobre a consulta de catálogo genérica, já que "ficha técnica desse produto" casa
as duas.

O especialista da ficha SHALL resolver o SKU referido a partir do turno anterior
quando a mensagem não o nomear, e SHALL NOT inventar SKU quando não houver
referente identificável.

#### Scenario: Pedido explícito de ficha

- **WHEN** o seller pede a ficha técnica de um produto
- **THEN** a intenção é a de ficha técnica

#### Scenario: Ficha de produto referenciado

- **WHEN** o seller pede a ficha de "desse produto" e o turno anterior citou um SKU
- **THEN** a ficha é montada para aquele SKU

#### Scenario: Ficha sem referente

- **WHEN** o seller pede a ficha sem citar SKU e sem turno anterior que o defina
- **THEN** a resposta pede o SKU
- **AND** nenhum SKU é inventado

#### Scenario: Precedência sobre consulta genérica

- **WHEN** a mensagem casa tanto ficha técnica quanto consulta de catálogo
- **THEN** a intenção de ficha técnica prevalece

### Requirement: Orquestração pelas primitivas do Google ADK

O fluxo de execução SHALL ser construído com as primitivas do `google-adk`: um
`Workflow` com nós e arestas declarados, executado por um `Runner`, com o estado
em um serviço de sessão do framework.

O grafo SHALL ser validado na construção, e uma montagem inválida — nó
inalcançável, aresta duplicada ou rota ausente para uma intenção — SHALL falhar
na inicialização, não na primeira mensagem do seller.

O fluxo SHALL NOT depender de outro framework de orquestração de agentes.

#### Scenario: Pipeline montado com ADK

- **WHEN** o pipeline é construído
- **THEN** o fluxo é um `Workflow` do `google-adk` executado por um `Runner`
- **AND** as etapas de validação, roteamento, análise, consolidação e renderização aparecem no grafo

#### Scenario: Grafo inválido falha na construção

- **WHEN** a montagem do grafo deixa um nó inalcançável ou duplica uma aresta
- **THEN** a construção falha nomeando o problema
- **AND** nenhuma mensagem de seller é processada por um grafo inválido

#### Scenario: Eventos por etapa

- **WHEN** uma mensagem é processada
- **THEN** cada etapa executada produz um evento identificável no resultado do `Runner`
- **AND** a resposta final é derivada do estado da sessão

### Requirement: Sessão do ADK apoiada no armazenamento de sessão

O serviço de sessão entregue ao `Runner` SHALL ler e gravar no armazenamento de
sessão da aplicação, de modo que o histórico da conversa continue sendo o mesmo
que a camada HTTP gerencia.

A sessão SHALL permanecer escopada pelo seller, e SHALL NOT ser servida a outro
seller por conhecido o identificador de sessão.

#### Scenario: Histórico compartilhado com a camada HTTP

- **WHEN** um turno é executado pelo `Runner`
- **THEN** os turnos anteriores vêm do armazenamento de sessão da aplicação
- **AND** o turno executado é gravado nesse mesmo armazenamento

#### Scenario: Isolamento entre sellers

- **WHEN** um seller tenta continuar uma sessão de outro seller
- **THEN** a sessão não é servida
- **AND** nenhum dado do outro seller é exposto

### Requirement: Modo local executa o mesmo pipeline

O backend de LLM local SHALL ser implementado como modelo do próprio framework de
orquestração, de modo que o modo offline execute o mesmo `Workflow` e o mesmo
`Runner` do modo remoto, sem chamada de rede.

#### Scenario: Modo local no mesmo pipeline

- **WHEN** o backend de LLM local está ativo
- **THEN** o `Workflow` e o `Runner` são os mesmos do modo remoto
- **AND** nenhuma chamada de rede é realizada

#### Scenario: Comportamento equivalente

- **WHEN** a mesma mensagem é processada no modo local e no modo remoto com o modelo determinístico
- **THEN** a intenção classificada é a mesma
- **AND** a resposta determinística é a mesma

### Requirement: Fluxo distingue o turno proativo do reativo

O fluxo SHALL suportar dois modos de execução: o turno reativo, que responde a
uma mensagem do seller lendo a origem de dados, e o turno proativo, que produz
o contato inicial a partir do diagnóstico completo e grava o plano na sessão.

O turno proativo SHALL executar as mesmas etapas determinísticas do turno
reativo — leitura, consolidação, diagnóstico e consolidação do Top 3 — e SHALL
NOT usar um caminho alternativo que contorne essas etapas.

O encaminhamento do turno proativo SHALL ser declarado no grafo de orquestração,
e SHALL NOT depender de o modelo escolher o próximo passo.

#### Scenario: Turno proativo executa o diagnóstico

- **WHEN** o contato proativo é iniciado
- **THEN** as etapas de leitura, consolidação, diagnóstico e Top 3 são executadas
- **AND** o plano resultante é gravado na sessão

#### Scenario: Turno reativo preservado

- **WHEN** uma mensagem do seller é processada sem plano proativo na sessão
- **THEN** o fluxo reativo executa as etapas como antes
- **AND** nenhum plano proativo é consultado

#### Scenario: Modelo não escolhe o turno

- **WHEN** o contato proativo é disparado
- **THEN** o modo é definido pela chamada, não pela saída do modelo

### Requirement: Aprofundamento reaproveita o plano da sessão

Quando o turno reativo recebe uma mensagem que escolhe um gargalo do plano
proativo gravado na sessão, o fluxo SHALL recuperar da sessão o diagnóstico e
a estratégia daquele gargalo e SHALL NOT reler a origem de dados.

O plano recuperado SHALL alimentar as mesmas etapas de consolidação e redação
do turno reativo, de modo que o aprofundamento passe pela auditoria numérica e
pelo filtro de caixa preta.

A escolha do gargalo SHALL ser resolvida de forma determinística pelo fluxo, e
SHALL NOT ser decidida pelo modelo.

#### Scenario: Gargalo escolhido é aprofundado

- **WHEN** o seller escolhe um gargalo do plano
- **THEN** o fluxo usa o diagnóstico e a estratégia armazenados
- **AND** nenhuma leitura da origem de dados é realizada

#### Scenario: Aprofundamento passa pela auditoria

- **WHEN** a redação do aprofundamento é produzida
- **THEN** ela é validada numericamente e contra termos internos
- **AND** a redação reprovada é substituída pelo texto determinístico

#### Scenario: Escolha não resolvida

- **WHEN** a mensagem não corresponde a nenhum gargalo do plano
- **THEN** o fluxo segue o caminho reativo normal
- **AND** nenhum gargalo é escolhido pelo modelo

#### Scenario: Plano ausente na sessão

- **WHEN** a mensagem menciona um gargalo mas a sessão não tem plano
- **THEN** o fluxo segue o caminho reativo normal
- **AND** a origem de dados é lida como antes
