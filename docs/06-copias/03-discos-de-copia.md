# Discos de copia en la base AISENS

> **Estado (2026-12-07):** discos revisados y formateados. SMART `PASSED`, atributos 5, 197 y 198 a 0 y autoprueba corta sin errores en los dos (el Seagate guarda un error ATA antiguo, de otra vida del disco). Montados en `/mnt/hdd-copias` y `/mnt/hdd-replica`, en `fstab` por UUID con `nofail`; desmontar, montar y escribir comprobado. Copias diarias, scrub y avisos activos (2.4).

## 1. Qué vamos a hacer y por qué

Dos discos duros viejos de 1 TB en la base AISENS ASDS-D03B (USB 3.0, dos bahías), cada uno **por separado**, sin RAID:

| Disco | Etiqueta | Dónde | Qué guarda |
|---|---|---|---|
| 1 | `hdd-copias` | `/mnt/hdd-copias` | Copia de los repositorios de restic `datos` y `sistema`, con todo su historial (`restic copy`) |
| 2 | `hdd-replica` | `/mnt/hdd-replica` | Réplica navegable de `/srv/datos` (archivos, fotos y vídeos), desde las snapshots de btrfs |

**Por qué por separado:** si muere uno, el otro sigue intacto y es otra clase de copia. No hay RAID con el disco de datos: el Crucial X9 y la base van por USB, y un corte dejaría el RAID degradado.

**Por qué en `/mnt` y no en `/srv`:** la copia nocturna guarda todo `/srv` menos `/srv/datos`, y se copiaría a sí misma.

En febrero, con el SSD de 1 TB, se reordena. Decisión del dueño y riesgo físico aceptado: memoria del 2026-12-06 y [índice de la Fase 6](README.md).

## 2. Pasos

### 2.1 Conectar (el dueño)

Los dos discos en la base y la base a un USB 3 del servidor. **No pulses el botón de clonar:** copia un disco encima del otro.

### 2.2 Revisar (solo lee)

```bash
sudo bash /opt/homelab/stacks/discos-copia/revisar.sh prueba-corta
```
- Muestra los discos USB nuevos, dejando fuera el del sistema y el de datos.
- Muestra el chip de la base y si usa `uas`, y los mensajes del núcleo.
- Por cada disco: su nombre fijo en `/dev/disk/by-id/`, lo que tiene ahora y su salud SMART.
- `prueba-corta` lanza la autoprueba SMART de 2 minutos. Después, `sudo bash revisar.sh` sin argumento enseña su resultado.

**Resultado:** los atributos 5, 196, 197 y 198 a 0, la salud `PASSED` y ningún reinicio del USB en el núcleo. Si un disco tiene sectores malos o pendientes, se para y se decide con el dueño.

### 2.3 Formatear (con el sí del dueño)

El dueño confirma que las series y los tamaños son los de sus discos. Entonces:
```bash
sudo CONFIRMO="<serie del 1> <serie del 2>" bash /opt/homelab/stacks/discos-copia/formatear.sh /dev/disk/by-id/<1> /dev/disk/by-id/<2>
```
El script **se niega** si alguno de los discos:
- es el del sistema o el de datos;
- no va por USB;
- tiene algo montado, RAID, LVM o swap;
- no coincide con la serie de `CONFIRMO`.

Si todo cuadra:
1. Copia `/etc/fstab`.
2. Borra cada disco y le crea una partición GPT y un btrfs con su etiqueta.
3. Los añade a `/etc/fstab` por UUID con `nofail`: el servidor arranca igual sin la base.
4. Los monta.

### 2.4 Tareas de copia (hecho el 2026-12-07)

```bash
sudo bash /opt/homelab/stacks/discos-copia/instalar.sh
```
- Crea en `hdd-copias` los repositorios `datos` y `sistema` con `restic init --from-repo … --copy-chunker-params`: así deduplican igual que los originales. Misma clave (`/etc/homelab/copias/clave`).
- Instala `externa.py`, `/etc/homelab/btrbk-replica.conf` y las unidades.
- Hace la primera pasada, restaura archivos de verdad desde la base y los compara con el original, y activa los temporizadores.
- Se puede repetir: no borra nada.

**Qué hace cada día a las 4:20** (`homelab-externa`, después de la copia de las 3:00):

| Disco | Qué | Cómo | Historial |
|---|---|---|---|
| `hdd-copias` | Repositorios `datos` y `sistema` | `restic copy` y la misma limpieza que los originales; los domingos, `check` leyendo el 10 % | 7 diarias, 4 semanales, 12 mensuales |
| `hdd-replica` | `archivos` y `Videos` | btrbk: `btrfs send/receive` incremental desde los snapshots de cada hora | `archivos`: 14 días, 8 semanas, 6 meses. `Videos`: 7 días |
| `hdd-replica` | Fotos de Immich (`library`, `upload`, `profile`, `backups`) | `rsync` a `immich/actual` y un snapshot de solo lectura al día | 14 días |

- **Por qué la réplica tiene su propia configuración de btrbk:** si estuviera en la de cada hora, con la base apagada los snapshots fallarían y dejarían de borrarse los viejos. La de la réplica no crea ni borra nada en `/srv/datos` (`resume --preserve-snapshots`).
- **Por qué rsync para Immich:** sus fotos están en una carpeta, no en un subvolumen, y `btrfs send` solo envía subvolúmenes. Las miniaturas y los vídeos recodificados no se copian: Immich los regenera.
- **Con la base apagada** no escribe nada (en `/mnt` caería en el nvme): lo anota como desconectada. Al volver, se pone al día sola.
- `respaldo-pc` no se replica: es temporal, hasta formatear el PC.

**Scrub** (`homelab-scrub`), el primer domingo de cada mes a las 10:00: lee todo y comprueba las sumas de `/srv/datos`, `hdd-copias` y `hdd-replica`, uno detrás de otro.

**Avisos por Telegram:**
- una copia o la réplica falla;
- un disco de la base lleva más de 3 días sin copia (base apagada o fallando);
- un disco de la base pasa del 85 %;
- el scrub encuentra errores o lleva más de 40 días sin hacerse;
- SMART de los dos discos, cada hora, como los demás. Con la base apagada salen como "desconectado", sin aviso;
- errores de btrfs de cualquier disco, con su punto de montaje.

El informe y `/disco` del bot muestran la base en una línea.

### 2.5 Restaurar desde la base

```bash
# restic: lo mismo que con el original, cambiando el repositorio
sudo env RESTIC_PASSWORD_FILE=/etc/homelab/copias/clave restic -r /mnt/hdd-copias/restic/datos snapshots
# Réplica: se navega directamente, en solo lectura
sudo ls /mnt/hdd-replica/btrbk/ /mnt/hdd-replica/immich/
```
Si muere el disco de datos, la réplica tiene los archivos tal cual. Para volver a usarlos como subvolumen: `btrfs send` del último snapshot de la base al disco nuevo.

## 3. Verificación

- [x] SMART `PASSED`, autoprueba corta sin errores y atributos 5, 197 y 198 a 0 en los dos (2026-12-07).
- [x] Montados por UUID con `nofail`; desmontar, montar y escribir comprobado (2026-12-07).
- [x] Primera pasada: `datos` y `sistema` con sus 4 instantáneas en `hdd-copias`, la última igual que en el original; `restic check` bien en los dos (2026-12-07).
- [x] Restaurado desde la base y comparado byte a byte con el original: el último volcado de Immich y `AdGuardHome.yaml` (2026-12-07).
- [x] Réplica: 4 snapshots de `archivos` y 2 de `Videos`, de solo lectura y con `Received UUID`; un archivo y una foto de Immich, iguales al original (2026-12-07).
- [x] Con `hdd-replica` desmontado: no escribe nada en `/mnt/hdd-replica`, lo anota como desconectado, SMART lo marca "desconectado" sin aviso y la copia de `hdd-copias` sigue (incremental, 5 s por repositorio) (2026-12-07).
- [x] El avisador en prueba no manda nada con los dos conectados; el informe y `/disco` muestran la línea de la base (2026-12-07).
- [ ] La primera pasada del temporizador, el 2026-12-08 a las 4:20.
- [ ] El primer scrub, el 2027-01-03.

## 4. Errores frecuentes

| Síntoma | Causa | Arreglo |
|---|---|---|
| Aviso "lleva N días sin copia: la base está apagada o desconectada" | Base apagada, cable suelto o el USB se reinició | Encenderla. Si no se monta sola: `sudo mount /mnt/hdd-copias /mnt/hdd-replica` |
| "el repositorio de la base no existe" | Disco cambiado o formateado | Repetir `instalar.sh` |
| btrbk: "no common parent" o la réplica tarda horas | La base estuvo apagada más de 48 h y el snapshot común se borró | Normal: hace un envío completo esa vez |
| El atributo 199 de SMART sube | Cable o base | Cambiar el cable o el puerto USB |

## 5. Cómo revertirlo

```bash
sudo systemctl disable --now homelab-externa.timer homelab-scrub.timer
sudo umount /mnt/hdd-copias /mnt/hdd-replica
sudo cp /etc/fstab.antes-hdd-<fecha> /etc/fstab && sudo systemctl daemon-reload
```
Los datos de los discos se pierden al formatear: lo que tuvieran antes no se recupera.

## 6. Seguridad

- Los repositorios de restic de la base están cifrados con la misma clave que los originales. Sin esa clave no sirven: guárdala en Vaultwarden y en papel.
- La réplica **no está cifrada**, como el disco de datos ([ADR 0001](../decisiones/0001-sin-cifrado-de-disco.md)). Las carpetas de `/mnt` son solo de root (700).
- `homelab-externa` corre sin red, con `ProtectSystem=strict`, y solo escribe en los dos discos, en su estado y en los cerrojos de los repositorios originales.
- **Riesgo aceptado:** la base está junto al servidor. Un robo, un incendio o una subida de tensión se llevaría todo. No hay copia fuera de casa (decisión del dueño).

## Fuentes

- restic 0.18.0: `restic help copy` y `restic help init` (opciones `--from-repo` y `--copy-chunker-params`), leídas en el servidor el 2026-12-07.
- btrbk 0.32.6: `man btrbk` (órdenes `resume` y `snapshot`, y qué hace con un destino inaccesible) y `man btrbk.conf` (`target`, `target_preserve`, `snapshot_create no`), leídas en el servidor el 2026-12-07. Probado en seco: con el destino desmontado, `btrbk snapshot` sale con código 10 y no borra snapshots.
