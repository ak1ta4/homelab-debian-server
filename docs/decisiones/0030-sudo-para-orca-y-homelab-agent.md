# ADR 0030: `sudo` completo para `orca` y `sudo` temporal de `homelab-agent`

- **Estado:** aceptada (2026-12-19; actualizada el 2026-12-21).
- **Decide:** el dueño.
- **Sustituye en la práctica a:** [ADR 0028](0028-sudo-para-antigravity.md) y matiza la [ADR 0002](0002-permisos-del-agente-de-ia.md).

## Contexto

Orca Remote Server (`/opt/orca-server`) corre como usuario `orca` y coordina los bots de `Homelab HQ`, las automatizaciones y las tareas de código. Para cerrar el SSH temporal de `homelab-agent` y operar tareas de mantenimiento, el dueño plantea el 2026-12-19 dar `sudo` completo a `orca`. Después, el 2026-12-21, decide mantener el `sudo` temporal que ya tenía `homelab-agent` porque puede necesitar la IA local (`agy`) en el servidor más adelante.

El 2026-12-19 se cerró y verificó el SSH temporal `99-qwen-temp.conf` de `homelab-agent` (copia de seguridad del archivo en `/root/` y recarga de `ssh`); ese acceso ya no existe.

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| **A.** `orca` sin `sudo` (ADR 0002) | Frontera real del sistema | El dueño ejecuta cada cambio; los scripts de actualización y mantenimiento de Orca no pueden parar o copiar `/opt/orca-server` |
| **B.** `sudo` acotado por comandos para `orca` | Menos superficie | Más reglas que mantener y frágiles ante nuevas tareas de mantenimiento |
| **C.** `sudo` completo para `orca` | Permite el mantenimiento y las actualizaciones nocturnas de Orca | Cualquier error o inyección en contenido leído por un bot puede ejecutar como root; root se salta el filtro de salida de la [ADR 0007](0007-filtro-de-salida-del-agente.md) |
| **D.** Mantener o retirar el `sudo` temporal de `homelab-agent` | El dueño decide cuándo quitarlo | Si se olvida, sigue activo; `homelab-agent` tampoco está limitado por el filtro de salida cuando usa `sudo` |

## Decisión

**Opción C para `orca`:**
- `/etc/sudoers.d/orca` con `orca ALL=(ALL) NOPASSWD: ALL` (root:root, `0440`).
- Validado con `sudo visudo -c` y comprobado con `sudo -u orca sudo -n id` = root.
- El dueño acepta el riesgo: cualquier contenido que lea Sophia u otro bot puede intentar ejecutar como root; las automatizaciones y los bots mantienen la regla de no cambiar el servidor sin indicación o aprobación del dueño.
- `orca-update.py` depende de este permiso para copiar `/opt/orca-server`, parar el servicio, instalar la versión nueva y volver atrás si falla.

**Opción D, mantener de momento, para `homelab-agent`:**
- Se mantiene `/etc/sudoers.d/99-homelab-agent-temp` (`homelab-agent ALL=(ALL) NOPASSWD: ALL`), sin fecha de fin, porque el dueño puede necesitar `agy` en el servidor más adelante.
- No se retira por ahora; se revisará y quitará cuando deje de hacer falta.
- El SSH temporal `99-qwen-temp.conf` de `homelab-agent` está cerrado y verificado desde el 2026-12-19: `sshd -T` confirma `publickey,keyboard-interactive`, `passwordauthentication no` y `permitrootlogin no`.

## Consecuencias

- **`orca` y `homelab-agent` dejan de ser fronteras de privilegios** mientras tengan `sudo`: lo que corra con `sudo` corre como root.
- Root puede leer los `.env` y el journal, entrar en la carpeta del dueño y saltarse el filtro de salida por usuario de la ADR 0007.
- Las reglas de `AGENTS.md` siguen vigentes: confirmación expresa antes de formatear, borrar datos, tocar arranque, drivers, red, firewall, DNS, DHCP, router o pagos; nunca secretos en el repositorio ni en el chat.
- Los registros de auditoría de `sudo` se conservan en `/var/log/sudo-io/` para revisar quién hizo qué.
- No hay secretos en `/etc/sudoers.d/`: solo reglas de permiso y usuarios.

## Cómo quitarlo

El dueño, con su usuario:
```bash
sudo rm /etc/sudoers.d/orca
sudo rm /etc/sudoers.d/99-homelab-agent-temp
sudo visudo -c
```
Comprobar que falla para cada cuenta:
```bash
sudo -u orca sudo -n true
```
```bash
sudo -u homelab-agent sudo -n true
```
Después, actualizar esta ADR, la [ADR 0002](0002-permisos-del-agente-de-ia.md), `AGENTS.md` y el [método](../agentes/metodo.md) para reflejar el estado real. Si solo se retira el de `homelab-agent`, el `sudo` completo de `orca` sigue en la [ADR 0030](0030-sudo-para-orca-y-homelab-agent.md).
