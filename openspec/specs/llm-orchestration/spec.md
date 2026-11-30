# llm-orchestration Specification

## Purpose
Permite que o copiloto interprete a pergunta do seller e redija a resposta em linguagem consultiva, mantendo uma fronteira rígida: o modelo escolhe o caminho e escreve o texto, mas nunca produz nem altera número, guardrail ou posição no Top 3.

## Requirements

### Requirement: Fronteira numérica do modelo de linguagem

O modelo de linguagem SHALL atuar apenas na interpretação da intenção, na escolha da ferramenta e na redação do texto em português. Valores numéricos, resultados de guardrail e a composição do Top 3 SHALL vir exclusivamente das ferramentas determinísticas, e o texto produzido pelo modelo SHALL NOT introduzir, alterar ou omitir valores.

#### Scenario: Números da resposta vêm das ferramentas

- **WHEN** a resposta é redigida pelo modelo a partir de um diagnóstico auditado
- **THEN** todo valor numérico exibido corresponde ao valor do diagnóstico ou do consolidado
- **AND** nenhum valor é calculado ou reformulado pelo modelo

#### Scenario: Modelo tenta alterar um valor

- **WHEN** a saída do modelo diverge de um valor auditado
- **THEN** a saída é descartada
- **AND** a resposta usa o valor auditado ou o caminho determinístico

#### Scenario: Recomendação bloqueada nunca aparece

- **WHEN** o Top 3 consolidado exclui recomendações bloqueadas
- **THEN** a redação do modelo não menciona as recomendações excluídas
- **AND** o conjunto de recomendações da resposta é o Top 3 determinístico

### Requirement: Interpretação estruturada da mensagem

A interpretação da mensagem SHALL produzir uma saída estruturada e validada, contendo a intenção reconhecida e a ferramenta a executar. Uma saída que não satisfaça o contrato SHALL NOT ser usada para prosseguir no fluxo.

#### Scenario: Interpretação válida

- **WHEN** o modelo devolve uma intenção e uma ferramenta dentro do contrato
- **THEN** o fluxo executa a ferramenta escolhida

#### Scenario: Interpretação fora do contrato

- **WHEN** a saída do modelo não satisfaz o contrato estruturado
- **THEN** a saída é rejeitada
- **AND** o fluxo segue o caminho determinístico

#### Scenario: Intenção não reconhecida pelo modelo

- **WHEN** o modelo não identifica uma intenção suportada
- **THEN** o fluxo segue o caminho de resposta padrão
- **AND** a execução não falha

### Requirement: LLM indisponível degrada sem quebrar a resposta

Quando o backend de LLM está configurado como local ou quando a chamada ao provedor falha, o fluxo SHALL concluir pelo caminho determinístico, produzindo resposta válida sem erro ao usuário.

#### Scenario: Backend local

- **WHEN** o backend de LLM está configurado como local
- **THEN** a execução conclui sem chamada de rede
- **AND** a resposta é produzida pelo caminho determinístico

#### Scenario: Falha do provedor

- **WHEN** a chamada ao provedor de LLM falha
- **THEN** a execução conclui com resposta válida
- **AND** a falha é registrada para diagnóstico interno

### Requirement: Ferramenta recebe o seller do estado

A ferramenta escolhida pelo modelo SHALL receber o identificador do seller do estado da execução, e SHALL NOT aceitá-lo da saída do modelo nem do texto do usuário.

#### Scenario: Seller nunca vem do modelo

- **WHEN** o modelo indica uma ferramenta a executar
- **THEN** o identificador do seller é o do estado da execução
- **AND** nenhum identificador de seller presente na saída do modelo é usado

### Requirement: Seleção de backend de LLM por configuração

O sistema SHALL selecionar a implementação de LLM a partir da configuração, aceitando apenas os valores suportados, e SHALL falhar na inicialização quando o valor configurado está fora do conjunto aceito.

#### Scenario: Backend válido

- **WHEN** a configuração indica um backend de LLM suportado
- **THEN** a implementação correspondente é usada

#### Scenario: Backend inválido

- **WHEN** a configuração indica um backend de LLM fora do conjunto aceito
- **THEN** a inicialização falha
- **AND** a mensagem lista os valores aceitos

### Requirement: Redação consultiva em português

A redação final SHALL ser em português, dirigida ao seller, e SHALL explicar a recomendação apoiada no diagnóstico auditado, sem jargão de implementação e sem prometer resultado que os dados não sustentam.

#### Scenario: Resposta explicativa

- **WHEN** existem recomendações no Top 3
- **THEN** a resposta explica por que cada uma foi recomendada
- **AND** a explicação referencia o gargalo e o impacto estimado auditados

#### Scenario: Ausência de recomendações

- **WHEN** não há recomendações elegíveis
- **THEN** a resposta explica a ausência em português
- **AND** não inventa recomendação
