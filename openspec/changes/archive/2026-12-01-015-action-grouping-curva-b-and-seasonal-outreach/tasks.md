# Tasks

## 1. Identificação `Nome (SKU)` e ênfase (design D1/D2, spec llm-orchestration)

- [x] 1.1 `apresentacao.py`: criar `identidade_produto(nome, sku)` — `Nome (SKU)`, `(SKU)` quando o nome falta, nunca o código nu.
- [x] 1.2 `apresentacao.py::ficha_tecnica`: título da ficha passa a `Ficha técnica — {identidade_produto(...)}`; o campo `SKU:` continua como linha de dado.
- [x] 1.3 `agents/graph.py::_texto_catalogo` e `adapters/adk_llm.py::_redigir_catalogo`: cada linha do ranking passa a `Nome (SKU)`.
- [x] 1.4 `agents/graph.py::_descrever_recomendacao`: identidade por nome e SKU, valores e ação em negrito.
- [x] 1.5 `agents/proativo.py::_estrategia`: usar `identidade_produto` (remove o `SKU ` literal) e aplicar negrito em percentual, valor e ação.
- [x] 1.6 `agents/proativo.py::texto_proativo`: cada gargalo da abertura em `Nome (SKU)`, impacto em negrito.
- [x] 1.7 `templates/whatsapp_simulator.html`: regex de ênfase passa a `\*\*([^*\n]+)\*\*`; asterisco isolado continua texto.
- [x] 1.8 `prompts/kam_consultative_instructions.txt`: regra de identificação `Nome (SKU)` e de ênfase (no máximo uma por linha).
- [x] 1.9 `prompts/outreach_instructions.txt`: idem para a abertura.
- [x] 1.10 Testes: `tests/unit/test_identidade_produto.py` (formato com nome, sem nome, SKU pai como fallback, mesma identidade em ficha/catálogo/card) e `tests/unit/test_enfase.py` (simulador renderiza `**x**` e não deixa asterisco; asterisco isolado é texto).

## 2. Agrupamento de ações e percentual de ajuste (design D3/D4, spec guardrails)

- [x] 2.1 `domain/agrupamento.py`: `AcaoAgrupada` e `agrupar_recomendacoes(...)` — chave por `TipoRecomendacao`, impacto individual, impacto combinado (ausente se algum item não medido), severidade máxima, ordem determinística.
- [x] 2.2 `apresentacao.py`: `frase_acao_agrupada(acao)` para o texto determinístico, com produtos, impactos e combinado em negrito.
- [x] 2.3 `apresentacao.py` ou `proativo.py`: `frase_ajuste_percentual(delta, autorizado)` — "reduza **7,5%** para igualar o vencedor"; alinhado quando zero; nada quando não medido ou não autorizado.
- [x] 2.4 `agents/proativo.py::_estrategia`: gargalo de preço emite o percentual de ajuste, respeitando `simulacao.resultado`.
- [x] 2.5 `agents/graph.py::_texto_deterministico`: Top recomendações apresentado por ação agrupada.
- [x] 2.6 `agents/contexto.py`: DTO da ação agrupada (`AcaoNoContexto`) e campo `acoes_agrupadas` em `ContextoRedacao`.
- [x] 2.7 `agents/graph.py::_contexto_redacao`: preencher as ações agrupadas a partir do Top 3.
- [x] 2.8 Testes: `tests/unit/test_agrupamento.py` (três iguais viram uma, tipos distintos não agrupam, limite de três preservado, combinado ausente com impacto não medido, ordem estável) e casos de percentual de ajuste em `tests/unit/test_ajuste_percentual.py`.

## 3. Oportunidade de ascensão em Curva B (design D5, spec diagnostic-engine)

- [x] 3.1 `domain/ascensao.py`: `OportunidadeAscensao`, constantes `ASCENSAO_CRESCIMENTO_MINIMO`, `ASCENSAO_PARTICIPACAO_MINIMA`, `ASCENSAO_GAP_MAXIMO`, e `avaliar_ascensao(...)` exigindo 2 de 3 sinais medidos.
- [x] 3.2 `domain/ascensao.py`: `avaliar_ascensoes(consolidados, ...)` ordenada por receita, só Curva B sem gargalo.
- [x] 3.3 `agents/graph.py::no_especialista`: calcular as oportunidades a partir dos consolidados e do diagnóstico; expor no estado.
- [x] 3.4 `agents/contexto.py`: DTO `AscensaoNoContexto` e campo em `ContextoRedacao`.
- [x] 3.5 `agents/graph.py::_texto_deterministico`: seção "Oportunidades de crescimento" separada do Top 3.
- [x] 3.6 `agents/graph.py::_valores_auditados`: incluir os percentuais dos sinais da oportunidade.
- [x] 3.7 `prompts/kam_consultative_instructions.txt`: instruir a alavanca de crescimento como oportunidade, sem impacto em reais.
- [x] 3.8 Testes: `tests/unit/test_ascensao_curva_b.py` (dois sinais basta, um sinal não basta, Curva A não conta, SKU com gargalo não conta, sinal não medido não conta, sem impacto em reais, ordem por receita).

## 4. Nath, calendário comercial e produtos sazonais (design D6/D7, spec proactive-outreach)

- [x] 4.1 `agents/proativo.py`: `apresentacao_nath(nome)` — `Oi, {nome}! Aqui é a **Nath**, sua **Gerente de Contas** na **Netshoes**.`
- [x] 4.2 `agents/proativo.py`: `texto_proativo` prefixa a apresentação; limite de caracteres verificado sobre o corpo, com `LIMITE_CARACTERES_PROATIVO` = 700 de corpo e novo `LIMITE_TOTAL_PROATIVO` = 800.
- [x] 4.3 `domain/calendario_comercial.py`: `OcasaoComercial`, `ocasiao_para_data(data)` (segunda-feira útil, data dupla, Dia das Mães, Dia dos Pais, Black Friday, Natal, Dia do Consumidor) e precedência promocional sobre rotina.
- [x] 4.4 `domain/calendario_comercial.py`: `produtos_sazonais(consolidados, ocasiao)` — cruzamento por categoria e nome, ordenado por receita, sem aderência inventada.
- [x] 4.5 `agents/proativo.py::montar_plano`: receber e registrar `ocasiao` e `produtos_sazonais` no plano; incluir os valores deles no conjunto auditado.
- [x] 4.6 `agents/outreach.py::iniciar_contato_proativo`: aceitar `ocasiao` opcional, inferir pela data quando ausente, repassar ao plano e ao contexto.
- [x] 4.7 `api/schemas.py`: `RequisicaoOutreach` com `ocasiao: OcasaoComercial | None`; `RespostaOutreach` ganha `ocasiao`.
- [x] 4.8 `api/routes.py`: `POST /outreach` aceita corpo opcional (`Body(default=None)`), valida a ocasião e a repassa.
- [x] 4.9 `prompts/outreach_instructions.txt`: apresentação pelo nome e cargo, ocasião comercial e produto sazonal como gancho.
- [x] 4.10 `templates/whatsapp_simulator.html`: seletor de ocasião (com "automático" como padrão), envio no corpo e reset ao iniciar nova conversa.
- [x] 4.11 Testes: `tests/unit/test_calendario_comercial.py` (cada ocasião por data, precedência, data sem ocasião), `tests/unit/test_produtos_sazonais.py`, `tests/unit/test_proativo_apresentacao.py` (nome e cargo no texto e no fallback, limite sobre o corpo), e casos de ocasião em `tests/unit/test_api_outreach.py`.

## 5. Card agrupado e identificado (spec card-rendering)

- [x] 5.1 `ports/renderer_port.py`: `RecomendacaoCard` passa a `AcaoCard` (ação, severidade, itens com identidade e impacto individual, impacto combinado); `CardViewModel.recomendacoes` → `acoes`.
- [x] 5.2 `adapters/card_renderer.py::montar_view_model`: agrupar via `agrupar_recomendacoes` e resolver a identidade do produto pelo consolidado.
- [x] 5.3 `templates/recommendation_card.html`: bloco por ação, com lista de produtos e impacto combinado; nome em destaque.
- [x] 5.4 Testes: atualizar `tests/unit/test_card_renderer.py`, `tests/unit/test_card_template.py` e `tests/unit/test_ports_renderer.py`; novo `test_card_agrupa_acao_identica` e `test_card_identifica_produto_por_nome_e_sku`.

## 6. Documentação e validação

- [x] 6.1 Atualizar `docs/ARQUITETURA_TECNICA.md` e `README.md`: identidade `Nome (SKU)`, agrupamento, percentual de ajuste, ascensão de Curva B, calendário comercial.
- [x] 6.2 `ruff check .` e `ruff format --check .` limpos.
- [x] 6.3 `pytest` verde, sem teste removido — apenas adaptado.
- [x] 6.4 `openspec validate 015-action-grouping-curva-b-and-seasonal-outreach --strict` e `openspec validate --all --strict`.
- [x] 6.5 Validação com backends reais (`DW_BACKEND=bigquery`, `LLM_BACKEND=vertexai`, `RENDERER_BACKEND=playwright`) no seller `10026`: abertura com nome e cargo, produto em `Nome (SKU)`, ação agrupada, percentual de ajuste, ocasião comercial aplicada e card agrupado.
- [x] 6.6 Arquivar a change com `openspec archive 015-action-grouping-curva-b-and-seasonal-outreach --yes`.