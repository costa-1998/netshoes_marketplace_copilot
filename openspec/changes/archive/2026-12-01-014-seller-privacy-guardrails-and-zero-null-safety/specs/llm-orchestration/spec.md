# Spec Delta

## MODIFIED Requirements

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

### Requirement: Ficha técnica do produto

A redação SHALL produzir uma ficha técnica estruturada quando a pergunta pedir
os detalhes de um produto. A ficha SHALL conter nome, SKU, curva, preço atual,
receita no período, unidades vendidas, estoque atual, participação do item na
receita do período e um diagnóstico comercial direto, usando apenas os campos
presentes no contexto auditado.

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

## ADDED Requirements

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