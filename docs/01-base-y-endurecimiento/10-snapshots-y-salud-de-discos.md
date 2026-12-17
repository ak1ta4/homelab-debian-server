# Fase 1, paso 10: snapshots del disco de datos y salud de los discos

> **Versiones usadas:** btrbk 0.32.6 y smartmontools 7.4 (Debian 13).

## 1. Qué vamos a hacer y por qué

**En sencillo:**
- **Snapshots:** cada hora, si algo ha cambiado, el servidor hace una "foto" de los archivos del PC y de las películas. Si borras o estropeas algo, lo recuperas de la foto en segundos, sin tocar las copias. No protegen de que muera el disco: para eso están las copias.
- **Salud:** cada hora mira el estado interno de los dos discos (errores, desgaste, temperatura) y avisa por Telegram antes de que uno muera. Las copias dependen de que vivan los dos.

**Técnicamente:**
- **btrbk** con `/etc/homelab/btrbk.conf` y `homelab-snapshots.timer`, cada hora. Snapshots de solo lectura en `/srv/datos/snapshots` (solo root), y solo si el subvolumen ha cambiado:

  | Subvolumen | Qué hay | Se guardan |
  |---|---|---|
  | `archivos` | Lo que llega del PC (Syncthing), incluidas las fotos que ve Immich | Todos los de 48 h; uno por día 14 días, por semana 8 y por mes 6 |
  | `Videos` | Películas, series y descargas | El último y uno por día 7 días |

- `Videos` guarda poco porque un snapshot retiene el espacio de lo que se borra, y las descargas terminadas se borran. Las descargas no pueden ir en su propio subvolumen: los enlaces duros de Radarr y Sonarr no lo cruzan.
- Fuera de los snapshots: Immich (`/srv/datos/immich`, en la raíz y no en un subvolumen) y `copias`. Los protegen las copias de restic.
- **smartctl** (`salud.py`, con `homelab-discos.timer`, cada hora). Encuentra cada disco por lo que tiene montado (`/` y `/srv/datos`), no por su letra. El SSD externo va por un adaptador USB que no se reconoce solo; se lee con `-d sntasmedia` (por dentro es NVMe).
- **Avisos:** SMART dice que falla, hay errores de lectura o escritura, la reserva baja a menos de su umbral + 10, el desgaste llega al 80 % o pasa de 70 °C. También si los snapshots o SMART dejan de mirarse 3 h.
- `smartd` (el vigilante de Debian) se desactiva: avisa por correo, que aquí no hay.
- Resúmenes en `/var/lib/homelab-snapshots/resultado.json` y `/var/lib/homelab-discos/resultado.json`, sin números de serie. Los leen `/disco` del bot, el informe y el avisador.

## 2. Conceptos previos

- **Snapshot de btrfs:** una copia instantánea de un subvolumen que comparte los datos con el original (*copy-on-write*). Ocupa solo lo que cambia después. Es de solo lectura y está **en el mismo disco**.
- **SMART:** el registro de salud que lleva cada disco: horas encendido, datos escritos, errores, sectores de reserva y temperatura.
- **Desgaste (*percentage used*):** cuánto de la vida de escritura prevista del SSD se ha gastado. Puede pasar del 100 %.
- **Reserva (*available spare*):** bloques de repuesto que le quedan al SSD. Por debajo del umbral, el fabricante lo da por gastado.

## 3. Requisitos y estado inicial

- El disco de datos del [paso 5](05-disco-de-datos.md), con los subvolúmenes `archivos`, `Videos` y `snapshots`.
- El bot y el avisador del [paso 5.2](../05-servicios/02-alertas.md).

## 4. Pasos

### 4.1 Salud de los discos

```bash
sudo bash /opt/homelab/stacks/discos/instalar.sh
```
1. Instala `smartmontools` sin recomendados y desactiva `smartmontools.service` (`smartd`).
2. Copia el script y las unidades, y lo ejecuta una vez.

   **Resultado:** una línea por disco con `sano`, la temperatura, el desgaste y 0 errores, y `PRUEBA BIEN`.
3. Activa el temporizador.

### 4.2 Snapshots

```bash
sudo bash /opt/homelab/stacks/snapshots/instalar.sh
```
1. Instala `btrbk` y desactiva su temporizador diario de Debian (sin configuración, no haría nada).
2. Copia la configuración a `/etc/homelab/btrbk.conf` y pone `/srv/datos/snapshots` en 700.
3. Prueba en seco: muestra los snapshots que haría (`+++`).
4. Hace el primero con la unidad.

   **Resultado:** `btrbk list snapshots` con uno de `archivos` y otro de `Videos`, y `PRUEBA BIEN`.
5. Activa el temporizador.

Para poner al día scripts, configuración y unidades después de un parche:
```bash
sudo bash /opt/homelab/stacks/avisos/actualizar.sh
```

### 4.3 Recuperar un archivo de un snapshot

1. Lista los snapshots:
   ```bash
   sudo ls /srv/datos/snapshots
   ```
   **Resultado:** nombres como `archivos.20261205T1911` (año, mes, día, `T`, hora y minuto).
2. Busca el archivo dentro, con la misma ruta que en `/srv/datos/archivos`:
   ```bash
   sudo ls "/srv/datos/snapshots/archivos.20261205T1911/pc/documentos"
   ```
3. Cópialo a su sitio conservando permisos y dueño:
   ```bash
   sudo cp -a "/srv/datos/snapshots/archivos.20261205T1911/pc/documentos/nota.txt" /srv/datos/archivos/pc/documentos/
   ```
   Syncthing lo devuelve también al PC.

## 5. Verificación

- **Salud:** `/disco` en el bot muestra "Salud (SMART)" y una línea por disco. En el informe, la fila **Salud de discos**.
- **Snapshots:** `/disco` muestra "Snapshots" con cuántos hay de cada uno y el último. En el informe, la fila **Snapshots**.
- Comprobado el 2026-12-05:
  - un archivo de un snapshot tiene la misma huella SHA-256 que el original;
  - escribir dentro de un snapshot da `Read-only file system`;
  - una segunda pasada sin cambios no crea otro snapshot;
  - un disco simulado con 3 errores a 72 °C da su aviso, sin enviarlo.

## 6. Errores frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| `Unknown USB bridge` en `smartctl` | El adaptador USB no está en la base de smartctl | Probar `-d sntasmedia`, `-d sntjmicron`, `-d sntrealtek` o `-d sat`; `salud.py` los prueba solo |
| `smartd` sigue en marcha tras `disable --now smartd` | `smartd.service` es un alias; el servicio es `smartmontools.service` | `systemctl disable --now smartmontools.service` |
| El disco de datos se llena y no se ve por qué | Snapshots que retienen lo borrado | `sudo btrfs filesystem du -s /srv/datos/snapshots/*` y bajar la retención en `btrbk.conf` |

## 7. Cómo revertirlo

Salud:
```bash
sudo systemctl disable --now homelab-discos.timer
```
```bash
sudo rm /etc/systemd/system/homelab-discos.* && sudo rm -r /usr/local/lib/homelab-discos /var/lib/homelab-discos && sudo systemctl daemon-reload
```
Snapshots (deja los que haya):
```bash
sudo systemctl disable --now homelab-snapshots.timer
```
```bash
sudo rm /etc/systemd/system/homelab-snapshots.* /etc/homelab/btrbk.conf && sudo systemctl daemon-reload
```
Borrar los snapshots es borrar datos: con confirmación del dueño, uno a uno con `sudo btrfs subvolume delete`.

## 8. Seguridad

- Los snapshots guardan también lo que se borra a propósito: un archivo con datos sensibles sigue en ellos hasta que caduca. Por eso no hay secretos en el disco de datos ([ADR 0001](../decisiones/0001-sin-cifrado-de-disco.md)).
- `/srv/datos/snapshots` es solo de root: los servicios no los ven y no pueden borrarlos. Un atacante con root sí podría.
- Los snapshots están en el mismo disco: no son una copia.

<!--
## 9. Para la entrevista

**En 30 segundos:** "En el disco de datos, que es btrfs, hago snapshots cada hora con btrbk, solo si hay cambios y con retención escalonada; en el de películas, corta, porque retendría el espacio de las descargas. Recuperar un archivo es copiarlo del snapshot. Además leo SMART cada hora de los dos discos y aviso por Telegram con errores, desgaste, reserva o temperatura. El externo va por un adaptador USB que smartctl no reconoce solo; había que decirle el tipo."

- *¿Snapshot o copia?* El snapshot deshace un error en segundos, pero muere con el disco. La copia está en otro disco.
- *¿Por qué no snapper?* btrbk es un solo archivo de configuración y servirá para enviar snapshots a otro disco btrfs cuando lleguen los nuevos.
-->

## Fuentes

- [btrbk: documentación](https://digint.ch/btrbk/doc/btrbk.conf.5.html)
- [btrfs: subvolúmenes y snapshots](https://btrfs.readthedocs.io/en/latest/Subvolumes.html)
- [smartmontools: adaptadores USB](https://www.smartmontools.org/wiki/Supported_USB-Devices)
- `man btrbk.conf`, `man smartctl`
