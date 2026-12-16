FROM node:22-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    python3 \
    make \
    g++ \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system --gid 10001 vozbot \
    && useradd --system --uid 10001 --gid vozbot --no-create-home --home-dir /tmp --shell /usr/sbin/nologin vozbot

ENV NODE_ENV=production
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev

COPY bot.mjs ./
RUN chown -R 10001:10001 /app

USER 10001:10001
CMD ["node", "bot.mjs"]
