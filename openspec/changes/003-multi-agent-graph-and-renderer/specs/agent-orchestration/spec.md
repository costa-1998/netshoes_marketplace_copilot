# Spec Delta

## MODIFIED Requirements

### Requirement: Roteamento determinístico por intenção

O fluxo SHALL selecionar o especialista a partir da intenção da mensagem. Com o backend de LLM local, a seleção SHALL ser por regra determinística, sem chamada a modelo de linguagem; com o backend de LLM remoto, a seleção SHALL usar a interpretação estruturada do modelo e SHALL recair na regra determinística quando a interpretação falhar ou não satisfizer o contrato. Uma intenção não reconhecida SHALL ser encaminhada para um caminho explícito de resposta padrão, não para erro.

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

### Requirement: Execução completa sem dependência de rede

O fluxo SHALL concluir de ponta a ponta produzindo resposta e estado final sem realizar chamada a serviço externo quando os backends de LLM e de dados estão configurados como locais. Com backends remotos configurados, a chamada externa é permitida, mas a falha de rede SHALL NOT impedir a resposta.

#### Scenario: Execução offline

- **WHEN** o fluxo é executado com os backends locais de dados e de LLM
- **THEN** a execução conclui com resposta preenchida
- **AND** nenhuma chamada de rede é realizada

#### Scenario: Falha de rede com backend remoto

- **WHEN** o backend remoto de LLM falha durante a execução
- **THEN** o fluxo conclui pelo caminho determinístico
- **AND** o chamador recebe resposta válida

## ADDED Requirements

### Requirement: Subagentes consomem apenas resultados auditados

Os subagentes especialistas SHALL obter recomendações, valores e ordenação exclusivamente das ferramentas determinísticas de diagnóstico e de simulação. O modelo de linguagem SHALL NOT ser fonte de número, guardrail ou posição no Top 3.

#### Scenario: Especialista executa ferramenta determinística

- **WHEN** um subagente especialista é acionado
- **THEN** ele consome o resultado de uma ferramenta determinística
- **AND** as recomendações propostas carregam os valores auditados

#### Scenario: Modelo tenta propor valor próprio

- **WHEN** a saída do modelo sugere um valor divergente do auditado
- **THEN** o valor do modelo é descartado
- **AND** prevalece o valor determinístico

### Requirement: Estado transporta o card renderizado

O estado final SHALL poder transportar o card renderizado da execução, sem afetar os demais campos nem a resposta textual.

#### Scenario: Card no estado final

- **WHEN** há recomendações e a renderização está habilitada
- **THEN** o estado final carrega o card renderizado
- **AND** a resposta textual permanece preenchida

#### Scenario: Renderização desabilitada

- **WHEN** a renderização está configurada como local sem geração de imagem
- **THEN** o estado final não carrega card
- **AND** a execução conclui normalmente