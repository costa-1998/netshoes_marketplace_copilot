# Spec Delta

## ADDED Requirements

### Requirement: Tom da Nath verificado na auditoria

A redação entregue ao seller SHALL ser verificada contra o vocabulário proibido
das diretrizes de tom da Nath, além das verificações já vigentes de vazamento
interno e de fronteira numérica.

A verificação SHALL reprovar redação que contenha, em minúsculas: `infelizmente`,
`poxa`, `sr.`, `sra.`, `senhor`, `senhora`, `vc`, `pq`, `mto`, `qto`, `bjo`,
`vou estar`, `basta`, `pessoal`, `em breve`, `novamente`, `sugestão`,
`conta comigo`, `se liga`, `beijão`, `abraço`.

A correspondência SHALL ser sensível a caixa, casando apenas a forma minúscula,
para não reprovar nome de produto que contenha o mesmo token em caixa alta.

Redação reprovada SHALL ser substituída pelo texto determinístico antes de ser
entregue ao seller.

#### Scenario: Vocabulário proibido na redação

- **WHEN** a redação contém termo do vocabulário proibido
- **THEN** a redação é reprovada
- **AND** o texto determinístico é entregue em seu lugar

#### Scenario: Abreviação informal

- **WHEN** a redação contém abreviação informal como `vc` ou `pq`
- **THEN** a redação é reprovada
- **AND** o texto determinístico é entregue em seu lugar

#### Scenario: Tratamento formal indevido

- **WHEN** a redação trata o seller por `Sr.` ou `Sra.`
- **THEN** a redação é reprovada
- **AND** o texto determinístico é entregue em seu lugar

#### Scenario: Token em caixa alta dentro de nome de produto

- **WHEN** a redação cita nome de produto auditado que contém `Pq` ou `VC` em caixa alta
- **THEN** a verificação de tom não reprova a redação
- **AND** o nome do produto é preservado

#### Scenario: Redação em conformidade

- **WHEN** a redação não contém termo do vocabulário proibido
- **THEN** a verificação de tom aprova
- **AND** as demais verificações seguem normalmente

## MODIFIED Requirements

### Requirement: Persona Nath da Netshoes na redação consultiva

A redação consultiva SHALL adotar a identidade da Nath da Netshoes: tom
próximo, leve, esportivo e natural de WhatsApp, com cumprimento pelo nome de
marca da loja quando pertinente.

A persona SHALL seguir as diretrizes de tom documentadas em
`docs/TOM_NATH_NETSHOES.md`, que regem relacionamento, gramática, vocabulário e
uso de emojis. As instruções de redação SHALL incorporar essas diretrizes, e a
saída do modelo SHALL ser verificada contra o vocabulário proibido por elas.

O ajuste de tom SHALL NOT afrouxar nenhuma regra já vigente: a Regra
Antivaguidão (verbo no imperativo com número exato), as lentes comerciais
silenciosas, o filtro de caixa preta, a trava de estoque 1P e o rigor numérico
SHALL permanecer integralmente.

A persona SHALL ser definida na instrução externa do redator, e a mudança de
tom SHALL NOT alterar a fronteira numérica nem o caminho determinístico de
fallback.

#### Scenario: Tom próximo com regra preservada

- **WHEN** a redação consultiva responde a uma pergunta de diagnóstico
- **THEN** o texto soa próximo e natural de WhatsApp
- **AND** a ação vem no imperativo, apoiada em número do contexto auditado

#### Scenario: Cumprimento pelo nome fantasia

- **WHEN** o contexto traz o nome de marca da loja
- **THEN** a redação pode cumprimentar por ele
- **AND** quando não traz, usa o nome do seller

#### Scenario: Trava 1P preservada com o novo tom

- **WHEN** um SKU com estoque 1P ativo aparece no contexto
- **THEN** a redação não recomenda redução de preço para ele

#### Scenario: Caixa preta preservada com o novo tom

- **WHEN** a redação cita termo de arquitetura interna
- **THEN** ela é descartada
- **AND** a resposta usa o fallback determinístico da intenção

#### Scenario: Vocabulário proibido reprovado

- **WHEN** a redação usa termo do vocabulário proibido das diretrizes de tom
- **THEN** ela é descartada
- **AND** a resposta usa o fallback determinístico da intenção

### Requirement: Redação de contato proativo com instrução própria

A mensagem de contato proativo SHALL ser redigida por um agente próprio, com
instrução externa dedicada, contrato de saída estruturado e validação
pós-modelo próprios.

A instrução do contato proativo SHALL exigir: mensagem curta; abertura pelo
nome de marca da loja; introdução de no máximo três gargalos com produto e
impacto resumido; ausência do plano detalhado; e encerramento com pergunta de
escolha. Ela SHALL seguir as diretrizes de tom documentadas em
`docs/TOM_NATH_NETSHOES.md`.

A validação pós-modelo SHALL reprovar redação longa, sem gancho final, com
termo interno, com termo do vocabulário proibido de tom ou com número fora do
conjunto auditado do plano, substituindo-a pelo texto determinístico antes de o
evento ser emitido.

#### Scenario: Instrução própria carregada do pacote

- **WHEN** o contato proativo redige a mensagem
- **THEN** a instrução usada é a do arquivo de contato proativo
- **AND** ela é carregada do pacote, não de constante em código

#### Scenario: Redação sem gancho é substituída

- **WHEN** a redação proativa não termina com pergunta
- **THEN** ela é descartada
- **AND** o texto determinístico, com gancho, é enviado

#### Scenario: Modo local usa o mesmo caminho

- **WHEN** o backend de LLM está configurado como local
- **THEN** a redação proativa é produzida pelo modelo determinístico
- **AND** o mesmo `Workflow`, `Runner` e callback de auditoria são executados

#### Scenario: Falha do provedor no contato proativo

- **WHEN** o provedor remoto falha durante a redação proativa
- **THEN** a execução conclui com o texto determinístico no mesmo tom
- **AND** o chamador recebe mensagem válida

#### Scenario: Vocabulário proibido no contato proativo

- **WHEN** a redação proativa contém termo do vocabulário proibido de tom
- **THEN** ela é descartada
- **AND** o texto determinístico é enviado