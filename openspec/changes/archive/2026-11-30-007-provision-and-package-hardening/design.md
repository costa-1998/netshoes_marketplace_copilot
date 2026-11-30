# Design

## Context

Ver `proposal.md` — Why. O que condiciona o desenho:

- `deploy/cloudrun.yaml` já lista os recursos e as permissões como comentário.
  É documentação, não execução — e foi exatamente o que faltou na validação da
  006.
- O `deploy.sh` assume `kam-copiloto@${PROJECT_ID}.iam.gserviceaccount.com`
  sem verificar. Falha no meio do Cloud Build, com erro que não aponta para a
  causa.
- `pyproject.toml` usa `[tool.hatch.build.targets.wheel] packages =
  ["src/kam_agent"]`. Construí o wheel e o template **está** incluído — mas por
  o hatchling varrer o pacote inteiro, não por declaração. Não há nada no
  arquivo que diga "este arquivo importa".
- O ambiente de desenvolvimento não tem Docker, então o build da imagem segue
  sem verificação.

## Goals / Non-Goals

**Goals**

- Um comando idempotente que deixa o projeto pronto para `deploy.sh`.
- Falha do deploy em 2 segundos, com a causa nomeada, quando falta provisionar.
- Garantia verificável de que o template do card está no pacote.

**Non-Goals**

- Administrar o projeto inteiro (ver proposal — Non-Goals).
- Verificar o build da imagem: continua dependendo de Docker.
- Trocar o backend de build do pacote.

## Decisions

### D1 — Script `gcloud` idempotente em vez de Terraform

**Decisão.** `deploy/provision.sh` com `set -euo pipefail`, checando existência
antes de cada criação.

**Racional.** São seis recursos e quatro bindings de papel. Terraform exigiria
gerenciar state, backend remoto e uma dependência nova no projeto — custo
desproporcional ao problema. Um script `gcloud` é auditável por leitura, roda
sem instalar nada e falha com a mensagem do próprio `gcloud`.

**Alternativas consideradas.**

- *Terraform.* Correto a longo prazo, errado para seis recursos. Descartado.
- *Documentar no README e deixar manual.* É o estado atual, e foi o que falhou.
  Descartado.

**Padrão de idempotência.** Cada passo segue "descreve → se não existe, cria".
`gcloud services enable` já é idempotente por natureza; para banco, repositório
e service account, a checagem é explícita. Binding de IAM usa
`add-iam-policy-binding`, que é idempotente no sentido de não duplicar.

**Ponto de atenção.** `gcloud iam service-accounts describe` devolve exit code
diferente de zero tanto para "não existe" quanto para "sem permissão". Tratar
os dois como "não existe" faria o script tentar criar e falhar com mensagem
errada. Por isso a checagem distingue o erro `NOT_FOUND` do resto (D2).

### D2 — Falha do provisionamento nomeia a permissão faltante

**Decisão.** O script verifica o código de erro; quando não é `NOT_FOUND`,
aborta dizendo que a identidade não tem permissão, em vez de seguir adiante.

**Racional.** O modo de falha que motivou esta change foi exatamente esse: o
operador não sabia que não tinha permissão até testar cada comando. Um script
que confunde "não existe" com "sem permissão" reproduz o problema que veio
resolver.

**Alternativas consideradas.**

- *Deixar o `gcloud` falhar naturalmente.* A mensagem é verdadeira mas chega no
  meio do script, depois de já ter criado metade dos recursos. Descartado:
  falhar cedo é melhor que falhar no meio.

### D3 — Pré-checagem no `deploy.sh`, não pré-requisito embutido

**Decisão.** O `deploy.sh` verifica a service account no início e aborta com
instrução de rodar `provision.sh`.

**Racional.** As duas responsabilidades são de identidades diferentes: provisionar
exige `roles/owner`; deployar exige papéis de deploy. Misturar as duas faria o
`deploy.sh` falhar por falta de permissão que ele não deveria precisar. A
pré-checagem dá o diagnóstico certo sem exigir privilégio extra.

**Alternativas consideradas.**

- *`deploy.sh` chama `provision.sh` automaticamente.* Conveniente, mas acopla
  deploy a provisionamento e quebra para quem tem só os papéis de deploy.
  Descartado.
- *Só documentar a ordem.* Foi o que falhou. Descartado.

### D4 — Templates declarados com `force-include`

**Decisão.** Declarar `src/kam_agent/templates/*.html` explicitamente em
`[tool.hatch.build.targets.wheel]`, com teste que constrói o wheel e inspeciona
o conteúdo.

**Racional.** Hoje funciona por acidente. O teste é o que transforma "funciona"
em "está garantido": ele falha se alguém remover a declaração, independente de
o backend passar a incluir ou não o arquivo.

**Alternativas consideradas.**

- *Só adicionar o teste, sem declarar.* O teste passaria hoje e não impediria a
  regressão ao trocar o backend — o teste estaria verificando o backend, não a
  intenção. Descartado.
- *Mover o template para dentro do código Python.* Elimina o problema de
  empacotamento, mas destrói a legibilidade do template e o fluxo do Jinja2.
  Descartado.

### D5 — Testes de script com `gcloud` stubado

**Decisão.** Testes que executam `bash -n`, `--help` e uma execução com um
`gcloud` falso no `PATH` que registra os comandos recebidos.

**Racional.** O comportamento mais importante do `provision.sh` é a
idempotência, e isso é lógica de fluxo — não dá para cobrir só com `bash -n`.
Um stub que registra chamadas permite verificar que a segunda execução não
recria recursos, sem tocar em GCP nenhum.

**Ponto de atenção.** O teste precisa controlar o `PATH` para que o stub vença
o `gcloud` real, e precisa de um `curl`/`git` inofensivos. Isso é feito no
próprio teste, não no script.

## Risks / Trade-offs

- **[Script de provisionamento com poder de criar recursos]** → É idempotente e
  não remove nada; o pior caso de reexecução é não fazer nada. Ainda assim,
  exige `roles/owner`, que deve ser usado deliberadamente.
- **[`gcloud` muda mensagens entre versões]** → A detecção de `NOT_FOUND` usa o
  texto do erro, que pode mudar. Mitigação: o script prefere falhar com
  mensagem clara a adivinhar; e o teste cobre o caminho de "já existe".
- **[Teste de wheel é lento]** → Constrói um wheel de verdade. Mitigação: usa
  `--no-deps`, que resolve em segundos.
- **[Stub de `gcloud` pode divergir do real]** → O teste prova o fluxo, não a
  compatibilidade com a CLI. Aceito: a compatibilidade é verificada no
  provisionamento real, uma vez por projeto.
- **[Build da imagem continua não verificado]** → Fora do escopo desta change;
  registrado como pendência desde a 006.

## Migration Plan

1. Rodar `deploy/provision.sh` uma vez, com uma identidade que tenha
   `roles/owner`, informando `--operator-email` para quem vai deployar.
2. Rodar `deploy/deploy.sh` — a pré-checagem confirma que o ambiente está
   pronto.
3. Rollback: o provisionamento não remove nada; desfazer é remover os recursos
   manualmente, se algum dia for necessário. O deploy tem rollback próprio no
   Cloud Run (revisões).

## Open Questions

Nenhuma. A localização do banco Firestore (`us-central1`) acompanha a região do
Cloud Run e é parâmetro do script; mudar não altera o código.