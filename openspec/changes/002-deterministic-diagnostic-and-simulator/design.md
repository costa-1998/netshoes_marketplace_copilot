# Design

## Context

Ver `proposal.md` — Why. Restrições concretas levantadas na inspeção do código da 001, que moldam as decisões abaixo.

**Estado dos contratos.** `PerformanceSKU` (`domain/models.py`) é um registro diário imutável (`frozen=True`, `extra="forbid"`) com granularidade declarada e ~40 campos `float | None`. `Recomendacao` já carrega `impacto_financeiro_estimado`, `gargalo` e uma tupla de `ResultadoGuardrailDetalhado`, e `bloqueada` deriva de qualquer guardrail não aprovado. `guardrails.py` expõe `classificar_gargalo`, `guardrails_da_acao`, `avaliar_todos` e `consolidar_top3` como funções puras sobre um único registro.

**Estado do grafo.** `no_especialista` (`agents/graph.py`) agrupa a janela por `sku_filho` mantendo o registro mais recente e somando receita, classifica o gargalo e chama `_recomendar(registro, gargalo, receita_janela)`. O impacto é `_IMPACTO_POR_GARGALO[gargalo] + receita_janela` — um valor base constante por tipo, somado à receita da janela. `_recomendar` é importado por `tests/unit/test_audit_regressions.py`, que passa `1000.0` como terceiro argumento posicional.

**Estado da simulação.** `price_simulation.py` já calcula custo unitário implícito (`preco_por * (1 - comissao) - margem / unidades`), rentabilidade projetada e bloqueio pelo piso de 5%. Não calcula preço-piso, não considera 1P nem Curva A.

**Dados.** A janela default de 14 dias cobre exatamente as 14 datas da fixture (2026-11-14 a 2026-11-27), 15 SKUs filho por seller, 5 sellers. `rentabilidade = margem / receita_faturada` e `taxa_conversao = compras_faturadas / cliques` se sustentam em 100% das linhas; 140 linhas têm `unidades_vendidas = 0` com `receita_faturada = 0.0`.

**Isolamento.** `tests/unit/test_domain_isolation.py` importa cada módulo de `domain` em subprocesso e proíbe `fastapi`, `langgraph`, `google.cloud`, `pydantic_settings`. Qualquer módulo novo em `domain/` entra nessa lista.

## Goals / Non-Goals

**Goals:**

- Um consolidado por SKU filho que seja o insumo único e estável de qualquer análise a jusante, com separação explícita entre o que se soma (fluxo) e o que se lê do último dia (estado).
- Um diagnóstico cujo impacto seja aritmética declarada sobre a janela consolidada — reproduzível por quem audita, sem reexecutar o motor.
- Estender a simulação existente sem quebrar seu contrato (`ResultadoSimulacaoPreco` e `simular_reducao_para_vencedor` continuam válidos para os testes da 001).
- Ligar os motores ao grafo mantendo `_recomendar` chamável com a assinatura atual.

**Non-Goals:**

- Previsão estatística, séries temporais ou qualquer modelo aprendido. As estimativas são heurísticas lineares declaradas.
- Persistir o consolidado ou o diagnóstico. São objetos em memória, derivados a cada execução.
- Trocar `csv` por `pandas` na consolidação. A agregação é um dicionário em uma passada.
- Alterar o schema das fixtures ou do dicionário de dados.

## Decisions

### D1. O consolidado é um modelo Pydantic frozen próprio, não um `PerformanceSKU` remendado

`SkuFilhoConsolidado` é um modelo novo em `domain/models.py` (ou no próprio `aggregation.py`) com os mesmos nomes de campo do `PerformanceSKU`, mais `data_ultimo_snapshot`, `dias_na_janela` e `taxa_cancelamento`. Reaproveitar `PerformanceSKU` exigiria inventar uma `data` para um registro que representa um intervalo, e `frozen=True` impediria recalcular taxas no lugar.

**Alternativa rejeitada:** um `dict[str, float]`. Perderia validação de tipo, `extra="forbid"` e a possibilidade de reusar as regras de guardrail que recebem `PerformanceSKU`.

**Consequência:** as regras de guardrail da 001 recebem `PerformanceSKU`. O diagnóstico precisa de uma ponte. Ver D3.

### D2. Fluxo soma, estado lê o último snapshot — e a lista é uma constante nomeada

`aggregation.py` declara duas tuplas explícitas: `CAMPOS_FLUXO` e `CAMPOS_ESTADO`. A soma ignora `None` (não o trata como zero) e só expõe `None` se nenhum dia fornecer o valor; o estado vem do registro de maior `data`, com desempate por `sku_filho` (estável). Isso torna a regra auditável por leitura da constante, não por inspeção de `if`s espalhados.

**Alternativa rejeitada:** classificar campo a campo por nome (`endswith("_dia")`, prefixos). Frágil e opaco.

### D3. O diagnóstico avalia um `PerformanceSKU` derivado do consolidado

`DiagnosticoSKU` é produzido a partir de um `PerformanceSKU` sintetizado do consolidado (mesmos campos, `data = data_ultimo_snapshot`), de modo que `classificar_gargalo` e `guardrails_da_acao` — já testados — sejam reutilizados sem duplicar regra. A síntese é uma função única, `PerformanceSKU.de_consolidado(...)`, testada isoladamente.

**Alternativa rejeitada:** reescrever as regras para aceitar `SkuFilhoConsolidado`. Duplicaria a lógica de guardrail e criaria duas fontes de verdade para a mesma decisão.

**Trade-off:** a síntese precisa mapear 1:1 os nomes de campo; um teste garante que nenhum campo do consolidado fica de fora.

### D4. Impacto mensal é fórmula por gargalo, não tabela de constantes

A unidade é **R$/mês (30 dias)** em todas as fórmulas, exceto onde a exposição é limitada por construção (ruptura). A base é `receita_diaria_media = receita_faturada_consolidada / dias_na_janela`, em **R$/dia**. O fator `30` converte dias em mês.

| Gargalo | Fórmula (R$/mês) | Insumos |
| :--- | :--- | :--- |
| Ruptura Curva A | `receita_diaria_media * max(0.0, 3.0 - cobertura)` — perda direta dos dias descobertos | `receita_faturada`, `dias_na_janela`, `cobertura` |
| Logística prazo/frete | `receita_diaria_media * 30 * (1.0 - buybox_win_rate) * GANHO_RECUPERACAO_BUYBOX` com `GANHO_RECUPERACAO_BUYBOX = 0.5` | `receita_faturada`, `dias_na_janela`, `buybox_win_rate` |
| Preço acima do concorrente | `margem_projetada_no_preco_vencedor * 30 / dias_na_janela` quando a simulação é aprovada; senão `None` | insumos da simulação |
| Cancelamento alto | `receita_diaria_media * 30 * (taxa_cancelamento - TAXA_CANCELAMENTO_LIMITE)` | `receita_faturada`, `cancelamentos`, `compras_faturadas` |
| Atrito checkout | `receita_diaria_media * 30 * queda_maxima_checkout * TAXA_RECUPERACAO_ATRITO` com `TAXA_RECUPERACAO_ATRITO = 0.25` | transições de checkout da janela |
| Trava 1P (sinalização) | `0.0` (não é gargalo acionável; só explica a ausência de ação de preço) | — |

**Por que ruptura não multiplica por 30.** A exposição da ruptura é limitada pelo horizonte de reposição: no máximo `3.0` dias descobertos. Multiplicar por 30 inventaria um mês inteiro de ruptura que o dado não sustenta. As demais fórmulas representam um efeito recorrente e por isso mensalizam.

**Preço: margem retida, não custo da redução.** O impacto é a margem projetada *no preço vencedor*, mensalizada — o valor **preservado/retido** ao igualar o vencedor, não um ganho incremental. `margem_projetada` é a margem total da janela no preço-alvo (soma de `(preco_alvo * (1 - comissao) - custo) * unidades`), então `* 30 / dias_na_janela` a converte em mês. O delta literal `margem_projetada - margem_atual` seria negativo sempre que a redução corta margem, e recomendações de preço quase nunca competiriam no Top 3 — a recomendação é a ação de se tornar competitivo, não o custo de fazê-lo.

**Consequência para o ranking:** como as demais fórmulas medem *perda evitável* e esta mede *margem retida*, a comparação no Top 3 não é estritamente maçã com maçã. Um SKU de preço pode superar um de ruptura por ser maior, não por ser mais urgente. Mitigação possível numa change futura: normalizar todas as fórmulas para "receita em risco" ou introduzir um fator de prioridade por tipo. Registrado aqui para que a decisão seja consciente, não acidental.

**Atrito: só pós-carrinho, com recuperação parcial.** A queda `cliques -> adicao_ao_carrinho` é abandono natural de navegação na PDP (constituição, guardrail #5, que nomeia apenas `carrinho -> envio -> pagamento`). Incluí-la inflava o impacto: nas fixtures, o passo cliques -> carrinho é o maior salto de todo o funil e gerava R$ 16 mil/mês de "atrito" para um SKU que perdia 86% dos cliques — número que não corresponde a nada acionável. Duas correções: (a) `calcular_queda_maxima_checkout` considera apenas as duas transições de checkout, e (b) `TAXA_RECUPERACAO_ATRITO = 0.25` reconhece que só uma fração da receita perdida no checkout é recuperável por ação. Com ambas, o mesmo SKU cai para R$ 1.449/mês. A constante existe para o mesmo fim que `GANHO_RECUPERACAO_BUYBOX` na logística: impedir que a fórmula prometa 100% de recuperação.

Fórmulas vivem em um dicionário `FUNCOES_IMPACTO: dict[TipoGargalo, Callable[[SkuFilhoConsolidado], float | None]]`, ao lado das constantes, e cada uma tem teste com número calculado à mão.

**Alternativa rejeitada:** manter `_IMPACTO_POR_GARGALO` (constante + receita). Foi o que a 001 fez e é justamente o que esta change corrige: o mesmo gargalo em SKUs de volumes diferentes produz o mesmo número base.

### D5. Severidade é enum ordenado derivado dos insumos, com fallback explícito

`Severidade` = `CRITICA | ALTA | MEDIA | BAIXA | NAO_AVALIAVEL`, em `domain/enums.py`. A derivação é uma função por gargalo, com limiares nomeados (ex.: Curva A com `cobertura <= 1.0` → `CRITICA`, `<= 2.0` → `ALTA`, `<= 3.0` → `MEDIA`). Insumo ausente → `NAO_AVALIAVEL`.

**Alternativa rejeitada:** um `float` de 0 a 1. Não é auditável nem legível no card e convida a comparações mágicas.

### D6. Preço-piso é resolvido algebricamente, não por busca

Dado `preco_alvo`, `custo`, `comissao` e o piso `p = 0.05`, a rentabilidade projetada é `(preco*(1-comissao) - custo) / preco`. Resolver `> p` dá `preco_piso = custo / (1 - comissao - p)`. Fórmula fechada, sem laço nem tolerância arbitrária. Se `1 - comissao - p <= 0`, o piso é inatingível e a simulação é não avaliável.

**Alternativa rejeitada:** busca binária sobre o preço. Desnecessária e introduz erro de arredondamento na fronteira.

**Nota:** o preço-piso é o menor preço que sustenta o piso; o bloqueio continua sendo pela rentabilidade projetada no preço-alvo (vencedor). Preço-piso é informação para o seller ("não desça abaixo de X"), não muda a decisão de aprovar a redução até o vencedor.

### D7. Bloqueio da simulação por 1P e Curva A usa os guardrails existentes

`simular_preco_sku` (tool) e o enriquecimento da simulação consultam `avaliar_trava_1p` e `avaliar_ruptura_curva_a` antes de aprovar. A regra de negócio já existe; esta change só a encadeia. Isso evita uma terceira cópia da condição `tem_1p`/`cobertura <= 3`.

**Alternativa rejeitada:** reimplementar as condições dentro de `price_simulation.py`. Divergiria na primeira mudança de limiar.

### D8. `_recomendar` mantém a assinatura; o terceiro argumento passa a ser o impacto

`_recomendar(registro, gargalo, impacto)` deixa de receber `receita_janela` e passa a receber o impacto já calculado. Os testes da 001 que passam `1000.0` continuam válidos (o valor vira o impacto). O nó especialista passa a chamar `_recomendar(registro_do_consolidado, gargalo, diagnostico.impacto_mensal_estimado or 0.0)`.

**Alternativa rejeitada:** mudar `_recomendar` para receber `DiagnosticoSKU`. Quebraria seis testes de regressão que exercitam a composição de guardrails — que é o que eles devem exercitar.

### D9. A consolidação é o único ponto que agrupa a janela

O agrupamento por `sku_filho` que hoje vive inline em `no_especialista` migra para `aggregation.py`. O grafo passa a: ler a janela → consolidar → diagnosticar → recomendar → consolidar Top 3. `tools/diagnostico.py` orquestra consolidar+diagnosticar e recebe o seller do estado; `tools/simulador.py` recebe o consolidado (ou o SKU) e o seller do estado.

**Alternativa rejeitada:** manter o agrupamento no grafo e adicionar o diagnóstico ao lado. Duas agregações da mesma janela divergiriam.

### D10. Testes com dados sintéticos, integração auto-pulável

Cada teste de motor constrói registros com `PerformanceSKU(...)` em memória — nenhum CSV. O teste de integração usa as fixtures locais e se auto-pula quando ausentes, como na 001 (D8 do design da 001). Um teste dedicado verifica que os novos módulos de `domain/` respeitam o isolamento.

### D11. `calcular_queda_maxima_checkout` é função pura pública em `guardrails.py`

O motor de diagnóstico precisa da maior queda entre as etapas de checkout para estimar o impacto de atrito. Essa lógica já existe dentro de `diagnosticar_funil`, mas só como parte de um `ResultadoGuardrailDetalhado`. Ela é extraída para `calcular_queda_maxima_checkout(registro) -> tuple[float, str | None]` (queda e etapa), pública em `guardrails.py`, e `diagnosticar_funil` passa a chamá-la. `diagnostic_engine.py` reutiliza a mesma função.

A função considera apenas `adicao_ao_carrinho -> adicao_de_informacoes_de_envio` e `adicao_de_informacoes_de_envio -> adicao_de_pagamento`. `cliques -> adicao_ao_carrinho` é abandono natural de navegação na PDP e não atrito de checkout — incluí-la contradizia o guardrail #5 da constituição e inflava o impacto em uma ordem de magnitude.

**Alternativa rejeitada:** recalcular a queda dentro do diagnóstico. Duplicaria a iteração do funil e divergiria de `QUEDA_FUNIL_ACENTUADA` na primeira mudança de limiar.

## Risks / Trade-offs

- **[Fórmulas de impacto são heurísticas]** → Um número em R$/30 dias pode ser lido como previsão. Mitigação: cada fórmula é declarada no design e testada com valor calculado à mão; o campo se chama `impacto_mensal_estimado`, não "receita esperada"; o diagnóstico carrega os insumos.
- **[Síntese `PerformanceSKU` ← consolidado pode omitir campo]** → Um campo novo no consolidado sem mapeamento viraria `None` silencioso. Mitigação: teste que compara o conjunto de campos do consolidado com o do `PerformanceSKU` sintetizado.
- **[`_recomendar` com terceiro argumento ressignificado]** → Quem passar receita achando que é receita agora passa impacto. Mitigação: renomear o parâmetro para `impacto_financeiro_estimado` e documentar; os testes existentes já passam um valor compatível.
- **[Janela default de 14 dias vs. `resumir_performance` de 30 dias]** → A ferramenta da 001 lê 30 dias; a consolidação default é 14. Se o grafo ler 30 e consolidar 14, os dias 15–30 são descartados. Mitigação: alinhar a leitura do grafo à janela de consolidação (ler 14 dias) e testar que `dias_na_janela` bate com o número de datas distintas.
- **[Registros `sku_pai` na consolidação]** → Não podem se misturar com SKU filho. Mitigação: chave de agrupamento inclui a granularidade; diagnóstico de `sku_pai` é `NAO_AVALIAVEL` por construção.

## Migration Plan

Sem migração de dados nem de schema. Deploy é a criação de módulos novos e a alteração de `agents/graph.py`. `PerformanceSKU` e `Recomendacao` ganham campos opcionais com default; nenhum campo é removido. Rollback: reverter o merge remove os módulos e restaura o especialista por registro.

## Open Questions

Nenhuma. Resolvido: a queda de checkout é exposta por `calcular_queda_maxima_checkout` em `guardrails.py` (D11), eliminando o recálculo local. A unidade de todas as fórmulas está fixada em R$/mês (D4), e o atrito aplica `TAXA_RECUPERACAO_ATRITO = 0.25`.