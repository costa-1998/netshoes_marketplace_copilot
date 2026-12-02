# diagnostic-engine Specification

## Purpose
Transforma o registro consolidado de um SKU filho em um diagnóstico acionável e priorizável: qual é o gargalo, quão severo, o que fazer e quanto vale em reais por mês — com a conta declarada e reproduzível a partir dos dados da janela.

## Requirements

### Requirement: Diagnóstico por SKU filho consolidado

O motor SHALL avaliar cada SKU filho consolidado contra os guardrails vigentes e SHALL produzir um diagnóstico por SKU filho, contendo o gargalo primário, a severidade, a ação recomendada e o impacto financeiro mensal estimado. Um diagnóstico SHALL NOT combinar dois SKUs filho.

#### Scenario: SKU filho com dado suficiente

- **WHEN** o SKU filho consolidado tem os insumos exigidos pelas regras
- **THEN** o diagnóstico expõe gargalo primário, severidade, ação recomendada e impacto mensal estimado
- **AND** o diagnóstico referencia o SKU filho e o SKU pai de origem

#### Scenario: Vários SKUs filho no catálogo

- **WHEN** o catálogo consolidado tem mais de um SKU filho
- **THEN** o motor produz um diagnóstico para cada um
- **AND** o conjunto devolvido é determinístico para a mesma entrada

### Requirement: Gargalo primário segue a ordem de prioridade da constituição

O motor SHALL escolher o gargalo primário aplicando, nesta ordem: ruptura em
Curva A, perda de Buy Box, cancelamento alto, atrito de checkout. A presença de
1P SHALL NOT suprimir o gargalo real e SHALL NOT ser classificada como gargalo.

Um gargalo SHALL ser apontado apenas a partir de insumo medido. Insumo ausente,
zero ou negativo SHALL resultar em não avaliável, e SHALL NOT ser interpretado
como ausência de problema.

#### Scenario: Ruptura em Curva A tem precedência

- **WHEN** o SKU filho é de Curva A com cobertura de três dias ou menos e também tem Buy Box baixa
- **THEN** o gargalo primário é ruptura em Curva A

#### Scenario: 1P ativo não mascara gargalo logístico

- **WHEN** o SKU filho tem 1P ativo e desvio positivo de prazo com Buy Box baixa
- **THEN** o gargalo primário é logístico
- **AND** a presença de 1P não é registrada como gargalo

#### Scenario: 1P ativo como único fato relevante

- **WHEN** o SKU filho tem 1P ativo e nenhum outro gargalo medido
- **THEN** o diagnóstico não aponta a presença do 1P como gargalo
- **AND** nenhuma fórmula de impacto é aplicada a ela

#### Scenario: Preço de referência zerado

- **WHEN** o preço de referência vencedor é zero
- **THEN** o diagnóstico não aponta gargalo de preço
- **AND** nenhum impacto é estimado a partir dele

#### Scenario: Prazo não medido

- **WHEN** o desvio de prazo está ausente e o preço não é maior que o vencedor
- **THEN** o diagnóstico não aponta gargalo logístico
- **AND** o motivo identifica o insumo ausente

### Requirement: Severidade é derivada dos insumos do gargalo

O diagnóstico SHALL classificar a severidade do gargalo em uma escala ordenada,
derivada dos mesmos insumos que determinam o gargalo — cobertura de estoque na
ruptura, taxa de vitória e desvio de prazo na Buy Box, taxa de cancelamento e
queda de funil. Severidade SHALL NOT ser atribuída sem insumo.

Insumo ausente, zero ou negativo em campo de medição SHALL resultar em
severidade não avaliável.

#### Scenario: Severidade a partir da cobertura

- **WHEN** o SKU filho é de Curva A com cobertura de um dia
- **THEN** a severidade é a mais alta da escala

#### Scenario: Insumo ausente impede severidade

- **WHEN** o insumo que determina a severidade está ausente
- **THEN** a severidade é não avaliável

#### Scenario: Insumo zerado impede severidade

- **WHEN** o insumo que determina a severidade chega como zero
- **THEN** a severidade é não avaliável
- **AND** nenhuma severidade é derivada do zero

### Requirement: Ação recomendada respeita a trava 1P e a ruptura de Curva A

A ação recomendada SHALL ser redução de preço apenas quando o preço está acima
do vencedor, o SKU não tem 1P ativo e não está em ruptura de Curva A. Quando
houver 1P ativo ou ruptura em Curva A, a ação SHALL NOT ser redução de preço.

A ação recomendada e o motivo do diagnóstico SHALL NOT mencionar estoque 1P,
estoque próprio nem disputa de Buy Box contra a própria Netshoes: a trava é
interna e silenciosa ao seller.

#### Scenario: Redução de preço permitida

- **WHEN** o preço está acima do vencedor, sem 1P ativo e sem ruptura em Curva A
- **THEN** a ação recomendada pode ser redução de preço

#### Scenario: 1P ativo proíbe redução de preço

- **WHEN** o SKU filho tem 1P ativo
- **THEN** a ação recomendada não é redução de preço
- **AND** o diagnóstico não menciona a presença do 1P

#### Scenario: Ruptura em Curva A proíbe redução de preço

- **WHEN** o SKU filho é de Curva A com cobertura de três dias ou menos
- **THEN** a ação recomendada não é redução de preço
- **AND** a ação recomendada prioriza reposição de estoque

### Requirement: Impacto financeiro mensal estimado com fórmula declarada

O diagnóstico SHALL expor um impacto financeiro estimado em reais por 30 dias
para o gargalo primário, calculado por uma fórmula declarada e determinística a
partir dos dados da janela consolidada. O impacto SHALL NOT ser um valor
constante por tipo de gargalo.

Receita não positiva SHALL NOT produzir impacto: quando a receita faturada da
janela for ausente, zero ou negativa, o impacto SHALL ser exposto como ausente,
e SHALL NOT ser apresentado como `R$ 0,00`.

#### Scenario: Impacto derivado da janela

- **WHEN** dois SKUs filho têm o mesmo gargalo mas volumes diferentes na janela
- **THEN** os impactos estimados diferem proporcionalmente aos volumes

#### Scenario: Impacto reconstruível

- **WHEN** o impacto de um diagnóstico é auditado
- **THEN** os insumos usados no cálculo estão disponíveis no diagnóstico ou no consolidado
- **AND** a fórmula declarada reproduz o valor exposto

#### Scenario: Impacto indisponível

- **WHEN** faltam insumos para a fórmula do gargalo
- **THEN** o impacto é exposto como ausente
- **AND** nenhum valor é inventado

#### Scenario: Receita zerada na janela

- **WHEN** a receita faturada da janela é zero
- **THEN** o impacto é exposto como ausente
- **AND** nenhum impacto de valor zero é apresentado como estimativa

### Requirement: Diagnóstico degrada para não avaliável

Quando o registro é de granularidade `sku_pai` ou quando faltam insumos exigidos
pelo guardrail, o diagnóstico SHALL ser marcado como não avaliável e SHALL NOT
emitir ação recomendada nem impacto.

Cobertura não medida em SKU de Curva A SHALL ser tratada como insumo faltante,
inclusive quando o valor chega como zero.

#### Scenario: Registro de SKU pai

- **WHEN** o consolidado é de granularidade `sku_pai`
- **THEN** o diagnóstico é não avaliável
- **AND** nenhuma ação ou impacto é emitido

#### Scenario: Insumo obrigatório ausente

- **WHEN** falta um insumo exigido pelo guardrail que decidiria o gargalo
- **THEN** o diagnóstico é não avaliável
- **AND** o motivo identifica o insumo ausente

#### Scenario: Curva A com cobertura zerada

- **WHEN** o consolidado é de Curva A e a cobertura chega como zero
- **THEN** o diagnóstico é não avaliável
- **AND** o motivo identifica a cobertura de estoque como não medida

### Requirement: Diagnóstico é auditável

Cada diagnóstico SHALL carregar os resultados de guardrail que o sustentam, com estado e motivo, de modo que a decisão possa ser reconstruída sem reexecutar o cálculo.

#### Scenario: Guardrails acompanham o diagnóstico

- **WHEN** um diagnóstico é consultado
- **THEN** os resultados de guardrail aplicados estão disponíveis
- **AND** cada um traz estado e motivo legível

### Requirement: Delta percentual frente ao vencedor da Buy Box

O diagnóstico SHALL expressar a diferença de preço e de prazo frente à
referência vencedora da Buy Box como delta percentual, calculado a partir dos
valores medidos. O diagnóstico SHALL NOT expor o valor absoluto da diferença
como se fosse percentual, nem converter percentual em reais por suposição.

O delta SHALL ser ausente quando qualquer um dos dois valores que o compõem não
for medido.

#### Scenario: Preço acima do vencedor

- **WHEN** o preço praticado é 100 e o preço vencedor é 90
- **THEN** o delta percentual de preço é de 11,1% acima do vencedor
- **AND** o valor é derivado dos dois preços medidos

#### Scenario: Prazo acima do vencedor

- **WHEN** o prazo praticado é 5 dias e o prazo vencedor é 4 dias
- **THEN** o delta percentual de prazo é de 25,0% acima do vencedor

#### Scenario: Preço igual ao vencedor

- **WHEN** o preço praticado é igual ao preço vencedor
- **THEN** o delta percentual de preço é de zero por cento
- **AND** o valor não é exposto como ausente

#### Scenario: Referência não medida

- **WHEN** o preço ou o prazo vencedor não é medido
- **THEN** o delta percentual correspondente é ausente
- **AND** nenhum percentual é estimado

### Requirement: Participação percentual do SKU na receita do seller

O diagnóstico SHALL expor a participação percentual do SKU filho na receita
faturada do seller na janela, calculada sobre o total de receita da janela. A
participação SHALL ser ausente quando a receita do seller não for positiva.

#### Scenario: SKU relevante na receita

- **WHEN** o SKU faturou 1.450 e o seller faturou 10.000 na janela
- **THEN** a participação do SKU na receita é de 14,5%

#### Scenario: Receita do seller zerada

- **WHEN** a receita total da janela é zero
- **THEN** a participação é ausente
- **AND** nenhum percentual é derivado de divisão por zero

### Requirement: Oportunidade de ascensão em SKU de Curva B

O motor determinístico SHALL avaliar SKUs de Curva B sem gargalo classificável
e SHALL expor, quando houver, uma oportunidade de ascensão para a Curva A.

A oportunidade SHALL ser sustentada por sinais medidos, e SHALL ser reconhecida
quando ao menos dois dos três sinais estiverem presentes:

- **crescimento de demanda:** variação percentual positiva de sessões entre as
  duas metades da janela acima do mínimo de ascensão;
- **peso na receita:** participação percentual do SKU na receita da janela
  igual ou acima do mínimo de participação;
- **gap de preço pequeno:** delta percentual frente ao preço vencedor positivo
  e igual ou abaixo do gap máximo de ascensão.

A oportunidade SHALL registrar quais sinais foram medidos e com que valor.
Ela SHALL NOT expor impacto financeiro estimado em reais: sem fórmula
declarada, o valor seria inventado.

Um SKU de Curva A, um SKU com gargalo classificável e um SKU cujos sinais não
sejam medidos SHALL NOT produzir oportunidade de ascensão.

#### Scenario: Curva B com crescimento e peso na receita

- **WHEN** um SKU de Curva B sem gargalo cresce acima do mínimo e responde por participação relevante da receita
- **THEN** o motor expõe uma oportunidade de ascensão
- **AND** a oportunidade nomeia os dois sinais medidos e seus valores

#### Scenario: Curva B com gap de preço pequeno e peso na receita

- **WHEN** um SKU de Curva B sem gargalo está pouco acima do vencedor e tem peso relevante
- **THEN** o motor expõe uma oportunidade de ascensão
- **AND** o gap é expresso em percentual

#### Scenario: Apenas um sinal presente

- **WHEN** um SKU de Curva B atende somente a um dos três sinais
- **THEN** nenhuma oportunidade de ascensão é exposta

#### Scenario: SKU de Curva B com gargalo

- **WHEN** um SKU de Curva B tem gargalo classificável
- **THEN** o diagnóstico de gargalo prevalece
- **AND** nenhuma oportunidade de ascensão é exposta para ele

#### Scenario: Sinais não medidos

- **WHEN** os sinais de crescimento, participação ou gap não são medição
- **THEN** o sinal ausente não conta como presente
- **AND** nenhuma oportunidade é derivada de dado não preenchido

#### Scenario: Oportunidade sem impacto em reais

- **WHEN** uma oportunidade de ascensão é exposta
- **THEN** ela carrega os sinais e a alavanca de crescimento
- **AND** não carrega impacto financeiro estimado

### Requirement: Ascensão não ocupa vaga de gargalo

A oportunidade de ascensão SHALL ser apresentada em seção própria, como alavanca
de crescimento, e SHALL NOT concorrer às vagas do Top 3 de gargalos.

#### Scenario: Catálogo com gargalos e oportunidade

- **WHEN** o seller tem três gargalos aprovados e uma oportunidade de ascensão
- **THEN** o Top 3 permanece com os três gargalos
- **AND** a oportunidade é apresentada separadamente

#### Scenario: Catálogo sem gargalos e com oportunidade

- **WHEN** o seller não tem gargalo acionável e tem oportunidade de ascensão
- **THEN** a resposta não inventa gargalo
- **AND** apresenta a oportunidade como caminho de crescimento
