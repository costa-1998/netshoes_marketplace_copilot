# Spec Delta

## MODIFIED Requirements

### Requirement: Auditoria numérica preservada no contato proativo

Todo número citado na mensagem proativa e no aprofundamento SHALL existir no
conjunto auditado do plano armazenado. A redação SHALL NOT introduzir termo de
arquitetura interna, métrica interna da plataforma nem menção a estoque próprio
da Netshoes.

Uma redação reprovada SHALL NOT chegar ao seller nem temporariamente: ela é
substituída, dentro do evento do modelo, pelo texto determinístico.

#### Scenario: Número fora do auditado

- **WHEN** a redação proativa cita um valor que não existe no plano armazenado
- **THEN** a redação é descartada
- **AND** a mensagem enviada é o texto determinístico

#### Scenario: Termo interno na redação

- **WHEN** a redação proativa expõe termo de arquitetura interna
- **THEN** a redação é descartada
- **AND** a mensagem enviada é o texto determinístico

#### Scenario: Fallback mantém o tom e o gancho

- **WHEN** a redação é descartada por qualquer motivo
- **THEN** o texto determinístico é enviado
- **AND** ele termina com o gancho de escolha

#### Scenario: Métrica interna na abertura proativa

- **WHEN** a redação proativa cita rentabilidade, margem, comissão, conversão ou volume absoluto de navegação
- **THEN** a redação é descartada
- **AND** a mensagem enviada é o texto determinístico

#### Scenario: Menção a estoque próprio na abertura proativa

- **WHEN** a redação proativa menciona estoque 1P ou disputa de Buy Box contra a própria Netshoes
- **THEN** a redação é descartada
- **AND** a mensagem enviada é o texto determinístico

## ADDED Requirements

### Requirement: Estratégia do gargalo sem métrica interna

A estratégia pré-computada de cada gargalo do plano SHALL ser expressa com
dados transparentes ao seller — impacto mensal, cobertura, delta percentual
frente ao vencedor e participação na receita — e SHALL NOT conter rentabilidade,
margem, comissão, taxa de conversão, contagem absoluta de sessões ou menção a
estoque próprio.

A estratégia SHALL continuar sendo a fonte do aprofundamento: o turno seguinte
entrega exatamente o que foi gravado, sem recalcular.

#### Scenario: Estratégia de gargalo de preço

- **WHEN** o gargalo é de preço acima do concorrente
- **THEN** a estratégia expressa a diferença como percentual acima do preço vencedor
- **AND** não menciona rentabilidade nem comissão

#### Scenario: Estratégia de gargalo logístico

- **WHEN** o gargalo é de prazo ou frete
- **THEN** a estratégia expressa a diferença como percentual acima do prazo vencedor
- **AND** não menciona métrica interna da plataforma

#### Scenario: Plano com SKU de estoque próprio

- **WHEN** o plano inclui um SKU com estoque próprio ativo
- **THEN** nenhuma estratégia menciona o estoque próprio
- **AND** nenhuma estratégia recomenda redução de preço para esse SKU

#### Scenario: Aprofundamento sem métrica interna

- **WHEN** o seller escolhe um gargalo e recebe o aprofundamento
- **THEN** o texto usa os valores gravados no plano
- **AND** nenhuma métrica interna da plataforma aparece

### Requirement: Participação do SKU na receita no plano proativo

O plano proativo SHALL registrar, para cada gargalo apresentado, a participação
percentual do SKU na receita do seller no período, quando a receita da janela
for positiva.

A participação SHALL compor o conjunto auditado do plano, de modo que a redação
que a citar seja aceita pela validação numérica.

#### Scenario: Gargalo com participação medida

- **WHEN** o SKU do gargalo responde por 14,5% da receita do período
- **THEN** o plano registra essa participação
- **AND** a redação pode citá-la sem ser reprovada

#### Scenario: Receita da janela zerada

- **WHEN** a receita total da janela é zero
- **THEN** a participação é registrada como ausente
- **AND** nenhum percentual é derivado de divisão por zero