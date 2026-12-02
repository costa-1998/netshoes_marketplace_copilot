# proactive-outreach Specification

## Purpose
Definir o contato que o copiloto inicia com o seller: diagnóstico completo
calculado antes da mensagem, abertura curta que cita o nome fantasia da loja e
os principais gargalos com gancho de escolha, plano detalhado de cada gargalo
pré-computado e guardado na sessão, e aprofundamento do gargalo escolhido no
turno seguinte sem recomeçar do zero.

## Requirements

### Requirement: Contato proativo calcula o diagnóstico antes de redigir

O contato proativo SHALL executar o diagnóstico completo do seller — leitura de
performance, consolidação da janela, diagnóstico por SKU filho e consolidação
do Top 3 — antes de produzir qualquer texto, e SHALL usar o nome fantasia da
loja na abertura.

O diagnóstico SHALL ser o mesmo cálculo determinístico usado pelo fluxo
reativo: nenhum gargalo, impacto ou ação do contato proativo pode ser derivado
por caminho diferente.

#### Scenario: Diagnóstico antes da mensagem

- **WHEN** o contato proativo é iniciado para um seller com gargalos
- **THEN** o diagnóstico é executado antes da redação
- **AND** a mensagem cita gargalos que existem no diagnóstico calculado

#### Scenario: Seller sem gargalos acionáveis

- **WHEN** o contato proativo é iniciado para um seller sem gargalo acionável
- **THEN** a mensagem informa que não há gargalo acionável no período
- **AND** nenhum gargalo é inventado para preencher a mensagem

#### Scenario: Nome fantasia na abertura

- **WHEN** o contato proativo é redigido
- **THEN** a mensagem usa o nome fantasia do seller na abertura
- **AND** quando a origem não fornece nome fantasia, usa o nome do seller

### Requirement: Mensagem proativa curta, com gancho de escolha

A mensagem de contato proativo SHALL ser curta, adequada à leitura rápida no
WhatsApp, e SHALL introduzir no máximo três gargalos, citando o nome real do
produto afetado e o impacto resumido de cada um.

A mensagem SHALL terminar com uma pergunta que convide o seller a escolher a
prioridade. A mensagem SHALL NOT apresentar o plano de ação detalhado de cada
gargalo: o detalhamento é o conteúdo do turno seguinte.

#### Scenario: Abertura com os principais gargalos

- **WHEN** o seller tem três ou mais gargalos acionáveis
- **THEN** a mensagem introduz no máximo três
- **AND** cada um cita o produto afetado e o impacto resumido

#### Scenario: Gancho final obrigatório

- **WHEN** a mensagem proativa é produzida
- **THEN** ela termina com uma pergunta convidando o seller a escolher a prioridade

#### Scenario: Sem plano detalhado na abertura

- **WHEN** a mensagem proativa introduz um gargalo
- **THEN** ela não apresenta o plano de ação detalhado daquele gargalo
- **AND** o detalhamento fica disponível para o turno seguinte

#### Scenario: Mensagem longa é descartada

- **WHEN** a redação produzida ultrapassa o limite de brevidade
- **THEN** ela não é enviada
- **AND** a resposta usa o texto determinístico no mesmo tom e com o mesmo gancho

### Requirement: Plano detalhado pré-computado na sessão

O contato proativo SHALL armazenar na sessão, antes de devolver a mensagem, o
mapa completo dos gargalos diagnosticados com a estratégia detalhada de cada
um — ação recomendada, valores auditados, guardrails aplicáveis e simulação de
preço quando houver — junto do turno inicial enviado.

O plano armazenado SHALL ser suficiente para responder ao turno seguinte sem
nova leitura da origem de dados.

#### Scenario: Plano gravado antes da resposta

- **WHEN** o contato proativo conclui com sucesso
- **THEN** a sessão contém o mapa de gargalos e as estratégias detalhadas
- **AND** a sessão contém o turno inicial enviado pela Nath

#### Scenario: Plano suficiente para o turno seguinte

- **WHEN** o turno seguinte escolhe um gargalo do plano
- **THEN** a resposta usa os valores já armazenados
- **AND** nenhuma nova leitura da origem de dados é necessária

#### Scenario: Sessão expirada

- **WHEN** o plano não está mais disponível na sessão
- **THEN** o turno seguinte segue o fluxo normal do chat
- **AND** nenhum plano é inventado

### Requirement: Aprofundamento do gargalo escolhido

Quando o seller responde ao contato proativo escolhendo um gargalo, o fluxo
SHALL recuperar da sessão o diagnóstico e a estratégia daquele gargalo e
entregar o aprofundamento completo dele, sem recalcular o diagnóstico.

A escolha SHALL ser resolvida de forma determinística: por posição na
mensagem proativa, por tipo de gargalo ou pelo produto citado. Uma escolha não
identificável SHALL NOT ser adivinhada.

#### Scenario: Escolha por posição

- **WHEN** o seller responde "vamos focar no primeiro"
- **THEN** o aprofundamento é o do primeiro gargalo apresentado
- **AND** o texto traz a estratégia detalhada daquele gargalo

#### Scenario: Escolha por tipo de gargalo

- **WHEN** o seller responde "me fala mais sobre o gargalo de estoque"
- **THEN** o aprofundamento é o do gargalo de estoque
- **AND** o texto traz a estratégia detalhada daquele gargalo

#### Scenario: Escolha pelo produto

- **WHEN** o seller responde citando o nome do produto afetado
- **THEN** o aprofundamento é o do gargalo daquele produto

#### Scenario: Escolha não identificável

- **WHEN** a mensagem do seller não identifica nenhum gargalo do plano
- **THEN** nenhum gargalo é escolhido
- **AND** o turno segue o fluxo normal do chat

### Requirement: Auditoria numérica preservada no contato proativo

Todo número citado na mensagem proativa e no aprofundamento SHALL existir no
conjunto auditado do plano armazenado. A redação SHALL NOT introduzir termo de
arquitetura interna, métrica interna da plataforma nem menção a estoque próprio
da Netshoes.

Uma redação reprovada SHALL NOT chegar ao seller nem temporariamente: ela é
substituída, dentro do evento do modelo, pelo texto determinístico.

#### Scenario: Número fora do auditado

- **WHEN** a redação proativa cita um valor que não existe no plano armazenado
- **THEN** a redação é descartada
- **AND** a mensagem enviada é o texto determinístico

#### Scenario: Termo interno na redação

- **WHEN** a redação proativa expõe termo de arquitetura interna
- **THEN** a redação é descartada
- **AND** a mensagem enviada é o texto determinístico

#### Scenario: Fallback mantém o tom e o gancho

- **WHEN** a redação é descartada por qualquer motivo
- **THEN** o texto determinístico é enviado
- **AND** ele termina com o gancho de escolha

#### Scenario: Métrica interna na abertura proativa

- **WHEN** a redação proativa cita rentabilidade, margem, comissão, conversão ou volume absoluto de navegação
- **THEN** a redação é descartada
- **AND** a mensagem enviada é o texto determinístico

#### Scenario: Menção a estoque próprio na abertura proativa

- **WHEN** a redação proativa menciona estoque 1P ou disputa de Buy Box contra a própria Netshoes
- **THEN** a redação é descartada
- **AND** a mensagem enviada é o texto determinístico

### Requirement: Estratégia do gargalo sem métrica interna

A estratégia pré-computada de cada gargalo do plano SHALL ser expressa com
dados transparentes ao seller — impacto mensal, cobertura, delta percentual
frente ao vencedor e participação na receita — e SHALL NOT conter rentabilidade,
margem, comissão, taxa de conversão, contagem absoluta de sessões ou menção a
estoque próprio.

A estratégia SHALL continuar sendo a fonte do aprofundamento: o turno seguinte
entrega exatamente o que foi gravado, sem recalcular.

#### Scenario: Estratégia de gargalo de preço

- **WHEN** o gargalo é de preço acima do concorrente
- **THEN** a estratégia expressa a diferença como percentual acima do preço vencedor
- **AND** não menciona rentabilidade nem comissão

#### Scenario: Estratégia de gargalo logístico

- **WHEN** o gargalo é de prazo ou frete
- **THEN** a estratégia expressa a diferença como percentual acima do prazo vencedor
- **AND** não menciona métrica interna da plataforma

#### Scenario: Plano com SKU de estoque próprio

- **WHEN** o plano inclui um SKU com estoque próprio ativo
- **THEN** nenhuma estratégia menciona o estoque próprio
- **AND** nenhuma estratégia recomenda redução de preço para esse SKU

#### Scenario: Aprofundamento sem métrica interna

- **WHEN** o seller escolhe um gargalo e recebe o aprofundamento
- **THEN** o texto usa os valores gravados no plano
- **AND** nenhuma métrica interna da plataforma aparece

### Requirement: Participação do SKU na receita no plano proativo

O plano proativo SHALL registrar, para cada gargalo apresentado, a participação
percentual do SKU na receita do seller no período, quando a receita da janela
for positiva.

A participação SHALL compor o conjunto auditado do plano, de modo que a redação
que a citar seja aceita pela validação numérica.

#### Scenario: Gargalo com participação medida

- **WHEN** o SKU do gargalo responde por 14,5% da receita do período
- **THEN** o plano registra essa participação
- **AND** a redação pode citá-la sem ser reprovada

#### Scenario: Receita da janela zerada

- **WHEN** a receita total da janela é zero
- **THEN** a participação é registrada como ausente
- **AND** nenhum percentual é derivado de divisão por zero
