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

Cada gargalo tem uma função declarada que devolve R$/30 dias a partir da janela consolidada:

| Gargalo | Fórmula (R$/30 dias) | Insumos |
| :--- | :--- | :--- |
| Ruptura Curva A | `receita_diaria_media * dias_de_cobertura_perdidos` onde `dias = max(0, COBERTURA_MINIMA_CURVA_A - cobertura)` | `receita_faturada`, `dias_na_janela`, `cobertura` |
| Logística prazo/frete | `receita_diaria_media * (1 - buybox_win_rate) * GANHO_RECUPERACAO_BUYBOX` com `GANHO_RECUPERACAO_BUYBOX = 0.5` | `receita_faturada`, `dias_na_janela`, `buybox_win_rate` |
| Preço acima do concorrente | delegado ao simulador: `margem_projetada_delta * 30 / dias_na_janela` quando a simulação é aprovada; senão `None` | insumos da simulação |
| Cancelamento alto | `receita_diaria_media * (taxa_cancelamento - TAXA_CANCELAMENTO_LIMITE)` | `receita_faturada`, `cancelamentos`, `compras_faturadas` |
| Atrito checkout | `receita_diaria_media * queda_maxima_funil * 30 / dias_na_janela` | funil da janela |
| Trava 1P (sinalização) | `0.0` (não é gargalo acionável; só explica a ausência de ação de preço) | — |

`receita_diaria_media = receita_faturada / dias_na_janela`. O fator 30 normaliza para mês. Fórmulas vivem em um dicionário `FUNCOES_IMPACTO: dict[TipoGargalo, Callable[[SkuFilhoConsolidado], float | None]]`, ao lado das constantes, e cada uma tem teste com número calculado à mão.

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

## Risks / Trade-offs

- **[Fórmulas de impacto são heurísticas]** → Um número em R$/30 dias pode ser lido como previsão. Mitigação: cada fórmula é declarada no design e testada com valor calculado à mão; o campo se chama `impacto_mensal_estimado`, não "receita esperada"; o diagnóstico carrega os insumos.
- **[Síntese `PerformanceSKU` ← consolidado pode omitir campo]** → Um campo novo no consolidado sem mapeamento viraria `None` silencioso. Mitigação: teste que compara o conjunto de campos do consolidado com o do `PerformanceSKU` sintetizado.
- **[`_recomendar` com terceiro argumento ressignificado]** → Quem passar receita achando que é receita agora passa impacto. Mitigação: renomear o parâmetro para `impacto_financeiro_estimado` e documentar; os testes existentes já passam um valor compatível.
- **[Janela default de 14 dias vs. `resumir_performance` de 30 dias]** → A ferramenta da 001 lê 30 dias; a consolidação default é 14. Se o grafo ler 30 e consolidar 14, os dias 15–30 são descartados. Mitigação: alinhar a leitura do grafo à janela de consolidação (ler 14 dias) e testar que `dias_na_janela` bate com o número de datas distintas.
- **[Registros `sku_pai` na consolidação]** → Não podem se misturar com SKU filho. Mitigação: chave de agrupamento inclui a granularidade; diagnóstico de `sku_pai` é `NAO_AVALIAVEL` por construção.

## Migration Plan

Sem migração de dados nem de schema. Deploy é a criação de módulos novos e a alteração de `agents/graph.py`. `PerformanceSKU` e `Recomendacao` ganham campos opcionais com default; nenhum campo é removido. Rollback: reverter o merge remove os módulos e restaura o especialista por registro.

## Open Questions

Nenhuma que bloqueie as tasks. A fórmula de atrito de checkout usa `queda_maxima_funil` que a 001 já calcula em `diagnosticar_funil`; se o valor não estiver exposto, o diagnóstico recalcula localmente com a mesma constante `QUEDA_FUNIL_ACENTUADA` — decisão de implementação, não de spec.