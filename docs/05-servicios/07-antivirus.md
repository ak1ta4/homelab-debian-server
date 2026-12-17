# Fase 5, paso 7: antivirus con ClamAV

> **Versión usada:** ClamAV 1.4.6 (Debian 13, `1.4.6+dfsg-1~deb13u1`).

## 1. Qué vamos a hacer y por qué

**En sencillo:** cada noche, el servidor pasa el antivirus por lo que llega de fuera: los archivos del PC, las fotos subidas a Immich y las descargas. Entre semana mira solo lo que ha cambiado; los domingos, todo. Si encuentra algo, avisa al momento por Telegram y **no borra nada**: decides tú.

**Técnicamente:**
- `clamscan` de Debian, sin el demonio `clamd` (ocuparía más de 1 GB de RAM todo el día para un análisis al día). `clamav-freshclam` baja las firmas solo.
- **Analiza** `/srv/datos/archivos`, `/srv/datos/immich/upload`, `/srv/datos/immich/library` y `/srv/datos/Videos/descargas`.
- `antivirus.py` con `homelab-antivirus.timer` a las 4:30, después de las copias de las 3:00:
  - entre semana, los archivos con cambios (contenido o metadatos) en las últimas 50 h;
  - los domingos, la primera vez y con `--completo`, todo;
  - archivos de hasta 500 MB (y 1 GB descomprimido).
- **Root con una sola capacidad** (`CAP_DAC_READ_SEARCH`, leer cualquier archivo), todo en solo lectura salvo su estado, sin red, sin dispositivos y con prioridad baja de CPU y disco. Con otro usuario no sirve: `clamscan` comprueba los permisos con `access()`, que no tiene en cuenta las capacidades, y da "Access denied".
- El resultado, con rutas y nombres de firma, en `/var/lib/homelab-antivirus/resultado.json`. Lo leen el avisador, el informe y `/seguridad`.
- Desde el 2026-12-06, también una línea JSON por detección, por análisis y por fallo en `detecciones.json`, que lee Wazuh ([detección, 4.7](09-deteccion.md#47-el-antivirus-en-wazuh-paso-4)).

## 2. Conceptos previos

- **Firmas:** las huellas de los programas maliciosos conocidos. Se actualizan varias veces al día; un antivirus con firmas viejas no ve lo nuevo.
- **EICAR:** un archivo de texto inofensivo que todos los antivirus detectan a propósito, para probarlos.
- **Falso positivo:** un archivo bueno marcado como malo. Por eso no se borra nada solo.

## 3. Requisitos y estado inicial

- El bot y el avisador del [paso 5.2](02-alertas.md).
- Las copias de la [Fase 6](../06-copias/01-copias-locales.md), a las 3:00: el antivirus va después para no leer el disco a la vez.

## 4. Pasos

### 4.1 Instalar

```bash
sudo bash /opt/homelab/stacks/antivirus/instalar.sh
```
1. Instala `clamav` y `clamav-freshclam` sin recomendados. freshclam baja las firmas (unos 110 MB). Su demonio las comprueba cada hora.

   Desactiva `clamav-freshclam-once` (su temporizador y su servicio al arrancar), que Debian 13 activa además del demonio y chocan con él.

   **Resultado:** `freshclam: active` y `freshclam-once: disabled disabled`.
2. Copia el script y las unidades.
3. **Prueba de verdad:** crea el archivo EICAR en su carpeta de estado y lo analiza con la misma protección que la unidad.

   **Resultado:** `PRUEBA BIEN: detecta EICAR`.
4. Lanza el primer análisis completo en segundo plano y activa el temporizador de las 4:30.

Para poner al día el script y las unidades después de un parche:
```bash
sudo bash /opt/homelab/stacks/avisos/actualizar.sh
```

### 4.2 A mano

Lo cambiado en 50 h (o todo si es domingo):
```bash
sudo systemctl start homelab-antivirus.service
```
Todo, cualquier día: sin resultado anterior, el análisis es completo.
```bash
sudo rm /var/lib/homelab-antivirus/resultado.json
```
```bash
sudo systemctl start homelab-antivirus.service
```
Ver el último resultado: `/seguridad` en el bot, o
```bash
cat /var/lib/homelab-antivirus/resultado.json
```

### 4.3 Si encuentra algo

1. Mira la ruta y el nombre de la firma en el aviso. Si empieza por `PUA.` es un "programa no deseado" (instaladores con publicidad, cracks, mineros): no siempre es malo.
2. Si no lo quieres, bórralo **en el PC**: Syncthing lo borra también en el servidor. En Immich, desde Immich.
3. Si crees que es un falso positivo, déjalo: volverá a avisar el domingo. Se puede excluir más adelante.
4. Los snapshots de `archivos` y `Videos` lo conservan unos días aunque lo borres; no se ejecutan desde ahí.

## 5. Verificación

- `PRUEBA BIEN` con EICAR en el instalador.
- `systemctl list-timers homelab-antivirus.timer` da la próxima a las 4:30.
- Línea **Antivirus** en el informe de las 9:00 y en `/seguridad`.
- `systemctl is-active clamav-freshclam` da `active`, y `systemctl is-enabled clamav-freshclam-once.timer clamav-freshclam-once.service` da `disabled` dos veces.
- Primer análisis completo (2026-12-05): 14.790 archivos en 68 min, nada encontrado y 0 errores. Tardó más de lo previsto porque coincidió con el arranque de Wazuh y parte de sus firmas acabó en la swap.

## 6. Errores frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| `Access denied` en todos los archivos | Ejecutado como otro usuario (clamav) con capacidades | Como root con la capacidad limitada, como la unidad |
| `Can't create temporary directory for scan: /tmp/...` | `ProtectSystem=strict` sin `/tmp` escribible | `PrivateTmp=yes` |
| Aviso "firmas de más de 3 días" | freshclam parado o sin internet | `systemctl status clamav-freshclam` y `journalctl -u clamav-freshclam` |
| Aviso "Servicio fallido: `clamav-freshclam-once.service`", y en su journal `Failed to lock the log file /var/log/clamav/freshclam.log` | Debian 13 activa también el temporizador `clamav-freshclam-once`. Su pasada diaria choca con el demonio, que tiene el log bloqueado (pasó el 2026-12-06 a las 00:59) | El instalador lo desactiva desde el 2026-12-06. A mano: `sudo systemctl disable --now clamav-freshclam-once.timer` y `sudo systemctl reset-failed clamav-freshclam-once.service` |
| Tras reiniciar, `clamav-freshclam.service` fallido con `Failed to lock the log file` | El servicio `clamav-freshclam-once` también arranca al encender y se lleva el bloqueo (pasó el 2026-12-06, con solo el temporizador desactivado) | El instalador desactiva los dos. A mano: `sudo systemctl disable clamav-freshclam-once.service` y `sudo systemctl restart clamav-freshclam` |

## 7. Cómo revertirlo

```bash
sudo systemctl disable --now homelab-antivirus.timer
```
```bash
sudo rm /etc/systemd/system/homelab-antivirus.* /etc/logrotate.d/homelab-antivirus && sudo rm -r /usr/local/lib/homelab-antivirus /var/lib/homelab-antivirus && sudo systemctl daemon-reload
```
```bash
sudo apt purge clamav clamav-freshclam clamav-base
```

## 8. Seguridad

- Analizar archivos maliciosos es un riesgo en sí: el analizador ha tenido fallos. Por eso corre sin red, sin escribir fuera de su estado y con una sola capacidad.
- Solo detecta lo conocido. No sustituye a no abrir lo que no conoces ni a las copias.
- No mira el sistema (`/usr`, `/etc`): eso lo vigila [AIDE](08-auditoria.md).

<!--
## 9. Para la entrevista

**En 30 segundos:** "Puse ClamAV a analizar cada noche lo que entra de fuera: lo sincronizado del PC, las subidas de fotos y las descargas. Cambios diarios y completo semanal, sin el demonio para no gastar RAM. Corre como root pero con una sola capacidad, la de leer, en solo lectura y sin red. No pone nada en cuarentena: avisa por Telegram. Lo probé con EICAR con la misma protección que la unidad."

- *¿Por qué no como el usuario `clamav` con la capacidad de leer?* Porque `clamscan` comprueba con `access()` y la rechaza: hubo que darle la capacidad a root y quitarle el resto.
- *¿Por qué no borrar lo detectado?* Por los falsos positivos y porque el origen es el PC: borrarlo en el servidor no sirve, Syncthing lo vuelve a traer.
-->

## Fuentes

- [ClamAV: escaneo](https://docs.clamav.net/manual/Usage/Scanning.html)
- [ClamAV: firmas y freshclam](https://docs.clamav.net/manual/Usage/SignatureManagement.html)
- `man clamscan`, `man systemd.exec`
