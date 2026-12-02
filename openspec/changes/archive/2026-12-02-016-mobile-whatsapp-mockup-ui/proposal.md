# Proposal: Mockup Mobile do WhatsApp com Painel de Demonstração

## Why

A 015 fechou o conteúdo: a Nath se apresenta, o produto aparece como
`Nome (SKU)`, três itens com o mesmo ajuste viram uma ação só, e a abertura
carrega o calendário comercial. O que falta é o **palco**. Hoje o simulador é
uma página de desenvolvedor: uma caixa branca de 900px com uma barra de
configuração em cima, um cabeçalho que diz "KAM Virtual Netshoes" e um
compositor colado embaixo. Funciona para testar; não funciona para demonstrar.

Concretamente, quatro problemas aparecem na hora de apresentar o protótipo:

1. **Não parece WhatsApp.** A conversa mora numa caixa de página web. O
   cabeçalho não mostra a Nath, não tem avatar, não tem selo, e a tela não tem
   status bar, câmera, botão físico nem barra de gesto. Numa apresentação
   executiva, o público vê um formulário, não um aplicativo.

2. **Os controles competem com a conversa.** Presets de seller, campo livre,
   seletor de ocasião, sessão, botão proativo e sugestões dividem a mesma faixa
   horizontal no topo. O olho de quem assiste vai para os botões, não para a
   mensagem — e em tela de projetor a barra quebra em três linhas.

3. **O card PNG é exibido menor do que poderia.** Dentro de uma caixa de 900px
   ele aparece em 320px, e o seller não lê o card na simulação. O card só ganha
   tamanho no lightbox, o que exige um clique extra no meio da demo.

4. **O nome do seller conectado não aparece no aparelho.** O cabeçalho diz
   "KAM Virtual Netshoes" e um `seller 10026` solto embaixo. Numa demo, quem
   assiste pergunta "de qual loja é isso?" e a resposta não está na tela.

## What Changes

1. **Chassi de smartphone como área principal.** A conversa passa a viver
   dentro de uma moldura de aparelho moderno: bezel escuro, cantos
   arredondados, reflexo sutil, botões físicos laterais decorativos, câmera
   frontal e barra de gesto inferior. A moldura tem proporção fixa de aparelho
   e nunca é deformada pelo conteúdo.

2. **Status bar e cabeçalho de aplicativo.** A tela do aparelho ganha relógio
   atualizado, sinal de rede, Wi-Fi e bateria no topo; abaixo, o cabeçalho do
   WhatsApp Business com avatar da **Nath**, nome **`Nath · Netshoes`** com
   selo verificado, o nome fantasia do seller conectado como subtítulo e
   ícones discretos de chamada e menu.

3. **Conversa e compositor dentro da tela.** Papel de parede do WhatsApp,
   balões com rabicho e sombra suave, `**negrito**` preservado, cards PNG
   exibidos na largura útil da tela (com clique para o lightbox em tela cheia),
   indicador de "Nath está digitando..." durante a chamada e barra inferior
   mobile com campo de mensagem e botão de envio.

4. **Painel lateral de controles de demonstração.** Os controles saem de cima
   da conversa e vão para um painel ao lado do aparelho: seletor de seller
   (cinco presets + campo livre), seletor de ocasião conectado ao parâmetro
   `ocasiao` do `POST /outreach`, botão em destaque "Simular contato proativo",
   botão "Nova conversa" e chips de perguntas sugeridas. O painel é recolhível.

5. **Layout responsivo.** Em telas largas, painel e aparelho lado a lado; em
   telas estreitas, empilhamento com o aparelho preservando a proporção.

## Capabilities

### Modified Capabilities

- `whatsapp-simulator`: a página passa a apresentar a conversa dentro de um
  mockup de smartphone — chassi, status bar, cabeçalho com a Nath e o seller
  conectado, conversa e compositor dentro da tela — e move os controles de
  demonstração para um painel lateral recolhível, com layout responsivo.

## Impact

- **Arquivos alterados:** `templates/whatsapp_simulator.html` (reescrita do
  layout e do CSS; a lógica de conversa é preservada), `docs/ARQUITETURA_TECNICA.md`
  (seção 6.5), `README.md` (quando menciona o simulador),
  `tests/unit/test_whatsapp_simulator.py` (novos elementos, contratos
  existentes preservados).
- **Contratos preservados:** todos os IDs e seletores hoje testados
  (`presets`, `seller-livre`, `sessao-id`, `nova-conversa`, `conversa`,
  `mensagem`, `lightbox`, `contato-proativo`, `ocasiao`, `data-seller`,
  `data-sugestao`), o envio de `X-Seller-Id` e `X-Sessao`, a renderização de
  `**negrito**` e o corpo `{ocasiao}` do `POST /outreach`.
- **Nenhuma mudança de backend.** A change é de interface: nenhum endpoint,
  schema, regra de negócio ou limiar muda.
- **Sem recurso externo.** A página continua autocontida — sem CDN, sem fonte
  remota, sem build —, o que é hoje garantido por teste.

## Non-Goals

- Mudar o conteúdo das mensagens, o plano proativo, o card ou qualquer regra de
  negócio.
- Trocar o canal: a página continua chamando `POST /chat` e `POST /outreach`
  pelo mesmo contrato.
- Suportar tema escuro do WhatsApp ou múltiplos aparelhos.
- Adicionar animação de abertura, som ou notificação do sistema.
- Depender de biblioteca de UI, framework de front-end ou etapa de build.