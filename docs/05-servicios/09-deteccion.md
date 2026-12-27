# Fase 5, paso 9: detección con Suricata y Wazuh

> **Versiones usadas:** Suricata 8.0.8 (imagen `jasonish/suricata`), reglas ET Open, Wazuh 4.14.11 (manager, indexer, dashboard y agente).

**Estado (2026-12-24):**
- Hecho: Suricata (paso 1), Wazuh en local (paso 2), su agente en el servidor (paso 3), ClamAV en el panel (paso 4), el panel en la LAN y la tailnet y las alertas graves de Wazuh a Telegram (paso 5), y del paso 6 la retención de 30 días, el resumen para el informe y el aviso de versiones. Comprobado también que la tarjeta no junta paquetes ante Suricata (4.10). El dueño pidió adelantar Wazuh sin esperar a la semana de afinado de Suricata. Decisiones: [ADR 0022](../decisiones/0022-deteccion-con-suricata-y-wazuh.md).
- Ruido aplicado el 2026-12-24: 10 SIDs informativos en `stacks/suricata/disable.conf` y reglas Wazuh 100210/100211/100212 en `homelab_rules.xml`; detalle en Cerebro `raw/t3/2026-12-24-homelab-limpieza-nuphos-ruido.md` y `raw/t3/2026-12-24-dozzle-validacion-wazuh-revision.md`. El volumen restante de Wazuh se sigue vigilando en el informe diario.
- Pendiente: la revisión al mes (paso 7) y confirmar en el informe la bajada de ruido tras la limpieza del 24-dic.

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

Primera pasada del afinado (2026-12-06), mirando qué equipo dispara cada una. Quedan 53.572 reglas, 0 fallidas:

| Qué | Por qué |
|---|---|
| 2048911 (DNS cifrado a Quad9) | Es AdGuard, en el propio servidor, preguntando a su servidor de DNS |
| 2016149, 2016150 (STUN) | Tailscale, para atravesar el NAT |
| 2013504 (apt) | Las actualizaciones del propio servidor |
| 2035465, 2035466, 2060502, 2060503 (Discord) y 2027397 (Spotify) | Uso normal de la casa, sin valor de seguridad |

**Se quedan a propósito**, para la revisión de la semana: las consultas de IP externa (ipapi, ipwho, ipify), Mega y los dominios `.top`, `.to`, `.tk` y `.zip`. Casi todas salen de clientes de torrents del PC, pero también son lo que hace el software malicioso. Una sola regla desactivada no se puede ajustar a un equipo concreto sin poner su IP en el repositorio, y eso lo impide gitleaks.

Afinado del 2026-12-24 (ruido informativo que llenaba Wazuh y los informes), en `stacks/suricata/disable.conf`:

| SIDs | Por qué |
|---|---|
| 2033078, 2034635, 2012887, 2024897, 2060251, 2210058, 2210063, 2210027, 2210044 y 2221034 | STUN en puerto alto, Python BaseHTTP ServerBanner, HTTP POST `pass=` local a Tintero, Go HTTP User-Agent y anomalías de flujo de la captura local |

Tras aplicar el cambio se recargaron las reglas (`reglas.sh`, 53684 activas) y los SIDs quedan comentados en `suricata.rules`; en Wazuh, las reglas 100212 (nivel 0) silencian estas firmas de ruido.

Afinado del 2026-12-27 (confirmado por el dueño), en `stacks/suricata/disable.conf`:

| SID | Por qué |
|---|---|
| 2018918 | Telemetría DNS del móvil en LAN |

Tras recargar (`reglas.sh`), quedan `53683` reglas activas (`suricatasc -c uptime` → `OK`) y `sid:2018918` queda comentado.

Las alertas de Suricata también se ven en Wazuh, con el grupo `ids`.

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

### 4.4 Wazuh en local (paso 2)

```bash
sudo bash /opt/homelab/stacks/wazuh/instalar.sh
```
Basado en `wazuh-docker` v4.14.11 (un solo nodo), con estos cambios:

| De serie | Aquí |
|---|---|
| Publica el indexer (9200), la API (55000), syslog (514/udp) y el panel (443) en todas las interfaces | Nada fuera de `127.0.0.1`: el panel en `127.0.0.1:8443` y los puertos del agente (1514 y 1515) |
| Contraseñas por defecto escritas en el compose (`admin` / `SecretPassword`...) | Aleatorias, en `/srv/wazuh/.env` (600, solo root). Los hashes se hacen en Python, sin que la contraseña salga en `ps` |
| Cuatro usuarios de demostración en el indexer con contraseñas conocidas | Solo `admin` y `kibanaserver` |
| Sin límites de memoria | Indexer 2 GB (con 1 GB de *heap*), manager 2 GB y dashboard 1 GB |
| Etiquetas | Fijadas por digest |

**Resultado:** cinco líneas `BIEN`:
- el panel entra con la contraseña nueva;
- la de serie no entra (401);
- solo `admin` y `kibanaserver`;
- sin respuesta activa;
- ningún puerto fuera de `127.0.0.1`.

Se puede repetir: no cambia ni contraseñas ni certificados que ya existan.

### 4.5 El agente en el servidor (paso 3)

```bash
sudo bash /opt/homelab/stacks/wazuh/instalar-agente.sh
```
1. Repositorio oficial de Wazuh. Comprueba que la clave es la de firma de Wazuh (huella `0DCF CA55 47B1 9D2A 6099 5060 96B3 EE5F 2911 1145`).
2. Instala `wazuh-agent` en la **misma versión que el manager**, la retiene (`apt-mark hold`) y desactiva el repositorio, como recomienda Wazuh.
3. **Respuesta activa desactivada también en el agente** (la suya viene activada de serie).
4. Añade un bloque propio (`agente.conf`) para leer el `eve.json` de Suricata y los eventos del antivirus (4.7). El journal (SSH, sudo, Docker y los servicios) y `dpkg` ya los lee de serie. También trae de serie: integridad de archivos (FIM), CIS de Debian 13 (SCA), inventario y vulnerabilidades.
5. **Pruebas reales**, después de que el agente termine su primer escaneo:
   - un intento de SSH falso escrito en el journal con `logger`, sin tocar SSH;
   - la regla 9000001 de Suricata;
   - un archivo nuevo en `/etc/homelab`;
   - si está el antivirus, su prueba con EICAR (4.7).

   **Resultado:** las cuatro llegan al indexer como alertas (`BIEN`).

### 4.6 Entrar al panel

1. Entra al escritorio del servidor con Moonlight y abre Firefox en:
   ```
   https://127.0.0.1:8443
   ```
   El certificado es propio: Firefox avisa la primera vez. Acepta el riesgo para esa dirección.
2. Usuario `admin`. La contraseña la lees en una terminal del servidor:
   ```bash
   sudo grep WAZUH_INDEXER_PASSWORD /srv/wazuh/.env
   ```
   Guárdala en Bitwarden.
3. Lo primero que verás:
   - **Threat Hunting**: todas las alertas;
   - **File Integrity Monitoring**;
   - **Configuration Assessment** (la puntuación CIS de Debian 13);
   - **Vulnerability Detection**;
   - y Suricata dentro de las alertas, con el grupo `ids`.

   El agente se llama `servidor`. El `wazuh.manager` es el propio contenedor y usa otra política CIS, porque su base es otra distribución.

**Desde el PC y el móvil (desde el 2026-12-06, con el dueño):** `https://homelab.home.arpa:8443`, o la tarjeta **Wazuh** de Homepage, en el grupo Seguridad. El panel se publica en todas las IPv4 y `DOCKER-USER` solo deja pasar a la LAN y la tailnet, con `/etc/systemd/system/homelab-wazuh-lan.service` (cambia `<RED_LAN>` por la red de casa):

```ini
[Unit]
Description=Homelab: panel de Wazuh (8443) solo desde la LAN y la tailnet, en DOCKER-USER
After=docker.service
Requires=docker.service
PartOf=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/iptables -I DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 8443 --ctdir ORIGINAL ! -s <RED_LAN> -j DROP
ExecStart=/usr/sbin/iptables -I DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 8443 --ctdir ORIGINAL -i tailscale0 -s 100.64.0.0/10 -j RETURN
ExecStop=-/usr/sbin/iptables -D DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 8443 --ctdir ORIGINAL -i tailscale0 -s 100.64.0.0/10 -j RETURN
ExecStop=-/usr/sbin/iptables -D DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 8443 --ctdir ORIGINAL ! -s <RED_LAN> -j DROP

[Install]
WantedBy=docker.service
```
```bash
sudo systemctl daemon-reload && sudo systemctl enable --now homelab-wazuh-lan.service
```
Primero la unidad y después el `compose.yaml` con el puerto: así nunca está abierto sin filtro. `instalar.sh` comprueba que la unidad está activa y que su regla está en `DOCKER-USER`. Desde fuera de casa hace falta además `"tcp:8443"` en la política de Tailscale.

**Comprobado (2026-12-06):** desde un contenedor, con una IP que no es de la LAN, los intentos a 8443, 9696, 7878 y 8989 se descartan (sube el contador del `DROP`), y desde el servidor responden.

**Con un túnel SSH, si no hay regla** (o para ir por SSH): por el SSH de siempre (clave y TOTP), por la LAN o la tailnet. En PowerShell, con el usuario y el nombre con los que entras por SSH:
```
ssh -L 8443:127.0.0.1:8443 <usuario>@<servidor>
```
Con esa sesión abierta, en el navegador del PC: `https://localhost:8443`. Al cerrar la sesión SSH, se cierra el túnel.

**Tu propio usuario** (recomendado para el día a día, con la contraseña que quieras): en el panel, menú → **Indexer management** → **Security** → **Internal users** → **Create internal user**. Después, en **Roles** → `all_access` → **Mapped users** → **Manage mapping**, añádelo. `admin` queda como cuenta de rescate. Sobrevive a los reinicios: el indexer no vuelve a cargar los usuarios desde el archivo al arrancar.

**Cambiar la contraseña de `admin`:** el panel no deja, porque es un usuario reservado. Con el script, que la pide sin mostrarla:
```bash
sudo bash /opt/homelab/stacks/wazuh/cambiar-clave-admin.sh
```
1. Pide la nueva dos veces. Exige 16 caracteres o más, con mayúscula, minúscula, número y símbolo, y sin espacios ni `$ ' " ` \`. Si no cumple, no cambia nada.
2. La cambia en el indexer con el certificado de administrador, el único que puede tocar un usuario reservado.
3. Pone la misma en `.env` e `internal_users.yml`, y recrea el manager y el panel, que la usan por dentro.

**Resultado:** `BIEN` en tres pruebas: la nueva entra, la anterior no y el manager vuelve a enviar alertas al indexer. Guárdala en Bitwarden.

El script sigue la [guía oficial para Docker](https://documentation.wazuh.com/current/deployment-options/docker/changing-default-password.html), cambiando por la API en vez de con `securityadmin.sh`, que sustituiría todos los usuarios por los del archivo y borraría los que crees en el panel. El procedimiento a mano:
1. el hash nuevo en `internal_users.yml`;
2. el valor en `.env`;
3. recrear los contenedores;
4. `securityadmin.sh` en el indexer.

**Actualizar Wazuh es a mano:** el manager, el indexer, el dashboard y el agente van a la par, y el agente nunca por delante del manager.

### 4.7 El antivirus en Wazuh (paso 4)

La documentación de Wazuh lee ClamAV del syslog de su demonio, `clamd`, que aquí no se usa (gastaría más de 1 GB de RAM todo el día). En su lugar:

1. `antivirus.py` escribe **una línea JSON por evento** en `/var/lib/homelab-antivirus/detecciones.json` (640, solo root):
   - `deteccion`: el archivo y la firma, una línea por cada uno;
   - `analisis`: el fin de cada análisis, con los archivos vistos y las detecciones;
   - `error`: si el análisis falla.

   Si no puede escribir, el análisis sigue: el resultado de siempre (`resultado.json`, que leen el avisador y el informe) manda. Se rota cada mes (`/etc/logrotate.d/homelab-antivirus`), con 12 meses.
2. El agente lo lee con `log_format json` (`agente.conf`).
3. **Reglas propias** en el manager, en `stacks/wazuh/config/wazuh_cluster/homelab_rules.xml`. El contenedor las copia a `/var/ossec/etc/rules/` al arrancar, desde `/wazuh-config-mount`, igual que su `ossec.conf`:

   | Regla | Nivel | Cuándo |
   |---|---|---|
   | 100200 | 0 | Base: cualquier línea con `"homelab": "antivirus"` |
   | 100201 | 3 | Análisis terminado |
   | 100203 | 7 | El análisis ha fallado |
   | 100202 | 12 | **Detección**: "ClamAV: firma en archivo". Es lo que irá a Telegram en el paso 5 |
   | 100210, 100211 | 0 | Sesiones PAM abiertas y cerradas de `sudo` (ruido normal, grupo `pam,sudo`) |
   | 100212 | 0 | Firmas informativas de ruido conocido de Suricata (grupo `suricata`; los 10 SIDs del afinado del 2026-12-24) |

   Las reglas 100210/100211/100212 se añadieron el 2026-12-24 y se probaron con `wazuh-logtest`: las reglas 5501/5502 y 86601 pasan a 100210/100211/100212.

Para aplicarlo:
```bash
sudo bash /opt/homelab/stacks/avisos/actualizar.sh
```
```bash
sudo bash /opt/homelab/stacks/wazuh/instalar.sh
```
```bash
sudo bash /opt/homelab/stacks/wazuh/instalar-agente.sh
```
El primero instala el script y la rotación. El segundo recrea el manager con las reglas y comprueba con `wazuh-logtest` que la 100202 está cargada. El tercero pone el bloque en el agente y hace la prueba de punta a punta: el EICAR del antivirus (`--prueba`) llega al indexer como alerta de nivel 12.

Para probar una regla a mano, sin reiniciar nada, pega una línea en `wazuh-logtest`:
```bash
sudo docker exec -it wazuh-manager /var/ossec/bin/wazuh-logtest
```
```
{"homelab":"antivirus","evento":"deteccion","archivo":"/x","firma":"Prueba"}
```
**Resultado:** `id: '100202'`, `level: '12'` y `description: 'ClamAV: Prueba en /x'`.

En el panel: **Threat Hunting**, filtrando por `rule.groups: clamav`.

### 4.8 Mantenimiento (paso 6)

Lo hace `instalar.sh` (se puede repetir):
- **Retención de 30 días:** la política ISM `wazuh-retencion-30d` (`config/retencion-30d.json`) borra los índices de alertas, archivo, monitorización y estadísticas con más de 30 días. Los nuevos la toman solos por su `ism_template`, y a los que ya existen se les pone al instalar. Los `wazuh-states-*` (inventario y vulnerabilidades) no entran: son el estado de ahora, no un histórico. Hoy, las alertas ocupan unos 3 MB al día.
- **Resumen cada 5 minutos** (`resumen.py`, `homelab-wazuh-resumen.timer`; antes, cada 15): las alertas de 24 h por nivel, las graves, la última nota CIS y si el agente está conectado, en `/var/lib/homelab-wazuh/resultado.json`. No cuenta el agente 000, que es el propio contenedor del manager: su CIS es de otra distribución.
  - Fila **Detección (Wazuh)** en el informe de las 9:00 y en `/seguridad`.
  - Avisos: si el resumen deja de hacerse, si el indexer no responde o si el agente se desconecta. Los contenedores parados ya los avisa el avisador de siempre.
- **Versiones:** el informe dice "Wazuh 4.x.y (a mano)" cuando sale una nueva en GitHub. No entra en el actualizador automático.
- **Copias:** `/srv/wazuh` (compose, configuración, certificados y `.env`) entra en el repositorio `sistema` de restic, como todo `/srv` salvo los datos. Los índices no: se regeneran.

Ver la retención de un índice:
```bash
sudo bash -c 'grep ^WAZUH_INDEXER_PASSWORD= /srv/wazuh/.env | cut -d= -f2- | sed "s/^/user = \"admin:/; s/$/\"/" | docker exec -i wazuh-indexer curl -sk -K - "https://localhost:9200/_plugins/_ism/explain/wazuh-alerts-*?pretty"' | grep policy_id
```
**Resultado:** `wazuh-retencion-30d` en cada índice de alertas.

### 4.9 Alertas graves a Telegram (paso 5)

**En sencillo:** cuando Wazuh da una alerta de nivel 12 o más, llega al móvil por el bot de siempre en menos de 10 minutos. El token del bot no entra en Wazuh. Pedido y autorizado por el dueño el 2026-12-06.

Cómo funciona:
1. `resumen.py`, cada 5 minutos, pide al indexer las alertas de nivel 12 o más de la última hora y media que no había visto. Las recuerda por su identificador, no por la hora, porque pueden llegar desordenadas. El registro está en `/var/lib/homelab-wazuh/graves-vistas.json` (root, `600`).
2. Las nuevas forman una **tanda**, agrupada por regla, que se queda una hora en `resultado.json` (`tandas_graves`).
3. El avisador manda cada tanda una sola vez. Si Telegram falla, la reintenta en sus pasadas siguientes mientras dure la tanda.

Quedan fuera:
- el agente 000, que es el propio manager;
- las detecciones del antivirus (grupo `clamav`), porque esas ya las avisa el antivirus por su lado.

La primera pasada solo toma nota de lo que ya había, sin avisar de ello.

Así llega:
```text
Aviso
• Wazuh: 1 alerta grave, de nivel 12 o más:
• System user successfully logged to the system: nobody (desde <USUARIO_ADMIN>) (nivel 12)
Detalle en Wazuh: Threat Hunting.
```

Probarlo de verdad:
```bash
sudo runuser -u nobody -- true
```
Abre una sesión de `nobody`, que dispara la regla 40101 («System user successfully logged to the system», nivel 12).

**Resultado:** en menos de 10 minutos llega el aviso de arriba.

Para probarlo de noche sin sonido, se lanza el resumen y el avisador a mano con `AVISOS_SILENCIO=1`, que manda el mensaje con `disable_notification`:
```bash
sudo systemctl start homelab-wazuh-resumen.service
```
```bash
sudo systemd-run --wait --pipe \
  -p User=homelab-avisos -p Group=homelab-avisos \
  -p StateDirectory=homelab-avisos -p StateDirectoryMode=0700 \
  -p LoadCredential=telegram_token:/etc/homelab/avisos/telegram_token \
  -p LoadCredential=hc_ping:/etc/homelab/avisos/hc_ping_url \
  -E AVISOS_SILENCIO=1 /usr/local/lib/homelab-avisos/avisador.py
```
**Resultado:** sale sin texto y con código 0. El mensaje llega sin sonar.

Ojo: `runuser` o `su` hacia `nobody`, `daemon`, `bin` y otros usuarios clásicos de la lista `SYS_USERS` de Wazuh disparan la 40101 de verdad. Por eso el instalador del panel usa `setpriv`, que no abre sesión.

### 4.10 La tarjeta de red (offloads)

**En sencillo:** algunas tarjetas juntan varios paquetes en uno grande antes de que Suricata los vea (GRO y LRO), y eso puede confundirle. Aquí no pasa: Suricata los desactiva él solo al arrancar y los devuelve al parar. Es su opción `capture.disable-offloading`, activada por defecto, y puede hacerlo porque tiene `NET_ADMIN`. No hace falta ninguna unidad ni tocar NetworkManager.

Comprobado el 2026-12-06 con `ethtool`, que se instaló para esto, parando y arrancando Suricata:

| Momento | GRO | LRO |
|---|---|---|
| Suricata en marcha | `off` | `off [fixed]` |
| Suricata parado | `on` | `off [fixed]` |
| Suricata de nuevo en marcha | `off` | `off [fixed]` |

- LRO no existe en esta tarjeta (Realtek, driver `r8169`): sale `[fixed]`.
- SG, TSO y GSO vienen apagados de serie con este driver.
- `suricatasc -c "iface-stat eno1"` dio, a los pocos minutos, 14.912 paquetes, 0 perdidos y 0 con checksum inválido.

Mirarlo:
```bash
sudo ethtool -k eno1 | grep -E 'generic-receive|large-receive'
```
**Resultado:** `generic-receive-offload: off` y `large-receive-offload: off [fixed]`, con Suricata en marcha.

## 5. Verificación

- `PRUEBA BIEN` en el instalador: la regla 9000001 salta con tráfico real de `eno1`.
- `suricatasc -c ruleset-stats` da más de 53.000 reglas y 0 fallidas.
- La recarga en caliente funciona: tras cambiar `disable.conf`, `ruleset-reload-time` cambia y las reglas bajan, sin reiniciar el contenedor.
- El proceso corre como `homelab-suricata` (`docker top suricata`), con unos 450 MB.
- El actualizador lee la versión (8.0.8, al día) y su prueba por el socket acierta cuando debe y falla cuando debe.
- Fila **Red (Suricata)** en el informe y en `/seguridad`.
- Wazuh: los ocho `BIEN` del instalador (además de lo anterior: las reglas propias, la retención en todos los índices de alertas y el resumen), la API del manager responde 200 a `wazuh-wui` y `filebeat test output` da `talk to server... OK`.
- Agente: `agent_control -l` en el manager lo da `Active`, y las cuatro pruebas reales llegan al indexer.
- Antivirus (2026-12-06): el EICAR de `--prueba` llega como regla 100202, nivel 12, y `wazuh-logtest` da las reglas 100201 (nivel 3) y 100203 (nivel 7) con sus textos.
- Telegram (2026-12-06): con la alerta de prueba de 4.9, la pasada del resumen da `n_graves_nuevas: 1` y una tanda. El avisador la manda (`--prueba` enseña el texto, y el envío real, en silencio, sale con código 0) y en la pasada siguiente dice «nada nuevo que avisar».
- Tarjeta de red (2026-12-06): la tabla de 4.10, con 0 paquetes perdidos.
- **Memoria** al terminar: Wazuh unos 2,3 GB, el agente unos 380 MB. **Sin procesos muertos**, pero la swap pasó de 0,5 a 4,3 GB: el arranque de Wazuh coincidió con el primer análisis completo del antivirus. Hay que vigilarla los próximos días.
  - Noche del 2026-12-06: el análisis completo de las 4:30 (una hora, 14.819 archivos, sin detecciones) subió la swap de 2,0 a 5,0 GB y la dejó en 3,8 GB al acabar. La memoria disponible no bajó de 5,4 GB y ningún proceso se cerró por falta de memoria. La swap guarda páginas que no se usan: lo que importaría es quedarse sin memoria disponible.

## 6. Errores frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| Bucle de reinicios con `capng_change_id for main thread failed` | Falta `SETPCAP`: Suricata no puede quitarse los permisos al cambiar de usuario | Está en `cap_add` |
| `Variable "EXTERNAL_NET" is not defined` | Un valor suelto en `homelab.yaml`: `--include` reemplaza su bloque entero | Los valores sueltos, con `--set` |
| La prueba con `testmynids.org` no da alerta | El dominio está aparcado y ya no devuelve el texto de prueba | La regla propia 9000001 |
| Tras el instalador, `reglas.sh` da "Permission denied" | Reglas bajadas como root | El instalador devuelve las carpetas a `homelab-suricata` |
| Las pruebas del agente no llegan nada más instalarlo | Al conectarse, el agente se reinicia solo para aplicar la configuración del manager, y su primer escaneo de integridad toma de base lo que haya | El instalador espera a que termine el primer escaneo |
| El instalador da `MAL: las reglas propias cargadas` con `Procesos del manager en marcha: 0` | Se probó antes de que el manager recreado arrancara | El instalador espera ahora a que estén en marcha |
| El instalador fallaría con `MAL: admin y kibanaserver...` tras crear un usuario propio | La prueba pedía exactamente esos dos usuarios | Ahora comprueba que estén y que no haya usuarios de demostración: los propios del dueño valen |
| `pkill -f instalar-agente` corta la propia orden | `-f` también encuentra la línea de órdenes que lo lanza | Buscar el PID con `pgrep` y matar ese |
| No llega a Telegram una alerta grave que sí está en Wazuh | Es del antivirus (va por su aviso propio), es del agente 000, o la pasada que la vio falló | Mira `n_graves_nuevas` y `tandas_graves` en `/var/lib/homelab-wazuh/resultado.json` y `journalctl -u homelab-avisos` |
| Avisos de «System user successfully logged» tras una prueba | `runuser` o `su` a `nobody` u otro usuario de `SYS_USERS` | Usar `setpriv` en las pruebas |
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

Agente de Wazuh:
```bash
sudo systemctl disable --now wazuh-agent
```
```bash
sudo apt-mark unhold wazuh-agent && sudo apt purge wazuh-agent
```
```bash
sudo rm /etc/apt/sources.list.d/wazuh.list /usr/share/keyrings/wazuh.gpg
```
Solo el antivirus en Wazuh (paso 4): quita el bloque de `detecciones.json` de `agente.conf` y la línea de `homelab_rules.xml` de `compose.yaml`, y vuelve a lanzar `instalar.sh` e `instalar-agente.sh`. `antivirus.py` puede seguir escribiendo el archivo: no molesta.

El resumen de Wazuh:
```bash
sudo systemctl disable --now homelab-wazuh-resumen.timer && sudo rm /etc/systemd/system/homelab-wazuh-resumen.* && sudo rm -r /usr/local/lib/homelab-wazuh /var/lib/homelab-wazuh && sudo systemctl daemon-reload
```

Wazuh (deja sus datos en volúmenes de Docker):
```bash
sudo docker compose -f /srv/wazuh/compose.yaml down
```
Borrar los volúmenes (`down -v`) o `/srv/wazuh` es borrar datos: con confirmación del dueño.

## 8. Seguridad

- Suricata analiza tráfico hostil: ha tenido fallos. Por eso va actualizado (8.x), sin root y con lo justo, aunque con la red del servidor (la necesita para capturar).
- No ve dentro de lo cifrado (HTTPS, WireGuard): ve a quién se conecta, el nombre (SNI), DNS y el tráfico sin cifrar.
- Wazuh: contraseñas propias y fuera del repositorio, sin usuarios de demostración, nada publicado fuera de `127.0.0.1` y **sin respuesta activa** ni en el manager ni en el agente. El agente corre como root (lo necesita para vigilar el sistema); viene de un repositorio de terceros firmado, con la versión fijada.
- `eve.json` guarda IPs y nombres de dominio de la casa: se queda en el servidor, en `/srv/suricata/log` (solo su usuario), 14 días.

<!--
## 9. Para la entrevista

**En 30 segundos:** "Monté Suricata 8 en modo IDS en Docker, con la red del host para capturar la interfaz física con af-packet. Corre sin root y con lo justo. Uso las reglas de ET Open, actualizadas cada día y recargadas en caliente, y desactivo el ruido justificándolo regla a regla. La prueba es de punta a punta: una regla propia que salta con una petición real. Lo grave va a Telegram y, después, a Wazuh."

- *¿IDS o IPS?* IDS: en un servidor de casa, un falso positivo en modo IPS te corta Jellyfin o el SSH.
- *¿Por qué no ves toda la red?* El servidor no está en medio. Haría falta un switch con *port mirroring* o que el servidor fuera el router.
-->

## Fuentes

- [Suricata: descargas](https://suricata.io/download/) y [fin de vida de las ramas](https://suricata.io/our-story/eol-policy/)
- [suricata-update](https://docs.suricata.io/en/latest/rule-management/suricata-update.html)
- [Socket de control (recarga de reglas)](https://docs.suricata.io/en/latest/unix-socket.html)
- [Ajuste del rendimiento](https://docs.suricata.io/en/latest/performance/tuning-considerations.html)
- [eve.json](https://docs.suricata.io/en/latest/output/eve/eve-json-output.html)
- [Imagen jasonish/docker-suricata](https://github.com/jasonish/docker-suricata)
- [Wazuh: sintaxis de las reglas](https://documentation.wazuh.com/current/user-manual/ruleset/ruleset-xml-syntax/rules.html) y [reglas propias](https://documentation.wazuh.com/current/user-manual/ruleset/rules/custom.html)
- [Wazuh: retención de índices (ISM)](https://documentation.wazuh.com/current/user-manual/wazuh-indexer-cluster/index-lifecycle-management.html)
- [Wazuh: leer registros JSON](https://documentation.wazuh.com/current/user-manual/capabilities/log-data-collection/configuration.html)
