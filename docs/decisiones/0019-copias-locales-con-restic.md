# ADR 0019: copias locales con restic, cada disco con la copia del otro

- **Estado:** aceptada (2026-12-05).
- **Decide:** el dueño ("todo local por ahora"). La copia de fuera, más adelante.

## Contexto

Hasta ahora no había copias. Las fotos de Immich solo estaban en el disco de datos y en el iPhone. La configuración de los servicios y del sistema solo estaba en el nvme. El portátil tiene dos discos: el nvme (sistema, 460 GB) y el disco de datos (1,8 TB, btrfs).

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| Snapshots de btrfs | Instantáneos y gratis | En el mismo disco: si muere, mueren con él. Las fotos de Immich no están en un subvolumen |
| rsync a otro disco | Sencillo; los archivos se ven tal cual | Sin historial ni cifrado, y un borrado o un ransomware se copia encima |
| Borg | Maduro, deduplica y cifra | Solo habla SSH con un Borg al otro lado; menos destinos en la nube |
| **restic** | Deduplica, cifra, historial, `check` con lectura real, restaura por archivo. Muchos destinos (SFTP, S3, rclone a Google Drive) para la 6.2 | Una clave que no se puede perder |

## Decisión

- **restic 0.18.0 de Debian**: recibe los arreglos de seguridad de Debian. La versión de arriba, la 0.19.1, no hace falta.
- **Dos repositorios, cada uno en el otro disco:**
  - `datos` en el nvme: las fotos de Immich, los volcados diarios de su base de datos y los archivos del PC;
  - `sistema` en el disco de datos, en un subvolumen propio: `/srv/<servicio>`, `/etc`, `/opt/homelab`, `/usr/local/lib` y el estado de los avisos y del actualizador.
- **No se copian:**
  - los datos de Postgres de Immich: se copian sus volcados;
  - las miniaturas y los vídeos convertidos: se regeneran;
  - las películas: se pueden volver a conseguir;
  - `/home`;
  - el estado de Tailscale.
- **SQLite en marcha** (Beszel, Jellyfin, Syncthing): se vuelcan antes con la API de copia de SQLite, sin parar los servicios.
- A las 3:00, como root, sin red y con systemd que solo le deja escribir en los repositorios. Guarda 7 diarias, 4 semanales y 12 mensuales. Los domingos lee de verdad el 10 % de los datos.

## Consecuencias

- **Si muere un disco, el otro tiene la copia.**
- **Sigue sin proteger** de que muera el portátil entero, de un robo, de un incendio, ni de alguien con root, que puede borrar los dos repositorios. Eso lo cubre la 6.2: una copia fuera de casa, en modo de solo añadir (`rest-server --append-only` o un destino con versiones).
- **La clave** está en `/etc/homelab/copias/clave`, que también va en el repositorio `sistema`. Si mueren los dos discos, sin una copia de la clave fuera no hay nada que restaurar. **El dueño la guarda en Bitwarden** (lo hace al volver, con un script que la muestra solo en su terminal).
- **Espacio:** unos 100 GB en el nvme, que crecen con las fotos. El informe avisa a partir del 80 %.
- **No borrar fotos del iPhone** hasta la 6.2.
