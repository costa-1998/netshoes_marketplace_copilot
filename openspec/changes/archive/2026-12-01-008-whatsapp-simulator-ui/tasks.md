# Tasks

## 1. Página do simulador (design D1/D2)

- [x] 1.1 Criar `src/kam_agent/templates/whatsapp_simulator.html` como HTML5 autocontido: CSS num `<style>` e JS num `<script>`, sem `src`/`href` externos; verificar com `grep -nE '(src|href)="https?://'` sem resultados.
- [x] 1.2 Implementar a barra de configuração: presets dos sellers `10024`, `10026`, `11562`, `14861`, `30844` com o nome do seller no rótulo, input livre de `X-Seller-Id`, exibição do `sessao_id` atual e botão "Nova conversa".
- [x] 1.3 Implementar a área de chat: cabeçalho "KAM Virtual Netshoes", balões distintos para seller e agente, formatação de quebra de linha e `*ênfase*`, e indicador de "digitando...".
- [x] 1.4 Implementar o envio ao `POST /chat` com os headers `X-Seller-Id` e, quando houver, `X-Sessao`; guardar o `sessao_id` devolvido (design D3) e limpar a sessão em "Nova conversa".
- [x] 1.5 Implementar a exibição do `card_png_base64` como `<img>` com lightbox ao clicar (design D5), a tag discreta do `especialista`, e o caso de resposta sem card.
- [x] 1.6 Implementar o helper de escape do texto do agente antes de aplicar formatação, de modo que marcação vinda do servidor seja exibida como texto (design D6).
- [x] 1.7 Implementar os botões de sugestões rápidas que disparam a primeira mensagem com um clique.

## 2. Rota da página (design D4)

- [x] 2.1 Expor `GET /simulador` em `src/kam_agent/api/app.py` devolvendo o template como `HTMLResponse`, lendo o arquivo do pacote (não de caminho absoluto do checkout).
- [x] 2.2 Redirecionar `GET /` para `/simulador` com `RedirectResponse` (307).
- [x] 2.3 Confirmar que `/health`, `/chat` e `/docs` continuam respondendo como antes.

## 3. Empacotamento (design D1)

- [x] 3.1 Confirmar que `whatsapp_simulator.html` entra no wheel pela declaração `artifacts = ["src/kam_agent/templates/*.html"]` do `pyproject.toml`; ajustar só se necessário.
- [x] 3.2 Adicionar em `tests/unit/test_packaging.py` um caso que afirma a presença de `kam_agent/templates/whatsapp_simulator.html` no wheel construído.

## 4. Testes (design D2/D3)

- [x] 4.1 Criar `tests/unit/test_whatsapp_simulator.py` com `GET /simulador` → 200, `text/html` e presença dos elementos-âncora (configuração de seller, área de chat, lightbox, botão de nova conversa).
- [x] 4.2 Testar `GET /` → redirecionamento para `/simulador`.
- [x] 4.3 Testar que `GET /health` e `POST /chat` seguem respondendo com sucesso após a adição da rota.

## 5. Fechamento

- [x] 5.1 Rodar `ruff check .` e `ruff format --check .`.
- [x] 5.2 Rodar `pytest`.
- [x] 5.3 Rodar `openspec validate 008-whatsapp-simulator-ui --strict`; marcar os checkboxes `[x]`.