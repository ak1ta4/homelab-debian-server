# Hablar con las IAs del servidor por SSH

> **Estado (2026-12-08):** menú `ia` instalado en `/usr/local/bin/ia` y configuración de tmux del agente puesta. Probado en el servidor: abre una sesión, sigue viva al cortar la conexión y avisa del `sudo` antes de abrir Antigravity. Falta la prueba del dueño desde el PC (6).

## 1. Qué es y por qué

**En sencillo:** desde el PC abres una terminal, entras al servidor por SSH, escribes `ia` y eliges con quién hablar: **Claude Code** o **Antigravity**. Cada una se queda abierta en el servidor aunque cierres la terminal o se corte la red: al volver a escribir `ia`, sigues donde lo dejaste.

**Técnicamente:**
- Entras con tu usuario, `<USUARIO_ADMIN>`, con clave y TOTP, como siempre ([SSH de emergencia](../01-base-y-endurecimiento/02-ssh-de-emergencia.md)).
- `ia` abre cada IA como `homelab-agent` (`sudo -iu homelab-agent`), igual que se hacía a mano. Las dos IAs nunca corren con tu usuario.
- Cada una vive en su propia sesión de **tmux** del usuario `homelab-agent`: `claude`, `agy` y, si la pides, `terminal`.
- Claude trabaja en `~/homelab` y Antigravity en `~/homelab-agy`, cada una en su clon ([método, 9](metodo.md#9-varios-agentes-a-la-vez)).

## 2. Una vez, en el PC (Windows)

### 2.1 La clave SSH

Si **formateaste el PC** y no restauraste la carpeta `%USERPROFILE%\.ssh`, la clave antigua ya no está. Para comprobarlo:
```
dir %USERPROFILE%\.ssh
```
- Si existe `id_ed25519`, sigue en 2.2.
- Si no, crea una nueva y autorízala como en [SSH de emergencia, 4.1 y 4.2](../01-base-y-endurecimiento/02-ssh-de-emergencia.md#41-crear-la-clave-en-el-pc-pc-símbolo-del-sistema-tu-usuario-de-windows). Para pegar la clave pública en el servidor, entra por escritorio remoto. Después, borra de `~/.ssh/authorized_keys` la línea de la clave del PC antiguo.

### 2.2 Un nombre corto para el servidor

En `%USERPROFILE%\.ssh\config` (créalo con el Bloc de notas si no existe, **sin** extensión `.txt`):
```
Host homelab
    HostName <IP_SERVIDOR>
    User <USUARIO_ADMIN>
    # Mantiene viva la conexión y detecta antes un corte.
    ServerAliveInterval 30
```
Para fuera de casa, añade otro con la IP de la tailnet ([acceso remoto](../03-acceso-remoto.md)):
```
Host homelab-fuera
    HostName <IP_TAILSCALE_SERVIDOR>
    User <USUARIO_ADMIN>
    ServerAliveInterval 30
```

### 2.3 Una pestaña de Windows Terminal que entra directa (opcional)

Windows Terminal → **Configuración → Agregar un perfil nuevo → Perfil nuevo vacío**:
- **Nombre:** `Homelab IA`.
- **Línea de comandos:** `ssh -t homelab ia`.

Al abrir esa pestaña, pide el código TOTP y, después, la contraseña de `sudo`, y sale el menú. Puedes hacer otros dos perfiles con `ssh -t homelab ia claude` y `ssh -t homelab ia agy`, que van directos.

## 3. Cada día

```
ssh homelab
```
(o `ssh homelab-fuera` fuera de casa). Pide la frase de la clave, si tiene, y el código TOTP. Después:
```bash
ia
```
```
Sesiones abiertas:
claude: 1 windows (created …)

  1) Claude Code
  2) Antigravity
  3) Terminal del agente
  4) Salir
Elige:
```
- La primera vez en cada conexión, `sudo` te pide **tu** contraseña: es para pasar a `homelab-agent`.
- Si la IA **no estaba abierta**, pregunta si quieres **seguir la última conversación** (`s`, lo normal) o **empezar una nueva** (`n`).
- Si **ya estaba abierta**, vuelve a ella tal cual, sin preguntar.

Directo, sin menú: `ia claude`, `ia agy`, `ia terminal`. Para ver qué está abierto: `ia lista`.

### 3.1 Teclas de tmux

| Qué | Cómo |
|---|---|
| Salir **sin cerrar** la IA | `Ctrl+b` y luego `d`. Puedes cerrar la terminal o apagar el PC: sigue en el servidor |
| Subir por la conversación | La rueda del ratón |
| Seleccionar y copiar texto | Mantén `Mayúsculas` y selecciona con el ratón |
| Cambiar de IA | `Ctrl+b` y `d`, y otra vez `ia` |
| Ver en qué sesión estás | En la barra verde de abajo, a la izquierda: `[claude]`, `[agy]` o `[terminal]` |

Para **cerrar** una IA del todo, ciérrala como siempre: `/exit` o `Ctrl+c` dos veces. Queda una terminal de `homelab-agent` en la misma ventana; `exit` la cierra.

### 3.2 Elegir el modelo

| | Claude Code | Antigravity |
|---|---|---|
| Dentro de la conversación | `/model` | Ver `/help` en esa versión |
| Ver los modelos | `/model` | `agy models`, en `ia terminal` |
| Al abrir | `claude --model <modelo>` en `ia terminal` | `agy --model <modelo>` en `ia terminal` |

El modelo y el esfuerzo dependen del plan de cada cuenta.

## 4. Reglas que siguen valiendo

- **Hasta el 2026-12-08 a las 22:50, `homelab-agent` tiene `sudo` sin contraseña.** `ia agy` lo detecta, avisa y no abre Antigravity salvo que contestes `s`. Lo recomendado es esperar ([Antigravity, 2](antigravity.md#2-antes-de-empezar-dónde-están-los-límites-de-verdad)).
- **Una conversación de Claude, en un solo sitio.** Si Claude Code sigue abierto en el escritorio del servidor, ciérralo antes de seguir esa conversación por SSH. `ia claude` avisa si lo ve abierto fuera del menú.
- **Antigravity pide permiso para cada orden.** Apruébalas leyendo qué hacen; nunca elijas "aprobar siempre".
- **Las IAs no se hablan entre sí.** Lo que una deba saber de la otra va al repositorio ([método, 9](metodo.md#9-varios-agentes-a-la-vez)).
- **Cada reinicio del servidor cierra las sesiones** ([ADR 0006](../decisiones/0006-reinicio-e-inicio-de-sesion-automaticos.md)). Con `ia` se vuelven a abrir y, con `s`, siguen la última conversación.

## 5. Archivos

| Archivo en el repositorio | En el servidor |
|---|---|
| `stacks/agentes/ia` | `/usr/local/bin/ia` (root, 755) |
| `stacks/agentes/tmux.conf` | `/home/homelab-agent/.tmux.conf` |

Instalar o actualizar:
```bash
sudo install -m 755 -o root -g root /opt/homelab/stacks/agentes/ia /usr/local/bin/ia
sudo install -m 644 -o homelab-agent -g homelab-agent /opt/homelab/stacks/agentes/tmux.conf /home/homelab-agent/.tmux.conf
```

## 6. Verificación

- [x] `ia lista` sin sesiones dice que no hay ninguna (2026-12-08).
- [x] `ia terminal` abre la sesión `terminal` como `homelab-agent`, y la sesión sigue viva al cortar la terminal que la abrió (2026-12-08).
- [x] `ia agy` con `sudo` sin contraseña activo: avisa y no abre nada si no se contesta `s` (2026-12-08).
- [ ] Desde el PC: `ssh homelab`, `ia`, entrar en Claude, `Ctrl+b d`, cerrar la terminal, volver a entrar y seguir en la misma conversación.
- [ ] Lo mismo con Antigravity, después de las 22:50.
- [ ] El perfil de Windows Terminal `ssh -t homelab ia` abre el menú.

## 7. Errores frecuentes

| Síntoma | Causa | Arreglo |
|---|---|---|
| `Permission denied (publickey)` | El PC formateado no tiene la clave autorizada | 2.1 |
| `sudo: a terminal is required` | Se llamó sin `-t` desde el PC: `ssh homelab ia` | `ssh -t homelab ia` |
| `sessions should be nested with care` | Se lanzó `ia` dentro de otro tmux | Sal de ese tmux (`Ctrl+b d`) y lanza `ia` fuera |
| Colores raros o teclas que no van | La terminal del PC no es Windows Terminal | Usa Windows Terminal |
| `agy: command not found` en `ia terminal` | La terminal no cargó el `PATH` del usuario | `source ~/.profile` |

## 8. Cómo quitarlo

```bash
sudo rm /usr/local/bin/ia
sudo rm /home/homelab-agent/.tmux.conf
```
Las sesiones abiertas se cierran con `sudo -iu homelab-agent tmux kill-server`. Las conversaciones quedan guardadas en cada IA.

## Fuentes

- tmux 3.5a: `man tmux` (`new-session -A`, `has-session`, `mouse`, `history-limit`), leído en el servidor el 2026-12-08.
- Claude Code: `claude --help` (`--continue`, `--model`), en el servidor el 2026-12-08.
- Antigravity CLI 1.5.25: `agy --help` (`--continue`, `--model`, `models`), en el servidor el 2026-12-08.
