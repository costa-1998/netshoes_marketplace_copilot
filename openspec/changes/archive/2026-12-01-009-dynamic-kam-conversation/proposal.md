# Proposal: Conversa Dinâmica do KAM

## Why

O copiloto responde bem a "quais os principais gargalos?", mas não a
"qual meu principal produto?" nem a "qual o nome do SKU 206-0358-026-P". As
duas caem na mesma resposta de Top 3 recomendações, porque a intenção é
classificada como `padrao`, o especialista calcula gargalos de qualquer forma e
o redator recebe um contexto que só contém KPIs agregados e frases de
recomendação — sem nome de produto, sem SKU, sem ranking. O modelo não tem como
responder o que foi perguntado: o dado nem chega até ele.

A inspeção revelou três defeitos que se somam:

1. **Contexto cego.** `ContextoRedacao` não carrega catálogo: não há
   `nome_produto`, `sku_filho`, GMV por SKU, estoque nem flag 1P. Qualquer
   pergunta sobre produto é irrespondível.
2. **Validador numérico derruba toda redação real.** `extrair_numeros` lê
   `SKU 206-0246-068-6` como cinco números (`206`, `246`, `68`, `6`, `6`),
   porque o token não mistura letra e dígito como `C79-1588-010-38`. Esses
   números não existem no conjunto auditado e a validação reprova o texto —
   caindo no template fixo. Esse é o motivo estrutural do "despeja Top
   recomendações": com o LLM real, **toda** redação que cite um SKU numérico é
   descartada.
3. **Sem memória entre turnos.** A sessão resolve o dono, mas o grafo não lê
   nem grava histórico. "E qual o estoque dele?" não tem a que se referir.

## What Changes

1. **Contexto de catálogo no LLM.** `ContextoRedacao` passa a carregar uma
   lista de SKUs do seller (código, nome, GMV, unidades, preço, estoque,
   margem, flag 1P), formatada em pt-BR, com as duas representações (bruta e
   formatada) no conjunto auditado.
2. **Intenção `catalogo_sku` e `conversa`.** O roteador ganha as duas
   intenções, com regras semânticas ampliadas no fallback e instrução explícita
   no LLM. `catalogo_sku` responde consultas de produto/ranking/estoque/1P;
   `conversa` responde saudação e dúvida geral.
3. **Memória de turnos.** A rota carrega os últimos turnos da sessão no estado
   e grava cada turno (pergunta + resposta) ao final, com limite de tamanho.
4. **Prompts reescritos.** O redator responde a pergunta na primeira frase,
   em linguagem de KAM no WhatsApp, sem "Top recomendações:" quando a pergunta
   não pede recomendação. Os guardrails numéricos e o bloqueio de preço em 1P
   permanecem intactos.
5. **Card sob demanda.** O PNG só é renderizado para `diagnostico`, `preco` e
   resumo analítico — nunca para consulta pontual de SKU ou saudação.
6. **Validador numérico corrigido.** Códigos de SKU puramente numéricos
   passam a ser reconhecidos como identificadores.

## Capabilities

### New Capabilities

Nenhuma capability nova. A change torna a conversa existente capaz de responder
o que já se esperava dela.

### Modified Capabilities

- `llm-orchestration`: contexto de redação passa a incluir catálogo auditado;
  interpretação reconhece `catalogo_sku` e `conversa`; extração numérica
  reconhece SKU numérico como identificador.
- `agent-orchestration`: novas intenções no roteamento; estado transporta os
  turnos recentes; card condicionado à intenção.
- `session-memory`: a sessão passa a persistir turnos da conversa.
- `card-rendering`: card sob demanda, por intenção.
- `whatsapp-simulator`: a página passa a exibir conversa com memória do
  servidor.

## Impact

- **Arquivos alterados:** `ports/llm_port.py`, `agents/router.py`,
  `agents/graph.py`, `agents/state.py`, `adapters/vertex_ai_adapter.py`,
  `adapters/llm_validation.py`, `api/routes.py`, `domain/guardrails.py` (se
  necessário), `templates/whatsapp_simulator.html` (mensagem de contexto).
- **Sem mudança de contrato HTTP externo:** `/chat` e `/health` mantêm
  campos; a resposta passa a variar de conteúdo conforme a pergunta.
- **Sem dependência nova.**
- **Risco principal:** ampliar o contexto do LLM aumenta a chance de citação
  fora do auditado — mitigado pelo conjunto auditado que cresce junto.

## Non-Goals

- Roteamento por embeddings ou busca vetorial. O roteador continua LLM + regras.
- Histórico ilimitado. A sessão guarda um número limitado de turnos.
- Responder sobre SKU de outro seller. O catálogo continua escopado ao seller
  da sessão.
- Mudar o formato do card ou do template de recomendações.
- Autenticação de seller.