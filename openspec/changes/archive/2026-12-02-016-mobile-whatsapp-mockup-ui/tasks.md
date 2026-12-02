# Tasks

## 1. Chassi e tela do aparelho (design D1/D2)

- [x] 1.1 Reestruturar o HTML: `body` → `.palco` (painel + aparelho), com o aparelho em `.aparelho` e a tela em `.tela`.
- [x] 1.2 CSS do chassi: bezel escuro, cantos arredondados, reflexo sutil, `aspect-ratio` de aparelho e `height: min(760px, calc(100vh - 96px))`.
- [x] 1.3 Botões físicos laterais decorativos e barra de gesto inferior em CSS puro (`::before`/`::after`), com `aria-hidden`.
- [x] 1.4 Câmera frontal e barra de status com `id="status-hora"` e ícones SVG inline de sinal, rede sem fio e bateria.
- [x] 1.5 JS: atualizar `#status-hora` com o horário do dispositivo a cada 30 s, sem quebrar se o timer falhar.

## 2. Cabeçalho do aplicativo (design D3)

- [x] 2.1 Avatar estilizado da Nath (monograma), nome `Nath · Netshoes` com selo de verificação em SVG inline.
- [x] 2.2 Subtítulo com o nome da loja conectada; `data-nome` nos cinco presets e fallback `Atendendo: seller {id}` para seller livre.
- [x] 2.3 Ícones decorativos de chamada e menu; manter o literal `KAM Virtual Netshoes` no `title` e no `aria-label` (contrato de teste existente).
- [x] 2.4 `definirSeller` passa a atualizar o subtítulo do aparelho além do `#topo-seller`.

## 3. Conversa e compositor dentro da tela (design D5)

- [x] 3.1 Mover `#conversa`, `#sugestoes` e `#compositor` para dentro da tela do aparelho, com `min-height: 0` na área rolável.
- [x] 3.2 Papel de parede do WhatsApp, balões com rabicho e sombra suave, largura máxima relativa à tela.
- [x] 3.3 Card PNG com `max-width: 100%` dentro do balão, clique abrindo o lightbox em tela cheia.
- [x] 3.4 Indicador de digitação com o texto "Nath está digitando..." mantendo `id="digitando"`.

## 4. Painel lateral de controles (design D4)

- [x] 4.1 `<aside id="painel">` com os três blocos: Seller, Contato proativo e Perguntas rápidas.
- [x] 4.2 Mover `#presets`, `#seller-livre`, `#ocasiao`, `#contato-proativo`, `#nova-conversa`, `#sessao-id` e `#sugestoes` para o painel, preservando todos os ids e `data-*`.
- [x] 4.3 Botão `#alternar-painel` com `aria-expanded` e `aria-controls`, alternando a classe de recolhimento.
- [x] 4.4 `#contato-proativo` com peso visual de ação principal; acrescentar a sugestão "Focar no primeiro ponto".

## 5. Responsividade (design D7)

- [x] 5.1 `@media (max-width: 980px)`: empilhar painel e aparelho, painel acima, aparelho com altura automática e `aspect-ratio` mantido.
- [x] 5.2 `@media (max-width: 620px)`: remover padding do `body`, ajustar o aparelho ao espaço disponível, sem rolagem horizontal.
- [x] 5.3 Verificar que o `lightbox` continua cobrindo a tela inteira acima do chassi (`z-index`).

## 6. Testes

- [x] 6.1 Manter intactos os testes existentes de `tests/unit/test_whatsapp_simulator.py` e `tests/unit/test_enfase.py` — todos os ids e literais preservados.
- [x] 6.2 Novos testes do mockup: moldura do aparelho, barra de status, cabeçalho com a Nath e o selo, subtítulo da loja, `data-nome` nos presets, painel e botão de recolhimento.
- [x] 6.3 Teste de layout responsivo: presença das duas media queries e ausência de recurso externo (já coberto, reafirmar).
- [x] 6.4 Teste de que a tela do aparelho contém a conversa e o compositor, e de que o painel contém os controles.

## 7. Documentação e validação

- [x] 7.1 Atualizar `docs/ARQUITETURA_TECNICA.md` (seção 6.5) e `README.md` com o mockup e o painel.
- [x] 7.2 `ruff check .` e `ruff format --check .` limpos.
- [x] 7.3 `pytest` verde, sem teste removido — apenas adaptado.
- [x] 7.4 `openspec validate 016-mobile-whatsapp-mockup-ui --strict` e `openspec validate --all --strict`.
- [x] 7.5 Inspeção visual com backends reais em `http://127.0.0.1:8000/simulador`: chassi, status bar, cabeçalho, contato proativo com ocasião, card na largura da tela e lightbox.
- [x] 7.6 Arquivar a change com `openspec archive 016-mobile-whatsapp-mockup-ui --yes`.