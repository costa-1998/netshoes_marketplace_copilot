# Proposal: Inteligência Comercial Consultiva do KAM

## Why

Depois da 009 o agente responde a pergunta certa, mas ainda responde como
**leitor de tabelas**: devolve o número e para. "Seu principal produto é a
Caneca Térmica Inox Palmeiras 1200ml, com GMV de R$ 16.218,00" é correto e
inútil — não diz que restam 2 unidades em estoque nem que isso coloca o
carro-chefe em risco.

Um KAM sênior não entrega dado, entrega decisão. A diferença está em três
coisas que o agente não faz hoje:

1. **Não interpreta.** Não há persona nem diretriz de julgamento comercial; o
   texto é descritivo.
2. **Não tem ficha técnica.** `SkuNoContexto` expõe nome, GMV, preço, estoque,
   margem e 1P — falta `categoria_curva`, `margem` bruta, `rentabilidade` e o
   gargalo/impacto daquele SKU. Sem esses campos o modelo não monta um raio-X
   e não prioriza por impacto.
3. **Não tem barreira contra vazamento.** Nada impede o modelo de citar
   `BigQuery`, `prompt` ou `fallback` ao seller. Instrução de prompt não é
   verificável — é preciso um filtro, como já existe para números.

## What Changes

1. **Persona de KAM Sênior e Regra Antivaguidão** na instrução de redação:
   gentil, direto, acionável; proibido "poderia analisar", "talvez",
   "recomenda-se avaliar" quando há dado que sustenta comando.
2. **Lentes Comerciais aplicadas em silêncio** (ruptura em Curva A, proteção
   de margem e 1P, destravamento de conversão/frete, giro alto) — usadas para
   decidir o que dizer, jamais citadas pelo nome.
3. **Ficha Técnica / Raio-X** como formato próprio: nova intenção
   `ficha_tecnica`, com card textual estruturado (nome, SKU, curva, preço,
   receita, unidades, estoque, margem, 1P e um diagnóstico direto).
4. **Contexto completo do SKU:** `SkuNoContexto` ganha `categoria_curva`,
   `margem`, `rentabilidade`, `gargalo_principal` e `impacto_estimado`, e o
   validador numérico passa a aceitar todos eles nas duas formas.
5. **Guardrail de Caixa Preta verificável:** filtro de termos internos na
   redação, com fallback quando o texto vaza arquitetura ou gera código.

## Capabilities

### New Capabilities

Nenhuma capability nova.

### Modified Capabilities

- `llm-orchestration`: persona consultiva, regra antivaguidão, lentes
  comerciais, formato de ficha técnica, contexto completo do SKU, validação
  numérica ampliada e filtro de vazamento técnico.
- `agent-orchestration`: nova intenção `ficha_tecnica`, com resolução do
  referente pelo turno anterior.

## Impact

- **Arquivos alterados:** `ports/llm_port.py`, `agents/router.py`,
  `agents/graph.py`, `adapters/vertex_ai_adapter.py`,
  `adapters/llm_validation.py`.
- **Sem mudança de contrato HTTP:** `/chat` mantém os campos.
- **Sem dependência nova.**
- **Risco:** ampliar o contexto e a liberdade de redação aumenta a superfície
  de erro; mitigado pelo conjunto auditado e pelo filtro de caixa preta, que
  são verificáveis e não dependem da obediência do modelo.

## Non-Goals

- Inventar métricas que a base não tem (ex.: percentual de ruptura projetado,
  elasticidade de preço). As lentes orientam a leitura do que existe.
- Gerar gráficos ou imagens além do card PNG já existente.
- Mudar o card PNG ou o simulador.
- Treinar ou ajustar modelo. Tudo é instrução e filtro determinístico.