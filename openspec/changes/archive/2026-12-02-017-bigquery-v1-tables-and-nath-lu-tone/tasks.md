# Tasks

## 1. Configuração aponta para as tabelas V1 (design D1)

- [x] 1.1 Trocar os defaults de `bq_table_master` e `bq_table_sales` em `src/kam_agent/config.py` para `seller_master_V1` e `seller_sku_sales_V1`; verificar com `tests/unit/test_config.py` afirmando os dois nomes e o dataset `netshoes_marketplace_copiloto`.
- [x] 1.2 Atualizar `BQ_TABLE_MASTER` / `BQ_TABLE_SALES` em `.env.example`, `deploy/cloudrun.yaml` e `deploy/deploy.sh`; verificar que os três e o `config.py` declaram o mesmo par.
- [x] 1.3 Acrescentar teste unitário que lê os três artefatos e compara com `Settings()`, para que a divergência falhe no CI em vez de na demo.

## 2. Mapeamento das colunas renomeadas da V1 (design D1)

- [x] 2.1 Acrescentar ao `MAPEAMENTO` as entradas `bigquery` de `prazo_medio_de_envio` → `prazo_medio_envio` e `taxa_de_conversao` → `taxa_conversao`, mantendo as entradas antigas da fixture.
- [x] 2.2 Ajustar `test_bigquery_cobre_os_mesmos_campos_que_a_fixture` e `test_bigquery_usa_as_mesmas_colunas_que_a_fixture` de igualdade para continência: a fixture é subconjunto da origem bigquery.
- [x] 2.3 Teste unitário: linha com as colunas da V1 produz `prazo_medio_envio` e `taxa_conversao` preenchidos.

## 3. Normalização de unidade percentual (design D2)

- [x] 3.1 Acrescentar `escala: float = 1.0` a `EntradaMapeamento` e aplicá-la em `converter_registro` antes da regra de zero-como-ausência.
- [x] 3.2 Declarar as colunas percentuais numa constante única (`COLUNAS_PERCENTUAIS`) e usá-la em `converter_registro` e em `BigQuerySellerAdapter._master`.
- [x] 3.3 Teste: `percentual_de_comissao=23.77` da origem bigquery vira `0.2377`; `100` vira `1.0`; `None` continua `None`.
- [x] 3.4 Teste: a mesma coluna na origem fixture (já em fração) não é dividida.
- [x] 3.5 Teste de regressão do guardrail: com comissão em pontos normalizada, `calcular_preco_piso` devolve valor positivo e a simulação reprova a redução que fica no piso.
- [x] 3.6 Teste de regressão do gargalo logístico: `buybox_win_rate=7.14` normalizado para `0.0714` classifica como logística, não como saudável.

## 4. Nome de exibição sem razão social nem documento (design D3)

- [x] 4.1 Criar `nome_de_marca(valor)` em `apresentacao.py`: rejeita documento fiscal, marcador societário e valor vazio.
- [x] 4.2 Criar `formatar_caixa_amigavel(texto)`: Title Case preservando siglas de até 2 letras e tokens com dígito.
- [x] 4.3 Reescrever `nome_exibicao` para preferir o nome fantasia de marca, cair no nome do seller e aplicar o guardrail de documento ao resultado final.
- [x] 4.4 Testes: `SHOPTENNIS COMERCIO ... LTDA` cai para o nome do seller; CPF no fantasia cai para o nome do seller; CPF no `nome_seller` cai para o tratamento neutro; `ATIVA ESPORTES` vira `Ativa Esportes`; `JK SHOES` preserva a sigla.
- [x] 4.5 Teste de propriedade: nenhum dos 4.060 nomes do cadastro real, passado por `nome_exibicao`, devolve sequência de 8+ dígitos.

## 5. Diretrizes de tom e prompts (design D5)

- [x] 5.1 Escrever `docs/TOM_NATH_NETSHOES.md` com relacionamento, gramática, tabela usar/evitar, emojis e limites.
- [x] 5.2 Incorporar as diretrizes em `kam_consultative_instructions.txt` e `outreach_instructions.txt`, preservando placeholders e guardrails existentes.
- [x] 5.3 Atualizar `docs/ARQUITETURA_TECNICA.md` e `README.md` referenciando o guia e as tabelas V1.
- [x] 5.4 Teste: o guia existe, não está vazio e cobre as seções obrigatórias; os dois prompts citam o guia.

## 6. Verificação de tom na auditoria (design D6)

- [x] 6.1 Criar `validar_tom_da_redacao(texto)` em `adapters/llm_validation.py` com a lista de termos proibidos e correspondência em minúsculas.
- [x] 6.2 Ligar a verificação em `adk_pipeline.auditar_redacao` e em `adk_outreach`, depois do vazamento e antes dos números.
- [x] 6.3 Testes: `infelizmente`, `Sr.`, `vc`, `pq` reprovam; `Pq` e `VC` em nome de produto aprovam; texto limpo aprova.
- [x] 6.4 Teste: redação proativa com termo proibido cai no texto determinístico.

## 7. Presets do simulador (design D4)

- [x] 7.1 Trocar os cinco presets para `10024`, `7863`, `1202`, `14272`, `17036` com os nomes de exibição correspondentes em `data-nome`.
- [x] 7.2 Atualizar `PRESETS` e `NOMES_PRESET` em `tests/unit/test_whatsapp_simulator.py` e `tests/unit/test_simulador_mockup_mobile.py`.
- [x] 7.3 Teste: os cinco presets são distintos, têm `data-nome` e nenhum nome exibido contém documento fiscal.

## 8. Teste de integração re-escopado (design D7)

- [x] 8.1 Reescrever `tests/integration/test_bigquery_equivalencia.py` como smoke de dado real da V1, mantendo o auto-skip por `DW_BACKEND`, fixtures e ADC.
- [x] 8.2 Afirmar as invariantes: percentuais em `[0, 1]`, nenhum impacto negativo, guardrail de rentabilidade reprovando ao menos uma simulação, Top 3 produzido.
- [x] 8.3 Manter a equivalência entre implementações da mesma porta coberta por teste unitário com cliente falso.

## 9. Validação final

- [x] 9.1 Rodar `ruff check .`, `ruff format --check .`, `pytest` e `openspec validate --all --strict`.
- [x] 9.2 Validar end-to-end contra `pdia0024.netshoes_marketplace_copiloto.*_V1` + Vertex AI + Playwright, conferindo que a Nath chama a loja por nome de marca e que nenhum documento aparece.
- [x] 9.3 Arquivar a change, commitar, publicar e deixar o servidor no ar em `http://127.0.0.1:8000/simulador`.