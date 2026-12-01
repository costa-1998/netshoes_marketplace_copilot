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

### Requirement: Reconhecimento numérico equivalente entre contexto e redação

A validação numérica da redação SHALL reconhecer todo número na mesma forma em
que o contexto auditado pode exibi-lo. Formatos com múltiplos grupos decimais
(`142.304,12`, `142,304.12`), frações com muitas casas (`0.018377065422352904`)
e notação científica SHALL ser extraídos como um único valor. Códigos
alfanuméricos de SKU SHALL continuar sendo descartados, por serem
identificadores auditados e não valores.

#### Scenario: Fração de alta precisão é um único valor

- **WHEN** a redação cita uma taxa de conversão serializada como `0.018377065422352904`
- **THEN** o extrator produz exatamente um número, igual a esse valor
- **AND** nenhum fragmento do número é tratado como valor independente

#### Scenario: Milhar e decimal nos dois formatos

- **WHEN** a redação cita `142.304,12` ou `142,304.12`
- **THEN** o extrator produz o valor `142304.12` nos dois casos

#### Scenario: Notação científica

- **WHEN** a redação cita um número em notação científica, como `1.5e-7`
- **THEN** o extrator produz o valor correspondente como um único número

#### Scenario: SKU continua sendo identificador

- **WHEN** a redação cita o SKU `C79-1588-010-38` ao lado de um valor monetário
- **THEN** nenhum número é extraído do código do SKU
- **AND** apenas o valor monetário é validado

#### Scenario: Número inventado continua reprovado

- **WHEN** a redação cita um valor que não existe no conjunto auditado, ainda que acompanhado de SKU
- **THEN** a validação reprova a redação
- **AND** o valor inventado é identificado no motivo

### Requirement: Precisão limitada do contexto de redação

O contexto numérico entregue ao modelo SHALL ser serializado com precisão
decimal limitada, para não apresentar ruído de ponto flutuante nem induzir o
modelo a repetir dígitos que os dados não sustentam. O conjunto auditado SHALL
conter tanto o valor bruto quanto o valor arredondado exibido, de modo que a
redação seja aceita ao citar qualquer das duas formas.

#### Scenario: KPI fracionário no contexto

- **WHEN** um indicador agregado tem mais casas decimais do que a precisão de exibição
- **THEN** o contexto entregue ao modelo traz o valor arredondado
- **AND** o valor bruto permanece disponível para auditoria

#### Scenario: Redação cita o valor arredondado

- **WHEN** a redação cita o valor com a precisão de exibição do contexto
- **THEN** a validação aceita o texto
- **AND** a redação não é descartada

#### Scenario: Redação cita o valor bruto

- **WHEN** a redação cita o valor com a precisão original dos dados
- **THEN** a validação aceita o texto
- **AND** a redação não é descartada

### Requirement: Modelo configurado disponível no ambiente

O modelo de orquestração padrão SHALL ser um modelo disponível no ambiente
provisionado, e SHALL permanecer configurável para ambientes que habilitem
outros modelos. Um modelo indisponível SHALL NOT ser o padrão, para que o modo
generativo não degrade em silêncio para o caminho determinístico.

#### Scenario: Configuração padrão executa o caminho generativo

- **WHEN** o backend de LLM remoto está ativo com a configuração padrão
- **THEN** a interpretação da mensagem é executada pelo modelo configurado
- **AND** o fluxo não recorre ao roteador determinístico por indisponibilidade do modelo

#### Scenario: Modelo sobrescrito pelo ambiente

- **WHEN** o ambiente define um modelo de orquestração diferente do padrão
- **THEN** esse modelo é o usado na interpretação
- **AND** a configuração padrão não é imposta

#### Scenario: Modelo indisponível não passa em silêncio

- **WHEN** o modelo configurado não está disponível no ambiente
- **THEN** a falha é registrada de forma identificável no diagnóstico interno
- **AND** a resposta ao seller continua sendo produzida pelo caminho determinístico

### Requirement: Contexto de catálogo auditado para a redação

O contexto entregue ao modelo SHALL incluir os dados de catálogo e performance
dos SKUs do seller — código do SKU, nome do produto, GMV, unidades vendidas,
preço, estoque, margem e flag de estoque 1P — limitados aos SKUs mais relevantes
da janela e ao SKU citado na mensagem, quando houver.

Os valores monetários e percentuais SHALL aparecer formatados em pt-BR, e o
conjunto auditado SHALL conter tanto o valor bruto quanto o valor formatado, de
modo que a redação seja aceita ao citar qualquer das duas formas.

O contexto SHALL NOT incluir registros diários brutos nem identificador de
seller, preservando a fronteira existente.

#### Scenario: Pergunta sobre o produto de maior receita

- **WHEN** o seller pergunta qual é o seu principal produto
- **THEN** o contexto entregue ao modelo contém os SKUs com nome e receita
- **AND** o modelo pode nomear o produto de maior receita sem inventar dado

#### Scenario: Pergunta sobre o nome de um SKU

- **WHEN** o seller pergunta o nome de um SKU do seu catálogo
- **THEN** o contexto contém aquele SKU com o nome do produto
- **AND** a redação cita exatamente o nome auditado

#### Scenario: Valor formatado em pt-BR é aceito

- **WHEN** o contexto exibe um valor como `R$ 71.388,00` ou `1,89%`
- **THEN** a redação que cita essa forma é aceita pela validação numérica

#### Scenario: SKU fora do catálogo do seller

- **WHEN** o seller pergunta por um SKU que não está no seu catálogo
- **THEN** a resposta informa que não encontrou o SKU
- **AND** nenhum dado de produto é inventado

### Requirement: Extração numérica reconhece SKU puramente numérico

A validação numérica SHALL tratar como identificador — e não como valor — todo
código de SKU presente no contexto auditado, inclusive os formados apenas por
dígitos e separadores, como `206-0246-068-6`.

Códigos que não correspondem a SKU auditado SHALL continuar sujeitos à
validação como valores, para não abrir brecha para número inventado.

#### Scenario: SKU numérico ao lado de valor

- **WHEN** a redação cita `SKU 206-0246-068-6` e um impacto monetário
- **THEN** nenhum número é extraído do código do SKU
- **AND** apenas o impacto é validado

#### Scenario: Número inventado em formato de código

- **WHEN** a redação cita um código que não é SKU auditado, com valor fora do conjunto
- **THEN** a validação reprova a redação
- **AND** o valor é identificado como inventado

### Requirement: Redação responde à pergunta antes do template

A redação SHALL responder diretamente à pergunta do seller na primeira frase,
em linguagem natural e consultiva adequada ao WhatsApp. O formato de lista de
"Top recomendações" SHALL ser usado apenas quando a intenção for de diagnóstico
ou simulação e o seller não tiver feito pergunta pontual.

A redação SHALL preservar os guardrails: nunca citar número ou SKU fora do
contexto auditado, e nunca recomendar redução de preço em SKU com estoque 1P
ativo.

#### Scenario: Pergunta pontual não vira lista de recomendações

- **WHEN** o seller pergunta o nome de um SKU ou o seu produto mais vendido
- **THEN** a resposta começa respondendo o que foi perguntado
- **AND** não abre com "Top recomendações"

#### Scenario: Pergunta de diagnóstico mantém a lista

- **WHEN** o seller pergunta quais são os principais gargalos
- **THEN** a resposta pode apresentar as recomendações priorizadas
- **AND** cada item referencia o gargalo e o impacto auditados

#### Scenario: Guardrail de 1P preservado

- **WHEN** um SKU com estoque 1P ativo aparece no contexto
- **THEN** a redação não recomenda redução de preço para ele

### Requirement: Fallback determinístico por intenção

Quando o modelo está indisponível ou a redação é reprovada, a resposta SHALL
ser produzida por um texto determinístico adequado à intenção: consulta de
catálogo SHALL receber uma resposta de catálogo, saudação SHALL receber uma
resposta de conversa, e apenas diagnóstico e simulação SHALL receber o template
de Top recomendações.

#### Scenario: LLM falha em consulta de catálogo

- **WHEN** a intenção é consulta de catálogo e a redação do modelo falha ou é reprovada
- **THEN** a resposta traz informação de catálogo auditada
- **AND** não apresenta o template de Top recomendações

#### Scenario: LLM falha em saudação

- **WHEN** a intenção é conversa e a redação falha
- **THEN** a resposta cumprimenta ou responde a dúvida geral
- **AND** não apresenta recomendações nem card
