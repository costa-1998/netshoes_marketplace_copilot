"""Scripts de provisionamento e deploy: sintaxe, ajuda e fluxo (change 007).

O comportamento que mais importa do `provision.sh` é a idempotência, e isso é
lógica de fluxo — `bash -n` não pega. Os testes de fluxo usam um `gcloud`
falso no `PATH` que registra as chamadas, então nenhum recurso real do GCP é
tocado.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
PROVISION = RAIZ / "deploy" / "provision.sh"
DEPLOY = RAIZ / "deploy" / "deploy.sh"

PROJETO = "pdia0024"
SA = f"kam-copiloto@{PROJETO}.iam.gserviceaccount.com"


# --------------------------------------------------------------------------
# Stub de gcloud
# --------------------------------------------------------------------------


def _stub_gcloud(
    tmp_path: Path,
    *,
    sa_existe: bool,
    banco_existe: bool,
    repo_existe: bool = True,
    estado: Path | None = None,
) -> tuple[Path, Path]:
    """Cria um `gcloud` falso que registra chamadas e responde por cenário.

    O log é uma linha por invocação, com os argumentos separados por espaço.
    O cenário decide o que `describe` responde, para exercitar os caminhos de
    "já existe" e "não existe" sem GCP.

    ``estado``, quando informado, é um arquivo onde o stub anota o que "criou".
    É o que permite testar idempotência de verdade: a segunda execução enxerga
    o que a primeira criou, como aconteceria no GCP.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "gcloud.log"
    marca = estado or (tmp_path / "estado")

    script = f"""#!/usr/bin/env bash
echo "$*" >> {log!s}
marca={marca!s}
touch "$marca"
existe() {{ grep -qxF "$1" "$marca"; }}
marcar() {{ echo "$1" >> "$marca"; }}

comando="$1 $2"
case "$comando" in
  "services enable")
    exit 0 ;;
  "firestore databases")
    if [[ "$3" == "describe" ]]; then
      if existe banco || [[ "{"1" if banco_existe else "0"}" == "1" ]]; then exit 0; fi
      echo "NOT_FOUND: database not found"; exit 1
    fi
    marcar banco; exit 0 ;;
  "artifacts repositories")
    if [[ "$3" == "describe" ]]; then
      if existe repo || [[ "{"1" if repo_existe else "0"}" == "1" ]]; then exit 0; fi
      echo "NOT_FOUND: repository not found"; exit 1
    fi
    marcar repo; exit 0 ;;
  "iam service-accounts")
    if [[ "$3" == "describe" ]]; then
      if existe sa || [[ "{"1" if sa_existe else "0"}" == "1" ]]; then exit 0; fi
      echo "NOT_FOUND: Unknown service account"; exit 1
    fi
    marcar sa; exit 0 ;;
esac
exit 0
"""
    caminho = bin_dir / "gcloud"
    caminho.write_text(script, encoding="utf-8")
    caminho.chmod(caminho.stat().st_mode | stat.S_IEXEC)
    return bin_dir, log


def _rodar(script: Path, bin_dir: Path, *args: str, env_extra: dict | None = None):
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "HOME": os.environ.get("HOME", "/tmp"),
    }
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        ["bash", str(script), *args],
        capture_output=True,
        text=True,
        env=env,
        cwd=RAIZ,
        timeout=120,
    )


# --------------------------------------------------------------------------
# Sintaxe e ajuda
# --------------------------------------------------------------------------


@pytest.mark.parametrize("script", [PROVISION, DEPLOY], ids=["provision", "deploy"])
def test_script_tem_sintaxe_valida(script: Path) -> None:
    resultado = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
    assert resultado.returncode == 0, resultado.stderr


def test_scripts_sao_executaveis() -> None:
    for script in (PROVISION, DEPLOY):
        assert script.stat().st_mode & stat.S_IEXEC, f"{script.name} não é executável"


def test_provision_help_sai_com_zero() -> None:
    resultado = subprocess.run(
        ["bash", str(PROVISION), "--help"], capture_output=True, text=True, timeout=60
    )
    assert resultado.returncode == 0
    assert "--operator-email" in resultado.stdout
    assert "GCP_PROJECT_ID" in resultado.stdout


def test_provision_opcao_desconhecida_falha() -> None:
    resultado = subprocess.run(
        ["bash", str(PROVISION), "--inexistente"], capture_output=True, text=True, timeout=60
    )
    assert resultado.returncode == 2
    assert "desconhecida" in resultado.stderr


# --------------------------------------------------------------------------
# Fluxo do provisionamento
# --------------------------------------------------------------------------


def test_provision_em_ambiente_vazio_cria_recursos(tmp_path: Path) -> None:
    bin_dir, log = _stub_gcloud(tmp_path, sa_existe=False, banco_existe=False)
    resultado = _rodar(PROVISION, bin_dir)
    assert resultado.returncode == 0, resultado.stderr

    chamadas = log.read_text(encoding="utf-8")
    assert "firestore databases create" in chamadas
    assert "iam service-accounts create" in chamadas
    for api in (
        "run.googleapis.com",
        "cloudbuild.googleapis.com",
        "artifactregistry.googleapis.com",
        "firestore.googleapis.com",
        "bigquery.googleapis.com",
        "aiplatform.googleapis.com",
    ):
        assert api in chamadas


def test_provision_e_idempotente_quando_tudo_ja_existe(tmp_path: Path) -> None:
    """Reexecução não recria banco nem service account."""
    bin_dir, log = _stub_gcloud(tmp_path, sa_existe=True, banco_existe=True)
    resultado = _rodar(PROVISION, bin_dir)
    assert resultado.returncode == 0, resultado.stderr

    chamadas = log.read_text(encoding="utf-8")
    assert "firestore databases create" not in chamadas
    assert "iam service-accounts create" not in chamadas
    # Os papéis continuam sendo aplicados: `add-iam-policy-binding` é
    # idempotente e é o que garante o estado desejado.
    assert "add-iam-policy-binding" in chamadas


def test_provision_concede_papeis_minimos_da_service_account(tmp_path: Path) -> None:
    bin_dir, log = _stub_gcloud(tmp_path, sa_existe=True, banco_existe=True)
    assert _rodar(PROVISION, bin_dir).returncode == 0

    chamadas = log.read_text(encoding="utf-8")
    for papel in (
        "roles/datastore.user",
        "roles/bigquery.dataViewer",
        "roles/bigquery.jobUser",
        "roles/aiplatform.user",
    ):
        assert papel in chamadas


def test_provision_sem_operator_email_nao_concede_papel_de_operador(tmp_path: Path) -> None:
    bin_dir, log = _stub_gcloud(tmp_path, sa_existe=True, banco_existe=True)
    assert _rodar(PROVISION, bin_dir).returncode == 0

    chamadas = log.read_text(encoding="utf-8")
    assert "roles/run.admin" not in chamadas
    assert "user:" not in chamadas


def test_provision_com_operator_email_concede_papeis_de_deploy(tmp_path: Path) -> None:
    bin_dir, log = _stub_gcloud(tmp_path, sa_existe=True, banco_existe=True)
    resultado = _rodar(PROVISION, bin_dir, "--operator-email", "pessoa@empresa.com")
    assert resultado.returncode == 0, resultado.stderr

    chamadas = log.read_text(encoding="utf-8")
    assert "user:pessoa@empresa.com" in chamadas
    for papel in (
        "roles/run.admin",
        "roles/cloudbuild.builds.editor",
        "roles/iam.serviceAccountUser",
        "roles/artifactregistry.writer",
    ):
        assert papel in chamadas


def test_provision_sem_gcloud_falha_com_mensagem_clara(tmp_path: Path) -> None:
    """Um PATH só com os utilitários do sistema: tem bash, não tem gcloud."""
    vazio = tmp_path / "vazio"
    vazio.mkdir()
    for utilitario in ("bash", "grep", "cat", "dirname", "echo"):
        origem = shutil.which(utilitario)
        if origem:
            (vazio / utilitario).symlink_to(origem)
    resultado = subprocess.run(
        [str(vazio / "bash"), str(PROVISION)],
        capture_output=True,
        text=True,
        env={"PATH": str(vazio), "HOME": os.environ.get("HOME", "/tmp")},
        cwd=RAIZ,
        timeout=60,
    )
    assert resultado.returncode == 1
    assert "gcloud" in resultado.stderr


# --------------------------------------------------------------------------
# Pré-checagem do deploy (design D3)
# --------------------------------------------------------------------------


def test_deploy_aborta_sem_service_account(tmp_path: Path) -> None:
    """Falha antes do build, orientando o provisionamento."""
    bin_dir, log = _stub_gcloud(tmp_path, sa_existe=False, banco_existe=True)
    resultado = _rodar(DEPLOY, bin_dir)
    assert resultado.returncode != 0
    assert "provision.sh" in resultado.stderr
    assert "run deploy" not in log.read_text(encoding="utf-8")


def test_deploy_prossegue_com_service_account(tmp_path: Path) -> None:
    bin_dir, log = _stub_gcloud(tmp_path, sa_existe=True, banco_existe=True)
    _rodar(DEPLOY, bin_dir)
    # O deploy pode falhar depois (não há Cloud Run de verdade), mas a
    # pré-checagem precisa ter deixado o `run deploy` acontecer.
    assert "run deploy" in log.read_text(encoding="utf-8")


def test_provision_cria_repositorio_quando_ausente(tmp_path: Path) -> None:
    bin_dir, log = _stub_gcloud(tmp_path, sa_existe=True, banco_existe=True, repo_existe=False)
    assert _rodar(PROVISION, bin_dir).returncode == 0
    assert "artifacts repositories create" in log.read_text(encoding="utf-8")


def test_provision_nao_cria_repositorio_quando_existe(tmp_path: Path) -> None:
    bin_dir, log = _stub_gcloud(tmp_path, sa_existe=True, banco_existe=True, repo_existe=True)
    assert _rodar(PROVISION, bin_dir).returncode == 0
    assert "artifacts repositories create" not in log.read_text(encoding="utf-8")


def test_provision_duas_execucoes_seguidas_nao_duplicam_recursos(tmp_path: Path) -> None:
    """Idempotência de verdade: a 2ª execução enxerga o que a 1ª criou.

    O stub anota o que criou num arquivo de estado, então a segunda execução
    vê os recursos existentes — como aconteceria contra o GCP.
    """
    bin_dir, log = _stub_gcloud(tmp_path, sa_existe=False, banco_existe=False, repo_existe=False)
    primeira = _rodar(PROVISION, bin_dir)
    assert primeira.returncode == 0, primeira.stderr
    log.write_text("", encoding="utf-8")

    segunda = _rodar(PROVISION, bin_dir)
    assert segunda.returncode == 0, segunda.stderr

    chamadas = log.read_text(encoding="utf-8")
    assert "firestore databases create" not in chamadas
    assert "artifacts repositories create" not in chamadas
    assert "iam service-accounts create" not in chamadas
