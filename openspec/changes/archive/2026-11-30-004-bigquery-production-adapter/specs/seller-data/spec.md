# Spec Delta

## MODIFIED Requirements

### Requirement: Fonte de dados indisponível falha de forma explícita

Uma implementação de leitura cujo backend não está implementado SHALL falhar
levantando erro que nomeia a limitação. Ela SHALL NOT retornar coleção vazia,
para não ser confundida com "seller sem dados".

Uma implementação cujo backend **está** implementado mas cuja origem está
inacessível SHALL falhar levantando erro de domínio que identifica a origem e
a natureza da falha (autenticação, permissão, rede ou tabela ausente), sem
expor detalhe técnico interno ao cliente HTTP.

#### Scenario: Backend não implementado

- **WHEN** a leitura é solicitada a uma implementação cujo backend ainda não foi implementado
- **THEN** a operação levanta erro com mensagem não vazia que identifica a limitação
- **AND** nenhuma coleção vazia é retornada

#### Scenario: Origem inacessível

- **WHEN** a origem está selecionada e implementada, mas a leitura falha por credencial, permissão, rede ou tabela inexistente
- **THEN** a operação levanta erro de domínio com mensagem que nomeia a origem
- **AND** o detalhe técnico não chega à resposta HTTP
- **AND** a mensagem distingue falha de origem de "seller sem dados"

## ADDED Requirements

### Requirement: Identificadores de origem validados antes da consulta

O identificador de projeto, de dataset e de tabela usados para compor o nome
totalmente qualificado SHALL ser validados contra um conjunto fechado de
caracteres permitidos antes de qualquer consulta. Um identificador fora do
conjunto SHALL impedir a consulta.

Identificadores não SHALL ser recebidos do texto do usuário nem da saída de
modelo de linguagem: vêm exclusivamente da configuração.

#### Scenario: Identificador válido

- **WHEN** projeto, dataset e tabela contêm apenas letras, dígitos, hífen ou sublinhado
- **THEN** o nome qualificado é composto e a consulta prossegue

#### Scenario: Identificador inválido

- **WHEN** algum identificador contém caractere fora do conjunto permitido
- **THEN** a consulta não é executada
- **AND** a operação falha com erro que nomeia o identificador inválido

### Requirement: Valores de filtro sempre parametrizados

O identificador de seller e as datas da janela SHALL ser enviados como
parâmetros nomeados da consulta, nunca interpolados no texto SQL. A consulta
SHALL filtrar por seller e por janela de datas na própria origem.

#### Scenario: Filtro por seller

- **WHEN** a leitura é solicitada para um seller
- **THEN** a consulta contém um parâmetro de seller
- **AND** nenhum valor de seller aparece no texto SQL

#### Scenario: Filtro por janela

- **WHEN** a leitura recebe data inicial e final
- **THEN** a consulta filtra o campo de data entre os dois limites, inclusive
- **AND** as datas viajam como parâmetros, não como literal SQL

### Requirement: Equivalência entre origens de dados

Duas implementações da mesma porta que servem a mesma base de dados SHALL
produzir registros equivalentes para o mesmo seller e a mesma janela. A
equivalência SHALL ser verificável por comparação campo a campo dos registros
retornados e dos diagnósticos deles derivados.

#### Scenario: Mesma base, origens diferentes

- **WHEN** as duas implementações leem o mesmo seller e a mesma janela, com dados equivalentes na origem
- **THEN** os registros retornados são iguais campo a campo
- **AND** o diagnóstico consolidado produz os mesmos valores

#### Scenario: Origem remota indisponível no teste

- **WHEN** a verificação de equivalência não pode acessar a origem remota
- **THEN** a verificação é pulada explicitamente
- **AND** a ausência de credencial não é reportada como falha do código