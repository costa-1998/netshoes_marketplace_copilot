# Tasks

## 1. Configuração dos novos backends

- [ ] 1.1 Adicionar `llm_backend: Literal["mock", "vertexai"] = "mock"` e `renderer_backend: Literal["mock", "playwright"] = "mock"` em `src/kam_agent/config.py`; verificar com `tests/unit/test_config.py` cobrindo valor válido, valor inválido e ausência (default `mock`).
- [ ] 1.2 Adicionar `LLM_BACKEND` e `RENDERER_BACKEND` ao `.env.example` com comentário explicando que `mock` roda offline; verificar que `Settings()` carrega os defaults sem essas variáveis definidas.

## 2. Porta e adapters de LLM

- [ ] 2.1 Implementar `src/kam_agent/ports/llm_port.py` com os contratos `InterpretacaoMensagem` (intenção, ferramenta, justificativa) e `RedacaoResposta` (texto) e o `Protocol` `LLMPort` (`@runtime_checkable`) expondo `interpretar(mensagem)` e `redigir(contexto)`, sem `id_seller` na assinatura; verificar com `tests/unit/test_ports_llm.py` que um stub que satisfaz o protocolo passa em `isinstance` e um objeto sem os métodos não.
- [ ] 2.2 Implementar `MockLLMAdapter` em `src/kam_agent/adapters/vertex_ai_adapter.py` reutilizando `rotear` para interpretar e um template para redigir (design D2); verificar com `tests/unit/test_llm_mock.py` que a interpretação é determinística e idêntica à de `rotear` para as mesmas mensagens.
- [ ] 2.3 Implementar `VertexAIAdapter` com `with_structured_output` usando `llm_model_orchestrator` para interpretar e `llm_model_specialists` para redigir, sem instanciar cliente no import; verificar com `tests/unit/test_llm_vertex.py` que a construção não abre conexão e que a falha do provedor é levantada como exceção tratável.
- [ ] 2.4 Implementar `validar_numeros_da_redacao(texto, valores_permitidos)` que extrai números do texto em português (`R$ 1.234,56` e `1234.56`) e reprova quando algum número não está no conjunto auditado (design D1); verificar com `tests/unit/test_llm_validacao_numerica.py` cobrindo número auditado (aceita), número inventado (reprova) e contagens estruturais 1–3 (aceitas).
- [ ] 2.5 Adicionar `build_llm_port(settings)` em `src/kam_agent/adapters/factory.py`; verificar com `tests/unit/test_factory.py` que `mock` devolve o adapter mock, `vertexai` devolve o adapter Vertex e valor desconhecido falha.

## 3. Porta e adapters de renderização

- [ ] 3.1 Implementar `src/kam_agent/ports/renderer_port.py` com o `Protocol` `RendererPort` (`@runtime_checkable`) expondo `renderizar(view_model) -> bytes | None`; verificar com `tests/unit/test_ports_renderer.py` que um stub que satisfaz o protocolo é aceito por `isinstance`.
- [ ] 3.2 Implementar `src/kam_agent/templates/recommendation_card.html` com layout de 600px contendo cabeçalho do seller (nome, reputação), KPIs da janela (GMV, conversão, rentabilidade) e os cards do Top 3 (badge de severidade, SKU filho, gargalo, ação, impacto em R$); verificar com `tests/unit/test_card_template.py` que o HTML gerado contém todos esses elementos para um view model preenchido.
- [ ] 3.3 Implementar `montar_view_model(estado)` em `src/kam_agent/adapters/card_renderer.py` achatando seller, KPIs e Top 3 em strings formatadas e cores por severidade, sem cálculo de negócio (design D5); verificar com teste que os valores do view model correspondem exatamente aos do estado auditado e que a ordem do Top 3 é preservada.
- [ ] 3.4 Implementar `JinjaCardRenderer` (renderiza HTML via Jinja2) e `PlaywrightCardRenderer` (HTML → PNG 600px, `device_scale_factor=2`, design D6) e `MockRenderer` (devolve `None`); verificar com teste de HTML sempre rodando e teste de PNG marcado `skipif` quando o Chromium não está disponível.
- [ ] 3.5 Adicionar `build_renderer_port(settings)` em `src/kam_agent/adapters/factory.py`; verificar com `tests/unit/test_factory.py` que `mock` e `playwright` resolvem os adapters corretos e valor desconhecido falha.

## 4. Grafo multi-agente

- [ ] 4.1 Adicionar `llm: LLMPort | None`, `renderer: RendererPort | None` e `card_png_base64: NotRequired[str | None]` ao `EstadoAgente` em `src/kam_agent/agents/state.py`; verificar com `tests/unit/test_agent_state.py` que o estado mínimo continua construível sem os campos novos.
- [ ] 4.2 Alterar `no_rotear` para usar `llm.interpretar` quando o LLM estiver disponível, com fallback para `rotear` quando a interpretação falhar ou vier fora do contrato (design D3); verificar com `tests/unit/test_graph_llm.py` cobrindo interpretação válida, interpretação inválida (cai no determinístico) e LLM ausente.
- [ ] 4.3 Garantir que `no_especialista` continua consumindo exclusivamente `diagnosticar_catalogo` e `simular_preco_sku`, sem o LLM como fonte de número; verificar com teste que um LLM que devolve valores divergentes não altera `recomendacoes` nem `diagnosticos` no estado.
- [ ] 4.3b Acionar `simular_preco_sku` quando a intenção roteada for `preco` (design D10): extrair o SKU da mensagem por heurística determinística e, sem match, usar o SKU de maior impacto de `PRECO_ACIMA_CONCORRENTE`; verificar com `tests/unit/test_graph_simulacao.py` cobrindo SKU mencionado, SKU ausente da mensagem (maior impacto) e intenção diferente de `preco` (simulador não acionado).
- [ ] 4.4 Adicionar o nó `renderizar` entre `consolidar` e `END` (design D4), populando `card_png_base64` apenas quando há recomendações e o renderer está disponível; verificar com `tests/unit/test_graph_render.py` cobrindo com recomendações (card presente), sem recomendações (card ausente) e renderer ausente.
- [ ] 4.5 Alterar `no_consolidar` para usar `llm.redigir` na resposta quando disponível e válido, com fallback para o template determinístico (design D1/D3); verificar com `tests/unit/test_graph_llm.py` que a resposta redigida não introduz número fora do auditado e que a falha de redação mantém a resposta do template.
- [ ] 4.6 Garantir que a execução com `LLM_BACKEND=mock` não abre conexão de rede; verificar com `tests/unit/test_graph.py` estendido para proibir `socket.connect` durante toda a execução.

## 5. API

- [ ] 5.1 Adicionar `card_png_base64: str | None = None` em `RespostaChat` em `src/kam_agent/api/schemas.py`; verificar com `tests/unit/test_api_schemas.py` que o campo é opcional e que a resposta sem card serializa com `null` sem quebrar os campos existentes.
- [ ] 5.2 Adicionar `obter_porta_llm` e `obter_porta_renderer` em `src/kam_agent/api/dependencies.py` resolvendo via factory; verificar com `tests/unit/test_api_dependencies.py` que cada backend devolve a implementação correta.
- [ ] 5.3 Alterar `POST /chat` em `src/kam_agent/api/routes.py` para propagar `card_png_base64` do estado para a resposta; verificar com `tests/unit/test_api_routes.py` cobrindo resposta com card, sem card e garantindo que os campos da 001/002 permanecem inalterados.
- [ ] 5.4 Atualizar `health` para reportar `llm_backend` e `renderer_backend` e nomear indisponibilidade quando o backend remoto não pode ser inicializado (design D8); verificar com `tests/unit/test_api_health.py` cobrindo os quatro backends e o caso de renderer `playwright` sem Chromium.

## 6. Integração e fechamento

- [ ] 6.1 Escrever `tests/integration/test_chat_com_card.py` executando `POST /chat` com `DW_BACKEND=mock`, `LLM_BACKEND=mock` e `RENDERER_BACKEND=mock` para o seller `10024`, verificando que a resposta textual retorna, que `card_png_base64` é `null` no backend mock e que o Top 3 é respeitado; verificar que o teste se auto-pula quando as fixtures estão ausentes.
- [ ] 6.2 Verificar retrocompatibilidade: rodar a suíte completa da 001 e da 002 sem alteração e confirmar zero falhas; verificar com `pytest` que nenhum teste existente precisou ser modificado.
- [ ] 6.3 Documentar no `README.md` como alternar `LLM_BACKEND` e `RENDERER_BACKEND`, como instalar o Chromium (`playwright install chromium`) e o que cada backend exige; verificar executando literalmente os comandos documentados.
- [ ] 6.4 Rodar `ruff check .`, `ruff format --check .`, `pytest` e `openspec validate 003-multi-agent-graph-and-renderer --strict` e corrigir todas as falhas; verificar que a suíte termina com zero falhas e zero erros de lint.