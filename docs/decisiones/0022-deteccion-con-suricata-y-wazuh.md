# ADR 0022: detección con Suricata 8 y Wazuh de un solo nodo, solo detectar y sin nada expuesto

- **Estado:** aceptada (2026-12-05). Pasos 1 a 4 hechos, el panel en la red (paso 5) y la retención y el resumen del paso 6 también. Telegram (paso 5), hecho el 2026-12-06 con permiso del dueño. Afinado de ruido aplicado el 2026-12-24 (10 SIDs en Suricata y reglas Wazuh 100210/100211/100212); queda la revisión al mes.
- **Decide:** el dueño, con todas las recomendaciones del plan. Pidió adelantar Wazuh sin esperar a la semana de afinado de Suricata.

## Contexto

El dueño quiere aprender lo que se usa en un SOC y, de paso, proteger el servidor: un panel con las alertas de red, las detecciones del antivirus, los cambios de archivos, las vulnerabilidades y las comprobaciones CIS. El servidor es un portátil con 15 GB de RAM, que también mueve Immich y Jellyfin. No es la puerta de enlace de la casa: solo ve su propio tráfico y las consultas DNS que recibe AdGuard.

## Opciones

| Pieza | Elegida | Alternativas | Por qué |
|---|---|---|---|
| IDS | Suricata 8.0.8 en Docker (`jasonish/suricata`) | Suricata 7.0 de Debian | La rama 7.0 está en fin de vida desde julio de 2026. La imagen es de un desarrollador del proyecto, fijada por digest y en el actualizador |
| Panel | Wazuh 4.14 de un solo nodo, con la memoria limitada | EveBox (solo Suricata, unos 200 MB) | Es lo que el dueño quería aprender. EveBox queda como salida si la RAM no da |
| Agente | `wazuh-agent` del repositorio firmado de Wazuh, misma versión, retenido y con el repositorio desactivado | Sin agente (solo Suricata) | Sin agente no hay FIM, CIS, vulnerabilidades ni journal |
| ClamAV en Wazuh | Una línea JSON por evento y reglas propias | El syslog de `clamd` (lo que documenta Wazuh) | `clamd` gastaría más de 1 GB de RAM todo el día para un análisis al día |
| Retención | 30 días (ISM) | 90 días (el ejemplo de la documentación) | Un solo agente; basta para mirar atrás un mes y cuida el disco |
| Respuesta | Solo detectar | IPS o respuesta activa de Wazuh | Un bloqueo mal afinado puede dejar al dueño fuera de casa |

## Decisión

- **Suricata en modo IDS** sobre `eno1`, sin root, con las capacidades justas y sin publicar nada. ET Open a diario, recarga en caliente y `disable.conf` con cada regla quitada justificada.
- **Wazuh, nada hacia internet.** El indexer (9200) y la API (55000) no se publican. Contraseñas propias generadas al instalar, fuera del repositorio, sin usuarios de demostración. El panel, en el 8443 solo para la LAN y la tailnet (`DOCKER-USER`), abierto el 2026-12-06 con el dueño.
- **Respuesta activa desactivada** en el manager y en el agente, comprobado por los instaladores.
- **Reglas propias** en `homelab_rules.xml` (del 100200 en adelante), montadas por `/wazuh-config-mount`: viven en el repositorio, no dentro del contenedor.
- **A Telegram solo lo grave:** las graves de Suricata y, desde el 2026-12-06, el nivel 12 o más de Wazuh, por el avisador de siempre y sin meter el token del bot en Wazuh. Un resumen cada 5 minutos alimenta el aviso, el informe, `/seguridad` y el panel.
- **Sin unidad para los *offloads*:** Suricata desactiva GRO y LRO él solo al arrancar (`capture.disable-offloading`) y los devuelve al parar. Comprobado con `ethtool` (guía, 4.10).
- **Wazuh se actualiza a mano:** el manager, el indexer, el dashboard y el agente van a la par. El informe avisa cuando sale una versión nueva.
- **AIDE sigue un mes en paralelo** con el FIM de Wazuh; sin Falco. (AIDE sigue activo; su alerta benigna del 2026-12-24 por la actualización de `sudo` y el login TOTP del dueño quedó resuelta con `criticos: []`.)

## Consecuencias

- Un panel con todo lo de seguridad del servidor, y pruebas de punta a punta en los instaladores: SSH falso, la regla 9000001, un archivo en `/etc` y EICAR.
- **Unos 2,5 GB de RAM más** (Wazuh) y unos 400 MB de Suricata. La swap subió al coincidir con el antivirus: se vigila.
- Suricata no ve el resto de la casa. Para eso haría falta poner el servidor en medio de la red o un switch con *port mirroring*: es otra decisión, pendiente con el dueño.
- Más piezas que mantener, con un repositorio de terceros (el del agente). Revisión al mes: AIDE o FIM, el ruido, la RAM real y si Falco aporta algo.
- Revertirlo está en la guía: [detección, 7](../05-servicios/09-deteccion.md#7-cómo-revertirlo).
