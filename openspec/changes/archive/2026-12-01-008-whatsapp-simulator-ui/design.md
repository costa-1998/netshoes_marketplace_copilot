# Design

## Context

Ver `proposal.md` — Why. O que condiciona o desenho:

- O contrato do `/chat` já basta para o simulador: `POST /chat` aceita
  `X-Seller-Id` e `X-Sessao`, e devolve `resposta`, `sessao_id`, `especialista`,
  `total_recomendacoes` e `card_png_base64`. A tela não precisa de endpoint
  novo — precisa de um cliente que use os headers certos.
- `_resolver_sessao` (`api/routes.py`) tem quatro caminhos; dois deles importam
  aqui: com chave + seller reaproveita a sessão, e sem chave com seller gera
  uma nova. Mandar `X-Sessao` **e** `X-Seller-Id` é o caminho que mantém a
  mesma sessão; mandar só a sessão deixa o servidor inferir o dono.
- **O grafo não lê o histórico.** `executar` monta o estado inicial só com
  `id_seller`, `mensagem`, `correlation_id` e as portas; nenhum nó lê turnos
  anteriores, e a rota só faz `ler_ou_criar`, nunca `gravar` do resultado. A
  sessão hoje serve para resolver o dono, não para dar memória ao agente. O
  simulador não pode, portanto, prometer continuidade de raciocínio — apenas
  reenvio correto do identificador.
- A aplicação roda em Cloud Run com `--allow-unauthenticated` e serve o `/docs`
  por padrão. Servir uma página estática no mesmo processo é aditivo e não
  muda o contrato existente.
- `pyproject.toml` já declara `artifacts = ["src/kam_agent/templates/*.html"]`
  (change 007), então um template novo no mesmo diretório entra no wheel pela
  mesma garantia.
- A base de dados tem cinco sellers: `10024`, `10026`, `11562`, `14861`,
  `30844` (`tests/fixtures/seller_master.csv`). Presets fora dessa lista
  abririam uma conversa sem dados.

## Goals / Non-Goals

**Goals**

- Um cliente de demonstração que exercite o ciclo multi-turno real, com card.
- Zero dependência externa e zero passo de build.
- A rota nova convive com as existentes sem alterá-las.

**Non-Goals**

- Ver proposal — Non-Goals. Em especial: nada de streaming, auth ou webhook.

## Decisions

### D1 — Página estática servida pela API, não um app separado

**Decisão.** Um único arquivo HTML em `src/kam_agent/templates/`, devolvido por
`GET /simulador` como `HTMLResponse`.

**Racional.** O simulador precisa falar com o `/chat`; servido pela mesma
origem, não há CORS, não há configuração de base URL e a página acompanha o
deploy da API — a imagem publicada já traz a tela. Um app separado (Vite,
React) adicionaria Node, build e um segundo artefato de deploy para exibir o
que a API já devolve.

**Alternativas consideradas.**

- *Página estática em `deploy/` ou `static/` com `StaticFiles`.* Funciona, mas
  `StaticFiles` precisa montar diretório e a página não fica no pacote Python
  por padrão. O diretório `templates/` já é declarado em `artifacts`; reaproveitá-lo
  mantém a garantia de empacotamento num lugar só. Descartado.
- *App React/Vite.* Custo desproporcional: Node no CI, build, CORS, e um
  segundo serviço para hospedar. Descartado.

### D2 — Sem CDN, CSS e JS embutidos

**Decisão.** Todo o CSS num `<style>` e todo o JS num `<script>` do próprio
arquivo. Nenhum `src=` ou `href=` externo.

**Racional.** O ambiente de demonstração não pode depender de rede externa nem
de CDN disponível; uma tela que carrega sem fonte ou sem ícone parece quebrada.
Além disso, `--allow-unauthenticated` num Cloud Run exposto não deve puxar
terceiros. Sem passo de build, o arquivo versionado é o arquivo servido — o que
está no teste é o que está em produção.

### D3 — Sessão no cliente por `X-Sessao`, seller por `X-Seller-Id`

**Decisão.** O `sessao_id` devolvido pelo servidor é guardado em variável JS e
reenviado em todo turno junto de `X-Seller-Id`. "Nova conversa" descarta o
`sessao_id` local (e portanto o próximo envio não leva `X-Sessao`), fazendo o
servidor criar uma sessão nova.

**Racional.** É o caminho 1 de `_resolver_sessao` (chave + seller), o que
garante que o segundo turno caia na mesma sessão. Reiniciar não precisa de
endpoint: deixar de enviar `X-Sessao` já produz sessão nova no servidor.

**Limite explícito.** A continuidade aqui é de *sessão*, não de *contexto*: o
servidor devolve o mesmo identificador, mas o grafo processa cada mensagem
isoladamente (ver Context). O simulador exibe o histórico no navegador porque
é ele quem guarda as mensagens; não há expectativa de o agente "lembrar" — isso
exigiria carregar o histórico no estado e é Non-Goal desta change.

**Ponto de atenção.** Não usar `localStorage` para o `sessao_id`: uma sessão que
sobrevive ao recarregamento faria a tela mostrar conversa vazia mas continuar o
histórico antigo — confusão pior que recomeçar. O estado vive na memória da
página (ver Non-Goals).

### D4 — Redirecionar `/` para `/simulador`, não servir a página na raiz

**Decisão.** `GET /` responde `307` para `/simulador`; a página é servida em
`GET /simulador`.

**Racional.** A raiz é o que alguém digita para "ver o serviço". Um redireciona-
mento mantém a URL canônica única (`/simulador`) e deixa espaço para uma futura
página de status na raiz sem quebrar links. `307` preserva o método, embora na
prática seja só `GET`.

### D5 — Renderização do card como `<img data:>` e lightbox próprio

**Decisão.** `card_png_base64` é exibido num `<img src="data:image/png;base64,...">`;
clicar abre um overlay com a mesma imagem em tamanho cheio.

**Racional.** O servidor já entrega o PNG pronto; decodificar e re-renderizar no
cliente seria trabalho perdido. `data:` URI evita endpoint extra para a imagem.
O overlay é um `div` com `position: fixed` — sem biblioteca de modal.

### D6 — Formatação mínima e segura no cliente

**Decisão.** Quebras de linha viram `<br>`, e `*texto*` vira `<strong>`. Todo o
resto é inserido como texto (via `textContent`/escape), nunca como HTML cru.

**Racional.** O texto vem do LLM e não é confiável para `innerHTML` direto. Um
escape antes de aplicar só as duas substituições acima dá a formatação que o
WhatsApp usa no essencial sem abrir a página a injeção. É a razão de existir um
helper de escape no JS em vez de `innerHTML = resposta`.

### D7 — Presets a partir da base real

**Decisão.** Os botões de preset usam os cinco sellers presentes em
`tests/fixtures/seller_master.csv` (`10024`, `10026`, `11562`, `14861`,
`30844`), com o nome do seller no rótulo, e um input livre ao lado.

**Racional.** Preset que não existe na base demonstra um erro em vez do produto.
O input livre continua disponível para testar IDs arbitrários (incluindo o
comportamento de seller sem dados).

## Risks / Trade-offs

- **Página sem auth expõe o `/chat`.** Já era verdade antes da change: a API é
  `--allow-unauthenticated`. O simulador não piora a superfície; apenas a torna
  visível. Fica registrado em Non-Goals.
- **Teste de HTML por substring é frágil.** O teste de `/simulador` afirma a
  presença de elementos-âncora (ids/estruturas), não de layout. É o suficiente
  para pegar "a rota sumiu" ou "o template não veio", sem engessar o CSS.
- **Card grande em base64 no corpo.** Já é o comportamento atual do `/chat`; a
  tela só o exibe. Sem mudança de custo.

## Migration Plan

Aditiva: nenhuma migração. Deploy é o `deploy/deploy.sh` de sempre; a imagem
passa a conter o template. Rollback é reverter a change.

## Open Questions

Nenhuma que bloqueie a implementação. A lista de presets foi decidida com o
usuário (D7).