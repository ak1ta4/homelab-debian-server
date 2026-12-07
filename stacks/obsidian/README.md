# Obsidian: CouchDB para Self-hosted LiveSync

CouchDB 3.5.3 para sincronizar las notas de Obsidian con el plugin Self-hosted LiveSync. Solo escucha en `127.0.0.1:5984`, y Tailscale Serve lo publica a la tailnet en `https://<servidor>:6984`.

- `compose.yaml`: el contenedor, endurecido. Se instala en `/srv/obsidian`.
- `livesync.ini`: los ajustes que pide LiveSync (CORS, tamaños, un solo nodo, todo con usuario salvo `/_up`).
- `instalar.sh`: lo instala o lo pone al día, como root, y lo comprueba. Se puede repetir.
- `preparar.py`: crea la base `obsidian` y hace las comprobaciones de CouchDB. Lo llama `instalar.sh`.

La contraseña de la cuenta `obsidian` está en `/etc/homelab/obsidian/clave`, solo para root. En `/srv/obsidian/config/zz-local.ini` solo está cifrada.

**Actualizar, a mano:** cambia la versión y el digest en `compose.yaml` y repite `instalar.sh`. CouchDB no publica sus versiones en GitHub, así que el actualizador nocturno no lo sigue.

Guía: [`docs/05-servicios/05-obsidian.md`](../../docs/05-servicios/05-obsidian.md). Decisión: [ADR 0025](../../docs/decisiones/0025-obsidian-con-livesync.md).
