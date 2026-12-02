# Spec Delta

## ADDED Requirements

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