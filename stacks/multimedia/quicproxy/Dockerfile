# Imagen mínima del proxy TLS→QUIC: python3 (stdlib) + curl con HTTP/3.
# Debian 13 trae curl 8.x con nghttp3, el mismo del host.
FROM docker.io/debian:13-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates python3 \
    && rm -rf /var/lib/apt/lists/*
COPY quicproxy.py /app/quicproxy.py
CMD ["python3", "/app/quicproxy.py"]