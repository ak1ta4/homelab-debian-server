# Arch Linux en el PC principal: escritorio, IA local y Cerebro

> **Estado:** 2026-12-24. El PC principal corre Arch Linux con Hyprland y Quickshell; Windows 11 sigue en el otro disco (`nvme0n1`, con BitLocker) sin tocar. Los detalles de código y configuración viven en Cerebro (`raw/t3/2026-12-23-arch-ecosistema-ia.md`, `raw/t3/2026-12-23-tintero-lan-arch.md`, `raw/t3/2026-12-22-cachyos-dotfiles-setup.md` y `raw/t3/2026-12-24-*.md`); este documento resume el estado y los enlaces.

## 1. Resumen

- **Sistema:** Arch Linux en el SSD dedicado `sda` (ext4, `linux-zen`), con `nvidia-open-dkms` para la RTX 4070 de 12 GB, Ryzen 9 5900X, 32 GB de RAM y tres monitores. El arranque lo gestiona GRUB con Arch por defecto.
- **Usuario y red:** `<USUARIO_ARCH>`; IP LAN `<IP_PC>` (reserva DHCP) y Tailscale `<IP_TAILSCALE_PC>` (`<HOST_PC>.<NOMBRE_TAILNET>`).
- **Escritorio:** Hyprland 0.57.2 (API Lua), Quickshell con islas OLED y panel IA/GPU, SDDM OLED, Kitty, Yazi (`Super+E`), Thunar (`Super+Shift+E`), Rofi (`Ctrl+Q` o `Alt+F2`), `cliphist` y Mako. El repo público de dotfiles es `akit4-dotfiles` (antes `cachyos-dotfiles`), con `bootstrap.sh`; el overlay privado está en `akit4-arch-private` y su copia en el homelab (`subidas/arch-private-backup/`).
- **IA local:** Tintero v0.4.1 CUDA en `~/.local/share/tintero`, lanzado por `~/.local/bin/qwen4-server.sh` y el servicio de usuario `tintero.service`. Sirve `qwen4-cyber` (`Qwen4-35B-A3B-Cyber`, `IQ3_XXS` por defecto o `Q4_K_M`, contexto 131K) en el puerto `8085`, con `TINTERO_QWEN4_VRAM_RESERVE_MIB=2048` para no dejar sin VRAM a Hyprland ni a Quickshell.
- **Pi:** `@mariozechner/pi-coding-agent` v0.73.1 (instalado con `bun`) apunta a `http://127.0.0.1:8085/v1` (`tintero / qwen4-cyber`) y lee Cerebro siguiendo las reglas de `~/.pi/agent/AGENTS.md`.
- **Orca local y Gwen:** runtime de usuario en `~/.config/systemd/user/orca-runtime.service` (`orca serve --no-pairing --supervise`), con el SOUL de Gwen preparado en `~/.local/share/orca/gwen-soul.md`. La UI local de Gwen queda pendiente del último clic si no está creada.
- **Cerebro:** `/home/<USUARIO_ARCH>/Cerebro` se sincroniza en vivo con `syncthing.service` de usuario (carpeta `cerebro`), con el protocolo `wiki/hot.md` -> `wiki/index.md` -> páginas necesarias. Las reglas de lectura también están en `~/.pi/agent/AGENTS.md` y `~/.gemini/GEMINI.md`.

## 2. Tintero por LAN desde el homelab

El homelab consume Tintero por la LAN en `http://<IP_PC>:8085/v1`; no hace falta Tailscale ni tocar el filtro de salida. Se actualizaron el 2026-12-23:

- `/home/orca/.config/opencode/opencode.json` (copia `.bak-20261223-000446`);
- `/home/orca/.pi/agent/models.json` (copia `.bak-20261223-000446`).

**Comprobado desde el homelab:** `GET /v1/models` responde 200 con `qwen4-cyber` y una petición de prueba a `/v1/chat/completions` con `model: qwen4-tintero` responde 200.

**Límite y cuidado:** `<IP_PC>` es una IP DHCP; si cambia, hay que actualizar las dos URLs anteriores o fijar reserva. Los agentes o workspaces ya abiertos pueden necesitar recargar o abrir uno nuevo para leer la configuración. Fuera de casa, Tintero solo queda accesible por Tailscale; si Arch no está conectado a la tailnet o está en Windows, no responde.

## 3. Samba y Syncthing en Arch

- **Samba del homelab** montado con SMB3 persistente en `/etc/fstab` con `x-systemd.automount`, `nofail`, `_netdev` y credenciales en `~/.smbcredentials` (`600`):
  - `pc` -> `~/Red/homelab/pc`, solo lectura (escritura rechazada con `Read-only file system`);
  - `subidas` -> `~/Red/homelab/subidas`, lectura y escritura;
  - `peliculas` -> `~/Red/homelab/peliculas`, lectura y escritura.
- Marcadores en Thunar (`~/.config/gtk-3.0/bookmarks`) y enlaces simbólicos `~/Documentos`, `~/Imágenes` y `~/Vídeos` sin pisar `~/Pictures`.
- **Syncthing de usuario** (`syncthing.service`, `enabled` + `active`) sincroniza la carpeta `cerebro` entre Arch, Windows, el homelab y LiveSync del iPhone. La copia del servidor sigue en `/srv/datos/archivos/cerebro`.

## 4. SSH, Tailscale y Wake-on-LAN

- `sshd`, `tailscaled` y `NetworkManager` están activos y habilitados; la clave pública de `orca@homelab` está autorizada en `~/.ssh/authorized_keys` de `<USUARIO_ARCH>`.
- **Desde Arch al homelab:** alias `homelab`, con clave + TOTP.
- **Desde el homelab a Arch por LAN:** alias `arch` (SSH directo a `<IP_PC>`). Es el que usa `orca-update.py status` para consultar `pacman -Qu`.
- **Por Tailscale:** pendiente de la ACL de la tailnet (`tag:server` -> usuario propietario, puerto 22); `sshd` escucha y no hay firewall local bloqueando, el bloqueo es de la política. El alias previsto es `arch-ts`; cuando exista la regla `accept`, `orca-update.py status` y las tareas del homelab podrán usar Arch también fuera de casa.
- **WoL:** persistente en la interfaz Ethernet `enp7s0` (paquete `magic` con opción `g`) y GRUB arranca Arch por defecto. El flujo `despertar-pc` con aprobación por TOTP y ayudante root quedó descartado el 2026-12-24 (el homelab va con bots de Orca); no hay una vía alternativa aprobada.

## 5. Pendientes reales (2026-12-23)

- **Arch -> Windows:** comprobar el reinicio Linux -> Windows -> imagen y la vuelta sin pantalla negra ni congelación con los tres monitores y NVIDIA.
- **SSH por Tailscale:** añadir la regla `accept` en la ACL de la tailnet para `tag:server` -> `<USUARIO_ARCH>` en TCP 22 y probar `ssh arch-ts` desde el homelab; después, actualizar la configuración de `orca-update.py` si se quiere usar el alias.
- **Gwen local:** si no está creada en la UI de Orca de Arch, completar el alta con el SOUL preparado en `~/.local/share/orca/gwen-soul.md` y probar una conversación real con Cerebro.
- **WoL desde el móvil o una IA:** el plan de aprobación por TOTP/ayudante root quedó descartado el 2026-12-24; si se retoma, debe ser con una alternativa compatible con los bots de Orca y aprobación del dueño.
- **Documentación en Cerebro:** actualizar las páginas de `wiki/` con el estado final de Arch, Tintero, Pi/Gwen y los pendientes; las notas de trabajo ya están en `raw/t3/2026-12-23-arch-ecosistema-ia.md`, `2026-12-23-tintero-lan-arch.md` y `2026-12-22-cachyos-dotfiles-setup.md`.
- **App de Orca en Arch:** actualizar la app local si todavía muestra `1.4.313`; el servidor ya está en `1.4.322` (ver [guía de Orca](03-orca-servidor-y-flujo.md)).

## 6. Referencias

- [Orca Remote Server y flujo de trabajo](03-orca-servidor-y-flujo.md)
- [Nube con Syncthing y Samba](../05-servicios/03-nube.md)
- [Motor local del homelab](01-motor-local.md)
- [Histórico de Nuphos y voz local](02-orquestacion-nuphos-y-voz.md)
- Cerebro: `raw/t3/2026-12-23-arch-ecosistema-ia.md`, `raw/t3/2026-12-23-tintero-lan-arch.md`, `raw/t3/2026-12-22-cachyos-dotfiles-setup.md` y `raw/t3/2026-12-24-orca-update-1.4.322.md`
