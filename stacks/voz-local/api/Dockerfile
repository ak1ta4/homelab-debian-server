# Python 3.11: piper-phonemize 1.1.0 (dependencia de piper-tts 1.2.0) no tiene
# wheel manylinux para cp312; con cp311 si existe y el CLI "piper" es compatible.
FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system --gid 10001 voz \
    && useradd --system --uid 10001 --gid voz --no-create-home --home-dir /tmp --shell /usr/sbin/nologin voz

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py .
RUN mkdir -p /modelos && chown -R 10001:10001 /app /modelos

USER 10001:10001
EXPOSE 8120

CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8120"]
