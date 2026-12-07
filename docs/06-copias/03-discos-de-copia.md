# Discos de copia en la base AISENS

> **Estado (2026-12-07):** discos revisados y formateados. SMART `PASSED`, atributos 5, 197 y 198 a 0 y autoprueba corta sin errores en los dos (el Seagate guarda un error ATA antiguo, de otra vida del disco). Montados en `/mnt/hdd-copias` y `/mnt/hdd-replica`, en `fstab` por UUID con `nofail`; desmontar, montar y escribir comprobado. Faltan las tareas de copia (2.4).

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

### 2.4 Pendiente después de formatear

- **Copia de restic al disco 1:** `restic init --copy-chunker-params --from-repo …` y `restic copy` tras la copia de las 3:00.
- **Réplica en el disco 2:** `btrfs send` y `receive` incrementales de las snapshots de `/srv/datos`.
- **Mantenimiento:** scrub mensual de los dos, su SMART en `salud.py`, el informe, los avisos y el panel.

## 3. Cómo revertirlo

```bash
sudo umount /mnt/hdd-copias /mnt/hdd-replica
sudo cp /etc/fstab.antes-hdd-<fecha> /etc/fstab && sudo systemctl daemon-reload
```
Los datos de los discos se pierden al formatear: lo que tuvieran antes no se recupera.
