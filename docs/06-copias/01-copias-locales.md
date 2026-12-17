# Fase 6, paso 1: copias locales con restic

> **Versión usada:** restic 0.18.0 (Debian 13).

## 1. Qué vamos a hacer y por qué

**En sencillo:** el portátil tiene dos discos. Cada noche, cada uno guarda, cifrada, la copia de lo que vive en el otro. Si muere un disco, lo importante sigue en el otro. Y si se borra algo por error, se puede recuperar tal como estaba cualquier día de la última semana, cualquier semana del último mes o cualquier mes del último año.

**Técnicamente:**
- `copias.py`, como root, con `homelab-copias.timer` a las 3:00. Va después del volcado diario de la base de datos de Immich (2:00) y antes del actualizador (6:30). El actualizador y apt esperan si la copia no ha terminado.
- Dos repositorios de restic:

  | Repositorio | Dónde (disco) | Qué guarda |
  |---|---|---|
  | `datos` | `/var/backups/restic` (nvme) | Immich (`library`, `upload`, `profile` y los volcados de `backups`) y los archivos del PC (`/srv/datos/archivos`) |
  | `sistema` | `/srv/datos/copias/restic` (disco de datos, subvolumen propio) | `/srv/<servicio>`, `/etc`, `/opt/homelab`, `/usr/local/lib`, el estado de los avisos y del actualizador, las SQLite volcadas y la lista de paquetes |

- El resultado, sin secretos, en `/var/lib/homelab-copias/resultado.json`. Lo leen:
  - el avisador, que avisa si una copia falla o si la última tiene más de 36 h;
  - el informe de las 9:00, en la sección "Copias de seguridad";
  - el bot, con `/copias`.
- Decisión: [ADR 0019](../decisiones/0019-copias-locales-con-restic.md).

## 2. Conceptos previos

- **Repositorio:** la carpeta donde restic guarda las copias, cifradas y troceadas. No se leen a mano: se restauran con restic.
- **Instantánea (snapshot):** cada copia. Solo ocupa lo que cambió desde la anterior (deduplicación).
- **Retención:** cuántas instantáneas se guardan. Aquí, 7 diarias, 4 semanales y 12 mensuales.
- **`restic check --read-data`:** lee de verdad los datos y comprueba que no están dañados. Sin `--read-data`, solo mira la estructura.
- **Volcado de SQLite:** copia coherente de una base de datos en uso, hecha por la propia SQLite. Copiar el archivo a pelo mientras se escribe puede dar una copia rota.

## 3. Requisitos y estado inicial

- El disco de datos montado en `/srv/datos` ([paso 5 de la Fase 1](../01-base-y-endurecimiento/05-disco-de-datos.md)).
- El volcado diario de Immich activo: lo trae Immich, a las 2:00, en `/srv/datos/immich/backups`.

## 4. Pasos

### 4.1 Instalar

```bash
sudo bash /opt/homelab/stacks/copias/instalar.sh
```
1. Instala restic. Genera la clave en `/etc/homelab/copias/clave` (root, `600`), sin mostrarla, y crea los dos repositorios.
2. Hace la primera copia (la primera vez lo copia todo) y después la comprueba leyendo todos los datos.
3. **Restaura de verdad** una foto, el último volcado de Immich, la configuración de AdGuard y la SQLite de Beszel, y los compara con el original.

   **Resultado:** `igual` en cada archivo, el volcado se lee entero y la SQLite da `ok`.
4. Activa el temporizador de las 3:00.

### 4.2 Guardar la clave fuera del servidor (el dueño)

Sin la clave, las copias no sirven. Ahora mismo, la clave solo está en el servidor (y dentro del repositorio `sistema`). Si mueren los dos discos, no hay nada que restaurar. Con la copia de fuera (6.2), guardarla fuera es imprescindible.

```bash
sudo cat /etc/homelab/copias/clave
```
Cópiala en Bitwarden, como nota segura "restic homelab". No la pegues en ningún chat.

### 4.3 Restaurar

Todas las órdenes, como root y con la clave:
```bash
sudo -i
```
```bash
export RESTIC_PASSWORD_FILE=/etc/homelab/copias/clave
```
Ver las copias que hay:
```bash
restic -r /var/backups/restic snapshots
```
```bash
restic -r /srv/datos/copias/restic snapshots
```
Buscar un archivo:
```bash
restic -r /var/backups/restic find 'IMG_1234*'
```
Restaurar **en una carpeta aparte** (nunca encima del original sin mirarlo antes):
```bash
restic -r /var/backups/restic restore latest --target /var/tmp/restaurado --include /srv/datos/immich/upload
```
`latest` es la última. Con un ID de `snapshots`, una anterior. Después se revisa lo restaurado y se mueve a su sitio con el servicio parado.

**Casos:**
- **Una configuración** (por ejemplo, la de AdGuard): restaurarla del repositorio `sistema` en una carpeta aparte, comparar con `diff`, parar el servicio, copiarla y arrancarlo.
- **Una SQLite** (Beszel, Jellyfin, Syncthing): usar la volcada (`/var/lib/homelab-copias/sqlite/<ruta original>`), no la copia a pelo. Con el servicio parado, sustituir el archivo y borrar sus `-wal` y `-shm`.
- **Immich entero:** restaurar `library`, `upload` y `profile`, y la base de datos desde el último volcado. Sigue la guía oficial de Immich: [copias y restauración](https://docs.immich.app/administration/backup-and-restore).
- **Muere el nvme:** reinstalar Debian, instalar restic, recuperar la clave (de Bitwarden) y restaurar el repositorio `sistema`, que está en el disco de datos. Con `/etc/homelab`, `/srv/<servicio>` y `/opt/homelab` se vuelve a montar todo.
- **Muere el disco de datos:** disco nuevo y restaurar el repositorio `datos`, que está en el nvme, en `/srv/datos`.

### 4.4 A mano

```bash
sudo systemctl start homelab-copias.service
```
```bash
sudo journalctl -u homelab-copias -n 20 -o cat
```
Comprobar leyendo todos los datos (tarda tanto como copiar todo):
```bash
sudo CACHE_DIRECTORY=/var/cache/homelab-copias /usr/local/lib/homelab-copias/copias.py --comprobar-todo
```

## 5. Verificación

- [x] Instalado el 2026-12-05, por el agente con `sudo` temporal:
  - **Primera copia:** `datos`, 80,4 GB en 14.824 archivos, ocupa 76,7 GB; `sistema`, 2,0 GB, ocupa 1,1 GB. Unos 19 minutos.
  - **`check --read-data` de los dos repositorios:** bien. Leyó los 77 GB en menos de 2 minutos.
  - **Restaurado y comparado por sha256:** una foto de la biblioteca del PC, el volcado de Immich del día (`gunzip -t` bien) y `AdGuardHome.yaml`, todos iguales. La SQLite de Beszel volcada pasa `integrity_check`.
  - Las 7 SQLite volcadas sin errores. Aparecen en el informe (sección "Copias de seguridad") y en `/copias`.
- **Fallos que encontró la instalación, ya corregidos:**
  - `auxiliary.db` de Beszel, en WAL y sin `-wal` en ese momento, no se dejaba abrir en solo lectura con `ProtectSystem=strict`. Ahora se copia antes a una carpeta temporal;
  - la prueba de restauración buscaba la foto en `upload` y `library`, que están vacías porque las fotos vienen de la biblioteca externa del PC. Daba la comparación por buena sin archivo. Ahora busca también en la biblioteca del PC y falla si falta algo;
  - al reiniciar el temporizador con `Persistent=true`, hizo una copia en ese momento (como pasó con apt). Es inofensivo.
- [ ] La copia nocturna de las 3:00 en el informe de las 9:00, con pocos MB nuevos.
- [ ] La comprobación parcial del domingo.
- [ ] La clave guardada en Bitwarden (el dueño, al volver).

## 6. Errores frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| `unable to create lock` o `repository is already locked` | Una copia anterior se cortó (reinicio, apagado) | `copias.py` ya hace `restic unlock` antes de copiar. A mano: `restic -r <repo> unlock` |
| Aviso "no se pudo leer algún archivo" | Un archivo cambió o desapareció durante la copia, o no tiene permisos | Mirar el registro (`journalctl -u homelab-copias`). La copia se hizo con el resto |
| `wrong password or no key found` | La clave de `/etc/homelab/copias/clave` no es la del repositorio | Recuperarla de Bitwarden. Sin ella no hay forma de abrir el repositorio |
| El nvme se llena | Crecen las fotos o los archivos del PC | El informe avisa al 80 %. Quitar `archivos` del repositorio `datos` (su original está en el PC) o pasar a los discos nuevos |
| La copia tarda mucho una noche | Muchas fotos nuevas, o la comprobación del domingo | Nada, si termina. El actualizador y apt esperan |

## 7. Cómo revertirlo

- Dejar de hacer copias: `sudo systemctl disable --now homelab-copias.timer`.
- Quitarlo: borrar `/etc/systemd/system/homelab-copias.*` y `/usr/local/lib/homelab-copias`, y quitar `homelab-copias.service` del `After=` del actualizador y de apt.
- **Los repositorios son las copias**: borrarlos es borrar datos, y solo se hace con el dueño delante.

## 8. Seguridad

**Mitiga:**
- La muerte de un disco.
- Borrados y errores: hay un año de historial.
- Copias cifradas (AES-256): quien se lleve un disco no lee los repositorios sin la clave.
- La unidad corre sin red y solo escribe en los repositorios y en su estado (`ProtectSystem=strict`).

**Queda:**
- No protege de que muera el portátil entero, de un robo ni de un incendio: eso es la 6.2.
- Quien tenga root puede borrar los dos repositorios (ransomware). La 6.2 usará un destino de solo añadir.
- La clave está en el servidor. Hasta que esté en Bitwarden, perder los dos discos es perder las copias.
- La copia contiene secretos del servidor (`/etc/homelab`, `/etc/shadow`, claves de los servicios), cifrados.

<!--
## 9. Para la entrevista

**En 30 segundos:** "Tengo dos discos y cada uno guarda, cifrada, la copia del otro con restic: las fotos y los archivos en el disco del sistema, y la configuración en el de datos. Las bases de datos se vuelcan de forma coherente sin parar los servicios. Guarda un año de historial y una vez por semana lee de verdad parte de los datos. La instalación restauró archivos y los comparó con el original. Lo siguiente es una copia fuera de casa."

**Preguntas posibles:**
- *¿Por qué no snapshots de btrfs?* Están en el mismo disco: si muere, se van con él.
- *¿Una copia que no has restaurado es una copia?* No. Por eso la instalación restaura y compara, y cada domingo `check` lee parte de los datos.
-->

## Fuentes

- restic: [documentación](https://restic.readthedocs.io/en/stable/), [copias](https://restic.readthedocs.io/en/stable/040_backup.html), [restaurar](https://restic.readthedocs.io/en/stable/050_restore.html), [retención](https://restic.readthedocs.io/en/stable/060_forget.html) y [`check`](https://restic.readthedocs.io/en/stable/045_working_with_repos.html#checking-integrity-and-consistency).
- SQLite: [API de copia en caliente](https://www.sqlite.org/backup.html).
- Immich: [copias y restauración](https://docs.immich.app/administration/backup-and-restore).
