# Spec Delta

## ADDED Requirements

### Requirement: Persona Nath da Netshoes na redação consultiva

A redação consultiva SHALL adotar a identidade da Nath da Netshoes: tom
próximo, leve, esportivo e natural de WhatsApp, com cumprimento pelo nome
fantasia da loja quando pertinente.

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

- **WHEN** o contexto traz o nome fantasia da loja
- **THEN** a redação pode cumprimentar por ele
- **AND** quando não traz, usa o nome do seller

#### Scenario: Trava 1P preservada com o novo tom

- **WHEN** um SKU com estoque 1P ativo aparece no contexto
- **THEN** a redação não recomenda redução de preço para ele

#### Scenario: Caixa preta preservada com o novo tom

- **WHEN** a redação cita termo de arquitetura interna
- **THEN** ela é descartada
- **AND** a resposta usa o fallback determinístico da intenção

### Requirement: Redação de contato proativo com instrução própria

A mensagem de contato proativo SHALL ser redigida por um agente próprio, com
instrução externa dedicada, contrato de saída estruturado e validação
pós-modelo próprios.

A instrução do contato proativo SHALL exigir: mensagem curta; abertura pelo
nome fantasia; introdução de no máximo três gargalos com produto e impacto
resumido; ausência do plano detalhado; e encerramento com pergunta de escolha.

A validação pós-modelo SHALL reprovar redação longa, sem gancho final, com
termo interno ou com número fora do conjunto auditado do plano, substituindo-a
pelo texto determinístico antes de o evento ser emitido.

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