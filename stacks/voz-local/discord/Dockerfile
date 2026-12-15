FROM node:22-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    python3 \
    make \
    g++ \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --system --create-home --home-dir /app --shell /usr/sbin/nologin vozbot

WORKDIR /app
COPY package.json ./
RUN npm install --omit=dev

COPY bot.mjs ./
RUN chown -R vozbot:vozbot /app

USER vozbot
CMD ["node", "bot.mjs"]
