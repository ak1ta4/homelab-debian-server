import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import { Readable } from "node:stream";
import {
  AudioPlayerStatus,
  EndBehaviorType,
  StreamType,
  VoiceConnectionStatus,
  createAudioPlayer,
  createAudioResource,
  entersState,
  getVoiceConnection,
  joinVoiceChannel,
} from "@discordjs/voice";
import { Client, GatewayIntentBits } from "discord.js";
import prism from "prism-media";

function readSecret(fileVar, envVar) {
  const ruta = (process.env[fileVar] || "").trim();
  if (ruta) {
    try {
      return readFileSync(ruta, "utf-8").trim();
    } catch (err) {
      console.error(`[voz-discord] No se puede leer ${ruta}: ${err.message}`);
      return "";
    }
  }
  return (process.env[envVar] || "").trim();
}

const DISCORD_TOKEN = readSecret("DISCORD_BOT_TOKEN_FILE", "DISCORD_BOT_TOKEN");
const ALLOWED_USERS = new Set(
  readSecret("DISCORD_ALLOWED_USER_IDS_FILE", "DISCORD_ALLOWED_USER_IDS")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean),
);
const VOZ_API_URL = (process.env.VOZ_API_URL || "http://voz-api:8120").replace(/\/+$/, "");
const VOZ_API_TOKEN = readSecret("VOZ_API_TOKEN_FILE", "VOZ_API_TOKEN");
const LLM_API_URL = (
  process.env.LLM_API_URL || "http://ia-local:11434/v1/chat/completions"
).trim();
const LLM_API_KEY = readSecret("LLM_API_KEY_FILE", "LLM_API_KEY");
const LLM_MODEL = (process.env.LLM_MODEL || "qwen2.5:3b").trim();
const SYSTEM_PROMPT = (
  process.env.VOZ_SYSTEM_PROMPT ||
  "Eres Jarvis, asistente de voz del homelab. Responde en español, de forma natural, directa y breve (1 a 3 frases) porque tu respuesta se lee en voz alta."
).trim();

if (!VOZ_API_TOKEN) {
  console.error("[voz-discord] Falta VOZ_API_TOKEN_FILE/VOZ_API_TOKEN: no arranco sin token de voz-api.");
  process.exit(1);
}

if (!DISCORD_TOKEN) {
  console.log("[voz-discord] DISCORD_BOT_TOKEN vacio. Bot en espera hasta configurar secrets/discord_bot_token.");
  setInterval(() => {}, 3600_000);
} else {
  startBot();
}

function isAllowed(userId) {
  if (ALLOWED_USERS.size === 0) return false;
  return ALLOWED_USERS.has(userId);
}

function pcmToWav16k(pcmBuffer) {
  return new Promise((resolve, reject) => {
    const ff = spawn("ffmpeg", [
      "-f",
      "s16le",
      "-ar",
      "48000",
      "-ac",
      "2",
      "-i",
      "pipe:0",
      "-ar",
      "16000",
      "-ac",
      "1",
      "-f",
      "wav",
      "pipe:1",
    ]);
    const chunks = [];
    ff.stdout.on("data", (c) => chunks.push(c));
    ff.on("error", reject);
    ff.on("close", (code) => {
      if (code === 0) resolve(Buffer.concat(chunks));
      else reject(new Error(`ffmpeg exited with code ${code}`));
    });
    ff.stdin.end(pcmBuffer);
  });
}

async function transcribeWav(wavBuffer) {
  const form = new FormData();
  form.append("file", new Blob([wavBuffer], { type: "audio/wav" }), "turn.wav");
  form.append("language", "es");
  const res = await fetch(`${VOZ_API_URL}/v1/audio/transcriptions`, {
    method: "POST",
    headers: { Authorization: `Bearer ${VOZ_API_TOKEN}` },
    body: form,
  });
  if (!res.ok) throw new Error(`STT HTTP ${res.status}`);
  const data = await res.json();
  return String(data.text || "").trim();
}

async function askLlm(history, userText) {
  const messages = [
    { role: "system", content: SYSTEM_PROMPT },
    ...history.slice(-8),
    { role: "user", content: userText },
  ];
  const headers = { "Content-Type": "application/json" };
  if (LLM_API_KEY) headers.Authorization = `Bearer ${LLM_API_KEY}`;

  const res = await fetch(LLM_API_URL, {
    method: "POST",
    headers,
    body: JSON.stringify({
      model: LLM_MODEL,
      messages,
      max_tokens: 220,
      temperature: 0.4,
    }),
  });
  if (!res.ok) {
    const errTxt = await res.text().catch(() => "");
    throw new Error(`LLM HTTP ${res.status}: ${errTxt.slice(0, 120)}`);
  }
  const data = await res.json();
  return String(data.choices?.[0]?.message?.content || "").trim();
}

async function synthesizeSpeech(text) {
  const res = await fetch(`${VOZ_API_URL}/v1/audio/speech`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${VOZ_API_TOKEN}`,
    },
    body: JSON.stringify({ input: text }),
  });
  if (!res.ok) throw new Error(`TTS HTTP ${res.status}`);
  const arr = await res.arrayBuffer();
  return Buffer.from(arr);
}

function startBot() {
  const client = new Client({
    intents: [
      GatewayIntentBits.Guilds,
      GatewayIntentBits.GuildMessages,
      GatewayIntentBits.GuildVoiceStates,
      GatewayIntentBits.MessageContent,
    ],
  });

  const historyByGuild = new Map();
  const activeListening = new Set();

  client.once("ready", () => {
    console.log(`[voz-discord] Conectado como ${client.user.tag}`);
    if (ALLOWED_USERS.size === 0) {
      console.warn("[voz-discord] DISCORD_ALLOWED_USER_IDS vacio: se rechazara a todos los usuarios.");
    }
  });

  client.on("messageCreate", async (msg) => {
    if (msg.author.bot || !msg.guild) return;
    if (!isAllowed(msg.author.id)) return;

    const cmd = msg.content.trim().toLowerCase();

    if (cmd === "!salir") {
      const conn = getVoiceConnection(msg.guild.id);
      if (conn) {
        conn.destroy();
        await msg.reply("He salido del canal de voz.");
      }
      return;
    }

    if (cmd === "!entrar") {
      const vc = msg.member?.voice?.channel;
      if (!vc) {
        await msg.reply("Entra primero en un canal de voz.");
        return;
      }

      const connection = joinVoiceChannel({
        channelId: vc.id,
        guildId: msg.guild.id,
        adapterCreator: msg.guild.voiceAdapterCreator,
        selfDeaf: false,
        selfMute: false,
      });

      const player = createAudioPlayer();
      connection.subscribe(player);

      try {
        await entersState(connection, VoiceConnectionStatus.Ready, 15_000);
      } catch {
        connection.destroy();
        await msg.reply("No pude conectar al canal de voz.");
        return;
      }

      if (!historyByGuild.has(msg.guild.id)) historyByGuild.set(msg.guild.id, []);
      await msg.reply(`Conectado a **${vc.name}**. Habla cuando quieras (!salir para desconectar).`);

      const receiver = connection.receiver;
      receiver.speaking.on("start", (userId) => {
        if (!isAllowed(userId)) return;
        const lockKey = `${msg.guild.id}:${userId}`;
        if (activeListening.has(lockKey)) return;
        activeListening.add(lockKey);

        const opusStream = receiver.subscribe(userId, {
          end: { behavior: EndBehaviorType.AfterSilence, duration: 900 },
        });
        const decoder = new prism.opus.Decoder({
          rate: 48000,
          channels: 2,
          frameSize: 960,
        });

        const pcmChunks = [];
        opusStream.pipe(decoder);
        decoder.on("data", (chunk) => pcmChunks.push(chunk));

        decoder.on("end", async () => {
          activeListening.delete(lockKey);
          const pcm = Buffer.concat(pcmChunks);
          // Ignorar ruidos muy cortos (< 0.4s a 48kHz stereo 16-bit)
          if (pcm.length < 76_800) return;

          try {
            const wavIn = await pcmToWav16k(pcm);
            const text = await transcribeWav(wavIn);
            if (!text || text.length < 2) return;

            console.log(`[voz-discord] (${userId}): ${text}`);
            const hist = historyByGuild.get(msg.guild.id) || [];
            const reply = await askLlm(hist, text);
            if (!reply) return;

            hist.push({ role: "user", content: text }, { role: "assistant", content: reply });
            if (hist.length > 16) hist.splice(0, hist.length - 16);
            historyByGuild.set(msg.guild.id, hist);

            console.log(`[voz-discord] Jarvis: ${reply}`);
            const wavOut = await synthesizeSpeech(reply);
            const resource = createAudioResource(Readable.from(wavOut), {
              inputType: StreamType.Arbitrary,
            });
            player.play(resource);
            await entersState(player, AudioPlayerStatus.Playing, 5_000).catch(() => {});
          } catch (err) {
            console.error("[voz-discord] Error en turno de voz:", err.message);
          }
        });

        decoder.on("error", () => activeListening.delete(lockKey));
      });
    }
  });

  client.login(DISCORD_TOKEN).catch((err) => {
    console.error("[voz-discord] Error de login:", err.message);
  });
}
