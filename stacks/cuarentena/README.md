# Cuarentena anti-malware y verificación técnica de biblioteca

Servicio automatizado para verificar archivos recién incorporados a la biblioteca personal (`/srv/datos/Videos/Películas` y `/srv/datos/Videos/Series`) mediante análisis estructural, antivirus ClamAV, inspección técnica con `ffprobe` y evaluación con IA local (`qwen2.5:3b` en Ollama), enviando avisos a Discord Webhooks.

## Aviso legal y finalidad educativa

Este componente forma parte de un laboratorio doméstico con fines estrictamente educativos, de ciberseguridad y administración de sistemas. Está diseñado exclusivamente para verificar la integridad, seguridad y parámetros técnicos de bibliotecas personales, material con licencia libre o contenido de dominio público. No se incluyen ni recomiendan indexadores externos ni fuentes de contenido protegido.

## Flujo de verificación (fallo cerrado)

1. **Listas locales (`whitelist.txt` / `blacklist.txt`):** bloqueo inmediato si coincide con la lista negra.
2. **Análisis estructural:** detecta extensiones ejecutables o inusuales, dobles extensiones, archivos ocultos y tamaños anómalos.
3. **ClamAV (`clamscan`):** escaneo recursivo del directorio.
4. **Inspección técnica (`ffprobe`):** comprueba resolución (4K, 1080p, 720p, SD), códec de vídeo, HDR y pistas de audio/subtítulos.
5. **Veredicto con IA local (`qwen2.5:3b`):** evalúa el conjunto de evidencias y genera un resumen claro. Si hay infección, sospecha estructural o fallo de ClamAV/Ollama, aplica **fallo cerrado** moviendo la carpeta a `/srv/multimedia/cuarentena/cuarentena/` y notifica por Discord Webhook (`/etc/homelab/avisos/discord_seguridad` y `discord_multimedia`).

## Archivos

- [`analisis.py`](analisis.py): script principal en `/srv/multimedia/cuarentena/analisis.py` (admite `--prueba <ruta>` sin mover archivos).
- [`homelab-cuarentena.service`](homelab-cuarentena.service): unidad systemd `oneshot` con prioridad baja (`Nice=10`, `IOSchedulingClass=idle`) activada por `homelab-cuarentena.path`.
