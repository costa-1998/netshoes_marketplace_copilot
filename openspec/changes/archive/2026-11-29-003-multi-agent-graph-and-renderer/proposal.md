# Proposal

## Why

As changes 001 e 002 entregaram um fluxo conversacional inteiramente determinístico: o roteador escolhe o especialista por palavra-chave e o especialista aplica os motores de consolidação e diagnóstico. Isso é auditável, mas não é conversacional — a resposta é uma lista gerada por template, não uma redação consultiva que interpreta o que o seller perguntou. Ao mesmo tempo, o seller Long Tail recebe o diagnóstico apenas como texto, sem o card visual que a constituição exige para consumo em WhatsApp.

Esta change adiciona as duas camadas que faltam — interpretação por LLM e renderização visual — sem abrir mão da garantia central das changes anteriores: **o LLM nunca toca em número**. Ele interpreta a pergunta, escolhe a ferramenta e redige a explicação; os valores, o ranking e os guardrails continuam vindo exclusivamente dos motores determinísticos.

## What Changes

- **Novo `src/kam_agent/ports/llm_port.py`**: `LLMPort` como `Protocol` com `runtime_checkable`, expondo uma operação de interpretação com Structured Output (Pydantic) e uma de redação, ambas sem expor `id_seller` como entrada do chamador.
- **Novo `src/kam_agent/adapters/vertex_ai_adapter.py`**: `VertexAIAdapter` com orquestrador (`gemini-2.5-pro`) e especialistas (`gemini-2.5-flash`) via ADC, e `MockLLMAdapter` determinístico para o CI.
- **`Settings` ganha `LLM_BACKEND`** aceitando `mock|vertexai`, default `mock`, validado na inicialização como os demais backends; a factory resolve a porta.
- **`src/kam_agent/agents/graph.py` (modificado)**: o grafo passa a ter roteamento por LLM com fallback determinístico e subagentes que consomem exclusivamente `diagnosticar_catalogo` e `simular_preco_sku`. A redação final é consultiva em português, mas os números vêm do estado auditado.
- **Novo `src/kam_agent/ports/renderer_port.py`**: `RendererPort` para gerar o card PNG.
- **Novos `src/kam_agent/adapters/card_renderer.py` e `templates/recommendation_card.html`**: renderização Jinja2 + Playwright (Chromium headless, 600px) e um renderer mock para testes rápidos.
- **`Settings` ganha `RENDERER_BACKEND`** aceitando `mock|playwright`, default `mock`.
- **`POST /chat` (modificado)**: a resposta ganha `card_png_base64: str | None`, preenchido só quando há recomendações. O campo é opcional e aditivo — os contratos e testes da 001 e 002 continuam válidos.

Fora de escopo: integração real com WhatsApp, autenticação de seller, e qualquer alteração nos motores de agregação, diagnóstico ou simulação — eles permanecem a única fonte de números.

## Capabilities

### New Capabilities

- `llm-orchestration`: contrato de interpretação e redação por LLM com fronteira rígida — o modelo decide intenção, ferramenta e texto, mas SHALL NOT produzir, alterar ou omitir valores numéricos, guardrails ou posições do Top 3, que vêm exclusivamente das ferramentas determinísticas; inclui resolução por backend e degradação para o caminho determinístico quando o LLM está indisponível.
- `card-rendering`: contrato de geração do card visual de recomendações a partir do estado consolidado — cabeçalho do seller, KPIs da janela e Top 3 com severidade, SKU filho, gargalo, ação e impacto — com resolução por backend e ausência de card quando não há recomendações.

### Modified Capabilities

- `agent-orchestration`: o roteamento deixa de ser exclusivamente determinístico por palavra-chave e passa a aceitar interpretação por LLM, mantendo o caminho determinístico como fallback obrigatório; o especialista passa a consumir as ferramentas auditadas e a redação final é consultiva. A execução offline permanece um requisito — com `LLM_BACKEND=mock`, nenhuma chamada de rede ocorre.
- `chat-api`: a resposta de conversa passa a carregar opcionalmente o card renderizado em base64, sem alterar os campos existentes nem a obrigatoriedade da resposta textual.

## Impact

- **Código**: cria `ports/llm_port.py`, `ports/renderer_port.py`, `adapters/vertex_ai_adapter.py`, `adapters/card_renderer.py` e `templates/`; estende `config.py`, `adapters/factory.py`, `agents/state.py`, `agents/graph.py`, `api/schemas.py`, `api/routes.py`, `api/dependencies.py` e `.env.example`. `domain/` não muda e continua sem dependência de GCP.
- **Dependências**: nenhuma nova em `pyproject.toml` — `langchain-google-vertexai`, `google-genai`, `jinja2` e `playwright` já estão declarados.
- **Configuração**: duas variáveis novas, ambas com default seguro (`LLM_BACKEND=mock`, `RENDERER_BACKEND=mock`). Com os defaults, a aplicação roda offline e o CI não precisa de credencial GCP nem do binário do Chromium.
- **Sistemas externos**: Vertex AI só é chamado com `LLM_BACKEND=vertexai` e ADC presente. Playwright só é usado com `RENDERER_BACKEND=playwright` e o Chromium instalado; os testes unitários usam o renderer mock e o teste de PNG se auto-pula quando o navegador não está disponível.
- **Riscos e premissas conhecidas**:
  - O LLM é uma superfície de risco: a mitigação é estrutural, não textual — o modelo recebe o resultado auditado como dado imutável e devolve apenas texto e uma escolha de ferramenta validada por schema.
  - Structured Output reduz, mas não elimina, variação de formato. Toda saída do LLM é validada por Pydantic; falha de validação degrada para o caminho determinístico, nunca para erro ao usuário.
  - O PNG adiciona latência (Chromium headless). Por isso é opcional na resposta e o backend default é `mock`.