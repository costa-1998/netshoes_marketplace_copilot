# Imagem do copiloto KAM para Cloud Run (change 006, design D7).
#
# Dois estágios: o build carrega compilador e cache do pip, que não devem ir
# para a imagem final. O runtime recebe só o venv e o navegador.
#
# ORDEM IMPORTA: `playwright install --with-deps` precisa de root para instalar
# as bibliotecas de sistema do Chromium. Ele roda ANTES do `USER app`. Inverter
# produz uma imagem que constrói e falha em runtime, sem card e sem erro claro.

# --------------------------------------------------------------------------
# Estágio 1 — dependências Python
# --------------------------------------------------------------------------
FROM python:3.13-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

# Só o necessário para resolver o pacote; o código vem depois.
COPY pyproject.toml README.md ./
COPY src ./src

RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install .

# --------------------------------------------------------------------------
# Estágio 2 — runtime
# --------------------------------------------------------------------------
FROM python:3.13-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    # O Cloud Run injeta PORT; 8080 é o default documentado.
    PORT=8080 \
    # Chromium baixado aqui; o usuário `app` precisa poder lê-lo.
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

COPY --from=builder /opt/venv /opt/venv

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src

# Navegador + bibliotecas de sistema, ainda como root (ver nota no topo).
RUN pip install --no-cache-dir playwright \
    && playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

# Usuário sem privilégio (design D7). O Chromium roda em sandbox desativado
# pelo Playwright dentro do contêiner, então não precisa de root.
RUN useradd --create-home --uid 1000 app \
    && chown -R app:app /app /ms-playwright

USER app

EXPOSE 8080

# O health check é o mesmo endpoint que o Cloud Run consulta.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8080\")}/health').read()"

CMD ["sh", "-c", "exec uvicorn kam_agent.api.app:create_app --factory --host 0.0.0.0 --port ${PORT:-8080}"]