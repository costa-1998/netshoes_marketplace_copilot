# Proposal: Contato Proativo e Persona "Nath da Netshoes"

## Why

O copiloto hoje é **reativo**: só existe conversa quando o seller manda a
primeira mensagem. Para um seller Long Tail, isso é o gargalo comercial — ele
não abre o WhatsApp do KAM para perguntar "quais são meus problemas?", porque
não sabe que tem problema. O diagnóstico que o sistema já calcula fica parado
até alguém perguntar.

Duas lacunas concretas:

1. **Ninguém inicia a conversa.** A análise determinística (ruptura de Curva A,
   perda de Buy Box, atrito de checkout, cancelamento) existe e é auditada,
   mas só é produzida sob demanda. Um KAM humano liga para a carteira: traz o
   assunto, cita o número do seller e pergunta por onde começar. O agente não
   faz isso.

2. **O tom é de relatório, não de WhatsApp.** A persona atual é "KAM Sênior":
   correta, mas formal. Num canal onde a concorrência fala como gente —
   "Nath da Netshoes" — um texto de consultoria engessada perde a leitura. O
   ajuste de tom é o que faz a mensagem proativa ser lida e respondida.

Há ainda um risco específico desta mudança: **a mensagem proativa é a primeira
impressão**. Se ela despejar o plano de ação inteiro, o seller não lê; se ela
citar número errado, quebra a confiança construída pela auditoria numérica.
Por isso o desenho separa "abrir o assunto" de "aprofundar o assunto".

## What Changes

1. **Persona Nath da Netshoes no prompt consultivo.** `kam_consultative_
   instructions.txt` passa a definir a identidade da Nath: próxima, leve,
   esportiva, natural de WhatsApp, usando o nome fantasia da loja quando
   pertinente — **sem** afrouxar nada do que já é inegociável: Regra
   Antivaguidão, lentes comerciais silenciosas, guardrails de caixa preta,
   trava de estoque 1P e rigor numérico absoluto.

2. **Prompt próprio de contato proativo.** Novo `outreach_instructions.txt`
   (registrado no `loader.py` e empacotado no wheel) que redige uma mensagem
   **curta**: saúda pelo nome fantasia, introduz no máximo 2–3 gargalos com
   nome real de produto e impacto resumido, e **termina obrigatoriamente com um
   gancho de escolha** ("Em qual desses gargalos você quer focar primeiro?").
   O plano detalhado de cada gargalo fica de fora — é o que o turno seguinte
   entrega.

3. **Motor de contato proativo com memória de estratégias pré-computadas.**
   Novo caso de uso `iniciar_contato_proativo(id_seller, id_sessao=...)` que
   roda o diagnóstico completo, renderiza o card quando aplicável, redige a
   mensagem pelo `Runner` do ADK com o prompt de outreach (validada pelo mesmo
   `after_model_callback`) e **grava na sessão** o mapa completo de gargalos,
   as estratégias detalhadas de cada um e todos os valores auditados, junto do
   turno inicial enviado.

4. **Aprofundamento multi-turno sem recomeçar.** Quando o seller responde
   "vamos focar no primeiro", "me fala mais do estoque" ou "quero resolver a
   ruptura da caneca", o pipeline **recupera da sessão** os diagnósticos e
   planos já calculados e entrega o aprofundamento daquele gargalo — sem nova
   leitura de dados nem recálculo.

5. **Superfície HTTP e simulador.** Novo `POST /outreach` (headers
   `X-Seller-Id` / `X-Sessao`, devolve `id_sessao`, `resposta`,
   `gargalos_resumo` e `card_png_base64` quando houver) e um botão discreto
   **"Contato proativo"** ao lado de "Nova conversa" no `/simulador`, que
   dispara o contato e abre a conversa no balão do WhatsApp.

6. **`nome_fantasia` no cadastro do seller.** O campo não existe hoje em
   `SellerMaster`, na fixture nem na tabela real do BigQuery (verificado:
   `seller_master` tem 9 colunas e nenhuma é `nome_fantasia`). Entra como
   campo **opcional**, com fallback para `nome_seller` quando a origem não o
   fornece, de modo que o caminho BigQuery degrade em vez de quebrar.

## Capabilities

### New Capabilities

- `proactive-outreach`: contato periódico iniciado pelo copiloto — diagnóstico
  pré-computado, mensagem curta com gancho de escolha, estratégias armazenadas
  na sessão e aprofundamento por gargalo no turno seguinte.

### Modified Capabilities

- `llm-orchestration`: a persona de redação passa a ser a Nath da Netshoes e
  existe um segundo agente de redação, o de contato proativo, com instrução,
  contrato e validação próprios — preservando integralmente a fronteira
  numérica, o filtro de caixa preta e o fallback determinístico.
- `agent-orchestration`: o fluxo passa a distinguir o turno **proativo** do
  turno reativo, reaproveitando diagnósticos e planos armazenados na sessão
  quando o seller escolhe um gargalo.
- `session-memory`: a sessão passa a persistir, além dos turnos, o mapa de
  gargalos e as estratégias pré-computadas do contato proativo.
- `chat-api`: novo endpoint `POST /outreach` e `GET /simulador` passa a
  oferecer o disparo do contato proativo.
- `whatsapp-simulator`: novo botão "Contato proativo".
- `seller-data`: `SellerMaster` passa a expor `nome_fantasia` como campo
  opcional, com fallback documentado para `nome_seller`.

## Impact

- **Arquivos novos:** `src/kam_agent/prompts/outreach_instructions.txt`,
  `src/kam_agent/agents/outreach.py` (caso de uso proativo),
  `src/kam_agent/agents/adk_outreach.py` (montagem do agente de redação
  proativa) ou equivalente, testes correspondentes.
- **Arquivos alterados:** `prompts/kam_consultative_instructions.txt`,
  `prompts/loader.py`, `domain/models.py` (`SellerMaster.nome_fantasia`),
  `adapters/mock_seller_data.py`, `adapters/bigquery_adapter.py`,
  `adapters/schema_mapping.py`, `agents/graph.py` e `agents/adk_pipeline.py`
  (turno de aprofundamento), `agents/contexto.py` (`ContextoRedacao` ganha o
  contexto proativo), `api/routes.py`, `api/schemas.py`,
  `templates/whatsapp_simulator.html`, `scripts/generate_synthetic_data.py`,
  `docs/ARQUITETURA_TECNICA.md`, `README.md`.
- **Fixtures:** `tests/fixtures/seller_master.csv` ganha a coluna
  `nome_fantasia` (regenerável por `scripts/generate_synthetic_data.py`; o
  arquivo é ignorado pelo git).
- **Contratos externos preservados:** `POST /chat`, `GET /health` e o formato
  de `RespostaChat` não mudam. `POST /outreach` é aditivo.
- **Regras de negócio inalteradas:** `domain/` só ganha um campo opcional de
  cadastro; nenhum motor determinístico muda.

## Non-Goals

- Agendar disparo automático (cron, fila, Cloud Scheduler). O contato é
  **disparado por requisição**; a periodicidade é decisão do cliente que
  chama `POST /outreach`.
- Persistir o contato proativo em outro armazenamento que não o
  `SessionStorePort` já existente.
- Mudar as regras determinísticas de gargalo, impacto ou guardrail.
- Tornar o contato proativo um canal de notificação (e-mail, push, WhatsApp
  Business API). Continua sendo texto no mesmo canal conversacional.
- Reescrever o roteador de intenções: o turno seguinte continua sendo um
  `POST /chat` comum, apenas com contexto proativo disponível na sessão.