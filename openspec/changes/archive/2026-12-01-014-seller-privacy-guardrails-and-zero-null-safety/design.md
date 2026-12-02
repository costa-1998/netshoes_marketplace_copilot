# Design

## Context

Ver `proposal.md` — Why. O que condiciona o desenho:

- **O motor já tem a noção de "não avaliável".** `ResultadoGuardrail` tem três
  estados, e a spec `guardrails` já exige que guardrail sem dado resulte em
  `NAO_AVALIAVEL`, nunca em aprovação. O defeito não é falta de conceito: é que
  `0.0` e `None` entram por portas diferentes e só `None` é reconhecido.
- **`schema_mapping` já sabe converter zero em ausência.** `EntradaMapeamento`
  tem `zero_e_ausencia`, hoje ligado em `vmd`, `cobertura`, `sessoes` e
  `compras_faturadas` da origem `view`. A regra existe; está incompleta.
- **`delta_preco` e `delta_prazo` são diferenças, não medições.** Na fixture
  `delta_preco` vale `0.0` em 812 das 1050 linhas — e é verdade: preço igual ao
  vencedor. Tratar diferença zero como ausência destruiria o sinal. Já
  `winner_avg_price = 0` não é preço: é campo não preenchido.
- **`classificar_gargalo` devolve `TRAVA_1P`** e o motor de diagnóstico não tem
  fórmula de impacto para esse tipo — hoje isso levanta `KeyError` (verificado).
  O vazamento textual e o defeito de robustez têm a mesma raiz.
- **O card tem três KPIs fixos** em `CardViewModel` e no template
  `recommendation_card.html` (o arquivo que o pedido chama de
  `diagnostico_card.html`; o nome real é `recommendation_card.html`).
- **O conjunto auditado é derivado do contexto.** `_valores_auditados` monta a
  lista fechada de números que a redação pode citar a partir dos mesmos
  agregados que o modelo vê. Tirar métrica do contexto tira do conjunto — e o
  modelo passa a não poder citá-la nem por acidente.

## Goals / Non-Goals

**Goals**

- Uma regra única de "medição" no domínio: `None`, zero e negativo em campo de
  medição são dado não preenchido, e o guardrail que depende deles não decide.
- Nenhuma palavra sobre 1P chega ao seller — nem por fallback, nem por prompt,
  nem por rótulo —, com a trava de preço intacta.
- Nenhuma métrica interna da plataforma (rentabilidade, margem, comissão, CVR,
  visitas/sessões absolutas) no card, no contexto do modelo ou na ficha.
- Comparações expressas em percentual: delta vs. Buy Box, variação vs. período
  anterior, participação na receita.

**Non-Goals**

- Ver `proposal.md` — Non-Goals.

## Decisions

### D1 — "Medido" é uma propriedade do campo, não do valor isolado

**Decisão.** O domínio ganha dois auxiliares em `domain/guardrails.py`:

```python
def medido(valor: float | None, *, minimo: float = 0.0) -> bool
def valor_medido(valor: float | None, *, minimo: float = 0.0) -> float | None
```

`medido(v)` é `v is not None and v > minimo`. `valor_medido(v)` devolve `v`
quando medido, senão `None`.

A classificação dos campos:

| Classe | Campos | Zero é medição? |
| --- | --- | --- |
| Preço | `preco_de`, `preco_por`, `preco_1p`, `winner_avg_price` | não |
| Duração | `prazo_medio_envio`, `winner_avg_prazo`, `cobertura` | não |
| Receita | `receita_captada`, `receita_faturada` | não |
| Diferença | `delta_preco`, `delta_prazo`, `margem` (total da janela) | **sim** (zero = igual / margem nula) |
| Taxa | `buybox_win_rate`, `taxa_conversao`, `rentabilidade` | **sim** |
| Contagem | `estoque`, `sessoes`, `cliques`, etapas do funil, `cancelamentos` | **sim** |

**Racional.** Zero é ambíguo só quando o campo é derivado (preço, duração,
razão, receita agregada): ali `0` quase sempre significa "não veio". Em
contagem e em diferença, zero é informação — "não vendeu nada", "preço igual ao
vencedor", "estoque zerado". Confundir as duas classes é o que produzia tanto o
gargalo inventado quanto o silenciamento indevido.

`estoque = 0` continua sendo ruptura de verdade: é contagem.

**Propagação.**

- `avaliar_buybox_preco_vs_logistica`: exige `preco_por` e `winner_avg_price`
  medidos; sem isso, `NAO_AVALIAVEL`. Sem `delta_prazo` medido e com
  `delta_preco <= 0`, o resultado é `NAO_AVALIAVEL` — não se afirma "gargalo
  logístico" sem medir prazo, e o `or 0.0` que transformava `None` em "sem
  desvio" sai.
- `avaliar_ruptura_curva_a`: `cobertura` não medida → `NAO_AVALIAVEL`.
- `calcular_queda_maxima_checkout`: já exige etapa anterior positiva; passa a
  exigir que a etapa de destino não seja negativa.
- `diagnosticar_cancelamento`: já exige `compras_faturadas > 0`.
- `_receita_diaria_media`, `_impacto_*`: receita não positiva → impacto
  ausente, nunca `R$ 0,00`.
- `simular_reducao_para_vencedor`: preços não medidos → `NAO_AVALIAVEL`.
- `_curva_a_sem_cobertura` (`diagnostic_engine`): cobertura não medida, e não
  apenas `None`.

### D2 — 1P deixa de ser gargalo e vira trava silenciosa

**Decisão.** `classificar_gargalo` não devolve mais `TipoGargalo.TRAVA_1P`. A
presença de 1P continua bloqueando redução de preço em `avaliar_trava_1p`,
`guardrails_da_acao` e `simular_reducao_para_vencedor` — mas o diagnóstico
segue para o gargalo real (ou `NENHUM`).

**Racional.** Três defeitos, uma correção:

1. **Robustez.** `TRAVA_1P` não tem fórmula de impacto nem severidade; chegar
   ao motor levantava `KeyError` (reproduzido). Como gargalo, ele não existe.
2. **Silêncio.** Gargalo classificado vira linha de output (`ROTULO_GARGALO`,
   plano proativo, card). Só de não ser emitido, some do texto.
3. **Semântica.** A spec já diz que "a presença de 1P é registrada como trava da
   ação de preço, não como gargalo". O código contrariava a própria spec.

**Também sai do texto:** `_nota_1p` (graph e `adk_pipeline`), o selo
`(estoque 1P ativo)` nas duas listagens de catálogo, o campo "Status 1P" da
ficha, o rótulo `"trava_1p"` do dicionário de exibição, a menção nos dois
prompts e o `tem_1p` do `SkuNoContexto` (o modelo não recebe a flag, então não
pode citá-la).

O identificador interno do guardrail (`trava_1p`) permanece para auditoria: ele
não compõe texto ao seller.

**Validador.** `validar_sem_vazamento` passa a reprovar `1P` / `1p` (token
próprio, porque o extrator de palavras descarta dígitos), "estoque próprio",
"própria Netshoes" e "canibaliz".

### D3 — Métricas internas saem do contexto, não só da instrução

**Decisão.** `SkuNoContexto` perde `margem`, `margem_formatada`,
`rentabilidade`, `rentabilidade_formatada` e `tem_1p`. `ContextoRedacao.kpis`
passa a carregar apenas `gmv`, `unidades`, `participacao_top3` e
`variacao_navegacao`. A ficha técnica perde as linhas "Rentabilidade" e
"Status 1P".

**Racional.** Instrução de prompt não é verificável; ausência de dado é.
Enquanto o número estiver no contexto, o modelo vai citá-lo — foi o que a
change 005 já provou com a conversão. O validador entra como segunda barreira,
não como a primeira.

**Validador.** Novo conjunto de termos reprovados: `rentabilidade`, `margem`,
`comissão`/`comissao`, `take rate`, `taxa de conversão`/`taxa de conversao`,
`cvr`, `conversão`/`conversao`, `visitas`, `sessões`/`sessoes`.

### D4 — Percentual é a forma de comparar

**Decisão.** Três grandezas novas, todas percentuais e todas calculadas no
domínio puro:

1. **Delta vs. Buy Box** — `(preco_por - winner_avg_price) / winner_avg_price`
   e `(prazo_medio_envio - winner_avg_prazo) / winner_avg_prazo`, expostos como
   `8,5% acima do preço vencedor` / `12,0% acima do prazo vencedor`. Derivados
   dos dois campos medidos, e não da coluna `delta_preco` — que na fixture é
   diferença em reais e na view é percentual, e por isso não serve de unidade.
2. **Variação de navegação** — soma de `sessoes` na segunda metade da janela
   contra a primeira metade, expressa como variação percentual. Sem contagem
   absoluta. Janela com metade sem sessão medida → ausente (D1).
3. **Participação na receita** — `receita_faturada` do SKU sobre a receita do
   seller na janela, e a participação agregada do Top 3.

**Racional.** O seller não precisa do número absoluto de visitas nem da margem
da plataforma para decidir: precisa saber que o preço está 8,5% acima do
vencedor, que a navegação caiu 12% e que aquele item responde por 14,5% da
receita. É a mesma decisão, sem expor a régua interna.

### D5 — Card troca os KPIs por métricas transparentes

**Decisão.** `CardViewModel` troca `conversao_formatada` e
`rentabilidade_formatada` por `unidades_formatadas` e
`participacao_top3_formatada`. O template passa a exibir **RECEITA (GMV)**,
**UNIDADES VENDIDAS** e **PARTICIPAÇÃO TOP 3**.

**Racional.** O card é a vitrine que o seller encaminha. Receita, unidades e
participação são fatos da loja dele; conversão e rentabilidade são réguas da
plataforma. A participação do Top 3 também explica por que aquelas três
recomendações foram escolhidas.

### D6 — A trava 1P continua bloqueante, e isso é testado

**Decisão.** Nenhum teste da trava é removido. `avaliar_trava_1p` e
`simular_reducao_para_vencedor` mantêm comportamento e motivos; só o texto do
motivo deixa de nomear o 1P ao seller, e o tipo de gargalo deixa de existir.
Testes novos garantem que um SKU com 1P ativo e preço acima do vencedor
**continua** sem recomendação de redução, mesmo com o silêncio textual.

**Racional.** O risco de "silenciar" é silenciar demais. A regra de negócio é
a parte que não pode mudar; o texto é a parte que muda.

## Riscos

- **Silenciar demais.** Um SKU com 1P e preço acima do vencedor passa a
  receber diagnóstico `NENHUM` (não há ação permitida). É o comportamento
  correto — nada a recomendar —, mas muda o Top 3 de sellers com muito 1P.
  Mitigação: teste dedicado; a contagem de bloqueadas segue no estado.
- **Variação de navegação com janela curta.** Duas metades de 7 dias é o
  mínimo para uma variação com sentido. Janela ímpar: a primeira metade fica
  com a data extra.
- **Duplicação de regra de zero.** `schema_mapping` e o domínio passam a
  validar a mesma coisa. É intencional: a origem protege o dado, o domínio
  protege a decisão — e um teste fixa que os dois concordam.