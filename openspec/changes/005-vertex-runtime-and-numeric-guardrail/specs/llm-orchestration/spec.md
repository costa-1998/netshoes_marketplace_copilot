# Spec Delta

## ADDED Requirements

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