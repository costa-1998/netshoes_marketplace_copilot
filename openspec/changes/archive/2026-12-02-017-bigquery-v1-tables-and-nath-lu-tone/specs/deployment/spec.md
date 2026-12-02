# Spec Delta

## MODIFIED Requirements

### Requirement: Configuração sensível fora da imagem

Credenciais e identificadores de projeto SHALL NOT estar embutidos na imagem, e
SHALL ser fornecidos pelo ambiente de execução. A ausência de uma credencial
SHALL degradar a dependência correspondente no health check, e SHALL NOT
impedir a inicialização do serviço.

Os nomes de dataset e de tabela da origem analítica SHALL ser configuráveis pelo
ambiente, e a configuração padrão do serviço SHALL apontar para as tabelas
oficiais em uso. A configuração de deploy, o arquivo de exemplo de variáveis e
o código SHALL declarar o mesmo par dataset/tabela, de modo que a divergência
seja detectável por leitura.

#### Scenario: Credencial fornecida pelo ambiente

- **WHEN** o serviço é iniciado com a credencial vinda do ambiente de execução
- **THEN** a dependência correspondente opera
- **AND** nenhum valor de credencial está na imagem

#### Scenario: Credencial ausente

- **WHEN** o serviço é iniciado sem a credencial exigida por uma dependência selecionada
- **THEN** o health check nomeia a dependência indisponível
- **AND** o serviço permanece no ar

#### Scenario: Tabelas de origem declaradas de forma consistente

- **WHEN** a configuração padrão, o exemplo de variáveis e o manifesto de deploy são lidos
- **THEN** os três declaram o mesmo dataset e as mesmas tabelas
- **AND** os nomes correspondem às tabelas oficiais em uso