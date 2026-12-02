# Spec Delta

## ADDED Requirements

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

## MODIFIED Requirements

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