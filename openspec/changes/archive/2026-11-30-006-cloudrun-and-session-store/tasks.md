# Tasks

## 1. Renomear a porta e o adapter em memória (design D1)

- [x] 1.1 Criar `src/kam_agent/ports/session_store.py` com `SessionStorePort` contendo `ler`, `gravar`, `apagar` e o novo `ler_ou_criar(chave, id_seller)`; remover `ports/session_memory.py`; verificar com `tests/unit/test_ports_session_memory.py` renomeado para `test_ports_session_store.py`, cobrindo conformidade do stub completo, não conformidade do stub incompleto e presença dos quatro métodos.
- [x] 1.2 Renomear `adapters/in_memory_session.py` para `adapters/memory_session_store.py` com a classe `MemorySessionStore`, implementando `ler_ou_criar` sobre o dicionário existente e preservando o relógio monotônico injetável (design D5); verificar com `tests/unit/test_in_memory_session.py` renomeado para `test_memory_session_store.py`.
- [x] 1.3 Atualizar os imports e nomes em `adapters/factory.py`, `api/dependencies.py`, `api/routes.py`, `api/app.py`, `tests/unit/test_factory.py`, `tests/unit/test_api_routes.py` e `tests/unit/test_api_dependencies.py`; verificar com `ruff check .` e `pytest` verdes, sem referência remanescente a `SessionMemoryPort` ou `InMemorySessionAdapter`.

## 2. Isolamento por seller e leitura-ou-criação (design D2/D3)

- [x] 2.1 Implementar em `MemorySessionStore` a associação da sessão ao `id_seller` e a recusa de leitura cruzada entre sellers; verificar com teste que uma sessão criada para um seller e consultada com outro devolve ausência e que a sessão original permanece íntegra.
- [x] 2.2 Cobrir `ler_ou_criar` com testes de sessão inexistente (cria associada ao seller), sessão existente do mesmo seller (reaproveita, não recria) e chave de outro seller (não devolve estado alheio).
- [x] 2.3 Ajustar `_resolver_sessao` em `src/kam_agent/api/routes.py` para usar `ler_ou_criar` em vez da sequência ler-gravar, mantendo o contrato de erro quando não há seller nem sessão; verificar com `tests/unit/test_api_routes.py` (incluindo `test_sem_sessao_nem_seller_erro_controlado` e `test_sessao_reaproveita_seller`).

## 3. Identificador de sessão na resposta (design D4)

- [x] 3.1 Adicionar `sessao_id: str` a `RespostaChat` em `src/kam_agent/api/schemas.py` e devolvê-lo na rota, ecoando o valor recebido ou o gerado; verificar com teste que a resposta traz `sessao_id` não vazio e que, sem `X-Sessao` no primeiro turno, o valor devolvido reaproveita o seller num segundo turno.
- [x] 3.2 Devolver o mesmo valor no header `X-Sessao` da resposta; verificar com teste que o header existe e é igual ao campo do corpo.
- [x] 3.3 Confirmar que os testes da 001–005 continuam passando sem alteração, em especial os de `/chat` e de card; verificar com `pytest` completo.

## 4. Adapter Firestore (design D2/D3/D6)

- [x] 4.1 Adicionar `google-cloud-firestore` a `pyproject.toml` e criar `src/kam_agent/adapters/firestore_session.py` com `FirestoreSessionStore` de cliente injetável e import tardio do SDK; verificar com teste que a construção sem cliente não falha por import e que a classe satisfaz `SessionStorePort`.
- [x] 4.2 Implementar `ler_ou_criar`, `ler`, `gravar` e `apagar` sobre a coleção configurável, gravando `seller_id` e `expira_em` no documento; verificar com teste de cliente dublado cobrindo criação, reaproveitamento, recusa por seller divergente e remoção.
- [x] 4.3 Aplicar o TTL na leitura, tratando documento vencido como ausente mesmo que ainda exista fisicamente (design D6); verificar com teste de documento com `expira_em` no passado.
- [x] 4.4 Traduzir falhas do SDK em erro de domínio sem vazar credencial nem detalhe técnico, no mesmo padrão de `FonteDeDadosIndisponivel`; verificar com teste de cada tipo de falha do cliente.
- [x] 4.5 Implementar `firestore_disponivel(settings, client=None) -> tuple[bool, str | None]` que nunca levanta; verificar com teste de sucesso e de cada falha.

## 5. Configuração e health do armazenamento remoto

- [x] 5.1 Estender `memory_backend` em `src/kam_agent/config.py` para `Literal["memory", "firestore"]` com default `memory`, e adicionar `firestore_collection: str = "sessoes"`; verificar com `tests/unit/test_config.py` cobrindo default, valor aceito e mensagem de erro listando os aceitos.
- [x] 5.2 Atualizar `build_session_memory_port` em `adapters/factory.py` para resolver os dois backends e falhar listando os aceitos; verificar com `tests/unit/test_factory.py`.
- [x] 5.3 Adicionar a verificação de `firestore_disponivel` ao `_dependencias_indisponiveis` em `api/routes.py`, nomeando a dependência de sessão em caso de falha; verificar com `tests/unit/test_api_health.py` cobrindo disponível, indisponível e a continuidade do `/chat`.
- [x] 5.4 Atualizar `.env.example` com `MEMORY_BACKEND`, `FIRESTORE_COLLECTION` e a nota de que `memory` é o default offline.

## 6. Empacotamento e deploy (design D7/D8)

- [x] 6.1 Criar `Dockerfile` multi-stage: estágio de build instalando o venv, estágio de runtime copiando o venv, instalando `playwright install --with-deps chromium` antes de trocar para o usuário `app`, com `PORT` default 8080 e `USER app`.
  > **Não verificado:** o ambiente não tem Docker (`docker` não está no PATH), então `docker build` e `docker run` não foram executados. O Dockerfile foi revisado por leitura, com atenção à ordem `playwright install --with-deps` → `USER app`, mas **não há prova de que a imagem constrói**. Rodar `docker build -t kam-copiloto .` antes do primeiro deploy.
- [x] 6.2 Criar `.dockerignore` excluindo `.venv`, `.git`, caches e `tests/fixtures`.
  > **Não verificado:** a ausência do venv no contexto de build não pôde ser confirmada sem Docker. O arquivo está escrito; a confirmação depende de `docker build` com `--progress=plain`.
- [ ] 6.3 Verificar no contêiner que o processo não roda como root (`id -u` diferente de 0) e que o Chromium é lançado com sucesso; verificar com uma chamada a `/health` com `RENDERER_BACKEND=playwright` retornando `status: ok`.
  > **Bloqueada:** exige Docker. O `USER app` e o `PLAYWRIGHT_BROWSERS_PATH` estão no Dockerfile, mas o lançamento do Chromium como usuário sem privilégio não foi exercitado.
- [x] 6.4 Criar `deploy/deploy.sh` e `deploy/cloudrun.yaml` com as variáveis de ambiente, limites de recurso e a nota sobre a service account; verificar com `bash -n deploy/deploy.sh` e com a leitura do manifesto documentando cada variável.
- [x] 6.5 Atualizar `README.md` com a seção de deploy (build, execução local do contêiner, deploy no Cloud Run, criação da coleção no Firestore e permissão `datastore.user`) e atualizar `openspec/project.md` na linha de memória de sessão.

## 7. Fechamento

- [x] 7.1 Rodar `ruff check .`, `ruff format --check .`, `pytest` e `openspec validate 006-cloudrun-and-session-store --strict`; marcar os checkboxes `[x]`.
- [x] 7.2 Rodar o smoke test local com `MEMORY_BACKEND=memory` e com `DW_BACKEND=bigquery LLM_BACKEND=vertexai RENDERER_BACKEND=playwright`, confirmando que a resposta traz `sessao_id` e que um segundo turno enviando esse valor reaproveita a sessão.