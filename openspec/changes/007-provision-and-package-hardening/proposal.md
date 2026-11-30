# Proposal: Provisionamento e Hardening de Empacotamento

## Why

A validação de produção da change 006 parou antes do deploy. Os artefatos de
`deploy/` estavam corretos, mas o ambiente `pdia0024` não estava pronto, e o
conhecimento de "o que provisionar" existia só como comentário no
`deploy/cloudrun.yaml`:

- O banco Firestore `(default)` **não existe** no projeto. O adapter falha com
  `NotFound` em qualquer operação.
- A service account `kam-copiloto@pdia0024.iam.gserviceaccount.com` **não
  existe**. O `deploy.sh` a assume e falharia com erro obscuro no meio do build.
- O operador não tem `run.services.create`, `cloudbuild.builds.create` nem
  `datastore.databases.create`. Descobrir isso exigiu `testIamPermissions`.

Nada disso é descoberto por teste: são pré-requisitos de infraestrutura, e cada
um falha num ponto diferente do caminho — alguns no deploy, um só na primeira
mensagem de um seller. Provisionar à mão significa repetir a descoberta a cada
ambiente novo.

Há também um risco silencioso de empacotamento: o `recommendation_card.html`
entra no wheel hoje por consequência do backend de build, não por declaração
explícita. Trocar o backend faria o card sumir da imagem — e a resposta textual
continuaria funcionando, então ninguém notaria até alguém reclamar que o card
parou de chegar.

## What Changes

1. **`deploy/provision.sh` idempotente.** Um comando que deixa o projeto pronto
   para o deploy: habilita as 6 APIs, cria o banco Firestore Native, o
   repositório do Artifact Registry e a service account com os papéis mínimos.
   Roda quantas vezes for preciso sem efeito colateral. Aceita
   `--operator-email` para conceder os papéis de deploy a quem vai operar.
2. **Pré-checagem no `deploy.sh`.** Antes de disparar o build, confirma que a
   service account existe e orienta rodar `provision.sh` quando não existe —
   falhando em 2 segundos em vez de no meio do Cloud Build.
3. **Templates declarados no `pyproject.toml`.** O `recommendation_card.html`
   passa a estar incluído por declaração, com teste que constrói o wheel e
   confere o arquivo dentro dele.
4. **Documentação do fluxo.** `README.md` e `openspec/project.md` passam a
   descrever `provision.sh` → `deploy.sh` como sequência, com o que cada um
   exige de permissão.

## Capabilities

### New Capabilities

Nenhuma. As mudanças endurecem garantias que a capability `deployment` já
declara — o card precisa funcionar na imagem publicada e a configuração sensível
não pode estar embutida. O que falta é tornar isso verificável e repetível, não
declarar comportamento novo.

### Modified Capabilities

- `deployment`: passa a exigir que os artefatos de renderização estejam
  presentes no pacote **por declaração**, verificável sem depender do backend de
  build; e que o provisionamento do ambiente seja repetível e verificado antes
  do deploy, com falha explícita e orientada quando um pré-requisito falta.

## Impact

- **Arquivos novos:** `deploy/provision.sh`, `tests/unit/test_deploy_scripts.py`,
  `tests/unit/test_packaging.py`.
- **Arquivos alterados:** `pyproject.toml` (declaração dos templates),
  `deploy/deploy.sh` (pré-checagem), `README.md`, `openspec/project.md`.
- **Sem mudança de código de aplicação:** nenhum módulo em `src/kam_agent/`
  muda de comportamento.
- **Sem mudança de contrato HTTP ou de dados.**
- **Requer permissão de provisionamento** (`roles/owner` ou equivalente) para
  rodar o script uma vez por projeto. O `deploy.sh` continua exigindo apenas os
  papéis de deploy.

## Non-Goals

- Criar a política de IAM de *todos* os papéis do projeto: o script concede o
  mínimo que o copiloto precisa, não administra o projeto.
- Substituir Terraform. O escopo é um punhado de recursos idempotentes; um
  script `gcloud` é proporcional.
- Automatizar o deploy em CI/CD. O pipeline continua fora de escopo.
- Resolver o build da imagem, que segue não verificado por falta de Docker no
  ambiente de desenvolvimento.
- Implementar autenticação de seller.