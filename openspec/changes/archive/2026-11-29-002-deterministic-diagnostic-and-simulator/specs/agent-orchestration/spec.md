# Spec Delta

## MODIFIED Requirements

### Requirement: Consolidação aplica guardrails e Top 3

Antes de devolver a resposta, o fluxo SHALL remover recomendações bloqueadas ou não avaliáveis e SHALL limitar o resultado às três de maior impacto financeiro estimado. O especialista SHALL propor recomendações a partir do diagnóstico determinístico do catálogo consolidado por SKU filho, e o impacto de cada recomendação SHALL ser o impacto mensal estimado do diagnóstico — SHALL NOT ser um valor constante por tipo de gargalo.

#### Scenario: Especialista propõe recomendação bloqueada

- **WHEN** o especialista propõe uma recomendação bloqueada por guardrail junto de outras aprovadas
- **THEN** a recomendação bloqueada é removida da resposta
- **AND** as aprovadas permanecem elegíveis

#### Scenario: Especialista propõe mais de três candidatas

- **WHEN** o especialista propõe mais de três recomendações aprovadas
- **THEN** a resposta final contém no máximo três
- **AND** são as de maior impacto financeiro estimado

#### Scenario: Recomendação a partir do diagnóstico consolidado

- **WHEN** o especialista analisa o catálogo do seller
- **THEN** as recomendações são derivadas dos diagnósticos por SKU filho consolidado
- **AND** o impacto de cada recomendação é o impacto mensal estimado do seu diagnóstico

#### Scenario: SKU filho com múltiplos dias na janela

- **WHEN** um SKU filho aparece em vários dias da janela
- **THEN** ele contribui com no máximo uma recomendação
- **AND** o impacto não é multiplicado pelo número de dias