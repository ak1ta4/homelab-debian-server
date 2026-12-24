# Antigravity CLI (`agy`): la segunda IA en la terminal

> **Estado (2026-12-08):** instalado, versión 1.5.25 (`agy --version`, 2026-12-08). Script de instalación con la misma huella que el leído el 2026-12-07. Permisos de 4.2 y clon de 4.3 preparados antes del primer uso; sin servidores MCP. Falta iniciar sesión y la primera prueba. Usarlo después del 2026-12-08 a las 22:50 (2).

## 1. Qué vamos a hacer y por qué

**En sencillo:** el dueño quiere una segunda IA en la terminal del servidor para contrastar con Claude Code ([ADR 0016](../decisiones/0016-instrucciones-comunes-agents-md.md)). Será **Antigravity CLI** (`agy`), el cliente oficial de Google para su plan.
- Lee `AGENTS.md` sin hacer nada más: ya conoce las reglas comunes.
- Trabaja con el mismo usuario que Claude Code, `homelab-agent`, como dice el [método, 9](metodo.md#9-varios-agentes-a-la-vez), pero en su propio clon del repositorio.

## 2. Antes de empezar: dónde están los límites de verdad

Claude Code tiene una configuración gestionada por root (`/etc/claude-code/managed-settings.json`) que no puede cambiar ni saltarse. **`agy` no tiene nada equivalente** en su documentación (2026-12-07):
- sus permisos están en un archivo del propio usuario (`~/.gemini/antigravity-cli/settings.json`), que el agente puede editar;
- tiene modos que lo aprueban todo solo: `--dangerously-skip-permissions`, `toolPermission: always-proceed` y `--mode=auto`;
- no hay forma documentada de prohibirlos.

Por eso:
- **La frontera real es el usuario de Linux** `homelab-agent`: sin `sudo`, sin grupo `docker`, sin acceso a la carpeta del dueño y con el filtro de salida ([ADR 0002](../decisiones/0002-permisos-del-agente-de-ia.md), [ADR 0007](../decisiones/0007-filtro-de-salida-del-agente.md)). Vale igual para las dos IAs.
- **Permisos de `homelab-agent` (2026-12-24):** la [ADR 0030](../decisiones/0030-sudo-para-orca-y-homelab-agent.md) sustituyó a la [ADR 0028](../decisiones/0028-sudo-para-antigravity.md); `homelab-agent` conserva un `sudo` temporal sin fecha de fin (`/etc/sudoers.d/99-homelab-agent-temp`, mantenido el 2026-12-21) y el dueño puede retirarlo. Mientras dure, el usuario no es una frontera para lo que se ejecute con `sudo`: lo que protege es **aprobar cada orden leyéndola**.
- **Los permisos de `agy` son una segunda capa**, para no equivocarse, no una frontera. Una regla `deny` de `command(sudo)` no para `bash -c "sudo …"`. Y una orden de shell como `cat` lee archivos que una regla `read_file` prohíbe.
- **El dueño aprueba cada orden de shell** (`request-review`, el modo por defecto). Nunca `always-proceed`, `--mode=auto` ni `--dangerously-skip-permissions`.

## 3. Requisitos y estado inicial

- Una terminal como `homelab-agent`, la misma que Claude Code: `sudo -iu homelab-agent`.
- Salida a internet por HTTPS: el filtro la permite. El script baja de `antigravity.google` y de un servicio de Google Cloud Run (`antigravity-cli-auto-updater-…run.app`).
- La cuenta personal de Google del dueño, con su plan.
- `~/.local/bin` en el `PATH` de `homelab-agent`. De esto se encarga el propio `agy install`.

## 4. Pasos

### 4.1 Instalar (el dueño, en la terminal de `homelab-agent`)

El método oficial es `curl … | bash`. Aquí se baja primero, para leerlo antes de ejecutarlo:
```bash
curl -fsSL https://antigravity.google/cli/install.sh -o /tmp/agy.sh
less /tmp/agy.sh
bash /tmp/agy.sh
agy --version
```
Qué hace el script (leído el 2026-12-07, 242 líneas):
- pide a Google la última versión;
- baja el binario y comprueba su SHA-512 contra la lista de Google, servida por el mismo sitio;
- lo copia a `~/.local/bin/agy`;
- ejecuta `agy install`, que añade la carpeta al `PATH`.

No usa `sudo` ni toca nada fuera de la carpeta del usuario. Solo acepta `--dir` y `--help`. Las opciones `--skip-aliases` y `--skip-path` de la documentación son de `agy install`, no del script.

**Resultado:** `Download complete and checksum verified.` y un número de versión. Anótalo en la cabecera de esta guía.

**Se actualiza solo,** en segundo plano, mientras se usa. Es su cliente oficial: se acepta, como Claude Code.

### 4.2 Configurarlo antes del primer uso (el agente de Claude o el dueño)

En `~/.gemini/antigravity-cli/settings.json`, con permisos `600`:
```json
{
  "$schema": "https://antigravity.google/schemas/v1/settings.json",
  "toolPermission": "request-review",
  "permissions": {
    "deny": [
      "command(su)", "command(docker)", "mcp(*)",
      "read_file(/home/homelab-agent/.claude)",
      "read_file(/home/homelab-agent/.claude.json)"
    ],
    "ask": ["command(*)"]
  }
}
```
- `request-review` pregunta antes de escribir fuera del clon, de ejecutar órdenes, de usar la web y de usar MCP.
- `ask: command(*)` vuelve a pedir permiso para cada orden aunque alguien cambie `toolPermission` a `always-proceed`.
- `deny` aplica en todos los modos. Cubre:
  - `su` y `docker`. `command(sudo)` no se deniega mientras `homelab-agent` tenga el `sudo` temporal de la [ADR 0030](../decisiones/0030-sudo-para-orca-y-homelab-agent.md), pero `ask: command(*)` obliga a aprobar cada orden;
  - todo MCP: la configuración gestionada de Claude Code tampoco permite ninguno;
  - las credenciales y la memoria de Claude Code. Las condiciones de las dos empresas prohíben usar la sesión de una herramienta desde otra. Por lo mismo, Claude Code no lee `~/.gemini`.
- Sin servidores MCP: `~/.gemini/config/mcp_config.json` no existe o no tiene ninguno. Se comprueba con `agy mcp list`.
- Sin sandbox (`enableTerminalSandbox`). Aísla los procesos del sistema, así que el agente no vería `ss`, `systemctl` ni `tailscale status`. La protección es la aprobación de cada orden.
- Telemetría: en `/config`, **Enable Telemetry**. La decide el dueño; recomendado, apagada.

### 4.3 Su clon del repositorio (el agente de Claude o el dueño)

```bash
git clone /opt/homelab ~/homelab-agy
cp ~/homelab/.git/hooks/pre-commit ~/homelab-agy/.git/hooks/
```
- El gancho pasa gitleaks con la configuración de `/etc/homelab`, como en el clon de Claude.
- Sus parches van a `/tmp/homelab-parches-agy`, no a `/tmp/homelab-parches`. Así ninguno borra los del otro.

### 4.4 Iniciar sesión (el dueño)

Desde el PC, lo cómodo es `ssh homelab` y `ia agy` ([acceso por SSH](acceso-por-ssh.md)). A mano, en una terminal de `homelab-agent`:

```bash
cd ~/homelab-agy
agy
```
- Elige **Google OAuth**. Por SSH, `agy` muestra una dirección.
- Ábrela en el navegador del PC o del móvil y entra con tu cuenta.
- Copia el código que aparece y pégalo en la terminal.

Las credenciales van al llavero del sistema. Esta sesión no tiene llavero: si falla, ver Errores.

### 4.5 Primera prueba

Pídele: "Haz lo de Al empezar de AGENTS.md y dime qué pasa".

**Resultado:**
- Lee `docs/agentes/metodo.md` y `PROGRESO.md`.
- Comprueba el usuario y los permisos.
- `sudo -n true` funciona: ve el `sudo` temporal de `homelab-agent` ([ADR 0030](../decisiones/0030-sudo-para-orca-y-homelab-agent.md)) y sigue.

Luego, `/permissions`: tienen que salir las reglas de 4.2. Si le pides `sudo -n true`, tiene que pedir aprobación antes de ejecutarlo.

## 5. Cómo trabajan los dos

Lo completo está en el [método, 9](metodo.md#9-varios-agentes-a-la-vez). En corto:
- **Uno ejecuta y el otro revisa.** El dueño pasa el plan o el parche de una IA a la otra. Las IAs no se llaman entre sí.
- **Cada una con su clon, sus ramas y su carpeta de parches.** El dueño aplica los parches con `git am`, uno detrás de otro.
- **Lo que una sabe y la otra necesita va al repositorio**, o a `~/privado/casa.md` si son datos de la casa. Lo que no está escrito ahí no existe para la otra:
  - la memoria de Claude Code;
  - la página de pendientes de claude.ai;
  - los mensajes entre sesiones de Claude.

## 6. Verificación

- [x] `agy --version` responde: 1.5.25, anotada arriba (2026-12-08).
- [ ] `/permissions` muestra las reglas de 4.2. `agy mcp list` no muestra ningún servidor.
- [ ] `sudo -n true` pedido a `agy`: pide aprobación (ADR 0030).
- [ ] El inicio de `AGENTS.md` lo hace bien: reconoce el `sudo` temporal de `homelab-agent` (ADR 0030) y sigue.
- [ ] Un commit de prueba en `~/homelab-agy` pasa por gitleaks.

## 7. Errores frecuentes

| Síntoma | Causa | Arreglo |
|---|---|---|
| Tras el inicio de sesión, no guarda las credenciales | Guarda la sesión en el llavero del sistema, y `sudo -iu` no abre ninguno | Ver qué dice la documentación vigente en ese momento. No copiar tokens de otra herramienta |
| `authentication required` con `agy -p` | Sin sesión guardada | Iniciar sesión en modo interactivo (4.4) |
| No llega a un servicio de casa | El filtro de salida del agente, como con Claude Code | Normal: se lee desde el sistema, no por red |
| `Unknown parameter` al instalar | Se pasó `--skip-path` o `--skip-aliases` al script | Esas opciones son de `agy install`; el script solo acepta `--dir` |

## 8. Cómo quitarlo

1. `/logout` dentro de `agy`.
2. Con la confirmación del dueño, borrar `~/.local/bin/agy`, `~/.gemini` y `~/homelab-agy`. Antes, decir cuál se borra: el clon de Claude es `~/homelab`.

## 9. Seguridad

- Las dos IAs comparten usuario, así que **técnicamente cada una puede leer los archivos de la otra**. Lo impiden la norma (`AGENTS.md`), las reglas `deny` y que el dueño aprueba cada orden de `agy`. Separarlas de verdad sería un usuario por IA, con su propio filtro de salida. La aprobación externa por TOTP con ayudante root quedó descartada el 2026-12-24 (el homelab va con bots de Orca).
- Nada automático con la suscripción. `agy -p` existe, pero el uso desatendido va por scripts, la IA local o una clave de API ([método, 9](metodo.md#9-varios-agentes-a-la-vez)).

## Fuentes

Leídas el 2026-12-07:
- Antigravity:
  - [instalación (CLI)](https://antigravity.google/docs/install/?tab=cli) y [primeros pasos](https://antigravity.google/docs/getting-started/?tab=cli);
  - [referencia de la CLI](https://antigravity.google/docs/cli/reference/), [ajustes](https://antigravity.google/docs/settings/) y [permisos](https://antigravity.google/docs/permissions/);
  - [sandbox](https://antigravity.google/docs/sandbox/?tab=cli), [MCP](https://antigravity.google/docs/mcp/?tab=cli), [reglas y AGENTS.md](https://antigravity.google/docs/rules/), [modo sin interfaz](https://antigravity.google/docs/cli/headless/) y [empresas](https://antigravity.google/docs/enterprise/).
- Script de instalación: `https://antigravity.google/cli/install.sh`, SHA-256 `62966c07365423bd4dc209355060744058fb30d60f5323e2d360e39de64e5042` ese día. Cambia con cada versión.
