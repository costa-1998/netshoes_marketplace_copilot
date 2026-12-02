# Spec Delta

## ADDED Requirements

### Requirement: Agrupamento de recomendações de ação idêntica

Recomendações que compartilham o mesmo tipo de ação SHALL ser apresentadas como
uma única ação, listando os produtos envolvidos, o impacto individual de cada
um e o impacto combinado do grupo.

O agrupamento SHALL ocorrer depois da seleção do Top 3 e SHALL NOT alterar o
limite de três recomendações: agrupar é forma de apresentação, não autorização
para recomendar mais.

O impacto combinado SHALL ser a soma dos impactos individuais medidos. Quando
qualquer item do grupo tiver impacto não medido, o impacto combinado SHALL ser
ausente, nunca tratado como zero.

#### Scenario: Três SKUs com a mesma ação

- **WHEN** as três recomendações selecionadas têm o mesmo tipo de ação
- **THEN** elas são apresentadas como uma única ação
- **AND** os três produtos são listados com o impacto individual de cada um
- **AND** o impacto combinado do grupo é exibido

#### Scenario: Ações de tipos diferentes

- **WHEN** as recomendações selecionadas têm tipos de ação distintos
- **THEN** cada uma é apresentada como uma ação própria
- **AND** nenhum agrupamento é forçado

#### Scenario: Limite de três preservado

- **WHEN** existem mais de três recomendações aprovadas e três delas compartilham a ação
- **THEN** apenas três SKUs entram na resposta
- **AND** o agrupamento não acrescenta um quarto SKU

#### Scenario: Impacto individual ausente no grupo

- **WHEN** um item do grupo não tem impacto mensal medido
- **THEN** o impacto combinado não é exibido
- **AND** o item continua listado na ação agrupada

#### Scenario: Ordem determinística dos grupos

- **WHEN** existem dois grupos de ação com impactos combinados diferentes
- **THEN** o grupo de maior impacto combinado é apresentado primeiro
- **AND** a ordem é estável entre execuções com os mesmos dados

### Requirement: Percentual de ajuste para igualar o vencedor

A orientação de competitividade de preço SHALL expressar o percentual exato de
ajuste necessário para igualar a oferta vencedora da Buy Box, derivado do delta
percentual entre o preço praticado e o preço vencedor medidos.

O percentual de ajuste SHALL descrever o tamanho do ajuste e SHALL NOT
autorizar a redução de preço: a autorização continua sendo do guardrail de
preço, e o silêncio sobre a razão da restrição permanece.

Quando o delta percentual não for medido, a frase de ajuste SHALL NOT ser
emitida. Quando o delta for zero, a orientação SHALL declarar alinhamento, e
SHALL NOT sugerir ajuste de zero por cento.

#### Scenario: Preço acima do vencedor

- **WHEN** o preço praticado está 7,5% acima do preço vencedor
- **THEN** a orientação informa que reduzir 7,5% iguala a oferta vencedora
- **AND** o percentual é o mesmo delta auditado do diagnóstico

#### Scenario: Preço já alinhado

- **WHEN** o preço praticado é igual ao preço vencedor
- **THEN** a orientação declara alinhamento
- **AND** nenhum percentual de ajuste é sugerido

#### Scenario: Delta não medido

- **WHEN** o preço vencedor ou o preço praticado não é medição
- **THEN** nenhum percentual de ajuste é emitido
- **AND** a orientação recai em disponibilidade ou prazo

#### Scenario: Redução não autorizada pelo guardrail

- **WHEN** o guardrail de preço não aprova a redução até o vencedor
- **THEN** a orientação não emite o percentual de redução
- **AND** nenhuma menção à razão interna da restrição é feita