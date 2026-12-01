# Tasks

## 1. Contexto completo do SKU (design D4)

- [x] 1.1 Estender `SkuNoContexto` com `categoria_curva`, `margem`, `margem_formatada`, `rentabilidade`, `rentabilidade_formatada`, `gargalo_principal` e `impacto_estimado`/`impacto_formatado`, sem remover campos existentes; adicionar `sku_foco` a `ContextoRedacao` para a ficha não depender da ordem da lista.
- [x] 1.2 Preencher os novos campos em `_sku_do_contexto`, buscando gargalo e impacto no `estado["diagnosticos"]` (já calculados), sem recomputar nada.
- [x] 1.3 Incluir margem, rentabilidade e impacto por SKU em `_valores_auditados`, nas formas bruta e formatada.

## 2. Intenção de ficha técnica (design D3)

- [x] 2.1 Adicionar `ficha_tecnica` ao roteador, antes de `catalogo_sku`, com gatilhos "ficha técnica", "raio-x", "raio x", "detalhes dele/desse", "me dá os dados".
- [x] 2.2 Atualizar `FERRAMENTA_POR_INTENCAO` e a lista de intenções do contrato no adapter.
- [x] 2.3 Implementar a resolução do SKU da ficha: primeiro SKU citado nos turnos recentes; senão, o de maior receita do contexto.
- [x] 2.4 Implementar `_texto_ficha` como fallback determinístico estruturado.

## 3. Persona e lentes comerciais (design D1/D2)

- [x] 3.1 Reescrever `_INSTRUCAO_REDIGIR` com a persona de KAM sênior, a regra antivaguidão (com pares ruim → bom) e o formato por intenção, incluindo ficha técnica.
- [x] 3.2 Inserir as quatro lentes comerciais como critério de seleção, com a proibição explícita de nomeá-las.
- [x] 3.3 Garantir no prompt a proibição de recomendar redução de preço em SKU com `tem_1p = true`.

## 4. Guardrail de caixa preta (design D5)

- [x] 4.1 Implementar `validar_sem_vazamento(texto)` em `llm_validation.py`, com lista de termos internos por palavra inteira e detecção de bloco de código.
- [x] 4.2 Aplicar o filtro em `_redigir`, descartando a redação e caindo no fallback da intenção.
- [x] 4.3 Cobrir com teste: termo técnico derruba a redação; texto comercial limpo passa; "capital" não casa "api".

## 5. Testes (design D1–D6)

- [x] 5.1 Testar ficha técnica de SKU citado e de SKU referenciado no turno anterior ("desse produto").
- [x] 5.2 Testar aplicação silenciosa das lentes: ruptura em Curva A com estoque baixo, bloqueio de preço em 1P, impacto de frete como custo de não agir, estoque alto sem percentual inventado.
- [x] 5.3 Testar que a resposta não contém termos internos e que pedido de regras internas é redirecionado.
- [x] 5.4 Testar validação numérica de todos os campos do SKU (estoque, unidades, preço, margem, impacto).

## 6. Fechamento

- [x] 6.1 Rodar `ruff check .`, `ruff format --check .`, `pytest` e `openspec validate --all --strict`.
- [x] 6.2 Reiniciar o servidor local com BigQuery + Vertex AI + Playwright e reproduzir `"qual meu principal produto?"` → `"pode fazer uma ficha técnica desse produto?"`; marcar os checkboxes `[x]`.