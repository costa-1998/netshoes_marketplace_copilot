# Tasks

## 1. Provisionamento idempotente (design D1/D2)

- [x] 1.1 Criar `deploy/provision.sh` com `set -euo pipefail`, variáveis parametrizáveis (`GCP_PROJECT_ID` default `pdia0024`, `GCP_REGION` default `us-central1`, `SERVICE_ACCOUNT_NAME` default `kam-copiloto`) e `--help`; verificar com `bash -n deploy/provision.sh` e `deploy/provision.sh --help`.
- [x] 1.2 Implementar a habilitação das 6 APIs (`run`, `cloudbuild`, `artifactregistry`, `firestore`, `bigquery`, `aiplatform`) de forma idempotente; verificar com o teste de `gcloud` stubado que os 6 `services enable` são emitidos.
- [x] 1.3 Implementar a criação do banco Firestore Native `(default)` em `us-central1` somente quando ausente; verificar com o stub que, quando o banco já existe, nenhum `databases create` é emitido.
- [x] 1.4 Implementar a criação do repositório do Artifact Registry somente quando ausente; verificar com o stub cobrindo repositório existente e ausente.
- [x] 1.5 Implementar a criação da service account `kam-copiloto@<projeto>.iam.gserviceaccount.com` somente quando ausente, distinguindo `NOT_FOUND` de falha de permissão (design D2); verificar com o stub que "sem permissão" aborta com mensagem nomeando a permissão e não tenta criar.
- [x] 1.6 Conceder à service account os papéis mínimos (`roles/datastore.user`, `roles/bigquery.dataViewer`, `roles/bigquery.jobUser`, `roles/aiplatform.user`); verificar com o stub que os quatro bindings são emitidos.
- [x] 1.7 Implementar `--operator-email` concedendo os papéis de deploy (`roles/run.admin`, `roles/cloudbuild.builds.editor`, `roles/iam.serviceAccountUser`, `roles/artifactregistry.writer`, `roles/datastore.user`) apenas quando informado; verificar com o stub que sem a opção nenhum binding de operador é emitido.

## 2. Pré-checagem no deploy (design D3)

- [x] 2.1 Adicionar a `deploy/deploy.sh` verificação da existência da service account antes do build, abortando com orientação para rodar `deploy/provision.sh`; verificar com o stub que a ausência da conta impede a emissão de `run deploy`.
- [x] 2.2 Verificar com o stub que, com a conta presente, o `run deploy` prossegue.

## 3. Hardening de empacotamento (design D4)

- [x] 3.1 Declarar `src/kam_agent/templates/*.html` em `[tool.hatch.build.targets.wheel]` do `pyproject.toml`; verificar com `tests/unit/test_packaging.py`, que constrói o wheel com `--no-deps` e afirma que `kam_agent/templates/recommendation_card.html` está no arquivo.
- [x] 3.2 Verificar que o teste de empacotamento falha se a declaração for removida (rodar com a declaração comentada e confirmar a falha, depois restaurar).

## 4. Testes dos scripts (design D5)

- [x] 4.1 Criar `tests/unit/test_deploy_scripts.py` com `bash -n` para `deploy/provision.sh` e `deploy/deploy.sh`, e verificação de que `provision.sh --help` sai com código 0 e descreve as opções.
- [x] 4.2 Implementar no teste um `gcloud` stubado no `PATH` que registra as chamadas, e cobrir idempotência: duas execuções seguidas não emitem criação duplicada de banco, repositório nem service account.
- [x] 4.3 Cobrir no teste o caminho de falha: provisionamento sem permissão aborta nomeando a permissão; deploy sem service account aborta antes do build.

## 5. Documentação e fechamento

- [x] 5.1 Documentar em `README.md` o fluxo `provision.sh` → `deploy.sh`, com as permissões que cada um exige e o uso de `--operator-email`.
- [x] 5.2 Atualizar `openspec/project.md` registrando o provisionamento como pré-requisito do deploy.
- [x] 5.3 Rodar `ruff check .`, `ruff format --check .`, `pytest` e `openspec validate 007-provision-and-package-hardening --strict`; marcar os checkboxes `[x]`.