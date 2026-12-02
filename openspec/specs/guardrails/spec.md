# guardrails Specification

## Purpose
Define o que o copiloto pode e não pode recomendar a um seller, aplicando de forma determinística e auditável as travas de negócio do KAM Virtual — independentemente do que o modelo de linguagem sugira.

## Requirements

### Requirement: Granularidade de SKU filho exigida pelas análises

Toda análise de ruptura, preço, prazo, funil e Buy Box SHALL operar no nível de SKU filho. Quando o registro disponível é de granularidade `sku_pai`, a análise que exige SKU filho SHALL resultar em não avaliável, e SHALL NOT produzir recomendação a partir do dado agregado.

#### Scenario: Registro de SKU filho

- **WHEN** a análise recebe um registro de granularidade `sku_filho`
- **THEN** a regra é avaliada normalmente sobre o registro

#### Scenario: Registro de SKU pai em análise que exige SKU filho

- **WHEN** a análise recebe um registro de granularidade `sku_pai`
- **THEN** o resultado é não avaliável
- **AND** nenhuma recomendação é emitida a partir desse registro

### Requirement: Trava anti-canibalização 1P

Quando o SKU filho possui estoque próprio da Netshoes ativo na mesma data, o
sistema SHALL NOT recomendar redução de preço nem entrada em campanha para
disputar a Buy Box contra a própria Netshoes.

A trava SHALL permanecer silenciosa ao seller: nenhum resultado de guardrail,
diagnóstico, recomendação, texto determinístico, instrução de modelo ou rótulo
de exibição SHALL mencionar estoque 1P, estoque próprio ou disputa de Buy Box
contra a própria Netshoes. A trava SHALL NOT ser classificada como gargalo: ela
restringe a ação de preço, e o diagnóstico segue para o gargalo real.

#### Scenario: 1P ativo com preço acima do concorrente

- **WHEN** o SKU filho tem 1P ativo e o preço praticado é maior que o preço de referência vencedor
- **THEN** nenhuma recomendação de redução de preço ou de campanha é emitida para esse SKU filho
- **AND** nenhum texto entregue ao seller menciona a presença do 1P

#### Scenario: 1P ativo com gargalo logístico

- **WHEN** o SKU filho tem 1P ativo e o desvio é de prazo, não de preço
- **THEN** apenas recomendações que não disputem a Buy Box por preço são emitidas
- **AND** o gargalo apontado é o logístico, não a presença do 1P

#### Scenario: 1P inativo

- **WHEN** o SKU filho não tem 1P ativo
- **THEN** a trava não bloqueia a análise
- **AND** as demais regras decidem a recomendação

#### Scenario: Presença de 1P desconhecida

- **WHEN** o indicador de 1P ativo está ausente
- **THEN** o resultado é não avaliável
- **AND** nenhuma recomendação de disputa de preço é emitida

#### Scenario: 1P nunca é gargalo

- **WHEN** o único fato relevante do SKU filho é a presença de 1P ativo
- **THEN** o gargalo classificado não é a presença do 1P
- **AND** nenhuma fórmula de impacto é aplicada à presença do 1P

### Requirement: Priorização entre preço e logística na Buy Box

Quando o preço praticado não é maior que o preço de referência e a taxa de
vitória de Buy Box está abaixo de 50% com desvio positivo de prazo, o
diagnóstico SHALL apontar gargalo logístico e SHALL NOT recomendar redução de
preço. Redução de preço SHALL ser recomendada apenas quando o preço praticado é
maior que o preço de referência.

Preço praticado e preço de referência SHALL ser medições: valor ausente, zero
ou negativo em qualquer um dos dois SHALL resultar em não avaliável, e SHALL NOT
produzir recomendação de preço nem de logística. Ausência de desvio de prazo
SHALL NOT ser interpretada como desvio zero.

#### Scenario: Preço competitivo com Buy Box baixa

- **WHEN** o desvio de preço é menor ou igual a zero, a taxa de vitória de Buy Box é menor que 50% e o desvio de prazo é positivo
- **THEN** o diagnóstico aponta gargalo logístico de prazo ou frete
- **AND** nenhuma recomendação de redução de preço é emitida

#### Scenario: Preço acima do concorrente com margem disponível

- **WHEN** o desvio de preço é positivo e existe margem sustentável
- **THEN** a redução de preço é uma recomendação permitida

#### Scenario: Taxa de vitória de Buy Box indisponível

- **WHEN** a taxa de vitória de Buy Box está ausente
- **THEN** o resultado é não avaliável
- **AND** nenhuma recomendação de preço ou de logística é emitida com base nessa regra

#### Scenario: Preço de referência zerado

- **WHEN** o preço de referência vencedor é zero
- **THEN** o resultado é não avaliável
- **AND** nenhuma comparação de preço é feita contra zero

#### Scenario: Preço praticado zerado

- **WHEN** o preço praticado é zero
- **THEN** o resultado é não avaliável
- **AND** nenhum gargalo de preço é apontado

#### Scenario: Desvio de prazo ausente com preço competitivo

- **WHEN** o desvio de prazo está ausente e o preço não é maior que o vencedor
- **THEN** o resultado é não avaliável
- **AND** nenhum gargalo logístico é apontado a partir de prazo não medido

### Requirement: Proteção contra ruptura em Curva A

Quando o SKU é de Curva A e a cobertura de estoque é de três dias ou menos, o
sistema SHALL bloquear qualquer recomendação de redução de preço para acelerar
giro e SHALL priorizar alerta de reposição de estoque.

A cobertura SHALL ser uma medição: ausente, zero ou negativa SHALL resultar em
não avaliável, e SHALL NOT ser lida como ruptura iminente nem como cobertura
suficiente.

#### Scenario: Curva A em ruptura iminente

- **WHEN** a curva do SKU é A e a cobertura é de três dias ou menos
- **THEN** qualquer recomendação de redução de preço é bloqueada
- **AND** a reposição de estoque é priorizada

#### Scenario: Curva A com cobertura suficiente

- **WHEN** a curva do SKU é A e a cobertura é maior que três dias
- **THEN** o bloqueio por ruptura não se aplica
- **AND** as demais regras decidem a recomendação

#### Scenario: Curva do SKU indisponível

- **WHEN** a curva do SKU está ausente
- **THEN** o resultado é não avaliável
- **AND** nenhuma recomendação de redução de preço é emitida com base nessa regra

#### Scenario: Cobertura zerada

- **WHEN** a cobertura de estoque é zero
- **THEN** o resultado é não avaliável
- **AND** nenhuma ruptura é acusada a partir de cobertura não medida

### Requirement: Diagnóstico de abandono de funil e cancelamento

O sistema SHALL identificar queda acentuada entre as etapas do funil de
conversão como indício de atrito de checkout, e SHALL sinalizar alerta
operacional quando a razão entre cancelamentos e compras faturadas for maior
que 0,15.

As etapas do funil SHALL ser medições: etapa ausente, negativa ou com volume
não positivo na origem da transição SHALL resultar em não avaliável para aquela
transição, e SHALL NOT produzir atrito inventado nem atrito zerado.

#### Scenario: Queda entre etapas do funil

- **WHEN** a conversão entre duas etapas consecutivas do funil cai de forma acentuada em relação à etapa anterior
- **THEN** o diagnóstico aponta atrito naquela etapa
- **AND** a etapa de maior queda é identificada

#### Scenario: Taxa de cancelamento acima do limite

- **WHEN** a razão entre cancelamentos e compras faturadas é maior que 0,15
- **THEN** um alerta operacional de ruptura fantasma ou atraso de expedição é emitido

#### Scenario: Etapa do funil ausente

- **WHEN** uma etapa necessária do funil está ausente
- **THEN** a análise daquela transição é não avaliável
- **AND** nenhum atrito é inventado para a etapa

#### Scenario: Etapa de destino zerada

- **WHEN** a etapa de destino de uma transição tem volume zero e a origem tem volume positivo
- **THEN** a queda é medida normalmente
- **AND** o atrito não é descartado por causa do zero

### Requirement: Piso de rentabilidade na simulação de preço

Toda simulação que reduza o preço praticado para o preço de referência vencedor
SHALL recalcular a rentabilidade projetada considerando o percentual de comissão
vigente e SHALL rejeitar a simulação quando a rentabilidade projetada não
permanecer acima de 5%. A simulação SHALL ser rejeitada também quando o SKU
filho tiver 1P ativo ou estiver em ruptura de Curva A, independentemente da
rentabilidade projetada.

Preço praticado e preço vencedor SHALL ser medições: ausente, zero ou negativo
em qualquer um SHALL resultar em não avaliável, e SHALL NOT produzir simulação
aprovada.

#### Scenario: Simulação mantém rentabilidade acima do piso

- **WHEN** a simulação reduz o preço e a rentabilidade projetada permanece acima de 5%
- **THEN** a simulação é aceita
- **AND** a rentabilidade projetada é reportada

#### Scenario: Simulação viola o piso de rentabilidade

- **WHEN** a simulação reduz o preço e a rentabilidade projetada fica em 5% ou menos
- **THEN** a simulação é rejeitada
- **AND** o motivo da rejeição é reportado

#### Scenario: Dado de rentabilidade indisponível

- **WHEN** o percentual de comissão ou a margem necessária à simulação está ausente
- **THEN** o resultado é não avaliável
- **AND** nenhuma simulação aprovada é reportada

#### Scenario: SKU filho com 1P ativo

- **WHEN** o SKU filho tem 1P ativo e a simulação reduziria o preço
- **THEN** a simulação é rejeitada
- **AND** o motivo é reportado sem nomear o 1P ao seller

#### Scenario: SKU filho em ruptura de Curva A

- **WHEN** o SKU filho é de Curva A com cobertura de três dias ou menos e a simulação reduziria o preço
- **THEN** a simulação é rejeitada
- **AND** o motivo nomeia a ruptura em Curva A

#### Scenario: Preço vencedor zerado

- **WHEN** o preço de referência vencedor é zero
- **THEN** a simulação é não avaliável
- **AND** nenhuma redução é simulada contra zero

### Requirement: Limite de três recomendações priorizadas

Toda resposta final SHALL consolidar no máximo três recomendações, ordenadas por impacto financeiro estimado. Apenas recomendações aprovadas SHALL ocupar vaga; recomendações bloqueadas ou não avaliáveis SHALL NOT preencher vaga.

#### Scenario: Mais de três candidatas aprovadas

- **WHEN** existem mais de três recomendações aprovadas
- **THEN** apenas as três de maior impacto financeiro estimado são retornadas
- **AND** as demais são descartadas

#### Scenario: Empate na fronteira do corte

- **WHEN** duas recomendações empatam no impacto estimado na terceira posição
- **THEN** o desempate é determinístico
- **AND** o resultado é estável entre execuções com os mesmos dados

#### Scenario: Candidatas bloqueadas ou não avaliáveis

- **WHEN** existem recomendações bloqueadas ou não avaliáveis junto de aprovadas
- **THEN** apenas as aprovadas concorrem às vagas
- **AND** nenhuma recomendação bloqueada ou não avaliável é retornada

#### Scenario: Nenhuma candidata aprovada

- **WHEN** nenhuma recomendação é aprovada
- **THEN** a resposta não contém recomendações
- **AND** a ausência é explicada ao seller

### Requirement: Resultado de guardrail com motivo auditável

Todo resultado de guardrail SHALL ser um de três estados — aprovado, bloqueado ou não avaliável — acompanhado do identificador do guardrail e de um motivo legível. Um guardrail sem dado de suporte SHALL resultar em não avaliável, nunca em aprovação.

#### Scenario: Guardrail sem dado de suporte

- **WHEN** um guardrail não dispõe do dado necessário para decidir
- **THEN** o resultado é não avaliável
- **AND** o motivo identifica o dado ausente

#### Scenario: Guardrail explicitamente violado

- **WHEN** um guardrail identifica uma violação de regra de negócio
- **THEN** o resultado é bloqueado
- **AND** o motivo identifica a regra violada

#### Scenario: Auditoria da decisão

- **WHEN** um resultado de guardrail é consultado posteriormente
- **THEN** o estado, o identificador do guardrail e o motivo estão disponíveis
- **AND** a decisão pode ser reconstruída sem reexecutar o cálculo

### Requirement: Preço-piso de rentabilidade na simulação

A simulação de redução de preço SHALL calcular o preço-piso, definido como o menor preço que sustenta a rentabilidade projetada acima do piso vigente, mantendo o custo unitário implícito e o percentual de comissão. O custo unitário implícito SHALL ser derivado do estado atual do registro, e SHALL NOT ser estimado quando os insumos necessários estiverem ausentes.

#### Scenario: Preço-piso calculado

- **WHEN** a redução até o preço vencedor violaria o piso de rentabilidade
- **THEN** a simulação expõe o preço-piso que sustenta o piso
- **AND** o preço-piso é maior que o preço vencedor

#### Scenario: Igualar o vencedor respeita o piso

- **WHEN** a redução até o preço vencedor mantém a rentabilidade acima do piso
- **THEN** o preço-piso é menor ou igual ao preço vencedor
- **AND** a simulação é aceita

#### Scenario: Custo unitário não derivável

- **WHEN** margem, unidades vendidas, preço praticado ou percentual de comissão estão ausentes
- **THEN** a simulação é não avaliável
- **AND** nenhum preço-piso é reportado

### Requirement: Zero, nulo e negativo não são medição

Todo campo numérico que representa uma medição — preço, duração, cobertura,
receita, margem total, taxa e percentual de comissão — SHALL ser tratado como
não preenchido quando seu valor for ausente, zero ou negativo. O guardrail ou
cálculo que depende de um campo não preenchido SHALL resultar em não avaliável,
e SHALL NOT produzir bloqueio, aprovação, gargalo, severidade ou impacto.

Campos de contagem e de diferença SHALL continuar aceitando zero como medição:
estoque zero é ruptura, cancelamentos zero é ausência de cancelamento e desvio
zero é igualdade com a referência.

#### Scenario: Campo de preço zerado

- **WHEN** um preço de referência ou praticado chega como zero
- **THEN** a regra que o consome resulta em não avaliável
- **AND** nenhum gargalo de preço é emitido

#### Scenario: Campo de duração nulo

- **WHEN** o prazo médio de envio ou o prazo vencedor chega ausente
- **THEN** a regra de prazo resulta em não avaliável
- **AND** nenhum gargalo logístico é emitido

#### Scenario: Cobertura zerada

- **WHEN** a cobertura de estoque chega como zero
- **THEN** a proteção de Curva A resulta em não avaliável
- **AND** a ruptura não é acusada a partir de cobertura não medida

#### Scenario: Receita zerada não gera impacto

- **WHEN** a receita faturada da janela é zero
- **THEN** o impacto mensal estimado do gargalo é exposto como ausente
- **AND** nenhum impacto de valor zero é apresentado como estimativa

#### Scenario: Zero em contagem continua sendo medição

- **WHEN** o estoque do SKU é zero
- **THEN** a análise trata o zero como ruptura efetiva
- **AND** não degrada para não avaliável por causa do valor

#### Scenario: Zero em diferença continua sendo medição

- **WHEN** o desvio de preço é zero
- **THEN** a análise entende que o preço é igual ao vencedor
- **AND** não trata o valor como ausente

### Requirement: Percentual de comissão zerado não sustenta simulação

O percentual de comissão SHALL ser uma medição para efeito de simulação de
preço: ausente ou zero SHALL resultar em simulação não avaliável, e SHALL NOT
ser lido como comissão nula.

#### Scenario: Comissão ausente

- **WHEN** o percentual de comissão está ausente
- **THEN** a simulação é não avaliável
- **AND** nenhum preço-piso é reportado

#### Scenario: Comissão zerada

- **WHEN** o percentual de comissão chega como zero
- **THEN** a simulação é não avaliável
- **AND** o custo unitário implícito não é derivado com comissão nula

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
