FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
ARG GITHUB_TOKEN=""

WORKDIR /build

RUN apt-get update && \
    apt-get install -y --no-install-recommends git && \
    rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN if [ -n "$GITHUB_TOKEN" ]; then \
        git config --global url."https://x-access-token:${GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; \
    fi && \
    pip install --upgrade pip && \
    pip wheel --wheel-dir /wheels -r requirements.txt

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    PLAYWRIGHT_HEADLESS=true \
    PLAYWRIGHT_BROWSER_CHANNEL=chrome \
    BSOFT_SESSIONS_DIR=/app/storage/bsoft_sessions

WORKDIR /app

COPY --from=builder /wheels /wheels
COPY --from=builder /build/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --no-index --find-links=/wheels -r /tmp/requirements.txt && \
    playwright install --with-deps chromium chrome ffmpeg && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/* /wheels /tmp/requirements.txt /root/.cache


COPY backend /app/backend
COPY Conectividade /app/Conectividade

RUN useradd -m -u 1001 appuser && \
    mkdir -p /app/backend/app/data /app/storage/bsoft_sessions && \
    chown -R appuser:appuser /app

# USER appuser


EXPOSE 8000

CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
