# Actualizador de contenedores

La guía completa, con el porqué, está en la [Fase 5, paso 2 G](../../docs/05-servicios/02-actualizador.md). Decisión: [ADR 0018](../../docs/decisiones/0018-contenedores-que-se-actualizan-solos.md).

| Archivo | En el servidor | Qué hace |
|---|---|---|
| [`actualizador.py`](actualizador.py) | `/usr/local/lib/homelab-actualizador/` | Busca versiones nuevas, copia los datos, actualiza, comprueba y, si falla, vuelve atrás. La lista de servicios y sus pruebas está en `SERVICIOS` |
| [`homelab-actualizador.service`](homelab-actualizador.service) | `/etc/systemd/system/` | Como root (maneja Docker), sin secretos |
| [`homelab-actualizador.timer`](homelab-actualizador.timer) | `/etc/systemd/system/` | A las 6:45, antes de apt (7:00-8:00) y del informe (9:00) |
| [`apt-daily-upgrade.timer.conf`](apt-daily-upgrade.timer.conf) y [`.service.conf`](apt-daily-upgrade.service.conf) | `/etc/systemd/system/apt-daily-upgrade.{timer,service}.d/homelab.conf` | Las actualizaciones del sistema de 7:00 a 8:00, esperando al actualizador si no ha terminado |
| [`homelab-apt-nightly.sh`](homelab-apt-nightly.sh) | `/usr/local/sbin/` | Actualiza APT de noche y, si cambiaron paquetes de Docker o Dozzle no responde 200 en `:8080/healthcheck`, reinicia `dozzle_proxy` y, si hace falta, `dozzle`. Aplicado y validado en el servidor el 2026-12-24 (PR #3, `3edaa24`) |
| [`homelab-apt-nightly.service`](homelab-apt-nightly.service) y [`.timer`](homelab-apt-nightly.timer) | `/etc/systemd/system/` | Ejecutan el script a las 04:30 Europe/Madrid |
| [`instalar-apt-nightly.sh`](instalar-apt-nightly.sh) | — | Instala o actualiza el script y las unidades con copia previa y `bash -n`, sin ejecutar la actualización |
| [`instalar.sh`](instalar.sh) | — | Instala, prueba sin cambiar nada, prueba una vuelta atrás con Dozzle y activa el temporizador, con confirmación |
| — | `/var/lib/homelab-actualizador/resultado.json` | El resultado de la última pasada, sin secretos. Lo leen el avisador y el informe |
| — | `/var/lib/homelab-actualizador/copias/` (`700`) | La copia de la última actualización de cada servicio y lo que falló (`<servicio>-fallida-<FECHA>`) |

## Añadir un servicio

Una entrada en `SERVICIOS` con su repositorio de GitHub, sus imágenes, sus datos y una prueba que demuestre que funciona. Antes de activarlo, `--prueba` tiene que decir `funciona`.
