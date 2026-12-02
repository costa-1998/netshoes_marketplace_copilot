# deployment Specification

## Purpose
Define como o copiloto é empacotado e executado em contêiner: a porta em que
escuta, o usuário com que roda, a disponibilidade do navegador headless exigido
pela renderização de card e as garantias que o processo pode assumir sobre o
ambiente em que é iniciado.

## Requirements

### Requirement: Imagem executável com renderização funcional

A imagem do serviço SHALL conter tudo o que a renderização de card exige,
inclusive o navegador headless e suas bibliotecas de sistema, de modo que a
geração de card funcione na imagem publicada sem instalação adicional em tempo
de execução.

#### Scenario: Card gerado na imagem publicada

- **WHEN** o serviço roda a partir da imagem publicada com renderização headless ativa
- **THEN** a geração de card conclui
- **AND** nenhuma dependência do navegador precisa ser instalada em tempo de execução

#### Scenario: Navegador ausente não derruba a resposta

- **WHEN** o navegador headless não pode ser iniciado
- **THEN** a resposta textual é devolvida normalmente
- **AND** a ausência do card é representada como ausência, não como erro

### Requirement: Execução sem privilégio de root

O processo do serviço SHALL rodar com usuário sem privilégio administrativo, e
SHALL NOT depender de escrita em diretório de sistema para operar.

#### Scenario: Processo sem root

- **WHEN** o contêiner é iniciado
- **THEN** o processo do serviço roda como usuário sem privilégio de root

#### Scenario: Escrita em diretório temporário

- **WHEN** a renderização precisa de diretório temporário
- **THEN** a escrita ocorre em local gravável pelo usuário sem privilégio
- **AND** a operação não falha por permissão

### Requirement: Contrato de porta e de saúde do contêiner

O serviço SHALL escutar na porta definida pela plataforma de execução, e SHALL
responder ao endpoint de saúde de modo que a plataforma possa distinguir
instância pronta de instância em inicialização.

#### Scenario: Porta fornecida pela plataforma

- **WHEN** a plataforma define a porta a ser usada
- **THEN** o serviço escuta nessa porta

#### Scenario: Instância pronta

- **WHEN** o serviço conclui a inicialização
- **THEN** o endpoint de saúde responde com sucesso
- **AND** a plataforma pode encaminhar tráfego para a instância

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

### Requirement: Artefatos de renderização declarados no pacote

Os artefatos exigidos pela renderização de card SHALL estar declarados como
parte do pacote distribuído, e não incluídos por consequência do backend de
build. A ausência de um artefato declarado SHALL ser detectável sem executar a
aplicação.

#### Scenario: Artefato presente no pacote construído

- **WHEN** o pacote distribuído é construído
- **THEN** o artefato de template do card está presente dentro dele
- **AND** a presença é verificável sem iniciar a aplicação

#### Scenario: Troca do backend de build

- **WHEN** o backend de build do pacote é trocado
- **THEN** o artefato de template continua presente
- **AND** a garantia vem da declaração, não do comportamento do backend

### Requirement: Provisionamento idempotente do ambiente

O sistema SHALL oferecer um meio de provisionar o ambiente de execução que
habilite as APIs necessárias, crie os recursos de armazenamento e a identidade
de serviço com seus papéis mínimos, e que possa ser executado repetidamente sem
efeito colateral nem falha quando os recursos já existem.

#### Scenario: Primeira execução em ambiente vazio

- **WHEN** o provisionamento roda num projeto sem os recursos
- **THEN** as APIs necessárias são habilitadas
- **AND** os recursos de armazenamento e a identidade de serviço são criados com os papéis mínimos

#### Scenario: Reexecução em ambiente já provisionado

- **WHEN** o provisionamento roda novamente num projeto já provisionado
- **THEN** a execução conclui com sucesso
- **AND** nenhum recurso existente é recriado nem duplicado
- **AND** nenhuma configuração existente é removida

#### Scenario: Concessão de papéis ao operador

- **WHEN** o provisionamento é invocado indicando o operador de deploy
- **THEN** o operador recebe os papéis necessários para executar o deploy
- **AND** nenhum papel além dos de deploy é concedido ao operador

#### Scenario: Ambiente sem permissão de provisionamento

- **WHEN** o provisionamento é executado por uma identidade sem permissão para criar os recursos
- **THEN** a execução falha com mensagem que identifica a permissão faltante
- **AND** nenhum recurso é deixado em estado parcial silencioso

### Requirement: Pré-condição verificada antes do deploy

O deploy SHALL verificar, antes de iniciar a construção da imagem, que a
identidade de serviço exigida existe, e SHALL falhar com orientação explícita
quando ela não existe, em vez de falhar no meio da construção.

#### Scenario: Identidade de serviço ausente

- **WHEN** o deploy é solicitado num ambiente onde a identidade de serviço não existe
- **THEN** a execução falha antes de iniciar a construção
- **AND** a mensagem orienta o provisionamento do ambiente

#### Scenario: Identidade de serviço presente

- **WHEN** o deploy é solicitado num ambiente provisionado
- **THEN** a verificação conclui
- **AND** a construção da imagem prossegue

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

### Requirement: Dependências de orquestração declaradas

O pacote SHALL declarar o framework oficial de orquestração de agentes do Google
como dependência, e SHALL NOT declarar frameworks de orquestração que tenham sido
substituídos.

A ausência de um framework de orquestração substituído SHALL ser verificável sem
executar a aplicação.

#### Scenario: Framework oficial declarado

- **WHEN** as dependências do projeto são inspecionadas
- **THEN** o framework oficial de orquestração está declarado
- **AND** o framework substituído não está declarado

#### Scenario: Import de framework removido

- **WHEN** o código de aplicação é inspecionado
- **THEN** nenhum módulo importa o framework de orquestração substituído
- **AND** a suíte de testes passa sem ele instalado

#### Scenario: Imagem constrói com as dependências novas

- **WHEN** a imagem é construída a partir do pacote
- **THEN** a instalação conclui
- **AND** a aplicação inicia e responde ao endpoint de saúde
