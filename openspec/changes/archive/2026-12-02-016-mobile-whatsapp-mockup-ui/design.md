# Design: Mockup Mobile do WhatsApp

## Contexto

`GET /simulador` serve um único arquivo autocontido
(`src/kam_agent/templates/whatsapp_simulator.html`, ~700 linhas) com HTML, CSS
e JS embutidos. A lógica de conversa — sessão, `POST /chat`, `POST /outreach`,
renderização de `**negrito**`, lightbox do card, presets de seller e seletor de
ocasião — está testada por contrato em `tests/unit/test_whatsapp_simulator.py`
e `tests/unit/test_enfase.py`, e a suíte afirma que a página não carrega
recurso externo.

A change é **de apresentação**. Nenhum endpoint, schema, regra de negócio ou
limiar muda. O risco real não é funcional, é de regressão silenciosa: reescrever
o layout e perder um seletor que o teste procura por string.

---

## D1 — Chassi de smartphone em CSS puro, com proporção fixa

**Decisão.** A moldura do aparelho é feita só com CSS (`border-radius`,
`box-shadow` em camadas para bezel e reflexo, `::before`/`::after` para os
botões laterais e a barra de gesto). Nenhuma imagem, nenhum SVG de moldura,
nenhuma biblioteca.

O aparelho usa `aspect-ratio: 9 / 19.5` e `height: min(760px, calc(100vh - 96px))`,
com `max-height` para nunca passar da janela. A **tela** é um container
`overflow: hidden` com altura fixa; a conversa scrolla **dentro** dela.

**Racional.** Uma moldura em imagem teria de existir em várias resoluções e
quebraria na primeira vez que o layout mudasse. Com proporção fixa e `overflow:
hidden` na tela, o chassi nunca é deformado pelo conteúdo — que é exatamente o
defeito que uma caixa `flex: 1` de página web tem hoje.

**Consequência aceita.** Em telas baixas (notebook 13"), o aparelho fica menor
que o ideal de demo. É preferível a rolar a página inteira durante a
apresentação: o chassi é o que fica visível, e o conteúdo rola dentro dele.

## D2 — Status bar com relógio real, ícones em SVG inline

**Decisão.** A status bar tem `id="status-hora"` atualizado por `setInterval`
de 30 s (não 1 s: o relógio mostra `HH:MM`, e um timer por segundo acorda a aba
à toa). Sinal, Wi-Fi e bateria são SVG inline com `aria-hidden="true"` — são
decoração de moldura, não informação para leitor de tela.

**Racional.** Relógio estático ("9:41") é o que todo mockup de Figma faz, e é
justamente o que denuncia que é mockup numa demo ao vivo. O custo de atualizar
é uma linha de JS.

## D3 — Cabeçalho com a Nath e o seller conectado, sem chamada nova

**Decisão.** O cabeçalho exibe avatar estilizado da Nath (monograma "N" em
círculo verde), nome `Nath · Netshoes` com selo verificado (SVG inline),
subtítulo `Atendendo: {nome fantasia}` e dois ícones decorativos (chamada,
menu). O nome fantasia vem de `data-nome` nos botões de preset — o dado já
está no rótulo de cada botão hoje (`11562 · Canguri Bikes`), só passa a ser
legível por máquina. Seller digitado manualmente exibe `Atendendo: seller
{id}`.

**Racional.** O nome do seller precisa estar **na tela do aparelho**, porque é
o que a plateia pergunta primeiro. Buscar o nome via `GET` novo custaria um
endpoint só para decoração; usar o rótulo do preset é determinístico e não
inventa dado — quando o nome não é conhecido, a página diz que é um seller por
id, em vez de inventar um nome.

O texto `KAM Virtual Netshoes` **continua** no HTML (no título da página e no
`aria-label` da região), porque um teste existente o procura e porque é o nome
do produto, não do personagem.

## D4 — Controles em painel lateral recolhível

**Decisão.** Os controles saem da faixa horizontal no topo e viram um painel
`<aside>` ao lado do aparelho, com três blocos rotulados:

1. **Seller** — os cinco presets (`#presets`, mesmos `data-seller`) e o campo
   livre (`#seller-livre`);
2. **Contato proativo** — o seletor de ocasião (`#ocasiao`, mesmos valores),
   o botão de destaque (`#contato-proativo`) e `#nova-conversa`;
3. **Perguntas rápidas** — os chips (`data-sugestao`), com as quatro sugestões
   atuais mais "Focar no primeiro ponto".

O painel tem um botão `#alternar-painel` que recolhe/expande, com
`aria-expanded` e `aria-controls`. O `#sessao-id` fica no rodapé do painel,
como informação de operação — não é conteúdo de conversa.

**Racional.** O `#contato-proativo` é a ação que a demo inteira existe para
mostrar; ele ganha peso visual de botão primário, e não de link de borda como
hoje. Recolher o painel é o que permite deixar o aparelho maior no projetor.

**Ordem no DOM: painel primeiro, aparelho depois.** No desktop o CSS põe o
painel à esquerda com `order` explícito; em telas estreitas ele empilha **em
cima** do aparelho, que é a ordem em que a demo acontece (escolhe o seller,
dispara, olha o aparelho).

## D5 — Conversa e compositor dentro da tela

**Decisão.** Os elementos `#conversa`, `#sugestoes` e o `<form id="compositor">`
passam a viver **dentro** do container da tela do aparelho, empilhados com
`flex-direction: column` e `min-height: 0` no meio rolável — o idioma do flexbox
para "o do meio rola, os outros não".

O card PNG usa `max-width: 100%` dentro do balão. A tela útil tem ~300 px CSS,
mas o PNG real tem 1200 px de largura (600 × `device_scale_factor` 2), então a
imagem reduzida continua nítida — melhor que hoje, em que o card aparece em
320 px dentro de uma caixa de 900 px com espaço desperdiçado dos dois lados.

O indicador de digitação passa a dizer **"Nath está digitando..."** num
`id="digitando"` (o id é preservado) com os três pontinhos animados ao lado.

## D6 — Preservação de contratos como requisito, não como cuidado

**Decisão.** Todos os ids e atributos hoje exercitados pela suíte continuam
existindo com a mesma semântica: `presets`, `seller-livre`, `sessao-id`,
`nova-conversa`, `contato-proativo`, `ocasiao`, `conversa`, `conversa-vazia`,
`mensagem`, `enviar`, `compositor`, `lightbox`, `lightbox-img`,
`lightbox-fechar`, `sugestoes`, `topo-seller`, `digitando`, `data-seller`,
`data-sugestao`, mais os literais `X-Seller-Id`, `X-Sessao`, `sessao_id` e a
regex de negrito `\*\*([^*\n]+)\*\*`.

**Racional.** O teste do simulador é de contrato servido, não de navegador: ele
afirma que a página contém o que faz o comportamento acontecer. Reescrever o
layout sem preservar esses nomes trocaria um teste por uma promessa.

## D7 — Responsividade em dois pontos de quebra

**Decisão.** `@media (max-width: 980px)` empilha painel e aparelho e solta a
altura fixa do aparelho para `auto` com `aspect-ratio` mantido;
`@media (max-width: 620px)` remove padding do `body` e reduz o aparelho ao
espaço disponível. O painel recolhido vira uma faixa compacta no topo.

**Racional.** 980 px é onde painel de 320 px + aparelho de ~420 px param de
caber lado a lado. Abaixo disso, empilhar é a única opção que não encolhe o
aparelho a ponto de o texto do balão ficar ilegível — que é o que hoje
acontece com a `.app` em 620 px.

---

## Riscos

| Risco | Mitigação |
| :--- | :--- |
| Regressão silenciosa de seletor | D6 lista os nomes; o teste existente roda sem alteração, e os novos testes cobrem os elementos do mockup |
| Aparelho deformado pelo conteúdo | `aspect-ratio` + `overflow: hidden` na tela + `min-height: 0` na área rolável |
| Relógio/ícones quebrando em navegador antigo | `aspect-ratio` e `clamp()` são amplamente suportados; o relógio cai no valor inicial se o timer falhar |
| Demo em projetor com pouco espaço vertical | `height: min(760px, calc(100vh - 96px))` e painel recolhível |
| Nome do seller inventado | `data-nome` só nos presets; seller livre diz `seller {id}` |