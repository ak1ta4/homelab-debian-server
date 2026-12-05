# Copias de seguridad

La guía completa, con el porqué y **cómo restaurar**, está en la [Fase 6, paso 1](../../docs/06-copias/01-copias-locales.md). Decisión: [ADR 0019](../../docs/decisiones/0019-copias-locales-con-restic.md).

| Archivo | En el servidor | Qué hace |
|---|---|---|
| [`copias.py`](copias.py) | `/usr/local/lib/homelab-copias/` | Vuelca las SQLite, copia con restic a los dos repositorios, borra las copias viejas y, los domingos, comprueba. Las rutas están en `REPOS` |
| [`homelab-copias.service`](homelab-copias.service) | `/etc/systemd/system/` | Como root, sin red, y solo escribe en los repositorios y en su estado |
| [`homelab-copias.timer`](homelab-copias.timer) | `/etc/systemd/system/` | A las 3:00. Si el servidor estaba apagado, al arrancar |
| [`instalar.sh`](instalar.sh) | — | Instala, hace la primera copia, la comprueba entera y restaura de verdad para comparar |
| — | `/etc/homelab/copias/clave` (root, `600`) | La clave de restic. Guárdala también en Bitwarden |
| — | `/var/backups/restic` y `/srv/datos/copias/restic` | Los dos repositorios |
| — | `/var/lib/homelab-copias/resultado.json` | El resultado de la última copia, sin secretos. Lo leen el avisador, el informe y el bot |

## Actualizar

Tras un parche que cambie estos archivos:
```bash
sudo install -m 755 /opt/homelab/stacks/copias/copias.py /usr/local/lib/homelab-copias/
```
Con unidades nuevas, cópialas a `/etc/systemd/system/` y haz `sudo systemctl daemon-reload`.
