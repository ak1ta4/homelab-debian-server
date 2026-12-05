# Fase 5, paso 9: detección con Suricata y Wazuh

> **Versiones usadas:** Suricata 8.0.8 (imagen `jasonish/suricata`), reglas ET Open. Wazuh: pendiente.

**Estado:** paso 1 (Suricata) hecho el 2026-12-05. El resto, según el plan aprobado por el dueño ese día: Wazuh de un solo nodo con la memoria limitada, su agente en el servidor, ClamAV y AIDE en el panel, sin respuesta activa y el panel solo para la LAN y la tailnet.

## 1. Qué vamos a hacer y por qué

**En sencillo:** Suricata mira todo el tráfico que entra y sale del servidor, y lo compara con unas 53.000 reglas de ataques conocidos: programas maliciosos que llaman a casa, exploits contra servicios, escaneos, dominios peligrosos. **Solo mira y avisa, no bloquea.** Lo grave te llega a Telegram al momento; el resto, en el informe. Más adelante, todo esto se verá en el panel de Wazuh.

**Técnicamente:**
- **Suricata 8.0.8 en Docker**, con la imagen de Jason Ish (uno de los desarrolladores principales de Suricata en OISF y autor de `suricata-update`). No es una imagen oficial de OISF; va fijada por digest y en el actualizador. La de Debian 13 (7.0.10) es de una rama en fin de vida desde el 2026-07-07.
- **Modo IDS** con af-packet (`tpacket-v3`, 2 hilos) en `eno1`. Red del servidor (`network_mode: host`), sin publicar nada.
- **Sin root:** el entrypoint de la imagen ajusta su usuario a `homelab-suricata` (PUID/PGID) y Suricata suelta root al arrancar. Sin más permisos que los de capturar y cambiar de usuario, con `no-new-privileges`, 1 GB y 2 CPU como máximo.
- **Configuración:** la de la imagen, más:
  - `homelab.yaml` con `--include`, que **reemplaza bloques enteros**: interfaces, salidas (solo `eve.json` con alertas y anomalías) y archivos de reglas;
  - `--set` para valores sueltos: perfil `low` y sin estadísticas.
- **Reglas:** ET Open con `suricata-update`, cada día a las 5:45, con recarga en caliente. Las desactivadas, en `disable.conf`. Las propias, en `homelab.rules` (SID 9000000-9099999).
- **Resumen** cada 5 minutos (`resumen.py`, como root, sin red) en `/var/lib/homelab-suricata/resultado.json`. Lo leen el avisador, el informe y `/seguridad`.
- **Qué ve:** solo el tráfico del servidor, no el del resto de la casa. El servidor no es el router, y el router no puede copiar el tráfico hacia otro equipo. Sí ve lo que se difunde a toda la LAN.

## 2. Conceptos previos

- **IDS / IPS:** un IDS detecta y avisa; un IPS además corta el tráfico. Aquí, solo IDS: un falso positivo no puede cortar nada.
- **Regla (firma):** describe un tráfico sospechoso. Tiene un número (SID), un mensaje y una **gravedad**: 1 grave, 2 media, 3 leve.
- **ET Open:** el conjunto de reglas gratuito de Proofpoint Emerging Threats, el de por defecto de `suricata-update`.
- **eve.json:** el registro de Suricata, un evento JSON por línea.
- **HOME_NET:** lo que Suricata considera "casa". Se usa el de la imagen: las tres redes privadas, que incluyen las de Docker.

## 3. Requisitos y estado inicial

- Docker de la [Fase 1](../01-base-y-endurecimiento/08-docker.md).
- El bot y el avisador del [paso 5.2](02-alertas.md), y el [actualizador](02-actualizador.md).

## 4. Pasos

### 4.1 Instalar

```bash
sudo bash /opt/homelab/stacks/suricata/instalar.sh
```
1. Crea el usuario `homelab-suricata` y las carpetas de `/srv/suricata` (`etc`, `lib`, `log` y `homelab`).
2. Baja la imagen, copia la configuración por defecto y las reglas ET Open sin las de `disable.conf`.
3. Prueba la configuración (`suricata -T`).

   **Resultado:** `Configuration provided was successfully loaded`.
4. Arranca el contenedor.

   **Resultado:** `53581 rules successfully loaded, 0 rules failed` y `Engine started`.
5. **Prueba de verdad:** una petición HTTP real a `example.com/homelab-prueba-suricata` dispara la regla propia 9000001.

   **Resultado:** `PRUEBA BIEN: Suricata ve el tráfico de eno1 y da la alerta`.
6. Instala el resumen, las reglas diarias y la rotación de registros, y activa los temporizadores.

Se puede repetir: no borra nada. Para poner al día scripts, unidades, `homelab.rules` y `disable.conf` después de un parche:
```bash
sudo bash /opt/homelab/stacks/avisos/actualizar.sh
```
Si cambia `homelab.yaml` o `compose.yaml`, además:
```bash
sudo docker compose -f /srv/suricata/compose.yaml up -d --force-recreate
```

### 4.2 Afinar: quitar el ruido

Las primeras semanas salen alertas de cosas normales. Para cada una:
1. Mira las más repetidas en `/seguridad` del bot, o:
   ```bash
   sudo jq -r 'select(.event_type=="alert") | "\(.alert.signature_id) \(.alert.signature)"' /srv/suricata/log/eve.json | sort | uniq -c | sort -rn | head -20
   ```
2. Si sabes de dónde viene y es normal, añade su SID a `stacks/suricata/disable.conf`, con un comentario del porqué.
3. Aplícalo:
   ```bash
   sudo bash /opt/homelab/stacks/avisos/actualizar.sh
   ```
   ```bash
   sudo systemctl start homelab-suricata-reglas.service
   ```

Desactivadas el primer día:

| Qué | Por qué |
|---|---|
| Grupo `emerging-p2p` | qBittorrent las dispararía todo el rato |
| 2033966, 2033967, 2071627, 2071628 (Telegram) | Es el bot de avisos del servidor |
| 2200121 (`SURICATA Ethertype unknown`) | Tramas de la LAN que Suricata no reconoce |

Pendiente de la semana de afinado: `ET INFO Spotify P2P Client` (2027397), el anuncio de Spotify de algún equipo de casa.

### 4.3 Mirar a mano

```bash
sudo docker exec --user suricata suricata suricatasc -c uptime
```
```bash
sudo docker exec --user suricata suricata suricatasc -c ruleset-stats
```
```bash
sudo tail -f /srv/suricata/log/eve.json | jq -c 'select(.event_type=="alert") | [.timestamp, .alert.severity, .alert.signature, .src_ip, .dest_ip]'
```
```bash
cat /var/lib/homelab-suricata/resultado.json
```

## 5. Verificación

- `PRUEBA BIEN` en el instalador: la regla 9000001 salta con tráfico real de `eno1`.
- `suricatasc -c ruleset-stats` da más de 53.000 reglas y 0 fallidas.
- La recarga en caliente funciona: tras cambiar `disable.conf`, `ruleset-reload-time` cambia y las reglas bajan, sin reiniciar el contenedor.
- El proceso corre como `homelab-suricata` (`docker top suricata`), con unos 450 MB.
- El actualizador lee la versión (8.0.8, al día) y su prueba por el socket acierta cuando debe y falla cuando debe.
- Fila **Red (Suricata)** en el informe y en `/seguridad`.

## 6. Errores frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| Bucle de reinicios con `capng_change_id for main thread failed` | Falta `SETPCAP`: Suricata no puede quitarse los permisos al cambiar de usuario | Está en `cap_add` |
| `Variable "EXTERNAL_NET" is not defined` | Un valor suelto en `homelab.yaml`: `--include` reemplaza su bloque entero | Los valores sueltos, con `--set` |
| La prueba con `testmynids.org` no da alerta | El dominio está aparcado y ya no devuelve el texto de prueba | La regla propia 9000001 |
| Tras el instalador, `reglas.sh` da "Permission denied" | Reglas bajadas como root | El instalador devuelve las carpetas a `homelab-suricata` |
| gitleaks bloquea el `HOME_NET` con la red privada de clase C | La regla de IPs de la casa no distingue rangos genéricos | No escribir ese rango: el `HOME_NET` de la imagen ya lo incluye |

## 7. Cómo revertirlo

```bash
sudo systemctl disable --now homelab-suricata-reglas.timer homelab-suricata-resumen.timer
```
```bash
sudo docker compose -f /srv/suricata/compose.yaml down
```
```bash
sudo rm /etc/systemd/system/homelab-suricata-* /etc/logrotate.d/homelab-suricata && sudo rm -r /usr/local/lib/homelab-suricata /var/lib/homelab-suricata && sudo systemctl daemon-reload
```
Borrar `/srv/suricata` (configuración, reglas y registros) es borrar datos: con confirmación del dueño.

## 8. Seguridad

- Suricata analiza tráfico hostil: ha tenido fallos. Por eso va actualizado (8.x), sin root y con lo justo, aunque con la red del servidor (la necesita para capturar).
- No ve dentro de lo cifrado (HTTPS, WireGuard): ve a quién se conecta, el nombre (SNI), DNS y el tráfico sin cifrar.
- `eve.json` guarda IPs y nombres de dominio de la casa: se queda en el servidor, en `/srv/suricata/log` (solo su usuario), 14 días.

## 9. Para la entrevista

**En 30 segundos:** "Monté Suricata 8 en modo IDS en Docker, con la red del host para capturar la interfaz física con af-packet. Corre sin root y con lo justo. Uso las reglas de ET Open, actualizadas cada día y recargadas en caliente, y desactivo el ruido justificándolo regla a regla. La prueba es de punta a punta: una regla propia que salta con una petición real. Lo grave va a Telegram y, después, a Wazuh."

- *¿IDS o IPS?* IDS: en un servidor de casa, un falso positivo en modo IPS te corta Jellyfin o el SSH.
- *¿Por qué no ves toda la red?* El servidor no está en medio. Haría falta un switch con *port mirroring* o que el servidor fuera el router.

## Fuentes

- [Suricata: descargas](https://suricata.io/download/) y [fin de vida de las ramas](https://suricata.io/our-story/eol-policy/)
- [suricata-update](https://docs.suricata.io/en/latest/rule-management/suricata-update.html)
- [Socket de control (recarga de reglas)](https://docs.suricata.io/en/latest/unix-socket.html)
- [Ajuste del rendimiento](https://docs.suricata.io/en/latest/performance/tuning-considerations.html)
- [eve.json](https://docs.suricata.io/en/latest/output/eve/eve-json-output.html)
- [Imagen jasonish/docker-suricata](https://github.com/jasonish/docker-suricata)
