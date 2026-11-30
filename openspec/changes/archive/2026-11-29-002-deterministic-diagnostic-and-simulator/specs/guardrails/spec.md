# Spec Delta

## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: Piso de rentabilidade na simulação de preço

Toda simulação que reduza o preço praticado para o preço de referência vencedor SHALL recalcular a rentabilidade projetada considerando o percentual de comissão vigente e SHALL rejeitar a simulação quando a rentabilidade projetada não permanecer acima de 5%. A simulação SHALL ser rejeitada também quando o SKU filho tiver 1P ativo ou estiver em ruptura de Curva A, independentemente da rentabilidade projetada.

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
- **AND** o motivo nomeia a trava 1P

#### Scenario: SKU filho em ruptura de Curva A

- **WHEN** o SKU filho é de Curva A com cobertura de três dias ou menos e a simulação reduziria o preço
- **THEN** a simulação é rejeitada
- **AND** o motivo nomeia a ruptura em Curva A