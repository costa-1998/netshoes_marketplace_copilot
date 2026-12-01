# Tasks

## 1. Nome fantasia no cadastro (design D1, spec seller-data)

- [x] 1.1 Adicionar `nome_fantasia: str | None = None` a `SellerMaster` em `domain/models.py`.
- [x] 1.2 Incluir `nome_fantasia` em `_CAMPOS_MASTER` (`adapters/mock_seller_data.py`).
- [x] 1.3 Emitir a coluna `nome_fantasia` em `scripts/generate_synthetic_data.py` e regenerar `tests/fixtures/seller_master.csv`.
- [x] 1.4 Criar `nome_exibicao(seller)` em `apresentacao.py`: `nome_fantasia or nome_seller or "sua loja"`, nunca o `id_seller`.

## 2. Persona Nath no prompt consultivo (design D8, spec llm-orchestration)

- [x] 2.1 Reescrever a abertura de `kam_consultative_instructions.txt` para a identidade Nath da Netshoes.
- [x] 2.2 Acrescentar seção de tom (próximo, leve, esportivo, WhatsApp) e cumprimento pelo nome fantasia.
- [x] 2.3 Preservar íntegras as seções PERSONALIDADE E TOM (Regra Antivaguidão + par ruim/bom), COMO LER O DADO, FORMATO POR INTENÇÃO e REGRAS INVIOLÁVEIS (CAIXA PRETA, trava 1P).
- [x] 2.4 Acrescentar a instrução de aprofundamento: quando o contexto trouxer `plano_gargalo`, entregar o plano daquele gargalo com os números auditados.

## 3. Prompt de contato proativo (design D3/D4, spec llm-orchestration)

- [x] 3.1 Criar `src/kam_agent/prompts/outreach_instructions.txt` com placeholders `{nome_fantasia}`, `{gargalos}`, `{contexto}`.
- [x] 3.2 Registrar os placeholders em `PLACEHOLDERS_ESPERADOS` (`prompts/loader.py`).
- [x] 3.3 Confirmar que `artifacts` no `pyproject.toml` já cobre `src/kam_agent/prompts/*.txt`.

## 4. Plano e aprofundamento (design D2/D5, spec proactive-outreach)

- [x] 4.1 Criar `agents/proativo.py` com `CHAVE_PROATIVO`, `LIMITE_CARACTERES_PROATIVO` e `montar_plano(...)` — diagnóstico completo + Top 3 + estratégia por gargalo.
- [x] 4.2 `texto_proativo_deterministico(plano)`: tom da Nath, no máximo 3 gargalos, gancho final, dentro do limite.
- [x] 4.3 `contexto_proativo(plano)` e `valores_auditados_proativo(plano)` para a redação e a auditoria.
- [x] 4.4 `resolver_gargalo_proativo(mensagem, plano)`: ordinal, tipo de gargalo e produto/SKU, determinístico.
- [x] 4.5 `reconstruir_do_plano(estado)`: reconstrói diagnósticos, recomendações, consolidado e simulação sem reler a porta.
- [x] 4.6 `agents/graph.py`: `no_especialista` usa `reconstruir_do_plano` quando há `proativo` + `gargalo_foco`; `executar` aceita e propaga `proativo`.
- [x] 4.7 `agents/state.py`: `proativo` e `gargalo_foco` no `EstadoAgente`.

## 5. Agente de redação proativa (design D3/D4)

- [x] 5.1 `adapters/adk_llm.py`: `redigir_proativo(contexto)` e despacho por `modo` no `MockKamLlm`.
- [x] 5.2 `agents/contexto.py`: `nome_fantasia`, `modo`, `gargalos_proativos` e `plano_gargalo` em `ContextoRedacao`.
- [x] 5.3 `agents/adk_outreach.py`: `Workflow` `START → redigir_proativo` com `Runner` e ponte de sessão.
- [x] 5.4 `agents/adk_pipeline.py`: `instrucao_proativo`, `auditar_contato_proativo` (comprimento, gancho, caixa preta, números) e `ao_falhar_modelo_proativo`.
- [x] 5.5 `agents/adk_pipeline.py`: `no_mapear` resolve `gargalo_foco` e roteia para o especialista do gargalo.
- [x] 5.6 `agents/outreach.py`: `iniciar_contato_proativo(...)` — diagnóstico, redação, card, gravação do plano e do turno inicial na sessão.

## 6. API (design D6, spec chat-api)

- [x] 6.1 `api/schemas.py`: `GargaloResumo` e `RespostaOutreach`.
- [x] 6.2 `api/routes.py`: `POST /outreach` reutilizando `_resolver_sessao`; leitura de `proativo` no `/chat`.
- [x] 6.3 Manter o mapeamento de erro existente (domínio → 422, inesperado → 500 com `correlation_id`).

## 7. Simulador (design D7, spec whatsapp-simulator)

- [x] 7.1 Botão "Contato proativo" ao lado de "Nova conversa".
- [x] 7.2 `dispararContatoProativo()`: limpa a sessão, chama `POST /outreach`, exibe o balão e adota o `id_sessao` devolvido.
- [x] 7.3 Indicador de espera e erro na mesma conversa; card e lightbox reaproveitados.

## 8. Testes

- [x] 8.1 `tests/unit/test_proativo.py`: plano gravado com gargalos, estratégias e valores auditados; texto determinístico com nome fantasia, no máximo 3 gargalos e gancho final.
- [x] 8.2 `tests/unit/test_proativo.py`: `resolver_gargalo_proativo` por ordinal, tipo e produto; escolha não identificável devolve `None`.
- [x] 8.3 `tests/unit/test_proativo.py`: `reconstruir_do_plano` devolve diagnóstico, recomendação e simulação sem tocar a porta.
- [x] 8.4 `tests/unit/test_outreach_guardrails.py`: redação longa, sem gancho, com termo interno ou com número inventado é substituída.
- [x] 8.5 `tests/unit/test_api_outreach.py`: `POST /outreach` com seller, sem seller, com sessão e sem card.
- [x] 8.6 `tests/unit/test_prompts_loader.py`: `outreach_instructions.txt` carrega e declara os placeholders.
- [x] 8.7 `tests/unit/test_nome_fantasia.py`: cadastro sem `nome_fantasia` não falha e a exibição recai no `nome_seller`.
- [x] 8.8 `tests/integration/test_end_to_end_outreach.py`: disparo proativo e aprofundamento no mesmo seller, com as fixtures reais.

## 9. Documentação e fechamento

- [x] 9.1 Atualizar `docs/ARQUITETURA_TECNICA.md` com o fluxo proativo, `POST /outreach` e o novo prompt.
- [x] 9.2 Atualizar `README.md` (tabela de endpoints, prompts, botão do simulador).
- [x] 9.3 Rodar `ruff check .`, `ruff format --check .`, `pytest` e `openspec validate --all --strict`.
- [x] 9.4 Subir o servidor com `DW_BACKEND=bigquery LLM_BACKEND=vertexai RENDERER_BACKEND=playwright` e validar o disparo proativo e o aprofundamento no seller `10026`.