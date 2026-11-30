# Proposal: Vertex Runtime e Guardrail Numérico

## Why

O primeiro smoke test com os três backends reais (`DW_BACKEND=bigquery`,
`LLM_BACKEND=vertexai`, `RENDERER_BACKEND=playwright`) revelou duas falhas que
a suíte com `LLM_BACKEND=mock` nunca podia expor, porque o mock não cita KPI
fracionário no texto e não faz chamada de rede:

1. **O orquestrador configurado não existe no ambiente.** `llm_model_orchestrator`
   aponta para `gemini-2.5-pro`, mas o Vertex AI do projeto `pdia0024` responde
   `404 NOT_FOUND` para esse modelo em `us-central1`. A interpretação do LLM
   falha em 100% das chamadas e o fluxo cai sempre no roteador determinístico —
   o modo `vertexai` nunca interpreta de fato.
2. **O guardrail numérico reprova redação correta.** O extrator de números
   (`_PADRAO_NUMERO`) casa no máximo um separador decimal, então uma
   conversão serializada como `0.018377065422352904` é lida como dois números
   (`0.018` e `377065422352904.0`). O segundo não está no conjunto auditado, o
   texto legítimo é descartado e a resposta degrada para o template
   determinístico. Toda redação que cite um KPI fracionário é rejeitada.

O efeito combinado é que `LLM_BACKEND=vertexai` entrega exatamente o mesmo
texto do `mock` — o caminho generativo nunca aparece em produção, e o defeito
passa despercebido por parecer "degradação graciosa".

## What Changes

1. **Extrator numérico** — `_PADRAO_NUMERO` passa a aceitar múltiplos grupos
   decimais (`142.304,12`, `142,304.12`, `0.018377065422352904`) e notação
   científica (`1.5e-7`), preservando intacta a regra que descarta códigos
   alfanuméricos de SKU (`C79-1588-010-38`).
2. **Contexto de redação** — os KPIs enviados ao modelo são serializados com
   precisão limitada, para não poluir o prompt com ruído de IEEE 754 nem
   convidar o modelo a repetir 17 casas. O conjunto auditado continua
   carregando o valor bruto **e** o arredondado, de modo que tanto a citação
   arredondada quanto a bruta sejam aceitas.
3. **Default do orquestrador** — `llm_model_orchestrator` passa de
   `gemini-2.5-pro` para `gemini-2.5-flash`, que está disponível no ambiente.
   A variável `LLM_MODEL_ORCHESTRATOR` continua configurável para ambientes
   com o tier Pro habilitado.
4. **Testes de regressão** — cobertura explícita dos quatro casos que falharam
   ou não estavam cobertos: float de alta precisão, milhar+decimal nos dois
   formatos, notação científica e SKU ao lado de número válido.

## Capabilities

### New Capabilities

Nenhuma. As duas correções restauram comportamento que as specs `llm-orchestration`
e `guardrails` já exigem; nenhum contrato novo é introduzido.

### Modified Capabilities

- `llm-orchestration`: ganha requisitos que fixam que a extração de números do
  texto redigido MUST reconhecer a mesma forma que o contexto pode exibir —
  incluindo decimais de várias casas e separadores de milhar —, que a precisão
  do contexto entregue ao modelo MUST ser limitada e auditada nas duas formas,
  e que o modelo configurado MUST estar disponível no ambiente.

## Impact

- **Arquivos alterados:** `src/kam_agent/adapters/llm_validation.py`
  (padrão do extrator), `src/kam_agent/agents/graph.py` (contexto de redação e
  conjunto auditado), `src/kam_agent/config.py` (default do orquestrador),
  `.env.example`, `README.md`, `openspec/project.md` (stack declarada).
- **Specs alteradas:** `llm-orchestration` (delta MODIFIED + ADDED).
- **Sem quebra de contrato de API:** `/chat` e `/health` mantêm formato e
  códigos de resposta. `DW_BACKEND=mock` e `LLM_BACKEND=mock` continuam
  produzindo byte a byte o comportamento atual.
- **Sem migração de dados nem mudança de dependências:** só código de borda.
- **Risco de falso negativo:** afrouxar o extrator não pode afrouxar o
  guardrail. Toda mudança é acompanhada de teste que prova que número
  inventado continua reprovando.