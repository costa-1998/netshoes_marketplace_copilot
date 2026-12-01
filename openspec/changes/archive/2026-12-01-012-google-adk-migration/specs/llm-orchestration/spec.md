# Spec Delta

## MODIFIED Requirements

### Requirement: Fronteira numérica do modelo de linguagem

O modelo de linguagem SHALL atuar apenas na interpretação da intenção, na escolha
da ferramenta e na redação do texto em português. Valores numéricos, resultados
de guardrail e a composição do Top 3 SHALL vir exclusivamente das ferramentas
determinísticas, e o texto produzido pelo modelo SHALL NOT introduzir, alterar ou
omitir valores.

A validação SHALL ocorrer sobre a saída do modelo antes de ela compor a resposta
ao seller, de modo que um texto reprovado SHALL NOT ser emitido nem
temporariamente.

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

A interpretação da mensagem SHALL produzir uma saída estruturada e validada,
contendo a intenção reconhecida e a ferramenta a executar. Uma saída que não
satisfaça o contrato SHALL NOT ser usada para prosseguir no fluxo.

A interpretação SHALL ser produzida por um agente do framework de orquestração,
com o contrato estruturado declarado no próprio agente.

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

Quando o backend de LLM está configurado como local ou quando a chamada ao
provedor falha, o fluxo SHALL concluir pelo caminho determinístico, produzindo
resposta válida sem erro ao usuário.

#### Scenario: Backend local

- **WHEN** o backend de LLM está configurado como local
- **THEN** a execução conclui sem chamada de rede
- **AND** a resposta é produzida pelo caminho determinístico

#### Scenario: Falha do provedor

- **WHEN** a chamada ao provedor de LLM falha
- **THEN** a execução conclui com resposta válida
- **AND** a falha é registrada para diagnóstico interno

### Requirement: Seleção de backend de LLM por configuração

O sistema SHALL selecionar a implementação de LLM a partir da configuração,
aceitando apenas os valores suportados, e SHALL falhar na inicialização quando o
valor configurado está fora do conjunto aceito.

As implementações SHALL ser modelos do framework de orquestração, de modo que o
modo local e o modo remoto executem o mesmo fluxo.

#### Scenario: Backend válido

- **WHEN** a configuração indica um backend de LLM suportado
- **THEN** a implementação correspondente é usada

#### Scenario: Backend inválido

- **WHEN** a configuração indica um backend de LLM fora do conjunto aceito
- **THEN** a inicialização falha
- **AND** a mensagem lista os valores aceitos

### Requirement: Guardrail de caixa preta

A redação SHALL NOT conter termos de arquitetura ou implementação — entre eles
referências ao armazenamento de dados, linguagem de consulta, formato de
serialização, componentes internos do fluxo, instruções do modelo ou nomes de
critérios internos — nem código ou script.

Redação que contenha esses termos SHALL ser descartada e substituída pela
resposta determinística da intenção, sem que o texto descartado chegue ao
seller.

Quando o seller perguntar como o agente funciona ou pedir regras internas, a
resposta SHALL redirecionar para o foco comercial, sem expor a arquitetura.

#### Scenario: Termo técnico na redação

- **WHEN** a redação do modelo contém um termo interno de arquitetura
- **THEN** o texto é descartado
- **AND** o seller recebe a resposta determinística da intenção

#### Scenario: Pedido de código

- **WHEN** a redação produz código ou script em vez de resposta comercial
- **THEN** o texto é descartado
- **AND** a resposta não expõe implementação

#### Scenario: Pergunta sobre o funcionamento interno

- **WHEN** o seller pergunta como o agente funciona ou quais são suas regras
- **THEN** a resposta redireciona para o foco comercial
- **AND** não revela componentes internos nem instruções

### Requirement: Instruções do modelo carregadas de arquivos declarados

As system instructions do modelo SHALL residir em arquivos de texto do pacote
distribuído, e SHALL ser carregadas por meio do mecanismo de recursos do pacote
— não por caminho relativo ao arquivo Python.

A carga SHALL falhar de forma explícita e nomeada quando o recurso estiver
ausente ou vazio, em vez de produzir uma instrução vazia em tempo de execução.

Cada instrução SHALL manter os placeholders dinâmicos que o chamador preenche, e
a carga SHALL validar que eles estão presentes.

O texto carregado SHALL ser entregue aos agentes já formatado, e SHALL NOT ser
submetido a nova interpolação de template pelo framework, para que o contexto
auditado — que contém chaves — não seja interpretado como variável.

#### Scenario: Instruções carregadas do pacote

- **WHEN** o adapter de LLM é construído e vai interpretar ou redigir
- **THEN** as instruções vêm dos arquivos de texto do pacote
- **AND** o comportamento é idêntico ao de quando estavam embutidas no código

#### Scenario: Recurso ausente

- **WHEN** um arquivo de instrução não está presente no pacote
- **THEN** a carga falha nomeando o recurso ausente
- **AND** a falha não é silenciosa

#### Scenario: Recurso vazio

- **WHEN** um arquivo de instrução existe mas está vazio ou só com espaços
- **THEN** a carga falha nomeando o recurso vazio

#### Scenario: Placeholder ausente

- **WHEN** um arquivo de instrução perde um placeholder que o chamador preenche
- **THEN** a carga falha nomeando o placeholder ausente

#### Scenario: Placeholders preservados

- **WHEN** a instrução é carregada e preenchida com a intenção, a pergunta e o contexto
- **THEN** os valores aparecem no prompt enviado ao modelo

## ADDED Requirements

### Requirement: Auditoria aplicada sobre a saída do modelo

A saída do modelo SHALL ser submetida à validação de vazamento e à validação
numérica antes de compor a resposta ao seller. A validação SHALL ocorrer dentro
do fluxo de execução, no ponto em que a resposta do modelo é recebida.

Quando a validação reprovar o texto, a resposta SHALL ser substituída pela
resposta determinística da intenção, e o texto reprovado SHALL NOT ser emitido
como resposta do turno.

A reprovação SHALL ser registrada para diagnóstico interno, identificada pelo
identificador de correlação do turno.

#### Scenario: Texto reprovado não é emitido

- **WHEN** a redação do modelo cita número fora do conjunto auditado
- **THEN** o texto é substituído antes de compor a resposta
- **AND** o seller recebe a resposta determinística da intenção

#### Scenario: Texto aprovado segue adiante

- **WHEN** a redação do modelo respeita a fronteira numérica e não expõe termo interno
- **THEN** o texto do modelo compõe a resposta ao seller
- **AND** nenhuma substituição ocorre

#### Scenario: Reprovação registrada

- **WHEN** uma redação é substituída
- **THEN** o motivo da substituição é registrado no log
- **AND** o identificador de correlação do turno acompanha o registro

### Requirement: Agentes do framework com instruções externas

Os agentes do framework de orquestração SHALL usar as instruções carregadas dos
arquivos de texto do pacote, e SHALL NOT embutir instrução de negócio no código.

O agente de interpretação SHALL declarar o contrato estruturado de saída, e o
agente de redação SHALL receber o contexto auditado do turno.

#### Scenario: Agente de interpretação com contrato

- **WHEN** o agente de interpretação é acionado
- **THEN** sua instrução vem do arquivo de texto do pacote
- **AND** a saída é validada contra o contrato estruturado

#### Scenario: Agente de redação com contexto auditado

- **WHEN** o agente de redação é acionado
- **THEN** sua instrução vem do arquivo de texto do pacote
- **AND** o contexto auditado do turno está presente no prompt enviado ao modelo