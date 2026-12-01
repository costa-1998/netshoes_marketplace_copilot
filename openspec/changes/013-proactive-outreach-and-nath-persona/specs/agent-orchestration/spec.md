# Spec Delta

## ADDED Requirements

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