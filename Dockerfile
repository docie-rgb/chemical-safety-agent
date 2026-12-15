# Public demo image: CSA_PUBLIC=1 (bundled fictional samples only, no uploads, no Local/Hybrid, no Ollama).
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends fonts-nanum && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY config config
COPY rules rules
COPY seed seed
COPY assets/sign_asset_manifest.json assets/sign_asset_manifest.json
COPY demo demo
COPY eval/datasets/synthetic eval/datasets/synthetic
ENV CSA_PUBLIC=1 \
    CSA_LLM_MODE=demo \
    CSA_DATA_DIR=/data \
    CSA_DB_URL=sqlite:////data/csa.db \
    CSA_REPLAY_DIR=/app/demo/replay \
    CSA_FONT_PATH=/usr/share/fonts/truetype/nanum/NanumGothic.ttf \
    PORT=8000
# Cloud mode stays off unless CSA_ALLOW_CLOUD=1, GEMINI_API_KEY (secret) and verified quotas in config/llm_quota.json.
# Set CSA_SESSION_SECRET as a platform secret so sessions survive restarts.
RUN mkdir -p /data && useradd -m appuser && chown -R appuser /data
USER appuser
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
