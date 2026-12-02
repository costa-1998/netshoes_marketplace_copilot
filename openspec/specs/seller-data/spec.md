# seller-data Specification

## Purpose
Define como o copiloto lê a performance diária por SKU filho de um seller, garantindo que todo dado entregue ao domínio seja isolado por seller, tenha granularidade declarada e não invente informação quando a origem não a fornece.

## Requirements

### Requirement: Leitura sempre isolada por seller

Toda leitura de performance SHALL exigir um identificador de seller e SHALL NOT executar sem ele. A leitura SHALL retornar apenas registros pertencentes ao seller solicitado.

#### Scenario: Leitura de seller existente

- **WHEN** a leitura é solicitada para um seller que possui registros na origem
- **THEN** a resposta contém apenas registros desse seller
- **AND** nenhum registro de outro seller é exposto

#### Scenario: Leitura sem identificador de seller

- **WHEN** a leitura é solicitada sem identificador de seller
- **THEN** a operação é rejeitada antes de qualquer acesso à fonte de dados
- **AND** nenhum registro é retornado

#### Scenario: Seller inexistente

- **WHEN** a leitura é solicitada para um seller que não possui registros
- **THEN** a resposta é uma coleção vazia
- **AND** nenhum erro é levantado

### Requirement: Janela temporal explícita

Toda leitura SHALL receber data inicial e data final explícitas. A leitura SHALL rejeitar uma janela cuja data inicial seja posterior à data final, sem acessar a fonte.

#### Scenario: Janela válida

- **WHEN** a leitura recebe data inicial anterior ou igual à data final
- **THEN** apenas registros dentro da janela inclusiva são retornados

#### Scenario: Janela invertida

- **WHEN** a leitura recebe data inicial posterior à data final
- **THEN** a operação é rejeitada
- **AND** nenhuma leitura de arquivo ou de tabela ocorre

#### Scenario: Janela sem registros

- **WHEN** a janela é válida mas não cobre nenhuma data com dados
- **THEN** a resposta é uma coleção vazia

### Requirement: Granularidade declarada por registro

Todo registro SHALL declarar sua granularidade como `sku_filho` ou `sku_pai`. Um registro de granularidade `sku_filho` SHALL conter o identificador do SKU filho; a ausência desse identificador SHALL ser rejeitada na construção do registro.

#### Scenario: Registro de SKU filho completo

- **WHEN** um registro declara granularidade `sku_filho` e traz o identificador do SKU filho
- **THEN** o registro é aceito
- **AND** a granularidade fica disponível para as regras que a exigem

#### Scenario: Registro de SKU filho sem identificador

- **WHEN** um registro declara granularidade `sku_filho` sem identificador de SKU filho
- **THEN** a construção do registro é rejeitada

#### Scenario: Registro de SKU pai

- **WHEN** a origem entrega dados apenas no nível de SKU pai
- **THEN** o registro é aceito com granularidade `sku_pai`
- **AND** o identificador de SKU filho permanece ausente

### Requirement: Normalização de ausência e ruído numérico

A camada de leitura SHALL normalizar valores antes de expor o registro: texto
vazio SHALL virar ausência, e resíduo de ponto flutuante próximo de zero SHALL
ser tratado como zero. A conversão de zero em ausência SHALL ser decidida por
coluna, nunca por tipo.

Nas colunas em que zero não é medição válida — preço, prazo e cobertura —, o
valor zero SHALL ser convertido em ausência, nas três origens. Nas colunas de
fluxo diário (receita, margem, unidades) e de contagem (estoque, etapas do
funil, cancelamentos), o zero SHALL ser preservado: ali zero é informação.

#### Scenario: Texto vazio

- **WHEN** uma coluna textual chega vazia
- **THEN** o campo correspondente é exposto como ausente
- **AND** não é exposto como string vazia

#### Scenario: Resíduo de ponto flutuante

- **WHEN** uma coluna numérica chega com valor cujo módulo é menor que `1e-9`
- **THEN** o valor é exposto como zero exato

#### Scenario: Zero com significado de ausência

- **WHEN** uma coluna cuja semântica de zero é "não medido" chega com valor zero
- **THEN** o campo correspondente é exposto como ausente

#### Scenario: Zero com significado de valor

- **WHEN** uma coluna monetária cuja semântica de zero é "dia sem venda" chega com valor zero
- **THEN** o valor zero é preservado

#### Scenario: Preço zerado na origem

- **WHEN** uma coluna de preço praticado ou de preço vencedor chega com valor zero
- **THEN** o campo correspondente é exposto como ausente
- **AND** nenhum gargalo de preço é derivado do zero

#### Scenario: Prazo ou cobertura zerados na origem

- **WHEN** uma coluna de prazo médio, prazo vencedor ou cobertura chega com valor zero
- **THEN** o campo correspondente é exposto como ausente
- **AND** nenhuma ruptura nem gargalo logístico é derivado do zero

#### Scenario: Contagem zerada na origem

- **WHEN** uma coluna de estoque, cancelamento ou etapa do funil chega com valor zero
- **THEN** o campo correspondente é exposto como zero
- **AND** o zero é tratado como medição pela análise

#### Scenario: Desvio zerado na origem

- **WHEN** uma coluna de desvio de preço ou de prazo chega com valor zero
- **THEN** o campo correspondente é exposto como zero
- **AND** o zero é lido como igualdade com a referência

### Requirement: Campos sem origem permanecem ausentes

Quando a origem não fornece uma coluna necessária a uma regra de negócio, o campo correspondente SHALL ser exposto como ausente. O sistema SHALL NOT derivar esse campo de outra coluna sem uma derivação declarada.

#### Scenario: Campo sem origem declarada

- **WHEN** o modelo exige um campo que não existe na origem e não possui derivação declarada
- **THEN** o campo é exposto como ausente
- **AND** nenhum valor é inventado a partir de outra coluna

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

### Requirement: Guarda contra contaminação entre sellers

Se a fonte devolver um registro cujo identificador de seller difere do solicitado, a leitura SHALL descartar esse registro e SHALL registrar a inconsistência. O registro contaminado SHALL NOT chegar ao domínio.

#### Scenario: Registro de outro seller na resposta

- **WHEN** a fonte devolve um registro cujo identificador de seller difere do solicitado
- **THEN** o registro é descartado
- **AND** a inconsistência é registrada
- **AND** os demais registros válidos são retornados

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

A equivalência SHALL ser exigida entre implementações que servem a **mesma**
base. Implementações que servem bases distintas — populações, janelas ou
snapshots diferentes — SHALL NOT ser comparadas campo a campo como se
equivalentes; para elas, a verificação SHALL afirmar as invariantes de leitura
do dado real.

#### Scenario: Mesma base, origens diferentes

- **WHEN** as duas implementações leem o mesmo seller e a mesma janela, com dados equivalentes na origem
- **THEN** os registros retornados são iguais campo a campo
- **AND** o diagnóstico consolidado produz os mesmos valores

#### Scenario: Bases distintas

- **WHEN** as duas implementações servem bases com populações ou janelas diferentes
- **THEN** a verificação não as compara campo a campo
- **AND** afirma as invariantes de leitura sobre a origem real

#### Scenario: Origem remota indisponível no teste

- **WHEN** a verificação de equivalência não pode acessar a origem remota
- **THEN** a verificação é pulada explicitamente
- **AND** a ausência de credencial não é reportada como falha do código

### Requirement: Nome fantasia do seller com fallback

O cadastro do seller SHALL expor o nome fantasia da loja como campo opcional.

O nome de exibição SHALL ser um nome de marca da loja. Um valor de nome fantasia
que seja razão social SHALL NOT ser usado na exibição, e um valor que contenha
documento fiscal SHALL NOT ser exibido em nenhuma hipótese.

A exibição SHALL preferir o nome fantasia quando ele for nome de marca, e SHALL
recair no nome do seller caso contrário. Nenhum documento fiscal SHALL compor o
nome de exibição, inclusive quando vier do nome do seller. O sistema SHALL NOT
inventar nome fantasia a partir de outra coluna nem usar o identificador do
seller como nome de exibição.

A ausência da coluna na origem SHALL NOT impedir a leitura do cadastro.

#### Scenario: Origem com nome fantasia

- **WHEN** a origem fornece nome fantasia que é nome de marca
- **THEN** o cadastro o expõe
- **AND** a exibição o usa

#### Scenario: Nome fantasia é razão social

- **WHEN** o nome fantasia contém marcador societário ou denominação de atividade
- **THEN** a exibição recai no nome do seller
- **AND** a razão social não é exibida

#### Scenario: Nome fantasia contém documento fiscal

- **WHEN** o nome fantasia contém sequência numérica de documento fiscal
- **THEN** a exibição recai no nome do seller
- **AND** o documento não é exibido

#### Scenario: Nome do seller contém documento fiscal

- **WHEN** o nome do seller contém sequência numérica de documento fiscal
- **THEN** a exibição usa um tratamento neutro
- **AND** o documento não é exibido

#### Scenario: Nome em caixa alta

- **WHEN** o nome escolhido para exibição está todo em caixa alta
- **THEN** a exibição o apresenta em caixa amigável
- **AND** siglas e tokens com dígito são preservados

#### Scenario: Origem sem nome fantasia

- **WHEN** a origem não fornece o nome fantasia
- **THEN** o campo é exposto como ausente
- **AND** a exibição usa o nome do seller
- **AND** a leitura do cadastro não falha

#### Scenario: Origem sem nome fantasia nem nome do seller

- **WHEN** a origem não fornece nome fantasia nem nome do seller
- **THEN** a exibição usa um tratamento neutro
- **AND** o identificador do seller não é usado como nome

### Requirement: Equivalência de zero como ausência entre origens

A conversão de zero em ausência para as colunas de preço, prazo e cobertura
SHALL ser a mesma nas origens `fixture`, `bigquery` e `view`: uma mesma linha
lógica com preço zerado SHALL produzir o mesmo campo ausente nas três.

A regra SHALL alcançar também os campos derivados de outra coluna, como o preço
vencedor derivado da view.

#### Scenario: Mesma linha em origens diferentes

- **WHEN** a mesma linha lógica é convertida pela origem de fixture e pela origem de view
- **THEN** os campos de preço, prazo e cobertura com valor zero resultam ausentes nas duas
- **AND** os campos de contagem com valor zero resultam zero nas duas

#### Scenario: Coluna derivada

- **WHEN** um campo é derivado de outra coluna, como o preço vencedor na view
- **THEN** a regra de zero como ausência se aplica também ao valor derivado
- **AND** o zero não é propagado como preço de referência

### Requirement: Unidade de percentual normalizada na leitura

Toda coluna de origem cuja semântica é percentual SHALL ser convertida para
fração (0–1) na camada de leitura, antes de virar campo do domínio. A escala
SHALL ser declarada por coluna no mapeamento, e SHALL NOT ser inferida do valor
lido.

A conversão SHALL valer para percentual de comissão, rentabilidade, taxa de
conversão e taxa de vitória de Buy Box, tanto nos registros de performance
quanto no cadastro do seller.

O domínio SHALL receber sempre a mesma unidade, qualquer que seja a origem.
Nenhum consumidor de percentual SHALL precisar saber de qual tabela o dado veio.

#### Scenario: Origem em pontos percentuais

- **WHEN** a origem entrega um percentual em pontos, como `23.77` para 23,77%
- **THEN** o campo do domínio recebe a fração `0.2377`
- **AND** o valor não é lido como 2377%

#### Scenario: Origem já em fração

- **WHEN** a origem entrega o percentual já em fração, como `0.2377`
- **THEN** o campo do domínio recebe `0.2377` sem nova divisão
- **AND** a escala da coluna é a declarada, não a adivinhada pelo valor

#### Scenario: Percentual exatamente cem por cento

- **WHEN** a origem entrega `100` em uma coluna percentual
- **THEN** o campo do domínio recebe `1.0`
- **AND** nenhuma heurística converte esse valor por ser igual à unidade

#### Scenario: Percentual ausente continua ausente

- **WHEN** a coluna percentual chega nula
- **THEN** o campo correspondente é exposto como ausente
- **AND** não é exposto como zero

### Requirement: Piso de rentabilidade operante sobre a origem real

A simulação de redução de preço SHALL continuar reprovando redução que leve a
rentabilidade projetada ao piso ou abaixo dele, qualquer que seja a origem dos
dados.

Quando a origem entrega percentual em unidade diferente da esperada pelo
domínio, a leitura SHALL normalizá-la antes da simulação, de modo que o custo
unitário implícito e o preço-piso permaneçam calculáveis.

#### Scenario: Redução que destrói margem

- **WHEN** a redução ao preço vencedor projeta rentabilidade no piso ou abaixo dele
- **THEN** a simulação é reprovada
- **AND** nenhuma recomendação de redução de preço é emitida

#### Scenario: Unidade da origem não desliga o guardrail

- **WHEN** a origem real entrega o percentual de comissão em pontos
- **THEN** a comissão é normalizada antes da simulação
- **AND** o preço-piso é positivo e finito, não zero
