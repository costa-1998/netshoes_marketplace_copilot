# Proposal: Cloud Run e Armazenamento de Sessão

## Why

O copiloto funciona localmente com os três backends reais, mas não pode ser
implantado como está, por três bloqueios independentes:

1. **A sessão morre com o processo.** `InMemorySessionAdapter` guarda o estado
   num dicionário do processo. O Cloud Run escala horizontalmente e recicla
   instâncias, então o turno 2 pode cair numa instância que nunca viu o turno 1.
   O seller perde o fio da conversa sem receber erro — o pior modo de falha.
2. **O cliente não consegue continuar a conversa.** `RespostaChat` não devolve
   identificador de sessão algum. Quem inicia sem `X-Sessao` recebe um UUID
   gerado no servidor e nunca o vê; não há como referenciar a sessão no turno
   seguinte. Hoje isso só funciona porque o cliente manda `X-Seller-Id` toda
   vez, o que resolve o seller mas não o histórico.
3. **Não existe artefato de deploy.** Não há `Dockerfile`. O card depende de
   Chromium headless, que não vem no Python slim, e o Playwright precisa de um
   conjunto específico de bibliotecas de sistema.

## What Changes

1. **Porta de sessão renomeada e ampliada.** `SessionMemoryPort` passa a
   `SessionStorePort` (o nome "memory" descreve a implementação, não o
   contrato). A interface ganha a leitura-ou-criação que o fluxo precisa e
   mantém `ler`/`gravar`/`apagar`.
2. **Dois adapters.** `MemorySessionStore` (default, mesmo comportamento de
   hoje, para teste e desenvolvimento) e `FirestoreSessionStore` (produção:
   sobrevive a restart e a múltiplas instâncias). Seleção por
   `MEMORY_BACKEND=memory|firestore`.
3. **Isolamento por seller e TTL explícitos.** A chave da sessão deixa de ser
   opaca: o documento carrega o `seller_id` e a leitura confere que o seller
   pedido é o dono da sessão. O TTL é aplicado no armazenamento e verificado na
   leitura, para não depender só da política de expiração do Firestore.
4. **Identificador de sessão na resposta.** `POST /chat` devolve `sessao_id` no
   JSON e no header `X-Sessao`. É aditivo: nenhum campo existente muda de tipo
   ou obrigatoriedade, e os testes da 001–005 continuam passando.
5. **Health check da sessão.** Com `MEMORY_BACKEND=firestore`, o `/health`
   confirma que o armazenamento responde e degrada nomeando a dependência.
6. **`Dockerfile` multi-stage** com Chromium para Playwright, porta `8080`,
   usuário não-root.
7. **Manifesto e script de deploy** para o Cloud Run.

## Capabilities

### New Capabilities

- `deployment`: como o serviço é empacotado e executado em contêiner — porta,
  usuário não-root, presença do navegador headless e o que o processo assume
  sobre o ambiente em que roda.

### Modified Capabilities

- `session-memory`: o contrato passa a exigir isolamento por `seller_id`,
  leitura-ou-criação atômica, expiração aplicada pelo armazenamento e
  verificação de saúde da dependência. O comportamento observável de TTL e
  isolamento entre chaves já existe e é preservado.
- `chat-api`: a resposta do endpoint de conversa passa a carregar o
  identificador da sessão, para que o cliente consiga continuar o histórico
  sem ter enviado `X-Sessao` no primeiro turno. O `/health` passa a reportar o
  backend de sessão remoto.

## Impact

- **Arquivos novos:** `src/kam_agent/adapters/firestore_session.py`,
  `Dockerfile`, `.dockerignore`, `deploy/` (manifesto e script).
- **Arquivos renomeados:** `ports/session_memory.py` →
  `ports/session_store.py`; `adapters/in_memory_session.py` →
  `adapters/memory_session_store.py`.
- **Arquivos alterados:** `config.py` (backend `firestore`), `factory.py`,
  `api/schemas.py`, `api/routes.py`, `api/dependencies.py`,
  `api/app.py` (header na resposta), `pyproject.toml` (dependência do
  Firestore), `.env.example`, `README.md`, `openspec/project.md`, e os testes
  que importam os nomes antigos.
- **Dependência nova:** `google-cloud-firestore`. Aumenta a imagem, mas o
  Firestore é o armazenamento gerenciado que já está no projeto GCP.
- **Sem quebra de contrato HTTP:** `sessao_id` e `X-Sessao` são aditivos;
  requisições e respostas existentes continuam válidas.
- **Sem migração de dados:** não há sessão persistida hoje para migrar.

## Non-Goals

- Autenticação de seller. `X-Seller-Id` continua sendo confiado; trocar isso é
  uma change de segurança própria, e o guardrail #7 já isola o seller do corpo
  da requisição.
- Redis ou qualquer armazenamento alternativo.
- Streaming da resposta ou do card.
- CI/CD completo com promoção entre ambientes: o script de deploy é uma
  ferramenta manual, não um pipeline.
- Reescrever o renderizador para reduzir o tamanho da imagem.