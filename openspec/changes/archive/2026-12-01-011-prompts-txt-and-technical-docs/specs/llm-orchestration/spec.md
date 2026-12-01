# Spec Delta

## ADDED Requirements

### Requirement: Instruções do modelo carregadas de arquivos declarados

As system instructions do modelo SHALL residir em arquivos de texto do pacote
distribuído, e SHALL ser carregadas por meio do mecanismo de recursos do
pacote — não por caminho relativo ao arquivo Python.

A carga SHALL falhar de forma explícita e nomeada quando o recurso estiver
ausente ou vazio, em vez de produzir uma instrução vazia em tempo de execução.

Cada instrução SHALL manter os placeholders dinâmicos que o chamador preenche,
e a carga SHALL validar que eles estão presentes.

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