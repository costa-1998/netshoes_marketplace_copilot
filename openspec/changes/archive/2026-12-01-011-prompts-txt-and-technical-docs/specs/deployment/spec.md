# Spec Delta

## ADDED Requirements

### Requirement: Documentação técnica do estado atual

O projeto SHALL manter um documento técnico que descreva o estado atual do
sistema, com fidelidade aos nomes reais de classes, portas, adaptadores, rotas
e variáveis de ambiente.

O documento SHALL cobrir: princípios arquiteturais, fluxo end-to-end, catálogo
de portas e adaptadores com seus modos de execução, modelo de dados e regras de
negócio determinísticas, engenharia de prompts e guardrails, contratos da API,
e configuração, testes e implantação.

O documento SHALL indicar a localização dos arquivos de instrução do modelo.

#### Scenario: Documento descreve o estado real

- **WHEN** alguém consulta o documento técnico
- **THEN** os nomes de portas, adaptadores, rotas e variáveis correspondem ao código
- **AND** a localização dos arquivos de instrução está indicada

#### Scenario: Índice de leitura

- **WHEN** alguém abre o README do projeto
- **THEN** encontra referência ao documento técnico e aos arquivos de instrução