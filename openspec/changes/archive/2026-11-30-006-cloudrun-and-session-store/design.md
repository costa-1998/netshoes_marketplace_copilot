# Design

## Context

Ver `proposal.md` — Why. O estado atual que condiciona o desenho:

- `SessionMemoryPort` tem três métodos (`ler`, `gravar`, `apagar`) e o estado é
  um `dict[str, Any]` opaco. A chave é uma string qualquer; o `id_seller` mora
  **dentro** do dict, não na chave.
- `InMemorySessionAdapter` guarda `dict[chave, (timestamp, estado)]` com
  `time.monotonic()`. Não serve em produção por dois motivos: o relógio é
  monotônico (não comparável entre instâncias) e o dicionário é local ao
  processo.
- `_resolver_sessao` em `api/routes.py` já lê o `id_seller` do estado da sessão
  e o grava de volta. É o único ponto que conhece a chave.
- A `RespostaChat` não tem campo de sessão. O cliente que não manda `X-Sessao`
  recebe um UUID que nunca vê.
- Não há `Dockerfile`. O Chromium do Playwright é baixado por
  `playwright install chromium`, que por si só não instala as bibliotecas de
  sistema (`--with-deps`).

## Goals / Non-Goals

**Goals**

- Estado de sessão que sobrevive a restart e é compartilhado entre instâncias.
- Chave de sessão ligada ao seller, não só um dict com o seller dentro.
- Cliente consegue continuar a conversa sem ter inventado um identificador.
- Imagem única que roda em Cloud Run com card funcionando.

**Non-Goals**

- Autenticação. Ver proposal — Non-Goals.
- Reduzir o tamanho da imagem ao mínimo. Prioriza-se funcionar a otimizar.
- Escolher a região ou a política de escala do Cloud Run.

## Decisions

### D1 — Renomear a porta de `SessionMemoryPort` para `SessionStorePort`

**Decisão.** O contrato passa a se chamar `SessionStorePort`, e o adapter
default vira `MemorySessionStore`.

**Racional.** "Memory" nomeia uma implementação, não um contrato — e o próprio
`project.md` já dizia "pronto para migração futura". Com duas implementações, o
nome antigo passa a mentir: `FirestoreSessionStore` não é memória. O rename é
mecânico e localizado (11 arquivos), e fazê-lo agora custa menos que conviver
com o nome errado.

**Alternativas consideradas.**

- *Manter `SessionMemoryPort` e só adicionar o Firestore.* Zero churn, mas
  perpetua um nome que contradiz a segunda implementação. Descartado.
- *Criar `SessionStorePort` novo e manter o antigo como alias.* Duas portas
  para o mesmo contrato convidam a divergirem. Descartado.

**Nota de execução.** O rename inclui arquivos de teste e a spec; é uma
mudança ampla em número de arquivos e rasa em risco, porque o Python resolve
tudo em import.

### D2 — A chave da sessão carrega o seller; o estado não é a fonte de verdade

**Decisão.** No Firestore, a chave do documento passa a ser
`sessao/{sessao_id}` com um campo `seller_id` gravado na criação. Toda leitura
confere `seller_id` do documento contra o seller da requisição.

**Racional.** Hoje o isolamento depende de o chamador lembrar de checar o
`id_seller` dentro do dict. Isso funciona porque só há um chamador, mas é uma
regra que vive na cabeça de quem chama. Pondo o seller na leitura da porta,
o isolamento passa a ser garantido pelo armazenamento — que é onde a spec
`session-memory` diz que ele deve estar.

**Alternativas consideradas.**

- *Compor a chave como `{seller_id}:{sessao_id}`.* Isola por construção e
  dispensa a checagem. Mas torna a chave do cliente dependente do seller, e o
  cliente já recebe `sessao_id` — se ele trocar o seller, a sessão
  simplesmente deixa de existir em vez de ser recusada explicitamente.
  Descartado: falha silenciosa é pior que recusa.
- *Manter a checagem no chamador.* Deixa a garantia fora da camada que a spec
  nomeia. Descartado.

### D3 — Leitura-ou-criação como método da porta

**Decisão.** A porta ganha `ler_ou_criar(chave, id_seller) -> dict`. Os três
métodos existentes permanecem.

**Racional.** O fluxo faz exatamente isso: "lê a sessão; se não existe, cria
com o seller; grava". Fazer isso em três chamadas de porta significa que o
adapter remoto faz três round-trips e que a lógica de "criar se ausente" fica
no chamador — onde cada novo chamador a reimplementa. No Firestore, a operação
cabe numa transação.

**Alternativas consideradas.**

- *Só `ler`/`gravar`, com o chamador decidindo.* É o desenho atual; funciona
  porque há um chamador. Não escala e não é atômico no backend remoto.
  Descartado.
- *Devolver um objeto de sessão tipado em vez de `dict`.* Mais limpo, mas
  amplia a mudança para todo o fluxo e o estado do grafo já é um `TypedDict`.
  Descartado nesta change; fica como candidato futuro.

### D4 — `sessao_id` na resposta e no header, ambos aditivos

**Decisão.** `RespostaChat` ganha `sessao_id: str`, e a rota devolve o mesmo
valor no header `X-Sessao`.

**Racional.** O corpo é o que o cliente tipado lê; o header é o que um cliente
HTTP genérico (ou um proxy) reaproveita sem parsear JSON. Devolver nos dois
custa uma linha e atende os dois estilos. Ambos são **aditivos**: nenhum campo
existente muda, e `Settings`/schemas continuam aceitando as mesmas
requisições.

**Risco de compatibilidade.** Os testes da 001–005 não verificam o conjunto
exato de campos da resposta (conferi `test_api_routes.py`), então um campo novo
não os quebra. O teste `test_sem_sessao_nem_seller_erro_controlado` continua
válido: sem seller **e** sem sessão, a rota ainda erra — criar sessão não
inventa seller.

**Alternativas consideradas.**

- *Só header.* Clientes que só leem JSON perdem a informação. Descartado.
- *Só corpo.* Perde o reaproveitamento natural do header. Descartado.
- *Exigir que o cliente mande `X-Sessao`.* É o comportamento atual e é
  exatamente o problema. Descartado.

### D5 — `MemorySessionStore` preserva `time.monotonic`

**Decisão.** O adapter em processo continua usando relógio monotônico e
injetável; só o Firestore usa tempo de parede.

**Racional.** Monotônico é imune a ajuste de relógio e é o certo para medir
intervalo dentro de um processo. O Firestore precisa de tempo de parede porque
o TTL é comparado entre instâncias e persistido no documento. Trocar o adapter
em memória para tempo de parede não traria benefício e quebraria os testes que
injetam relógio falso.

### D6 — TTL aplicado nos dois lados

**Decisão.** No Firestore, o documento grava `expira_em` (epoch) e a leitura
descarta o que já venceu; a política de TTL nativa do Firestore, se configurada,
é defesa em profundidade, não a garantia.

**Racional.** A spec exige que a expiração seja verificada na leitura. Se
dependesse só da política nativa, haveria uma janela em que o documento vencido
ainda é servido — e a política nativa não existe em emulador nem em teste.

### D7 — `Dockerfile` multi-stage com Chromium e usuário sem privilégio

**Decisão.** Dois estágios: `builder` instala as dependências Python num venv;
`runtime` copia o venv, instala as bibliotecas de sistema do Chromium e o
navegador, e roda como usuário `app` (UID não-root).

**Racional.** O estágio de build carrega compilador e cache do pip, que não
devem ir para a imagem final. O Chromium precisa de `playwright install
--with-deps chromium` para trazer as libs de sistema; sem `--with-deps` o
navegador instala mas não abre.

**Ponto de atenção.** `playwright install --with-deps` exige root — por isso
roda no estágio de build/instalação, antes do `USER app`. Instalar o navegador
como não-root deixaria o cache em `~app/.cache/ms-playwright`, que é o que se
quer em runtime; a ordem importa e está explícita no Dockerfile.

**Alternativas consideradas.**

- *Imagem oficial `mcr.microsoft.com/playwright/python`.* Traz tudo pronto,
  mas é grande e amarra a versão do Python à da imagem. Descartado: o controle
  do multi-stage é maior e a base slim é mais previsível.
- *Renderizar o card fora do processo (serviço separado).* Resolveria o
  tamanho, mas adiciona um salto de rede e um serviço a operar. Descartado
  nesta change.

### D8 — Deploy por script com `gcloud run deploy --source`

**Decisão.** Um script em `deploy/deploy.sh` que faz build e deploy com
`gcloud run deploy --source .`, mais um manifesto com as variáveis de ambiente
e os limites.

**Racional.** `--source` usa o Cloud Build para construir a imagem a partir do
`Dockerfile` e evita que o operador precise versionar a imagem num registry
manualmente. O manifesto documenta o que precisa estar setado, sem esconder a
configuração num comando longo.

**Alternativas consideradas.**

- *`cloudbuild.yaml` com pipeline completo.* Mais correto a longo prazo, mas
  é CI/CD, que está fora do escopo declarado. Descartado.
- *Deploy manual documentado só no README.* Repetível só na memória de quem
  leu. Descartado.

## Risks / Trade-offs

- **[Rename toca 11 arquivos]** → É mecânico e o Python falha alto em import
  errado; a suíte cobre. O risco real é esquecer um import em teste, que o
  `pytest` pega na hora.
- **[`google-cloud-firestore` engorda a imagem]** → Aceito: é o serviço
  gerenciado já disponível no projeto. Reduzir é otimização posterior.
- **[Sessão remota adiciona latência por turno]** → Uma leitura e uma escrita
  por requisição, contra 15–20 s de LLM. Irrelevante na prática.
- **[`sessao_id` na resposta é superfície nova]** → Não é segredo nem
  autenticação: conhecer o id não dá acesso, porque o isolamento por seller é
  verificado no armazenamento (D2). Vale registrar que, sem autenticação real,
  quem souber o id **e** o seller passa — é a limitação já declarada em
  Non-Goals.
- **[Firestore em emulador vs. real]** → Os testes unitários usam cliente
  dublado; um teste de integração opcional cobre o real, pulado sem credencial.
  Sem isso, a diferença entre emulador e produção só apareceria no deploy.
- **[Porta 8080 hardcoded]** → O Dockerfile expõe 8080 e o processo lê `PORT`
  com default 8080; o Cloud Run injeta `PORT`. Documentado no README.

## Migration Plan

1. Deploy com `MEMORY_BACKEND=memory` — comportamento idêntico ao atual, só com
   o campo `sessao_id` a mais na resposta.
2. Criar a coleção `sessoes` no Firestore e conceder `datastore.user` à service
   account do Cloud Run.
3. Trocar para `MEMORY_BACKEND=firestore` e verificar o `/health`.
4. Rollback: voltar `MEMORY_BACKEND=memory`. Não há dado a migrar; sessões em
   memória simplesmente não existem depois do restart, como hoje.

## Open Questions

Nenhuma que bloqueie a implementação. A escolha entre Firestore nativo e modo
Datastore fica para o operador no momento do deploy e não muda o código: o
adapter usa a API de documentos do Firestore.