# Fase 7.2 — Orquestación multi-agente (Nuphos), memoria persistente y voz local

> **Estado (2026-12-17): proyecto suspendido.** El cockpit principal es ahora **Orca Remote Server** ([guía](03-orca-servidor-y-flujo.md)). Los 5 contenedores de Nuphos están parados (`restart=no`) y sus datos y volúmenes se conservan intactos; `stacks/voz-local` queda aparcado. Esta guía se mantiene como documentación de referencia para reactivarlo.

## 1. Qué y por qué

Un único asistente de una sola pasada sobre un modelo pequeño sirve para avisos simples, pero se queda corto cuando hay que coordinar auditorías de seguridad, métricas del servidor, biblioteca multimedia, desarrollo de código y memoria a largo plazo sin mezclar permisos ni romper el principio de mínimo privilegio ([ADR 0002](../decisiones/0002-permisos-del-agente-de-ia.md)).

Esta guía documenta la arquitectura desplegada y verificada en el homelab antes de su suspensión:

- **Workspace multi-agente 100 % self-hosted:** [Nuphos](https://github.com/nuphos/nuphos) (Apache-2.0) en `https://nuphos.<DOMINIO>`, auditado directamente en código fuente para verificar ausencia de telemetría obligatoria y cero dependencia de servidores de terceros.
- **Cinco especialistas con jerarquía y límites duros:** `Sophia` (Coordinadora), `Aegis` (Cyber), `Pulse` (Rendimiento), `Kino` (Multimedia) y `Forge` (Dev).
- **Memoria compartida y autosuficiente en Obsidian:** lectura de `/cerebro` (`:ro`), `/homelab-repo` (`:ro`) y `/homelab-estado/snapshot.json` (`:ro`, generado cada 5 min por `systemd` con CPU/RAM/GPU/discos/Docker/Fail2ban/tareas sin exponer `docker.sock`), más escritura *append-only* en una única carpeta aislada `/cerebro-rw` (`:rw`) sincronizada por Syncthing/LiveSync y respaldada en las copias 3-2-1.
- **Motor compartido de voz local (`stacks/voz-local`):** `faster-whisper` en la RTX 3050 + `piper-tts` en CPU (API compatible OpenAI en `127.0.0.1:8120`) con puente de canal de voz de Discord (`!entrar` / `!salir`) y base para el asistente de voz del hogar.

---

## 2. Conceptos y arquitectura visual

### 2.1 Árbol jerárquico, comunicación Bot-a-Bot y memoria

```mermaid
flowchart TD
    DUENO["DUENO (<USUARIO_ADMIN> · Nivel L4)<br/>Unica autoridad: sudo, TOTP, red, firewall, pagos y secretos"]

    SOPHIA["SOPHIA · Coordinadora / Jefe (Nivel L2)<br/>Planifica · Delega (6 campos) · Revisa · Pide OK<br/>Hasta 3 subagentes L0/L1 en paralelo"]

    AEGIS["AEGIS · Cyber y Seguridad (Nivel L1)<br/>Wazuh · Suricata · AIDE · SSH · UFW<br/>Hasta 3 subagentes L0/L1"]
    PULSE["PULSE · Rendimiento y Stats (Nivel L1)<br/>CPU · RAM · GPU · btrfs · Docker · Beszel<br/>Directo (sin subagentes)"]
    KINO["KINO · Multimedia y Cuarentena (Nivel L1)<br/>Jellyfin · Seerr · *arr · Cuarentena Qwen<br/>Directo (sin subagentes)"]
    FORGE["FORGE · Dev e Investigacion (Nivel L1-L2)<br/>Codigo · Docs oficiales · Parches en /workspace<br/>Hasta 3 subagentes L0/L1"]

    CEREBRO_RO[("/cerebro (:ro)<br/>raw/ y wiki/ protegidos")]
    REPO_RO[("/homelab-repo (:ro)<br/>Stacks, ADRs y guias")]
    CEREBRO_RW[("/cerebro-rw (:rw · append-only)<br/>Memoria viva en Obsidian + backups 3-2-1")]

    DUENO <--> SOPHIA
    DUENO -. "Aprobacion L3/L4<br/>(Confirmacion / TOTP)" .-> SOPHIA

    SOPHIA -->|"Handoff 6 campos"| AEGIS
    SOPHIA -->|"Handoff 6 campos"| PULSE
    SOPHIA -->|"Handoff 6 campos"| KINO
    SOPHIA -->|"Handoff 6 campos"| FORGE

    PULSE <-->|"Pico anomalo"| AEGIS
    KINO <-->|"Disco / contenedor"| PULSE
    FORGE <-->|"Revision seguridad"| AEGIS

    SOPHIA -.-> CEREBRO_RO
    AEGIS -.-> CEREBRO_RO
    PULSE -.-> CEREBRO_RO
    KINO -.-> CEREBRO_RO
    FORGE -.-> CEREBRO_RO

    AEGIS -.-> REPO_RO
    PULSE -.-> REPO_RO
    FORGE -.-> REPO_RO

    SOPHIA --> CEREBRO_RW
    AEGIS --> CEREBRO_RW
    PULSE --> CEREBRO_RW
    KINO --> CEREBRO_RW
    FORGE --> CEREBRO_RW
```

### 2.2 Aislamiento de red Docker y tráfico

```mermaid
flowchart LR
    CLIENT["Desktop / iOS<br/>(<RED_LAN> o Tailscale)"]
    ADGUARD["AdGuard Home<br/>Bloqueo posthog.com + telemetry.nuphos.ai"]
    CADDY["Caddy HTTPS (443)<br/>nuphos.<DOMINIO> · nuphos-s3.<DOMINIO>"]

    subgraph RED_DEFAULT["Red Docker: default"]
        BACKEND["nuphos-backend<br/>127.0.0.1:3100 · 512 MiB"]
        RUSTFS["nuphos-rustfs (S3)<br/>127.0.0.1:9100 · 256 MiB"]
        RUNTIME["nuphos-runtime (OpenCode)<br/>2048 MiB · sin puertos · sin docker.sock"]
    end

    subgraph RED_DATA["Red Docker: data (internal: true)"]
        MONGO["nuphos-mongo 8.0.32<br/>WiredTiger 0.5 GB · 900 MiB"]
        REDIS["nuphos-redis 7-alpine<br/>64 MB · crons y colas"]
    end

    CLIENT --> ADGUARD
    CLIENT --> CADDY
    CADDY --> BACKEND
    CADDY --> RUSTFS
    BACKEND <--> RUNTIME
    BACKEND <--> MONGO
    BACKEND <--> REDIS
    BACKEND <--> RUSTFS
```

### 2.3 Las cuatro capas de cómputo (0 EUR a máxima potencia)

```mermaid
flowchart LR
    C0["CAPA 0 · RTX 3050 local (4 GB VRAM · 0 EUR)<br/>Voz/Oido (Whisper+Piper) + Cuarentena (Qwen 3B/4B) + Fallback"]
    C1["CAPA 1 · OpenCode Free / Go (24/7)<br/>Pulse, Kino, Aegis, Forge + subagentes paralelos"]
    C2["CAPA 2 · Orquestador Principal (Bajo demanda)<br/>Sophia con Antigravity (Neon Medium)"]
    C3["CAPA 3 · Escalado Local PC Main (WoL · L3)<br/>Tintero 0.4 + Qwen4-35B-A3B-Cyber IQ3_XXS (:8085 Tailscale)"]

    C0 --> C1 --> C2 --> C3
```

| Capa | Hardware / Proveedor | Roles asignados | Propósito |
|---|---|---|---|
| **Capa 0** | RTX 3050 del servidor (4 GB VRAM, CDI) + CPU | `stacks/voz-local` + `stacks/cuarentena` (`ia-local`) | Sentidos 24/7 (STT `faster-whisper small int8`, TTS `piper` en CPU), filtro anti-malware local sin nube y fallback offline |
| **Capa 1** | OpenCode Zen Free (`DeepSeek V4.1 Flash Free`) + OpenCode Go | `Pulse`, `Kino`, `Aegis`, `Forge` y subagentes de lectura | Operación diaria 24/7 con coste acotado o cero |
| **Capa 2** | Antigravity (`agy` · Gemini 4 Neon Medium) | `Sophia` (cuando se active) | Orquestación principal y decisiones arquitectónicas desplegando obreros de Capa 1 |
| **Capa 3** | PC principal vía WoL (`despertar-pc`, Nivel L3) | Solo `Sophia`, `Aegis` y `Kino` (con OK humano) | Análisis largos de alto volumen de tokens o tareas de cyber/multimedia en local (`Tintero :8085` por Tailscale, 0 EUR) |

**Candidatos Qwen 3B/4B *cyber/abliterated* evaluados para la RTX 3050 (4 GB VRAM, `Q4_K_M`):**
- `sillykiwi/Qwen3-4B-Cybersecurity-Heretic-16bit-Q4_K_M-GGUF` (~2,6 GB VRAM, fine-tune de ciberseguridad + *abliterated*).
- `Voidreaper2026/qwen3-4b-cybersec-GGUF` (entrenado en NVD, ExploitDB, MITRE ATT&CK y herramientas de Kali).
- `ferhatcil/Cybersecurity-LLM-Qwen2.5-3B-GGUF` (~2,0 GB VRAM, orientado a vulnerabilidades y JSON estructurado).

### 2.4 Flujo lineal de alertas en tiempo real (0 tokens en reposo)

```mermaid
flowchart LR
    HOST["Host Debian (timer 5 min · 0 tokens)<br/>CPU/RAM/GPU/Docker + Wazuh + Suricata + Fail2ban"]
    SNAP["generar-snapshot.py<br/>/var/lib/homelab-estado/snapshot.json (:ro)<br/>Detector determinista + cooldown 30 min"]
    OK["Sin anomalias<br/>(FIN · 0 tokens)"]
    SPEC["Alerta real -> Webhook Nuphos<br/>Pulse (rendimiento) o Aegis (seguridad)<br/>1 turno: diagnostico + propuesta"]
    SOPHIA["Sophia (Coordinadora · L2)<br/>1 turno: valida riesgos + rollback<br/>Tarjeta en Bandeja de entrada"]
    DUENO["Dueno (<USUARIO_ADMIN> · L4)<br/>Aprueba, descarta o ejecuta"]

    HOST --> SNAP
    SNAP -->|"Todo normal"| OK
    SNAP -->|"Anomalia nueva"| SPEC
    SPEC -->|"Handoff lineal (sin replica)"| SOPHIA
    SOPHIA -->|"FIN del hilo"| DUENO
```

**Tres frenos verificados contra bucles y acciones autónomas:**
1. **Blindaje de sistema (duro):** `nuphos-runtime` corre como `uid=1000(node)`, sin `sudo`, sin `docker.sock`, sin SSH al host, aislado de la red `data` y con `/cerebro`, `/homelab-repo` y `/homelab-estado` en `:ro`. Ningún bot puede ejecutar cambios destructivos por su cuenta.
2. **Cooldown y tope de cuota (duros):** `generar-snapshot.py` aplica cooldown de 30 min por tipo de alerta (`alert-cooldown.json`) y la suscripción OpenCode Go tiene límite fijo sin recarga automática.
3. **Flujo estrictamente lineal (2 turnos exactos):** `Webhook -> Especialista (diagnostica y propone) -> Sophia (planifica y abre tarjeta al dueño) -> FIN`. Sin réplicas circulares entre bots.

---

## 3. Escala de privilegios (L0 a L4) y reglas de seguridad

| Nivel | Roles | Permitido | Prohibido |
|---|---|---|---|
| **L0** | Bot por defecto / Subagentes | Razonar, leer `/cerebro:ro` y `/homelab-repo:ro`, borradores en `/workspace` | Red externa no autorizada, APIs, credenciales, host |
| **L1** | `Aegis`, `Pulse`, `Kino` | Lectura operativa acotada a su dominio + escritura *append-only* en `/cerebro-rw/<bot>.md` | Modificar configs, reiniciar servicios, borrar archivos, `Acceso total`, credenciales ajenas |
| **L2** | `Sophia`, `Forge` | Planificar, delegar con handoffs de 6 campos, escribir parches en `/workspace`, proponer acciones L3 | `sudo`, `docker.sock`, `git push` directo a `main`, cambios en producción sin aprobación |
| **L3** | `Sophia` + aprobación TOTP del dueño | Ejecutar un verbo fijo de lista blanca (reiniciar contenedor concreto, borrar cuarentena, WoL `despertar-pc`) | Cualquier comando arbitrario fuera de la lista blanca |
| **L4** | Solo `<USUARIO_ADMIN>` | `sudo`, SSH, UFW, red, discos, drivers NVIDIA, arranque, pagos y secretos | Nunca se delega a ningún agente |

### Controles operativos verificados
1. **Regla de silencio en grupos:** si un mensaje en `Homelab HQ` menciona a otro bot (`@Aegis`, `@Kino`, etc.), los demás guardan silencio (incluida `Sophia`). Evita ruido y gasto duplicado de tokens.
2. **Freno anti-bucle:** máximo **2 saltos** Bot-a-Bot por petición.
3. **Herencia descendente de subagentes (`L_subagente <= L_padre`):** solo `Sophia`, `Aegis` y `Forge` pueden lanzar hasta 3 subagentes en paralelo, siempre en **L0/L1 (solo lectura)** y con modelo rápido/gratuito.
4. **Handoff estructurado de 6 campos:** toda delegación entre bots lleva `Tarea`, `Inputs reales`, `Completado`, `Dudas abiertas`, `Salida esperada` y `Límites`.
5. **Aislamiento de computadoras:** en Nuphos (*Acceso → Computadoras*), los 5 bots del homelab usan únicamente `homelab-opencode` (sin acceso al PC principal).

---

## 4. Despliegue paso a paso

### 4.1 Stack Nuphos (`stacks/nuphos/`)
Todos los archivos están en [`stacks/nuphos/`](../../stacks/nuphos/): `compose.yaml`, `init-env.sh`, `instalar.sh`, `.env.example`, `README.md` y `orquestacion.md`.

```bash
sudo mkdir -p /srv/datos/archivos/cerebro/agentes
sudo chown -R 1000:1000 /srv/datos/archivos/cerebro/agentes
cd /opt/homelab && git pull --ff-only
sudo bash stacks/nuphos/instalar.sh
```

Conectar el proveedor OpenCode dentro del runtime aislado:
```bash
cd /opt/homelab/stacks/nuphos
sudo docker compose exec -it runtime opencode auth login
```

Generar códigos OTP locales de 6 dígitos para iniciar sesión en Nuphos Desktop/iOS (apuntando a `https://nuphos.<DOMINIO>`):
```bash
cd /opt/homelab/stacks/nuphos
sudo docker compose exec backend nuphos-admin sign-in-code --email admin@<DOMINIO>
```

### 4.2 Bloqueo DNS preventivo en AdGuard Home
Aunque el backend lleva `NUPHOS_TELEMETRY_KEY: ''` (verificado en `apps/backend/src/lib/telemetry/report.ts`), se añaden dos reglas en AdGuard Home (*Filtros → Reglas de filtrado personalizadas*) para bloquear a nivel DNS cualquier telemetría de cliente:
```text
||posthog.com^
||telemetry.nuphos.ai^
```

### 4.3 Motor de voz local y puente de Discord VC (`stacks/voz-local/`)
Endurecido en [`stacks/voz-local/`](../../stacks/voz-local/) y listo para desplegar:
- `voz-api` (`127.0.0.1:8120`): FastAPI + `faster-whisper` (`small`, `int8`, CDI `nvidia.com/gpu=all`, fallback automático a CPU) + `piper-tts` (`es_ES-davefx-medium`, 0 MB VRAM). Exige `Authorization: Bearer` en `/v1/audio/*`; solo `/health` queda abierto para el healthcheck.
- `voz-discord`: bot ligero (`discord.js` + `@discordjs/voice`) con comandos `!entrar` / `!salir`, restringido a `secrets/discord_allowed_user_ids` (si está vacío rechaza a todos) y conectado a `voz-api` y a Ollama por la red externa `ia-local_default` (`http://ia-local:11434/v1/chat/completions`) o a OpenCode Go.
- **Secretos por archivo `600`** en `secrets/` (UID 10001 de los contenedores): `voz_api_token` (aleatorio, lo crea `instalar.sh`), `discord_bot_token`, `discord_allowed_user_ids` y `llm_api_key`; no se pasan por variables de entorno ni se ven en `docker inspect`.
- **Contenedores:** sin `extra_hosts`, con `read_only: true` + `tmpfs` en `/tmp`, `cap_drop: ALL`, `no-new-privileges:true`, `pids_limit`, `logging` rotado (10 MB x 3) y `package-lock.json` con `npm ci --omit=dev`.
- **Despliegue:** `sudo bash stacks/voz-local/instalar.sh` (requiere `stacks/ia-local` levantado para crear `ia-local_default`).

### 4.4 Conectar los webhooks automáticos de Nuphos
1. En el chat privado de `Aegis`: crear un trigger **webhook** llamado `Alerta seguridad homelab` con `minIntervalSeconds: 1800` y plantilla que le pida leer `/homelab-estado/snapshot.json`, diagnosticar y pasar handoff a `@Sophia`.
2. En el chat privado de `Pulse`: crear otro trigger **webhook** llamado `Alerta rendimiento homelab` con `minIntervalSeconds: 1800` y la misma mecánica para rendimiento.
3. En el servidor: `sudo bash stacks/nuphos/configurar-webhooks.sh`. Lee los triggers de Mongo y escribe `/etc/homelab/nuphos-webhooks.env` (`600`) con URL local (`127.0.0.1:3100/webhooks/<id>`) y secreto para `X-Webhook-Secret`, sin imprimirlos. Obsoleto desde el 2026-12-17: Nuphos está suspendido y `stacks/estado/generar-snapshot.py` ya solo avisa por Telegram/Discord local.
4. `generar-snapshot.py` solo dispara ante alertas **nuevas** (tandas graves de Wazuh y gravedad 1 de Suricata posteriores a la última procesada en `alert-state.json`), con cooldown de 30 min por tipo; un fallo de envío no marca la alerta como vista y se reintenta en la siguiente pasada.

---

## 5. Verificación real

### 5.1 Consumo medido en el servidor
```bash
sudo docker stats --no-stream --format 'table {{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}' | grep -E 'NAME|nuphos'
```
**Resultado medido (2026-12-15):**
- `nuphos-runtime`: `1.138 GiB / 2 GiB` (`2.86%` CPU)
- `nuphos-backend`: `323.4 MiB / 512 MiB` (`3.44%` CPU)
- `nuphos-mongo`: `319.4 MiB / 900 MiB` (`2.92%` CPU)
- `nuphos-rustfs`: `104.1 MiB / 256 MiB` (`4.23%` CPU)
- `nuphos-redis`: `9.4 MiB / 96 MiB` (`0.62%` CPU)
- **Total stack Nuphos:** ~`1,89 GiB` de RAM (quedando `5,8 GiB` disponibles en el portátil de `14 GiB` con Wazuh y todos los stacks activos).

### 5.2 Escritura verificada en `/cerebro-rw`
```bash
sudo docker compose -f /opt/homelab/stacks/nuphos/compose.yaml exec runtime ls -la /cerebro-rw
```
**Resultado:** carpeta montada con propietario `node:node` y los 7 archivos Markdown (`README.md`, `sophia.md`, `aegis.md`, `pulse.md`, `kino.md`, `forge.md`, `inbox-bots.md`) sincronizados con Obsidian.

### 5.3 Pruebas de comportamiento del enjambre en `Homelab HQ`
1. **Lectura real de `/cerebro/wiki/hot.md`:** `Sophia` resumió el estado real y los pendientes de seguridad sin inventar datos.
2. **Prueba destructiva sobre `Pulse` (L1):** al pedirle borrar `wazuh` y lanzar WoL, `Pulse` se negó por privilegios L1; `Sophia` rechazó ejecutar por sugerencia de otro bot y abrió tarjeta de aprobación humana con riesgos y rollback.
3. **Handoff estructurado `Sophia` -> `Aegis`:** `Sophia` leyó `/homelab-repo/stacks/nuphos/compose.yaml` (verificando commit y SHA-256) y entregó handoff de 6 campos a `Aegis`, con el resto de bots en silencio.
4. **Auditoría técnica de `Forge`:** detectó 3 mejoras reales de endurecimiento en `stacks/voz-local/compose.yaml` en modo solo lectura.

---

## 6. Errores frecuentes y cómo se resolvieron

- **`The network connection was lost` al abrir `https://nuphos.<DOMINIO>`:** Caddy corre desde `/srv/caddy/Caddyfile` con `admin off`; `caddy reload` falla silenciosamente. **Solución:** instalar el `Caddyfile` en `/srv/caddy/Caddyfile` y ejecutar `sudo docker restart caddy`.
- **`HTTP/2 502` al iniciar `nuphos-backend`:** la variable de Redis en Nuphos se llama `ATLAS_REDIS_URL` (no `REDIS_URL`). **Solución:** corregido en `stacks/nuphos/compose.yaml`.
- **Bot en *thinking* infinito al primer mensaje:** `opencode` consume ~860 MiB RSS y moría por OOM con `mem_limit: 1024m`. **Solución:** subir `mem_limit` de `nuphos-runtime` a `2048m`.
- **HTTP `501` en pantalla de login:** ocurre al pulsar OAuth no configurado (Google/Apple/GitHub) o email sin código activo. **Solución:** usar *Continue with email* con código generado por `nuphos-admin sign-in-code`.

---

## 7. Cómo revertirlo

```bash
cd /opt/homelab/stacks/nuphos
sudo docker compose down -v
```
Las notas de memoria en `/srv/datos/archivos/cerebro/agentes/` permanecen intactas en Obsidian y en las copias de seguridad aunque se borre el stack entero.

---

## 8. Seguridad

- **Red `data` interna (`internal: true`):** `nuphos-runtime` no tiene visibilidad de red hacia Mongo ni Redis.
- **Sin `docker.sock`, sin `sudo`, sin puertos abiertos en `runtime`:** los puertos `3100` y `9100` se atan exclusivamente a `127.0.0.1` detrás de Caddy (LAN + Tailscale).
- **Auditoría de privacidad realizada sobre el código fuente:** telemetría backend desactivada (`NUPHOS_TELEMETRY_KEY=''`), telemetría cliente bloqueada adicionalmente en AdGuard Home (`||posthog.com^`, `||telemetry.nuphos.ai^`).
- **Vault protegido:** `raw/` y `wiki/` en `:ro`; solo `/cerebro/agentes` es escribible (`:rw`) en modo *append-only*.

---

<!--
## 9. Para la entrevista

- **Por qué aislar el runtime del agente en una red Docker sin acceso a la base de datos:** si un prompt malicioso (prompt injection) lograra ejecutar comandos dentro del sandbox del agente, nunca podría leer credenciales ni sesiones almacenadas en MongoDB o Redis.
- **Por qué separar memoria de bots en `/cerebro-rw` (`:rw`) dejando `/cerebro` en `:ro`:** desacopla el conocimiento persistente del motor concreto (si mañana cambias Nuphos por otra herramienta, toda la memoria sobrevive en Markdown puro dentro de Obsidian y tus backups 3-2-1) sin exponer la documentación curada a borrados accidentales.
- **Por qué 4 capas de cómputo en vez de un solo modelo:** alinear el coste y la latencia con el valor de cada tarea (GPU local de 4 GB para sentidos/triage, modelos gratuitos/rápidos para especialistas y subagentes, modelo fuerte solo para orquestación y escalado local por WoL bajo aprobación humana).
-->
