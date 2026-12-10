# S.O.P.H.I.A: asistente ligero en Discord con IA local

Bot ligero en Discord respaldado por el motor de IA local (Ollama + `qwen2.5:3b` en `127.0.0.1:11434`), diseñado bajo el principio de mínimo privilegio y sin `sudo` ([ADR 0002](../../docs/decisiones/0002-permisos-del-agente-de-ia.md)).

## Aviso legal y finalidad educativa

Este componente forma parte de un laboratorio doméstico con fines estrictamente educativos, de administración de sistemas y automatización. La gestión de biblioteca está pensada únicamente para colecciones personales, material con licencia libre o contenido de dominio público. No se incluyen ni configuran indexadores externos ni fuentes de contenido protegido.

## Arquitectura sin `sudo`

1. **Usuario aislado (`hermes`) y servicio endurecido ([`homelab-sophia.service`](homelab-sophia.service)):**
   - Corre como usuario sin privilegios `hermes`, con `NoNewPrivileges=true`, `ProtectSystem=strict`, `ProtectHome=true`, `PrivateTmp=true` y `ReadOnlyPaths=/srv/datos/archivos/cerebro`.
   - Solo tiene permiso de escritura sobre `/srv/hermes`, `/srv/datos/archivos/cerebro/inbox.md` y su nodo propio `/srv/datos/archivos/cerebro/sophia/` (`sophia/memoria.md`).
2. **Caché de estado sin secretos (`/run/homelab-descargas.txt`):**
   - [`homelab-descargas-cache.timer`](homelab-descargas-cache.timer) ejecuta cada 30 segundos [`homelab-descargas-recolector`](homelab-descargas-recolector) como servicio `oneshot` ([`homelab-descargas-cache.service`](homelab-descargas-cache.service)).
   - El recolector consulta las APIs locales de Radarr/Sonarr leyendo `/srv/multimedia/.env` y vuelca un resumen de texto plano en `/run/homelab-descargas.txt` (permisos `0644`, sin API keys ni credenciales).
   - El bot lee esa caché mediante [`homelab-descargas`](homelab-descargas), sin tocar nunca `.env`.
3. **Borrado acotado por socket Unix ([`homelab-media-helper.socket`](homelab-media-helper.socket)):**
   - Para eliminar un elemento concreto de la biblioteca personal, [`sophia.py`](sophia.py) llama a [`homelab-borrar-media`](homelab-borrar-media), que envía el nombre al socket `/run/homelab-media-helper.sock` (propiedad de `root:hermes`, modo `0660`).
   - systemd activa [`homelab-media-helper@.service`](homelab-media-helper@.service) bajo demanda ejecutando [`homelab-media-helper.py`](homelab-media-helper.py), que valida que la ruta esté estrictamente dentro de `/srv/datos/Videos/Películas` o `/srv/datos/Videos/Series`, exige coincidencia única y registra cada operación en `/var/log/homelab-media-borrados.log`.
4. **Telemetría del sistema ([`homelab-estado`](homelab-estado)):**
   - Recopila CPU, RAM, GPU (RTX 3050), temperaturas `hwmon` y uso de discos en solo lectura.

## Archivos

| Archivo | Destino en el servidor | Función |
|---|---|---|
| [`sophia.py`](sophia.py) | `/usr/local/lib/homelab-sophia/sophia.py` | Bot de Discord y cliente de Ollama |
| [`homelab-sophia.service`](homelab-sophia.service) | `/etc/systemd/system/homelab-sophia.service` | Unidad systemd endurecida |
| [`homelab-estado`](homelab-estado) | `/usr/local/bin/homelab-estado` | Lectura de CPU, RAM, GPU, temperaturas y discos |
| [`homelab-descargas-recolector`](homelab-descargas-recolector) | `/usr/local/bin/homelab-descargas-recolector` | Generador de caché sin secretos |
| [`homelab-descargas`](homelab-descargas) | `/usr/local/bin/homelab-descargas` | Lector de `/run/homelab-descargas.txt` |
| [`homelab-descargas-cache.service`](homelab-descargas-cache.service) | `/etc/systemd/system/homelab-descargas-cache.service` | Servicio `oneshot` del recolector |
| [`homelab-descargas-cache.timer`](homelab-descargas-cache.timer) | `/etc/systemd/system/homelab-descargas-cache.timer` | Temporizador cada 30 s |
| [`homelab-media-helper.py`](homelab-media-helper.py) | `/usr/local/lib/homelab-media-helper.py` | Ayudante socket-activado de borrado |
| [`homelab-borrar-media`](homelab-borrar-media) | `/usr/local/bin/homelab-borrar-media` | Cliente del socket Unix |
| [`homelab-media-helper.socket`](homelab-media-helper.socket) | `/etc/systemd/system/homelab-media-helper.socket` | Socket Unix (`root:hermes`, `0660`) |
| [`homelab-media-helper@.service`](homelab-media-helper@.service) | `/etc/systemd/system/homelab-media-helper@.service` | Instancia bajo demanda por conexión |
