# ==============================================================================
# Dimitri Self-Healing Agent - Dockerfile (Phase 7)
# ==============================================================================

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Install git for workspace management
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*

# Create unprivileged application user
RUN groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -s /sbin/nologin -d /home/appuser -m appuser

WORKDIR /app

# Ensure data directory exists and is writable by appuser
RUN mkdir -p /app/data && chown -R 10001:10001 /app/data

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY diagnostics/ ./diagnostics/
COPY patching/ ./patching/
COPY validation/ ./validation/
COPY staging/ ./staging/
COPY policy/ ./policy/
COPY approvals/ ./approvals/
COPY notifications/ ./notifications/
COPY production/ ./production/
COPY *.py .

USER 10001:10001

EXPOSE 8001

CMD ["python", "main.py"]
