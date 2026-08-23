# ==============================================================================
# Dimitri Test Application - Dockerfile (Phase 2)
# Optimized for Raspberry Pi 5 (Linux ARM64) and POSIX environments.
# ==============================================================================

FROM python:3.12-slim AS runtime

# Set security and Python runtime flags
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_PORT=8000

# Create unprivileged application user
RUN groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -s /sbin/nologin -d /home/appuser -m appuser

# Set working directory
WORKDIR /app

# Install dependencies first for Docker caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source code with correct ownership
COPY main.py .

# Switch to unprivileged user
USER 10001:10001

# Expose internal application port
EXPOSE 8000

# Run FastAPI via Uvicorn
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
