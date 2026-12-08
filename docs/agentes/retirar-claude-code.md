# Retirar Claude Code del servidor

> **Estado (2026-12-08):** inventario hecho, **nada borrado ni desinstalado**. El dueño pasa el trabajo del homelab a Antigravity CLI (`agy`). Esta lista sirve para quitar Claude Code después, sin romper nada. Revisado en el servidor el 2026-12-08 (`grep` en `/etc`, `/usr/local`, `/srv`, unidades de systemd, cron y el repositorio).

## 1. Qué hay y qué hacer con cada cosa

| # | Qué | Dónde | Para qué sirve | Qué hacer |
|---|---|---|---|---|
| 1 | Paquete `claude-code` 2.1.332-1 | `/usr/bin/claude` | El programa | Desinstalar (paso 3.4) |
| 2 | Su repositorio de apt y su llave | `/etc/apt/sources.list.d/claude-code.list`, `/etc/apt/keyrings/claude-code.asc` | Instalar y actualizar Claude Code | Borrar con el paquete |
| 3 | Actualización automática | `/etc/apt/apt.conf.d/57homelab-unattended-upgrades-claude-code` | `unattended-upgrades` actualiza también Claude Code (Fase 5.2 F) | Borrar **antes** del paquete. La crea `stacks/avisos/instalar-informe.sh` (líneas 34-38): quitar ese bloque del script, o la vuelve a crear si se repite |
| 4 | Configuración gestionada | `/etc/claude-code/managed-settings.json`, `.sin-sudo` y `.bak-20261205` | Límites que Claude Code no puede saltarse ([ADR 0002](../decisiones/0002-permisos-del-agente-de-ia.md)) | Borrar la carpeta después del paquete. **No limita a `agy`** |
| 5 | Temporizador `homelab-agente-restaurar` | `homelab-agente-restaurar.timer` y `.service` (y `.service.bak-20261208`) en `/etc/systemd/system/` | A las 22:50 del 2026-12-08 pone `managed-settings.json.sin-sudo` (punto 4). Ya **no** borra la regla de `sudo` ([ADR 0028](../decisiones/0028-sudo-para-antigravity.md)) | **No tocar hasta que haya corrido.** Después, `disable` y borrar las unidades (paso 3.1) |
| 6 | Regla de `sudo` | `/etc/sudoers.d/homelab-agent-agy` (sustituyó a `homelab-agent-temporal` el 2026-12-08) | `sudo` sin contraseña para `homelab-agent`, para Antigravity, sin fecha de fin | **No es de Claude:** se queda hasta que el dueño la quite (ADR 0028) |
| 7 | Registro de lo hecho con ese `sudo` | `/var/log/sudo-io/homelab-agent` | Auditoría de lo que hizo Claude con root | **Conservar** |
| 8 | Datos de Claude Code del agente | `~/.claude/`, `~/.claude.json` y `/tmp/claude-1001/` (de `homelab-agent`) | Sesión, conversaciones (con salidas del servidor) y memoria | Cerrar sesión (`/logout`) y borrar, con el sí del dueño. Lo útil de la memoria ya está en el repositorio (2026-12-08). `agy` no los lee ([AGENTS.md](../../AGENTS.md)) |
| 9 | Opción Claude del menú `ia` | `/usr/local/bin/ia`, `stacks/agentes/ia` | Abrir Claude por SSH | Quitar la opción y la función `claude_` cuando se desinstale |
| 10 | `CLAUDE.md` | Raíz del repositorio | Hace que Claude Code lea `AGENTS.md` | Puede quedarse (no molesta) o borrarse. Si se borra, quitar su mención en `AGENTS.md` y en el [ADR 0016](../decisiones/0016-instrucciones-comunes-agents-md.md) |
| 11 | Página de pendientes en claude.ai | Su dirección está en `~/privado/casa.md` | Casillas para el dueño | Congelada desde el 2026-12-08: lo vigente está en `PROGRESO.md`. El dueño puede borrarla |
| 12 | Textos que nombran a Claude | `README.md` (fila "IA"), `stacks/actualizador/instalar.sh` ("pásaselo a Claude"), `stacks/homepage/config/bookmarks.yaml` (enlace a claude.ai), `docs/agentes/metodo.md`, `docs/agentes/antigravity.md`, `docs/05-servicios/02-actualizador.md`, `docs/01-base-y-endurecimiento/06-actualizaciones-de-seguridad.md` | Documentación | Cambiar "Claude" por "el agente" donde se refiera al agente de turno. Los ADR y las lecciones son historia: no se reescriben |

**No es de Claude y se queda** (vale para cualquier IA que corra como `homelab-agent`):
- El usuario `homelab-agent`, sin `sudo` ni `docker` ([ADR 0002](../decisiones/0002-permisos-del-agente-de-ia.md)).
- El filtro de salida: `homelab-agente-salida.service` y `/etc/homelab/agente-salida.nft` ([ADR 0007](../decisiones/0007-filtro-de-salida-del-agente.md)). Filtra por usuario (`meta skuid`), no por programa: es la frontera real de `agy`.
- `AGENTS.md`, `docs/agentes/` y el flujo de parches.
- El menú `ia`, la configuración de tmux y el clon `~/homelab-agy`.

## 2. Antes de quitar nada

1. Que hayan pasado las 22:50 del 2026-12-08 y el temporizador haya corrido: `managed-settings.json` igual a `.sin-sudo`. El `sudo` de `homelab-agent` sigue para Antigravity ([ADR 0028](../decisiones/0028-sudo-para-antigravity.md)): no se toca aquí.
2. Que `agy` funcione en el servidor: la primera prueba de [antigravity.md, 4.5](antigravity.md#45-primera-prueba) hecha.
3. Que el clon de Claude (`~/homelab`) no tenga nada sin aplicar. El 2026-12-08 solo queda la rama `suricata-tailscale0` ([PROGRESO, Próximo](../PROGRESO.md#próximo)). Pásala antes a `~/homelab-agy` o sácala como parche.

## 3. Pasos (el dueño, con su usuario)

Comandos cortos, uno por línea.

### 3.1 El temporizador del `sudo` temporal

```bash
systemctl status homelab-agente-restaurar.service --no-pager
```
**Resultado:** `Active: inactive (dead)` y, en el registro, que corrió a las 22:50. Después:
```bash
sudo systemctl disable homelab-agente-restaurar.timer
sudo rm /etc/systemd/system/homelab-agente-restaurar.*
# (borra también el .service.bak-20261208)
sudo systemctl daemon-reload
```

### 3.2 La actualización automática

```bash
sudo rm /etc/apt/apt.conf.d/57homelab-unattended-upgrades-claude-code
```
Y en el repositorio, quitar el bloque de `stacks/avisos/instalar-informe.sh` que la crea.

### 3.3 Cerrar la sesión de Claude Code

Desde Claude Code, como `homelab-agent`: `/logout`. Cerrar las ventanas donde siga abierto (`ia lista`, el escritorio del servidor).

### 3.4 Desinstalar

```bash
sudo apt-get purge claude-code
sudo rm /etc/apt/sources.list.d/claude-code.list
sudo rm /etc/apt/keyrings/claude-code.asc
sudo rm -r /etc/claude-code
sudo apt-get update
```
**Resultado:** `command -v claude` no devuelve nada y `apt-get update` no nombra `downloads.claude.ai`.

AIDE contará los archivos quitados como "actualizaciones" de dpkg en el informe del día siguiente: es lo esperado.

### 3.5 Los datos de Claude del agente (borrar: confirmación expresa)

Se borra **solo** esto, en la carpeta de `homelab-agent`: `~/.claude`, `~/.claude.json` y `/tmp/claude-1001`. **No** se borran `~/.gemini` (Antigravity), `~/homelab-agy`, `~/homelab` (el clon antiguo, que se puede borrar aparte cuando no tenga ramas útiles) ni `~/privado`.
```bash
sudo rm -r /home/homelab-agent/.claude
sudo rm /home/homelab-agent/.claude.json
sudo rm -r /tmp/claude-1001
```

### 3.6 El repositorio

Un parche de `agy` con los puntos 9, 10 y 12 de la tabla, y `PROGRESO.md` al día.

## 4. Verificación

- [ ] El temporizador `homelab-agente-restaurar` ya no existe. La regla de `sudo` de Antigravity sigue o no según decida el dueño (ADR 0028).
- [ ] `command -v claude` vacío; `apt-get update` sin el repositorio de Claude.
- [ ] `nft list table inet agente_salida` sigue cargada: el filtro de salida no depende de Claude.
- [ ] `agy` sigue funcionando en `~/homelab-agy` y el menú `ia` abre Antigravity.
- [ ] El informe del día siguiente: "actualizaciones" en Integridad y nada raro en Detección.

## 5. Cómo deshacerlo

Volver a instalar Claude Code con la [documentación oficial vigente](https://code.claude.com/docs/en/setup) y reponer `/etc/claude-code/managed-settings.json` desde la copia de las copias de restic (`sistema` guarda `/etc`). La conversación borrada no se recupera.
