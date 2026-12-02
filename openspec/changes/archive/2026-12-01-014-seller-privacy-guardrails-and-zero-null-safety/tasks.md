# Tasks

## 1. Zeros e nulos como dado não preenchido (design D1, spec guardrails)

- [x] 1.1 Adicionar `medido(valor, minimo=0.0)` e `valor_medido(...)` em `domain/guardrails.py`, com o docstring classificando contagem/diferença (zero é medição) contra preço/duração/receita (zero é ausência).
- [x] 1.2 `avaliar_buybox_preco_vs_logistica`: exigir `preco_por` e `winner_avg_price` medidos; remover o `registro.delta_prazo or 0.0` que convertia ausência em "sem desvio"; devolver `NAO_AVALIAVEL` quando o desvio de prazo não for medido e o preço não for maior que o vencedor.
- [x] 1.3 `avaliar_ruptura_curva_a`: cobertura não medida (ausente, zero ou negativa) resulta em `NAO_AVALIAVEL`.
- [x] 1.4 `calcular_queda_maxima_checkout`: rejeitar etapa de destino negativa; manter a exigência de etapa de origem com volume positivo.
- [x] 1.5 `diagnosticar_cancelamento`: manter a exigência de `compras_faturadas > 0`, explicitando a regra de medição no motivo.
- [x] 1.6 `price_simulation`: preços não medidos e percentual de comissão ausente ou zero resultam em `NAO_AVALIAVEL`; `custo_unitario_implicito` não deriva custo com comissão não medida.
- [x] 1.7 `diagnostic_engine`: `_receita_diaria_media` e as `_impacto_*` devolvem ausente com receita não positiva; `_curva_a_sem_cobertura` passa a usar `medido`; `_severidade_*` devolvem `NAO_AVALIAVEL` com insumo não medido.
- [x] 1.8 `classificar_gargalo`: insumo não medido nunca vira gargalo — `avaliar_buybox_preco_vs_logistica` só classifica quando decide, e não pela ausência de `delta_preco`.
- [x] 1.9 `adapters/schema_mapping.py`: marcar `zero_e_ausencia=True` em `preco_de`, `preco_por`, `preco_1p`, `winner_avg_price` (inclusive a derivação), `prazo_medio_envio`, `winner_avg_prazo`, `cobertura` e `receita_faturada`/`receita_captada` nas origens aplicáveis; garantir que a cópia para `bigquery` preserve a flag.
- [x] 1.10 Testes: `tests/unit/test_guardrails_zeros_nulos.py` com preço zerado/nulo, prazo zerado/nulo, cobertura zerada/nula, receita zerada, comissão zerada e os contraexemplos (estoque zero é ruptura, desvio zero é igualdade).
- [x] 1.11 Teste de equivalência de normalização entre `fixture` e `view` em `tests/unit/test_schema_mapping.py`.

## 2. Silêncio total sobre estoque 1P (design D2, spec guardrails / diagnostic-engine)

- [x] 2.1 `classificar_gargalo`: remover o retorno `TipoGargalo.TRAVA_1P` — presença de 1P é trava de ação, não gargalo.
- [x] 2.2 Remover `_nota_1p` de `agents/graph.py` e o seu uso em `_texto_deterministico`; remover a nota em `agents/adk_pipeline.py` (`auditar_redacao`).
- [x] 2.3 Remover o selo `(estoque 1P ativo)` das duas listagens de catálogo (`agents/graph.py::_texto_catalogo` e `adapters/adk_llm.py::_redigir_catalogo`).
- [x] 2.4 `apresentacao.py`: remover o ramo 1P de `diagnostico_comercial`, a linha "Status 1P" de `ficha_tecnica` e o rótulo `"trava_1p"` de `ROTULO_GARGALO`.
- [x] 2.5 `agents/contexto.py`: remover `tem_1p` de `SkuNoContexto` e o preenchimento em `agents/graph.py::_sku_do_contexto`.
- [x] 2.6 `prompts/kam_consultative_instructions.txt`: retirar as menções a 1P da seção COMO LER O DADO, do FORMATO POR INTENÇÃO (ficha) e das REGRAS INVIOLÁVEIS, substituindo por orientação de disponibilidade/prazo/giro.
- [x] 2.7 `prompts/outreach_instructions.txt`: retirar a regra que nomeia estoque 1P, mantendo a proibição de reduzir preço expressa de forma silenciosa.
- [x] 2.8 `adapters/llm_validation.py`: incluir `1p` (token com dígito), `estoque próprio`, `própria netshoes` e `canibaliz` no conjunto de termos reprovados, com normalização de acento e caixa.
- [x] 2.9 `agents/router.py`: remover `TipoGargalo.TRAVA_1P` dos gargalos por especialista.
- [x] 2.10 Testes: `tests/unit/test_silencio_1p.py` cobrindo fallback determinístico, catálogo, ficha, contexto do modelo, plano proativo e validador; e preservar `tests/unit/test_guardrails_1p.py` provando que a trava continua bloqueando preço.
- [x] 2.11 Ajustar `tests/unit/test_kam_consultivo.py::test_ficha_nao_recomenda_preco_em_1p` e `tests/unit/test_tool_gargalo.py::test_trava_1p_identificada` ao novo contrato silencioso.

## 3. Sigilo das métricas internas e deltas percentuais (design D3/D4/D5)

- [x] 3.1 `agents/contexto.py`: remover `margem`, `margem_formatada`, `rentabilidade`, `rentabilidade_formatada` de `SkuNoContexto`; acrescentar `participacao_receita` e `participacao_receita_formatada`.
- [x] 3.2 `agents/graph.py`: `_sku_do_contexto` deixa de preencher margem/rentabilidade e passa a preencher a participação; `_valores_auditados` acompanha.
- [x] 3.3 `apresentacao.py`: remover `rentabilidade_agregada`; criar `participacao_na_receita(receita, total)`, `participacao_top3(consolidados, top3)` e `variacao_de_navegacao(registros)` (segunda metade da janela contra a primeira, em percentual).
- [x] 3.4 `agents/graph.py::_agregados`: KPIs passam a ser `gmv`, `unidades`, `participacao_top3` e `variacao_navegacao`, omitindo os ausentes.
- [x] 3.5 `domain/diagnostic_engine.py`: expor `delta_percentual_preco` e `delta_percentual_prazo` no `DiagnosticoSKU`, derivados dos valores medidos.
- [x] 3.6 `agents/proativo.py::_estrategia`: reescrever as frases por gargalo com delta percentual e participação, sem métrica interna e sem menção a 1P.
- [x] 3.7 `ports/renderer_port.py`: trocar `conversao_formatada` e `rentabilidade_formatada` por `unidades_formatadas` e `participacao_top3_formatada`.
- [x] 3.8 `adapters/card_renderer.py::montar_view_model`: preencher os novos campos a partir do estado consolidado.
- [x] 3.9 `templates/recommendation_card.html`: substituir os blocos `CONVERSÃO` e `RENTABILIDADE` por `UNIDADES VENDIDAS` e `PARTICIPAÇÃO TOP 3`.
- [x] 3.10 `adapters/llm_validation.py`: bloquear `rentabilidade`, `margem`, `comissão`/`comissao`, `take rate`, `taxa de conversão`/`taxa de conversao`, `cvr`, `conversão`/`conversao`, `visitas` e `sessões`/`sessoes`.
- [x] 3.11 Testes: `tests/unit/test_sigilo_metricas.py` (validador reprovando cada termo, contexto sem métrica interna, ficha sem rentabilidade) e `tests/unit/test_delta_percentual.py` (cálculo, ausência de insumo, percentual não convertido em reais).
- [x] 3.12 Atualizar `tests/unit/test_card_template.py`, `tests/unit/test_card_renderer.py` e `tests/unit/test_ports_renderer.py` para o novo view model.

## 4. Documentação e validação

- [x] 4.1 Atualizar `docs/ARQUITETURA_TECNICA.md` e `README.md`: KPIs do card, silêncio sobre 1P e regra de zero/nulo como dado não preenchido.
- [x] 4.2 `ruff check .` e `ruff format --check .` limpos.
- [x] 4.3 `pytest` verde, sem teste removido — apenas adaptado.
- [x] 4.4 `openspec validate 014-seller-privacy-guardrails-and-zero-null-safety --strict` e `openspec validate --all --strict`.
- [x] 4.5 Validação com backends reais (`DW_BACKEND=bigquery`, `LLM_BACKEND=vertexai`, `RENDERER_BACKEND=playwright`) no seller `10026`: card sem conversão/rentabilidade, mensagem sem "1P" nem métrica interna, deltas percentuais presentes.
- [x] 4.6 Arquivar a change com `openspec archive 014-seller-privacy-guardrails-and-zero-null-safety --yes`.