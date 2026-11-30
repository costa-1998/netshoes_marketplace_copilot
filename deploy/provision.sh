#!/usr/bin/env bash
#
# Provisionamento idempotente do ambiente do copiloto KAM (change 007).
#
# Deixa o projeto pronto para `deploy/deploy.sh`: habilita as APIs, cria o banco
# Firestore, o repositório do Artifact Registry e a service account com os
# papéis mínimos. Pode rodar quantas vezes for preciso — cada passo checa antes
# de criar, e nada é removido.
#
# Uso:
#   deploy/provision.sh
#   deploy/provision.sh --operator-email pessoa@empresa.com
#   GCP_PROJECT_ID=outro-projeto deploy/provision.sh
#
# Exige uma identidade com permissão de criar recursos no projeto
# (`roles/owner` ou equivalente). O deploy em si exige menos: ver deploy.sh.

set -euo pipefail

GCP_PROJECT_ID="${GCP_PROJECT_ID:-pdia0024}"
GCP_REGION="${GCP_REGION:-us-central1}"
SERVICE_ACCOUNT_NAME="${SERVICE_ACCOUNT_NAME:-kam-copiloto}"
REPOSITORIO_ARTIFACT="${REPOSITORIO_ARTIFACT:-kam-copiloto}"
OPERATOR_EMAIL=""

APIS=(
    run.googleapis.com
    cloudbuild.googleapis.com
    artifactregistry.googleapis.com
    firestore.googleapis.com
    bigquery.googleapis.com
    aiplatform.googleapis.com
)

PAPEIS_SERVICO=(
    roles/datastore.user
    roles/bigquery.dataViewer
    roles/bigquery.jobUser
    roles/aiplatform.user
)

PAPEIS_OPERADOR=(
    roles/run.admin
    roles/cloudbuild.builds.editor
    roles/iam.serviceAccountUser
    roles/artifactregistry.writer
    roles/datastore.user
)

uso() {
    cat <<'TXT'
Uso: deploy/provision.sh [opções]

Provisiona o ambiente do copiloto KAM de forma idempotente.

Opções:
  --operator-email <email>  Concede ao operador os papéis de deploy
                            (run.admin, cloudbuild.builds.editor,
                            iam.serviceAccountUser, artifactregistry.writer,
                            datastore.user). Sem esta opção, nenhum papel de
                            operador é concedido.
  -h, --help                Mostra esta ajuda e sai.

Variáveis de ambiente:
  GCP_PROJECT_ID          Projeto do GCP (default: pdia0024)
  GCP_REGION              Região dos recursos (default: us-central1)
  SERVICE_ACCOUNT_NAME    Nome da service account (default: kam-copiloto)
  REPOSITORIO_ARTIFACT    Repositório do Artifact Registry (default: kam-copiloto)
TXT
}

info() { echo "==> $*"; }
erro() { echo "erro: $*" >&2; }

ao_falhar() {
    local codigo=$?
    if [[ $codigo -ne 0 ]]; then
        erro "provisionamento interrompido (código ${codigo})."
        erro "Verifique se sua identidade tem permissão de criar recursos no projeto ${GCP_PROJECT_ID}."
        erro "Papéis típicos: roles/owner ou roles/editor mais roles/iam.serviceAccountAdmin."
    fi
    exit $codigo
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --operator-email)
            if [[ $# -lt 2 ]]; then
                erro "--operator-email exige um valor"
                exit 2
            fi
            OPERATOR_EMAIL="$2"
            shift 2
            ;;
        -h|--help)
            uso
            exit 0
            ;;
        *)
            erro "opção desconhecida: $1"
            uso >&2
            exit 2
            ;;
    esac
done

trap ao_falhar EXIT

if ! command -v gcloud >/dev/null 2>&1; then
    erro "gcloud não encontrado no PATH"
    exit 1
fi

SA_EMAIL="${SERVICE_ACCOUNT_NAME}@${GCP_PROJECT_ID}.iam.gserviceaccount.com"

info "projeto=${GCP_PROJECT_ID} região=${GCP_REGION} service account=${SA_EMAIL}"

# --------------------------------------------------------------------------
# 1. APIs
# --------------------------------------------------------------------------
info "habilitando APIs"
# `services enable` é idempotente: reabilitar uma API já habilitada não falha.
gcloud services enable "${APIS[@]}" --project "${GCP_PROJECT_ID}"

# --------------------------------------------------------------------------
# 2. Banco Firestore Native (default)
# --------------------------------------------------------------------------
info "verificando banco Firestore"
if gcloud firestore databases describe --database="(default)" \
    --project "${GCP_PROJECT_ID}" >/dev/null 2>&1; then
    info "banco Firestore já existe; nada a fazer"
else
    info "criando banco Firestore (native) em ${GCP_REGION}"
    gcloud firestore databases create \
        --database="(default)" \
        --location="${GCP_REGION}" \
        --type=firestore-native \
        --project "${GCP_PROJECT_ID}"
fi

# --------------------------------------------------------------------------
# 3. Repositório do Artifact Registry
# --------------------------------------------------------------------------
info "verificando repositório do Artifact Registry"
if gcloud artifacts repositories describe "${REPOSITORIO_ARTIFACT}" \
    --location="${GCP_REGION}" --project "${GCP_PROJECT_ID}" >/dev/null 2>&1; then
    info "repositório já existe; nada a fazer"
else
    info "criando repositório ${REPOSITORIO_ARTIFACT}"
    gcloud artifacts repositories create "${REPOSITORIO_ARTIFACT}" \
        --repository-format=docker \
        --location="${GCP_REGION}" \
        --description="Imagens do copiloto KAM" \
        --project "${GCP_PROJECT_ID}"
fi

# --------------------------------------------------------------------------
# 4. Service account
# --------------------------------------------------------------------------
info "verificando service account ${SA_EMAIL}"
sa_saida=""
if sa_saida="$(gcloud iam service-accounts describe "${SA_EMAIL}" \
    --project "${GCP_PROJECT_ID}" 2>&1)"; then
    info "service account já existe; nada a fazer"
else
    # Distinguir "não existe" de "sem permissão" (design D2): tratar os dois
    # como ausência faria o script tentar criar e falhar com a mensagem errada.
    if grep -q "NOT_FOUND" <<<"${sa_saida}"; then
        info "criando service account ${SERVICE_ACCOUNT_NAME}"
        gcloud iam service-accounts create "${SERVICE_ACCOUNT_NAME}" \
            --display-name="Copiloto KAM (Cloud Run)" \
            --project "${GCP_PROJECT_ID}"
    else
        erro "não foi possível consultar a service account ${SA_EMAIL}."
        erro "Isso indica falta de permissão, não ausência do recurso:"
        echo "${sa_saida}" >&2
        exit 1
    fi
fi

# --------------------------------------------------------------------------
# 5. Papéis da service account
# --------------------------------------------------------------------------
for papel in "${PAPEIS_SERVICO[@]}"; do
    info "concedendo ${papel} à service account"
    gcloud projects add-iam-policy-binding "${GCP_PROJECT_ID}" \
        --member="serviceAccount:${SA_EMAIL}" \
        --role="${papel}" \
        --condition=None \
        --quiet >/dev/null
done

# --------------------------------------------------------------------------
# 6. Papéis do operador (opcional)
# --------------------------------------------------------------------------
if [[ -n "${OPERATOR_EMAIL}" ]]; then
    for papel in "${PAPEIS_OPERADOR[@]}"; do
        info "concedendo ${papel} ao operador ${OPERATOR_EMAIL}"
        gcloud projects add-iam-policy-binding "${GCP_PROJECT_ID}" \
            --member="user:${OPERATOR_EMAIL}" \
            --role="${papel}" \
            --condition=None \
            --quiet >/dev/null
    done
else
    info "sem --operator-email; nenhum papel de operador concedido"
fi

info "provisionamento concluído"
info "próximo passo: deploy/deploy.sh"