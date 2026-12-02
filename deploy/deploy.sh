#!/usr/bin/env bash
#
# Deploy do copiloto KAM no Cloud Run (change 006, design D8).
#
# Usa `gcloud run deploy --source .`: o Cloud Build constrói a imagem a partir
# do Dockerfile e o deploy acontece na sequência, sem que a imagem precise ser
# versionada num registry à mão.
#
# Uso:
#   deploy/deploy.sh                 # projeto e serviço do manifesto
#   PROJECT_ID=outro deploy/deploy.sh
#
# Pré-requisitos (ver deploy/cloudrun.yaml):
#   - APIs habilitadas, service account com as permissões listadas
#   - coleção `sessoes` criada no Firestore
#   - `gcloud auth login` e `gcloud config set project`

set -euo pipefail

PROJECT_ID="${PROJECT_ID:-pdia0024}"
REGIAO="${REGIAO:-us-central1}"
SERVICO="${SERVICO:-kam-copiloto}"
CONTA="${CONTA:-kam-copiloto@${PROJECT_ID}.iam.gserviceaccount.com}"

if ! command -v gcloud >/dev/null 2>&1; then
    echo "erro: gcloud não encontrado no PATH" >&2
    exit 1
fi

if [[ ! -f Dockerfile ]]; then
    echo "erro: rode a partir da raiz do repositório (Dockerfile não encontrado)" >&2
    exit 1
fi

# Pré-checagem (design D3 da change 007): falhar em 2 segundos com a causa
# nomeada, em vez de no meio do Cloud Build com erro que não aponta para nada.
echo "==> verificando service account ${CONTA}"
if ! gcloud iam service-accounts describe "${CONTA}" --project "${PROJECT_ID}" >/dev/null 2>&1; then
    echo "erro: service account ${CONTA} não existe ou não é acessível." >&2
    echo "      provisione o ambiente primeiro:" >&2
    echo "        GCP_PROJECT_ID=${PROJECT_ID} deploy/provision.sh" >&2
    exit 1
fi

echo "==> projeto=${PROJECT_ID} região=${REGIAO} serviço=${SERVICO}"

# `--source .` faz o build com o Dockerfile do repositório.
# `--set-env-vars` espelha deploy/cloudrun.yaml; manter os dois em sincronia.
gcloud run deploy "${SERVICO}" \
    --source . \
    --project "${PROJECT_ID}" \
    --region "${REGIAO}" \
    --service-account "${CONTA}" \
    --port 8080 \
    --memory 1Gi \
    --cpu 1 \
    --concurrency 8 \
    --timeout 120 \
    --min-instances 1 \
    --max-instances 10 \
    --allow-unauthenticated \
    --set-env-vars "\
DW_BACKEND=bigquery,\
GCP_PROJECT_ID=${PROJECT_ID},\
GOOGLE_CLOUD_PROJECT=${PROJECT_ID},\
BQ_DATASET=netshoes_marketplace_copiloto,\
BQ_TABLE_MASTER=seller_master_V1,\
BQ_TABLE_SALES=seller_sku_sales_V1,\
BQ_LOCATION=US,\
LLM_BACKEND=vertexai,\
GCP_LOCATION=${REGIAO},\
LLM_MODEL_ORCHESTRATOR=gemini-2.5-flash,\
LLM_MODEL_SPECIALISTS=gemini-2.5-flash,\
RENDERER_BACKEND=playwright,\
MEMORY_BACKEND=firestore,\
FIRESTORE_COLLECTION=sessoes,\
SESSION_TTL_SECONDS=86400"

URL="$(gcloud run services describe "${SERVICO}" \
    --project "${PROJECT_ID}" --region "${REGIAO}" \
    --format 'value(status.url)')"

echo "==> publicado em ${URL}"

# Falha cedo se o health não estiver saudável, em vez de deixar o problema
# aparecer na primeira mensagem de um seller.
echo "==> verificando /health"
if ! curl -fsS --max-time 60 "${URL}/health"; then
    echo "erro: /health não respondeu com sucesso" >&2
    exit 1
fi
echo
echo "==> ok"