# Tasks

## 1. Contexto de catálogo (design D2/D3)

- [x] 1.1 Criar `SkuNoContexto` em `ports/llm_port.py` com `sku`, `nome`, `gmv`, `gmv_formatado`, `unidades`, `preco`, `preco_formatado`, `estoque`, `margem_formatada`, `tem_1p`; adicionar `skus: tuple[SkuNoContexto, ...]` a `ContextoRedacao` sem remover campos existentes.
- [x] 1.2 Em `agents/graph.py`, montar `skus` a partir dos consolidados ordenados por GMV, limitados a `MAX_SKUS_CONTEXTO`, incluindo obrigatoriamente o SKU citado na mensagem atual **ou nos turnos recentes**; verificar com teste que o SKU citado sempre entra, mesmo fora do topo por GMV.
- [x] 1.3 Formatar valores com `formatar_moeda`/`formatar_percentual` e incluir as duas representações (bruta e formatada) em `_valores_auditados`.

## 2. Validador numérico (design D4)

- [x] 2.1 Alterar `extrair_numeros`/`validar_numeros_da_redacao` para receber o conjunto de SKUs auditados e descartar tokens que casem um SKU conhecido, inclusive puramente numérico (`206-0246-068-6`).
- [x] 2.2 Cobrir com teste: `SKU 206-0246-068-6` não extrai número; código não auditado em formato de SKU continua sendo validado; regressão de `C79-1588-010-38` mantida.

## 3. Roteamento e intenções (design D1)

- [x] 3.1 Adicionar `catalogo_sku` e `conversa` a `INTENCOES` em `agents/router.py`, com ordem que faça consulta de estoque de SKU cair em `catalogo_sku` e "ruptura" seguir em `estoque`.
- [x] 3.2 Ampliar as regras semânticas: código de SKU, "produto", "ranking", "mais vendido", "estoque do SKU", "1P" → `catalogo_sku`; saudação isolada → `conversa`.
- [x] 3.3 Atualizar `FERRAMENTA_POR_INTENCAO` e `_interpretacao_util` para aceitar as novas intenções; instrução do LLM em `interpretar` passa a listar as seis intenções.
- [x] 3.4 Testar as duas perguntas-alvo no fallback determinístico e com o mock: `qual meu principal produto?` e `qual o nome do sku SKU 206-0358-026-P` → `catalogo_sku`.

## 4. Memória de turnos (design D5)

- [x] 4.1 Estender o estado da sessão com `turnos` e constante `MAX_TURNOS_MEMORIA`; ler os turnos recentes na rota e injetá-los no estado da execução.
- [x] 4.2 Gravar pergunta e resposta ao final do turno bem-sucedido, respeitando o isolamento por seller e o limite de turnos.
- [x] 4.3 Testar: turno seguinte recebe o contexto; limite descarta os antigos; sessão de outro seller não é lida.

## 5. Redação e fallback (design D7)

- [x] 5.1 Reescrever a instrução de `redigir` no adapter Vertex: responder a pergunta na primeira frase, usar lista só em diagnóstico/simulação, citar apenas o contexto auditado, não recomendar preço em 1P.
- [x] 5.2 Passar intenção e turnos recentes ao `ContextoRedacao`.
- [x] 5.3 Implementar `_texto_catalogo` e `_texto_conversa` como fallback determinístico por intenção; manter `_texto_deterministico` (Top 3) apenas para diagnóstico/simulação.
- [x] 5.4 Testar que consulta de catálogo não abre com "Top recomendações" e que diagnóstico continua apresentando a lista.

## 6. Card sob demanda (design D6)

- [x] 6.1 Condicionar `no_renderizar` a `INTENCOES_COM_CARD = {diagnostico, preco, funil, estoque}` — só intenções reais do roteador. Resumo de vendas cai em `diagnostico` e portanto já recebe card; não existe intenção `resumo`.
- [x] 6.2 Testar: diagnóstico e preço geram card; consulta de SKU e saudação não geram, mesmo com recomendações no estado.

## 7. Integração e fechamento

- [x] 7.1 Teste de integração com LLM mock cobrindo: ranking de produto, nome de SKU, acompanhamento "e o estoque dele?", bloqueio 1P e omissão do card em consulta pontual.
- [x] 7.2 Ajustar a página do simulador, se necessário, para refletir respostas sem card e a memória do servidor.
- [x] 7.3 Rodar `ruff check .`, `ruff format --check .`, `pytest` e `openspec validate 009-dynamic-kam-conversation --strict`; marcar os checkboxes `[x]`.