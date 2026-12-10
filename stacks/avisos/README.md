# Avisos del sistema por Telegram

La guía completa, con el porqué, está en la [Fase 5, paso 2](../../docs/05-servicios/02-alertas.md#46-avisos-del-sistema-d). Aquí, solo los archivos.

## Archivos

| Archivo | En el servidor | Qué hace |
|---|---|---|
| [`recolector.py`](recolector.py) | `/usr/local/lib/homelab-avisos/` | Como root y **sin red**: IPs bloqueadas por Fail2ban, contenedores con problemas y errores de las actualizaciones. Lo escribe en `/run/homelab-avisos/estado.json` |
| [`avisador.py`](avisador.py) | `/usr/local/lib/homelab-avisos/` | Como `homelab-avisos`, **sin privilegios**: lo junta con sus propias comprobaciones y manda a Telegram solo lo que cambia. Después, ping a Healthchecks |
| [`homelab-avisos-recolector.service`](homelab-avisos-recolector.service) | `/etc/systemd/system/` | El recolector: `PrivateNetwork=yes`, sin capacidades y el sistema en solo lectura |
| [`homelab-avisos.service`](homelab-avisos.service) | `/etc/systemd/system/` | El avisador, con el token, los webhooks de Discord y la ping URL por `LoadCredential=` |
| [`homelab-avisos.timer`](homelab-avisos.timer) | `/etc/systemd/system/` | Una pasada cada 5 minutos |
| [`bot.py`](bot.py) | `/usr/local/lib/homelab-avisos/` | Las consultas (E): escucha a Telegram y contesta solo al dueño, con órdenes de solo lectura |
| [`homelab-bot.service`](homelab-bot.service) | `/etc/systemd/system/` | El bot, siempre en marcha, con el mismo aislamiento que el avisador |
| [`homelab-avisos-recolector.timer`](homelab-avisos-recolector.timer) | `/etc/systemd/system/` | El recolector cada minuto, para las consultas |
| [`informe.py`](informe.py) | `/usr/local/lib/homelab-avisos/` | El informe diario (F) y, con `--muestra`, las muestras de cada 5 minutos |
| [`homelab-informe.service`](homelab-informe.service) y [`.timer`](homelab-informe.timer) | `/etc/systemd/system/` | El informe a las 9:00, con el token, el webhook `discord_alertas` y el usuario de AdGuard por `LoadCredential=` |
| [`homelab-informe-recolector.service`](homelab-informe-recolector.service) | `/etc/systemd/system/` | `recolector.py --diario`: las últimas 24 h del registro, como root y sin red |
| [`homelab-avisos-arranque.service`](homelab-avisos-arranque.service) | `/etc/systemd/system/` | "Me he reiniciado", al arrancar |
| [`homelab-avisos.tmpfiles`](homelab-avisos.tmpfiles) | `/etc/tmpfiles.d/homelab-avisos.conf` | `/run/homelab-avisos`, de root con el grupo `homelab-avisos` y `setgid` |
| [`avisos.conf.example`](avisos.conf.example) | `/etc/homelab/avisos/avisos.conf` (`640`) | Canales (`CANALES=telegram`, `discord` o `telegram,discord`), ID del grupo, IP del servidor, interfaz y el usuario de Telegram del dueño. Sin secretos |
| — | `/etc/homelab/avisos/telegram_token`, `hc_ping_url`, `adguard`, `discord_alertas` y `discord_seguridad` (`root:root`, `600`) | Los secretos. **No van al repositorio.** Deben existir aunque estén vacíos si no se usan (si falta un archivo, `LoadCredential=` hace fallar la unidad) |
| [`instalar.sh`](instalar.sh), [`instalar-consultas.sh`](instalar-consultas.sh), [`instalar-informe.sh`](instalar-informe.sh) y [`desinstalar.sh`](desinstalar.sh) | — | Instalar los avisos (D), las consultas (E) y el informe (F), con pruebas previas que solo imprimen, y quitarlo todo |

## Probar a mano

```bash
sudo runuser -u homelab-avisos -- /usr/local/lib/homelab-avisos/avisador.py --prueba
```
Imprime lo que mandaría, sin enviar ni guardar. Y la respuesta a una orden del bot:
```bash
sudo runuser -u homelab-avisos -- /usr/local/lib/homelab-avisos/bot.py --prueba contenedores
```
Y el informe, con las estadísticas de AdGuard:
```bash
sudo systemd-run --quiet --wait --pipe --collect -p User=homelab-avisos -p Group=homelab-avisos -p LoadCredential=adguard:/etc/homelab/avisos/adguard /usr/local/lib/homelab-avisos/informe.py --prueba
```

## Actualizar

Después de aplicar un parche que cambie estos scripts, sus unidades o las del actualizador:
```bash
sudo bash /opt/homelab/stacks/avisos/actualizar.sh
```
Los copia a su sitio, recarga systemd, reinicia el bot y enseña las próximas ejecuciones. No toca usuarios, secretos ni AdGuard.
