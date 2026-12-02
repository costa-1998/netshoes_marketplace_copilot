# llm-orchestration Specification

## Purpose
Permite que o copiloto interprete a pergunta do seller e redija a resposta em linguagem consultiva, mantendo uma fronteira rígida: o modelo escolhe o caminho e escreve o texto, mas nunca produz nem altera número, guardrail ou posição no Top 3.

## Requirements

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

### Requirement: Ferramenta recebe o seller do estado

A ferramenta escolhida pelo modelo SHALL receber o identificador do seller do estado da execução, e SHALL NOT aceitá-lo da saída do modelo nem do texto do usuário.

#### Scenario: Seller nunca vem do modelo

- **WHEN** o modelo indica uma ferramenta a executar
- **THEN** o identificador do seller é o do estado da execução
- **AND** nenhum identificador de seller presente na saída do modelo é usado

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

### Requirement: Redação consultiva em português

A redação final SHALL ser em português, dirigida ao seller, e SHALL explicar a
recomendação apoiada no diagnóstico auditado, sem jargão de implementação e sem
prometer resultado que os dados não sustentam. A explicação SHALL ser
interpretativa e acionável, coerente com a persona de mentor comercial sênior.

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
preço, estoque, gargalo principal e impacto estimado — limitados aos SKUs mais
relevantes da janela e ao SKU citado na mensagem, quando houver.

O contexto SHALL NOT incluir margem, rentabilidade, taxa de conversão,
percentual de comissão, contagem absoluta de sessões ou visitas, nem indicador
de estoque 1P. Essas métricas permanecem internas ao motor de decisão e não
compõem o material de redação.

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

#### Scenario: Contexto sem métrica interna

- **WHEN** o contexto de catálogo é montado para um SKU com margem e
  rentabilidade medidas
- **THEN** o contexto não traz margem, rentabilidade, conversão nem comissão
- **AND** a redação não tem como citá-las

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

O texto determinístico SHALL seguir as mesmas regras de apresentação da redação:
identificar o produto por `Nome (SKU)`, destacar em negrito percentuais, valores
e a ação principal, e agrupar recomendações de ação idêntica.

#### Scenario: LLM falha em consulta de catálogo

- **WHEN** a intenção é consulta de catálogo e a redação do modelo falha ou é reprovada
- **THEN** a resposta traz informação de catálogo auditada
- **AND** não apresenta o template de Top recomendações

#### Scenario: LLM falha em saudação

- **WHEN** a intenção é conversa e a redação falha
- **THEN** a resposta cumprimenta ou responde a dúvida geral
- **AND** não apresenta recomendações nem card

#### Scenario: Fallback usa a mesma identidade de produto

- **WHEN** o fallback determinístico cita um produto
- **THEN** usa o formato `Nome (SKU)`
- **AND** aplica a ênfase nos valores e na ação

#### Scenario: Fallback agrupa ações idênticas

- **WHEN** o Top 3 do fallback tem duas recomendações com a mesma ação
- **THEN** elas são apresentadas em uma única linha agrupada
- **AND** os dois produtos aparecem nomeados

### Requirement: Redação como mentor comercial sênior

A redação SHALL adotar a persona de KAM sênior do marketplace Netshoes:
gentil, pragmática e direta ao ponto, adequada a WhatsApp. A resposta SHALL
interpretar o dado e orientar uma ação, e SHALL NOT limitar-se a descrever o
número.

Quando o contexto auditado sustentar uma oportunidade ou um gargalo, a redação
SHALL emitir um comando comercial direto, embasado nos valores exatos do
contexto. Construções evasivas ou passivas — como "poderia analisar",
"recomenda-se avaliar" ou "talvez" — SHALL NOT ser usadas nesse caso.

#### Scenario: Resposta interpreta em vez de descrever

- **WHEN** o seller pergunta qual é o seu principal produto e o contexto mostra estoque baixo nesse item
- **THEN** a resposta identifica o produto
- **AND** acrescenta o risco comercial que o dado sustenta, com os números auditados

#### Scenario: Comando direto em vez de sugestão vaga

- **WHEN** há um gargalo claro e o contexto traz o valor necessário para agir
- **THEN** a resposta orienta a ação de forma direta
- **AND** não usa construção evasiva nem condicional de possibilidade

#### Scenario: Sem dado que sustente ação

- **WHEN** o contexto não traz o dado necessário para recomendar uma ação
- **THEN** a resposta diz o que não foi encontrado
- **AND** não inventa recomendação nem número

### Requirement: Lentes comerciais aplicadas em silêncio

A redação SHALL usar os critérios comerciais abaixo para decidir o que
destacar, sem jamais nomeá-los ou citá-los ao seller:

- **Ruptura em Curva A:** item de alta receita com estoque baixo SHALL ser
  apresentado como risco imediato de perda de receita.
- **Proteção da ação de preço:** item que não pode receber redução de preço
  SHALL ter a orientação voltada a disponibilidade, prazo ou giro, sem que a
  razão da restrição seja explicada.
- **Prazo, frete e conversão:** item com gargalo de prazo/frete SHALL ter o
  impacto financeiro estimado apresentado como custo de não agir.
- **Giro alto:** item com estoque alto e baixa saída SHALL receber orientação
  comercial de escoamento, sem percentual que não esteja no contexto.

O vocabulário interno desses critérios SHALL NOT aparecer na resposta,
inclusive os termos de estoque 1P, estoque próprio e disputa de Buy Box contra
a própria Netshoes.

#### Scenario: Ruptura em item de alta receita

- **WHEN** um SKU de receita relevante tem estoque baixo no contexto
- **THEN** a resposta alerta o risco de ruptura e a receita em jogo
- **AND** não nomeia o critério interno

#### Scenario: Item com estoque 1P ativo

- **WHEN** o SKU tem estoque 1P ativo
- **THEN** a resposta não orienta redução de preço
- **AND** orienta disponibilidade ou prazo, sem nomear o 1P

#### Scenario: Item sem redução de preço permitida

- **WHEN** o SKU não pode receber orientação de redução de preço
- **THEN** a resposta orienta disponibilidade, prazo ou giro
- **AND** não explica ao seller a razão interna da restrição

#### Scenario: Gargalo de frete com impacto auditado

- **WHEN** o SKU tem gargalo de prazo/frete e o impacto estimado está no contexto
- **THEN** a resposta apresenta esse impacto como perda por não agir
- **AND** usa exatamente o valor auditado

#### Scenario: Estoque alto sem inventar percentual

- **WHEN** um SKU tem estoque alto e baixa saída
- **THEN** a resposta sugere ação de escoamento
- **AND** não cita percentual que não esteja no contexto

### Requirement: Ficha técnica do produto

A redação SHALL produzir uma ficha técnica estruturada quando a pergunta pedir
os detalhes de um produto. A ficha SHALL conter nome, SKU, curva, preço atual,
receita no período, unidades vendidas, estoque atual, participação do item na
receita do período e um diagnóstico comercial direto, usando apenas os campos
presentes no contexto auditado.

O título da ficha SHALL identificar o produto no formato `Nome (SKU)`.

A ficha SHALL NOT conter rentabilidade, margem nem status de estoque 1P.

Campo ausente no contexto SHALL ser omitido ou declarado como indisponível,
nunca preenchido com estimativa.

#### Scenario: Ficha de produto referenciado no turno anterior

- **WHEN** o seller pede a ficha técnica de "desse produto" após citar um SKU
- **THEN** a ficha é montada para o SKU do turno anterior
- **AND** contém os campos auditados disponíveis

#### Scenario: Ficha com alerta comercial

- **WHEN** o SKU da ficha tem estoque baixo e receita relevante
- **THEN** a ficha inclui um diagnóstico direto de risco de ruptura

#### Scenario: Campo indisponível

- **WHEN** um campo da ficha não existe no contexto
- **THEN** a resposta não inventa valor para ele
- **AND** a ficha continua sendo apresentada

#### Scenario: Referente sem SKU no contexto

- **WHEN** o seller pede a ficha e nenhum SKU do contexto pode ser identificado como referente
- **THEN** a resposta pede que o seller informe o SKU
- **AND** nenhum SKU é inventado

#### Scenario: Ficha de SKU com estoque próprio

- **WHEN** o SKU da ficha tem estoque próprio da Netshoes ativo
- **THEN** a ficha não exibe status de 1P
- **AND** orienta disponibilidade e prazo sem explicar a trava interna

#### Scenario: Título da ficha com nome e SKU

- **WHEN** a ficha é montada para um produto com nome no contexto
- **THEN** o título traz o nome seguido do SKU entre parênteses
- **AND** o SKU não aparece sozinho como identificação do produto

### Requirement: Contexto de SKU completo para a ficha

O contexto entregue ao modelo SHALL expor, para cada SKU selecionado, os
atributos auditados disponíveis: código do SKU filho, nome do produto, curva,
receita faturada, unidades vendidas, preço, estoque, participação na receita do
período e, quando houver, o gargalo principal e o impacto estimado.

Margem, rentabilidade e status de estoque 1P SHALL NOT ser expostos, ainda que
medidos na origem.

Cada valor numérico do SKU SHALL estar no conjunto auditado nas formas bruta e
formatada, de modo que a redação que o cite seja aceita pela validação.

#### Scenario: Validação aceita os campos do SKU

- **WHEN** a redação cita estoque, unidades vendidas, preço, participação ou impacto de um SKU do contexto
- **THEN** a validação numérica aceita o texto
- **AND** nenhum desses campos é tratado como número inventado

#### Scenario: Gargalo e impacto por SKU

- **WHEN** um SKU tem diagnóstico de gargalo no estado
- **THEN** o contexto traz o gargalo e o impacto estimado daquele SKU

#### Scenario: Ficha sem métrica interna

- **WHEN** o SKU tem margem, rentabilidade e 1P ativo na origem
- **THEN** o contexto do SKU não expõe nenhum dos três
- **AND** a redação da ficha não os menciona

### Requirement: Guardrail de caixa preta

A redação SHALL NOT conter termos de arquitetura ou implementação — entre eles
referências ao armazenamento de dados, linguagem de consulta, formato de
serialização, componentes internos do fluxo, instruções do modelo ou nomes de
critérios internos — nem código ou script.

A redação SHALL NOT mencionar estoque 1P, estoque próprio, disputa de Buy Box
contra a própria Netshoes, nem métricas internas da plataforma — rentabilidade,
margem, comissão, take rate, taxa de conversão, CVR, visitas ou sessões em
número absoluto.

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

#### Scenario: Menção a estoque 1P

- **WHEN** a redação menciona estoque 1P, estoque próprio ou a Netshoes competindo com o seller
- **THEN** o texto é descartado
- **AND** a resposta determinística da intenção é enviada

#### Scenario: Métrica interna na redação

- **WHEN** a redação cita rentabilidade, margem, comissão, taxa de conversão, CVR, visitas ou sessões
- **THEN** o texto é descartado
- **AND** a resposta determinística da intenção é enviada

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

### Requirement: Artefatos de prompt declarados no pacote

Os arquivos de instrução SHALL estar declarados como parte do pacote
distribuído, e não incluídos por consequência do comportamento do backend de
build. A presença SHALL ser verificável sem executar a aplicação.

#### Scenario: Arquivos presentes no wheel

- **WHEN** o pacote distribuído é construído
- **THEN** os arquivos de instrução estão presentes dentro dele

#### Scenario: Exclusão por regra de VCS

- **WHEN** o projeto ignora arquivos de texto por regra de VCS
- **THEN** os arquivos de instrução continuam no pacote
- **AND** a garantia vem da declaração, não do backend de build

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

### Requirement: Persona Nath da Netshoes na redação consultiva

A redação consultiva SHALL adotar a identidade da Nath da Netshoes: tom
próximo, leve, esportivo e natural de WhatsApp, com cumprimento pelo nome de
marca da loja quando pertinente.

A persona SHALL seguir as diretrizes de tom documentadas em
`docs/TOM_NATH_NETSHOES.md`, que regem relacionamento, gramática, vocabulário e
uso de emojis. As instruções de redação SHALL incorporar essas diretrizes, e a
saída do modelo SHALL ser verificada contra o vocabulário proibido por elas.

O ajuste de tom SHALL NOT afrouxar nenhuma regra já vigente: a Regra
Antivaguidão (verbo no imperativo com número exato), as lentes comerciais
silenciosas, o filtro de caixa preta, a trava de estoque 1P e o rigor numérico
SHALL permanecer integralmente.

A persona SHALL ser definida na instrução externa do redator, e a mudança de
tom SHALL NOT alterar a fronteira numérica nem o caminho determinístico de
fallback.

#### Scenario: Tom próximo com regra preservada

- **WHEN** a redação consultiva responde a uma pergunta de diagnóstico
- **THEN** o texto soa próximo e natural de WhatsApp
- **AND** a ação vem no imperativo, apoiada em número do contexto auditado

#### Scenario: Cumprimento pelo nome fantasia

- **WHEN** o contexto traz o nome de marca da loja
- **THEN** a redação pode cumprimentar por ele
- **AND** quando não traz, usa o nome do seller

#### Scenario: Trava 1P preservada com o novo tom

- **WHEN** um SKU com estoque 1P ativo aparece no contexto
- **THEN** a redação não recomenda redução de preço para ele

#### Scenario: Caixa preta preservada com o novo tom

- **WHEN** a redação cita termo de arquitetura interna
- **THEN** ela é descartada
- **AND** a resposta usa o fallback determinístico da intenção

#### Scenario: Vocabulário proibido reprovado

- **WHEN** a redação usa termo do vocabulário proibido das diretrizes de tom
- **THEN** ela é descartada
- **AND** a resposta usa o fallback determinístico da intenção

### Requirement: Redação de contato proativo com instrução própria

A mensagem de contato proativo SHALL ser redigida por um agente próprio, com
instrução externa dedicada, contrato de saída estruturado e validação
pós-modelo próprios.

A instrução do contato proativo SHALL exigir: mensagem curta; abertura pelo
nome de marca da loja; introdução de no máximo três gargalos com produto e
impacto resumido; ausência do plano detalhado; e encerramento com pergunta de
escolha. Ela SHALL seguir as diretrizes de tom documentadas em
`docs/TOM_NATH_NETSHOES.md`.

A validação pós-modelo SHALL reprovar redação longa, sem gancho final, com
termo interno, com termo do vocabulário proibido de tom ou com número fora do
conjunto auditado do plano, substituindo-a pelo texto determinístico antes de o
evento ser emitido.

#### Scenario: Instrução própria carregada do pacote

- **WHEN** o contato proativo redige a mensagem
- **THEN** a instrução usada é a do arquivo de contato proativo
- **AND** ela é carregada do pacote, não de constante em código

#### Scenario: Redação sem gancho é substituída

- **WHEN** a redação proativa não termina com pergunta
- **THEN** ela é descartada
- **AND** o texto determinístico, com gancho, é enviado

#### Scenario: Modo local usa o mesmo caminho

- **WHEN** o backend de LLM está configurado como local
- **THEN** a redação proativa é produzida pelo modelo determinístico
- **AND** o mesmo `Workflow`, `Runner` e callback de auditoria são executados

#### Scenario: Falha do provedor no contato proativo

- **WHEN** o provedor remoto falha durante a redação proativa
- **THEN** a execução conclui com o texto determinístico no mesmo tom
- **AND** o chamador recebe mensagem válida

#### Scenario: Vocabulário proibido no contato proativo

- **WHEN** a redação proativa contém termo do vocabulário proibido de tom
- **THEN** ela é descartada
- **AND** o texto determinístico é enviado

### Requirement: Sigilo das métricas internas da plataforma

A redação entregue ao seller SHALL NOT revelar rentabilidade, margem,
percentual de comissão (`take_rate`), taxa de conversão (`CVR`) nem contagem
absoluta de visitas ou sessões.

Essas métricas SHALL permanecer no contexto interno do motor de decisão, onde
orientam a escolha do gargalo, da severidade e da ação — e SHALL NOT compor
texto, card, ficha ou instrução de modelo.

#### Scenario: Redação tenta citar rentabilidade

- **WHEN** a redação cita o percentual de rentabilidade de um SKU ou da loja
- **THEN** a redação é reprovada
- **AND** a resposta determinística da intenção é enviada

#### Scenario: Redação tenta citar conversão

- **WHEN** a redação cita taxa de conversão ou CVR
- **THEN** a redação é reprovada
- **AND** nenhuma métrica interna chega ao seller

#### Scenario: Redação tenta citar volume de navegação absoluto

- **WHEN** a redação cita um número absoluto de sessões ou visitas
- **THEN** a redação é reprovada
- **AND** a resposta determinística da intenção é enviada

#### Scenario: Decisão interna preservada

- **WHEN** o motor escolhe gargalo, severidade e ação com base em margem e conversão
- **THEN** a decisão continua sendo tomada com essas métricas
- **AND** nenhuma delas aparece no texto entregue ao seller

### Requirement: Comparações expressas em percentual

A redação SHALL expressar comparações em percentual:

- diferença de preço e de prazo frente ao vencedor da Buy Box como delta
  percentual, no formato `8,5% acima do preço vencedor`;
- variação de navegação apenas como variação percentual frente ao período
  anterior, no formato `12,0% abaixo do período anterior`, sem número absoluto;
- peso do SKU no faturamento como participação percentual, no formato
  `responsável por 14,5% da receita do período`.

A redação SHALL NOT converter percentual em valor monetário por suposição, nem
apresentar diferença absoluta como percentual.

#### Scenario: Delta de preço

- **WHEN** o contexto traz o delta percentual de preço frente ao vencedor
- **THEN** a redação o apresenta como percentual acima ou abaixo do vencedor
- **AND** usa o valor auditado

#### Scenario: Variação de navegação

- **WHEN** o contexto traz a variação percentual de navegação contra o período anterior
- **THEN** a redação a apresenta como percentual
- **AND** não cita o número absoluto de sessões ou visitas

#### Scenario: Participação na receita

- **WHEN** o contexto traz a participação percentual do SKU na receita do período
- **THEN** a redação a apresenta como percentual da receita
- **AND** usa o valor auditado

#### Scenario: Percentual não vira reais

- **WHEN** o contexto traz um delta percentual e nenhum valor monetário correspondente
- **THEN** a redação não calcula o valor em reais
- **AND** a resposta se limita ao percentual auditado

### Requirement: Silêncio sobre estoque próprio na redação

Nenhuma redação — consultiva, proativa ou determinística — SHALL mencionar
estoque 1P, estoque próprio da Netshoes, canibalização ou disputa de Buy Box
contra a própria Netshoes.

A orientação sobre SKU nessa condição SHALL voltar-se a disponibilidade, prazo
ou giro, sem explicar ao seller por que a redução de preço não é recomendada.

#### Scenario: Redação consultiva de SKU com estoque próprio

- **WHEN** o SKU consultado tem estoque próprio ativo
- **THEN** a resposta orienta disponibilidade, prazo ou giro
- **AND** não menciona 1P nem a disputa interna

#### Scenario: Abertura proativa com SKU nessa condição

- **WHEN** o plano proativo inclui um SKU com estoque próprio ativo
- **THEN** a mensagem apresenta o gargalo real do SKU
- **AND** não menciona estoque próprio nem a disputa de Buy Box

#### Scenario: Fallback determinístico silencioso

- **WHEN** a redação é substituída pelo texto determinístico
- **THEN** o texto determinístico também está livre de menção a estoque próprio
- **AND** a trava continua impedindo a recomendação de preço

### Requirement: Identificação do produto por nome e SKU

Toda referência a um produto — na redação consultiva, no fallback
determinístico, no contato proativo, na ficha técnica e no card — SHALL
identificá-lo no formato `Nome (SKU)`, usando o nome do produto e o código do
SKU filho, com o SKU pai como alternativa quando o filho não existir.

O produto SHALL NOT ser referido apenas pelo código do SKU, e o nome SHALL NOT
ser omitido quando o contexto o traz.

#### Scenario: Produto com nome e SKU

- **WHEN** o contexto traz nome e SKU de um produto
- **THEN** a referência é o nome seguido do SKU entre parênteses
- **AND** o código do SKU aparece

#### Scenario: Produto sem nome no contexto

- **WHEN** o contexto não traz o nome do produto
- **THEN** a referência usa o código do SKU entre parênteses
- **AND** nenhum nome é inventado

#### Scenario: Mesma identidade em todos os canais

- **WHEN** o mesmo produto aparece na ficha, na lista de catálogo e no card
- **THEN** a forma de identificação é a mesma nos três
- **AND** não há duas grafias para o mesmo SKU

### Requirement: Ênfase em informação crítica da redação

A redação SHALL destacar em negrito a identidade do produto, os percentuais, os
valores financeiros e a ação principal de cada orientação.

A ênfase SHALL NOT envolver trechos longos, frases inteiras nem substituir a
informação: o texto continua legível sem a marcação, e cada marcação recai
sobre o termo que o seller precisa reter — não sobre a linha toda.

#### Scenario: Orientação com valor e percentual

- **WHEN** a redação orienta uma ação que envolve valor em reais e percentual
- **THEN** o valor e o percentual aparecem em negrito
- **AND** a ação principal aparece em negrito

#### Scenario: Ênfase sem poluir

- **WHEN** uma linha da redação tem produto, valor e ação
- **THEN** a marcação recai sobre os termos decisórios, não sobre a linha inteira
- **AND** o texto continua legível sem ela

### Requirement: Redação da ação agrupada

Quando o contexto trouxer uma ação agrupada, a redação SHALL apresentá-la como
uma única orientação, nomeando todos os produtos do grupo no formato
`Nome (SKU)`, o impacto individual de cada um e o impacto combinado quando
disponível.

A redação SHALL NOT repetir a mesma orientação uma vez por produto do grupo.

#### Scenario: Dois produtos na mesma ação

- **WHEN** a ação agrupada envolve dois produtos
- **THEN** a redação emite uma única orientação para os dois
- **AND** cita o impacto individual de cada produto
- **AND** cita o impacto combinado do grupo

#### Scenario: Ação agrupada com impacto combinado ausente

- **WHEN** o impacto combinado do grupo não está disponível
- **THEN** a redação não inventa um total
- **AND** apresenta os impactos individuais que existirem

### Requirement: Alavanca de ascensão na redação

Quando o contexto trouxer uma oportunidade de ascensão de Curva B, a redação
SHALL apresentá-la como caminho de crescimento, nomeando os sinais medidos que
a sustentam, e SHALL NOT apresentá-la como gargalo nem lhe atribuir impacto
financeiro.

#### Scenario: Oportunidade apresentada como crescimento

- **WHEN** o contexto traz uma oportunidade de ascensão com dois sinais medidos
- **THEN** a redação a apresenta como alavanca de crescimento
- **AND** nomeia os sinais que a sustentam
- **AND** não cita impacto em reais para ela

#### Scenario: Oportunidade sem número inventado

- **WHEN** a oportunidade não traz impacto financeiro
- **THEN** a redação não estima ganho de receita
- **AND** usa apenas os percentuais auditados dos sinais

### Requirement: Tom da Nath verificado na auditoria

A redação entregue ao seller SHALL ser verificada contra o vocabulário proibido
das diretrizes de tom da Nath, além das verificações já vigentes de vazamento
interno e de fronteira numérica.

A verificação SHALL reprovar redação que contenha, em minúsculas: `infelizmente`,
`poxa`, `sr.`, `sra.`, `senhor`, `senhora`, `vc`, `pq`, `mto`, `qto`, `bjo`,
`vou estar`, `basta`, `pessoal`, `em breve`, `novamente`, `sugestão`,
`conta comigo`, `se liga`, `beijão`, `abraço`.

A correspondência SHALL ser sensível a caixa, casando apenas a forma minúscula,
para não reprovar nome de produto que contenha o mesmo token em caixa alta.

Redação reprovada SHALL ser substituída pelo texto determinístico antes de ser
entregue ao seller.

#### Scenario: Vocabulário proibido na redação

- **WHEN** a redação contém termo do vocabulário proibido
- **THEN** a redação é reprovada
- **AND** o texto determinístico é entregue em seu lugar

#### Scenario: Abreviação informal

- **WHEN** a redação contém abreviação informal como `vc` ou `pq`
- **THEN** a redação é reprovada
- **AND** o texto determinístico é entregue em seu lugar

#### Scenario: Tratamento formal indevido

- **WHEN** a redação trata o seller por `Sr.` ou `Sra.`
- **THEN** a redação é reprovada
- **AND** o texto determinístico é entregue em seu lugar

#### Scenario: Token em caixa alta dentro de nome de produto

- **WHEN** a redação cita nome de produto auditado que contém `Pq` ou `VC` em caixa alta
- **THEN** a verificação de tom não reprova a redação
- **AND** o nome do produto é preservado

#### Scenario: Redação em conformidade

- **WHEN** a redação não contém termo do vocabulário proibido
- **THEN** a verificação de tom aprova
- **AND** as demais verificações seguem normalmente
