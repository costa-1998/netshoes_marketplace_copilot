# Design

## Context

Ver `proposal.md` — Why. O que condiciona o desenho:

- `SkuNoContexto` (`ports/llm_port.py`) tem `sku`, `nome`, `gmv`,
  `gmv_formatado`, `unidades`, `preco`, `preco_formatado`, `estoque`,
  `margem_formatada`, `tem_1p`. Faltam `categoria_curva`, `margem` bruta,
  `rentabilidade` e o par `gargalo_principal`/`impacto_estimado`.
- `_sku_do_contexto` (`agents/graph.py:479`) monta o DTO a partir do
  `SkuFilhoConsolidado`; os diagnósticos por SKU já existem no estado
  (`estado["diagnosticos"]`), então o gargalo/impacto sai de lá sem cálculo novo.
- `_valores_auditados` já inclui estoque e unidades; falta incluir margem,
  rentabilidade e impacto por SKU para o raio-X.
- A instrução de redação é `_INSTRUCAO_REDIGIR` (`adapters/vertex_ai_adapter.py`),
  hoje sem persona nem restrição de vocabulário.
- O roteador (`agents/router.py`) tem `catalogo_sku`, `conversa` e as intenções
  analíticas; não distingue "ficha técnica" de "nome/estoque".

## Goals / Non-Goals

**Goals**

- Resposta que interpreta e recomenda, não só descreve.
- Ficha técnica estruturada, montada de dado auditado.
- Garantia verificável de que termos internos não chegam ao seller.

**Non-Goals**

- Ver proposal — Non-Goals.

## Decisions

### D1 — Persona e antivaguidão na instrução, com exemplo de saída

**Decisão.** A instrução de redação define a persona (KAM Sênior Netshoes:
gentil, pragmático, direto) e proíbe explicitamente as construções passivas,
listando-as. Cada regra vem acompanhada de um par "ruim → bom" com números do
próprio contexto.

**Racional.** Instrução negativa sozinha ("não seja vago") não dá ao modelo o
alvo. O par "ruim → bom" ancora o estilo e reduz a variância. Mantemos
`temperature=0.0`, então o exemplo funciona como template de forma, não de
conteúdo.

### D2 — Lentes comerciais como critério de seleção, nunca como vocabulário

**Decisão.** As quatro lentes entram na instrução como *critérios de leitura*,
com a regra explícita: "jamais cite o nome das lentes; elas decidem o que você
diz, não como você rotula".

**Racional.** O valor está no julgamento, não no jargão. Rotular "Prevenção de
Ruptura em Curva A" no WhatsApp soa a relatório e vaza arquitetura. A lente
escolhe o fato relevante (estoque baixo num item de alta receita); a frase
resultante é comercial ("restam 2 unidades do seu carro-chefe").

**Custo da Inação.** Onde houver impacto auditado, a instrução pede que ele
seja dito como risco de não agir — usando o valor do contexto, não estimativa.

### D3 — `ficha_tecnica` como intenção própria

**Decisão.** Nova intenção `ficha_tecnica`, disparada por "ficha técnica",
"raio-x", "detalhes dele/desse produto", "me dá os dados". É um subtipo de
consulta de catálogo, mas com formato de saída distinto.

**Racional.** "qual o nome do SKU X" e "faz uma ficha técnica do SKU X" querem
coisas diferentes do mesmo dado. Uma intenção própria permite instruir o
formato sem condicional no prompt, e mantém o roteamento determinístico.

**Resolução do referente.** "desse produto" só tem sentido com o turno anterior.
A seleção de SKUs já considera os turnos (009); aqui o mesmo referente define
qual SKU vira a ficha — o primeiro SKU citado nos turnos recentes, ou o de
maior receita quando não há referência.

**Ordem no roteador.** `ficha_tecnica` vem antes de `catalogo_sku`: "ficha
técnica desse produto" casa as duas, e a específica deve vencer.

### D4 — Contexto completo do SKU, com valor bruto e formatado

**Decisão.** `SkuNoContexto` ganha `categoria_curva`, `margem`, `margem_valor`,
`rentabilidade`, `rentabilidade_formatada`, `gargalo_principal` e
`impacto_estimado` (com `impacto_formatado`). Cada número entra no conjunto
auditado nas duas formas.

**Racional.** É a mesma regra da 005/009 estendida: o modelo cita o que vê, e
o validador aceita exatamente o que o contexto exibe. O gargalo e o impacto vêm
de `estado["diagnosticos"]`, já calculados — não há recomputação.

### D5 — Filtro de caixa preta determinístico, não instrução

**Decisão.** `validar_sem_vazamento(texto)` em `llm_validation.py` reprova a
redação que contenha termos internos (`bigquery`, `sql`, `json`, `pipeline`,
`prompt`, `lente`, `comercial_`, `especialista`, `fallback`, `validador`,
`langgraph`, `api`, blocos de código). Redação reprovada cai no fallback da
intenção, como já acontece com número inventado.

**Racional.** Instrução de prompt não é verificável; comparação de termos é. É
o mesmo argumento que sustenta a fronteira numérica. O filtro é conservador de
propósito: prefere descartar uma redação boa a deixar vazar arquitetura.

**Ponto de atenção.** "API" e "pipeline" podem aparecer em contexto comercial
legítimo raramente; a lista usa correspondência por palavra inteira para não
pegar substrings ("capital" não casa "api").

### D6 — Fallback de ficha técnica com o mesmo conteúdo auditado

**Decisão.** Sem LLM ou com redação reprovada, `ficha_tecnica` recebe um texto
determinístico no mesmo formato estruturado, montado do `SkuNoContexto`.

**Racional.** O formato é o produto; o fallback não pode degradar para "Top
recomendações". Mantém a promessa de resposta por intenção da 009.

## Risks / Trade-offs

- **Filtro de caixa preta com falso positivo.** Uma palavra como "validador"
  num contexto legítimo derrubaria a redação. Aceito: o fallback é correto e o
  custo de vazar arquitetura é maior.
- **Instrução mais longa.** Prompt maior, mais tokens por chamada. Aceito: a
  qualidade consultiva é o objetivo da change.
- **Ficha de SKU fora do topo.** Se o referente não estiver no contexto, a
  resposta deve pedir o SKU, não inventar. Entra como cenário no spec.

## Migration Plan

Aditiva no contrato HTTP. Deploy é o `deploy/deploy.sh` de sempre.

## Open Questions

Nenhuma que bloqueie.