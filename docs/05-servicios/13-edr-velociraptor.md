# Fase 5, paso 13: EDR con Velociraptor (plan, sin instalar)

> **Estado (2026-12-07):** solo el plan. El dueño lo decide. Nada instalado ni abierto.
>
> **Versión a usar:** Velociraptor 0.77.4 (23-11-2026). La documentación pide la 0.77.3 o posterior por fallos de seguridad. Se vuelve a comprobar el día de instalarlo.

## 1. Qué haría y por qué

**En sencillo:** un EDR vigila **dentro de cada ordenador** qué programas arrancan, qué tocan y a qué se conectan. Permite buscar en todos a la vez y, si algo pinta mal, **aislar un equipo de la red** con un clic.

- **Velociraptor** es de código abierto y lo usan equipos profesionales de respuesta a incidentes.
- La central va en el servidor. En cada ordenador vigilado va un agente: el PC y el propio servidor.
- **Todo queda en casa**, a diferencia de LimaCharlie, que es gratis pero en su nube.

**Qué no hace:**
- No bloquea antes, como un antivirus: detecta, investiga y responde.
- No cubre el iPhone, el iPad ni los aparatos sin agente. Esos los cubren AdGuard y Suricata.

## 2. Alternativas valoradas (2026-12-07)

| | Por qué no, o no ahora |
|---|---|
| LimaCharlie Community Edition | EDR completo y gratis hasta 2 equipos, pero todo lo que hace el PC iría a su nube |
| Fibratus | Solo en el PC, sin central. Se puede sumar más adelante y enviar sus alertas a Wazuh |
| Elastic Defend | Necesita su propia base de datos, además de la de Wazuh; no hay RAM para las dos |
| OpenEDR | Casi parado: un solo cambio en dos años |
| Agente de Wazuh + Sysmon en el PC | Compatible con esto. Es detección por reglas sobre los registros, no investigación ni aislamiento |

## 3. Cómo quedaría

| Pieza | Dónde | Detalle |
|---|---|---|
| Servidor | Paquete `.deb` que genera el propio Velociraptor, como servicio de systemd con su usuario | Datos en `/srv/velociraptor` |
| Puerto de los agentes | **8500/TCP**, solo casa y tailnet (UFW) y `tcp:8500` en la política de Tailscale | El 8000 por defecto ya lo usa Vaultwarden |
| Panel | Solo en `127.0.0.1:8889`, publicado a la tailnet con Tailscale Serve en el **8889** | Certificado válido, como Vaultwarden. Su propio usuario y contraseña |
| Agente del PC | Un `.msi` que genera el servidor, con la configuración dentro | Se quita en **Aplicaciones instaladas** |
| Agente del servidor | `.deb` de cliente | |
| Vigilancia continua | Procesos nuevos, DNS, servicios y tareas programadas nuevas, reglas Sigma | Se elige al instalar, con lo que ofrezca esa versión |

**Recursos:** según su documentación, menos de 400 MB de RAM incluso con miles de equipos. Hoy hay unos 8,4 GB disponibles y 266 GB libres en el nvme.

## 4. Pasos, cuando el dueño diga que sí

1. Leer la documentación vigente: despliegue, `.deb`, `.msi` y monitorización.
2. Generar la configuración y el paquete del servidor, e instalarlo.
3. **Firewall (con confirmación):** UFW para el 8500 desde casa y la tailnet, y `tcp:8500` y `tcp:8889` en la política de Tailscale (el dueño).
4. Tailscale Serve: el 8889 hacia el panel. Cuenta del dueño en el panel.
5. `.msi` del PC. El dueño lo instala como administrador.
6. Activar la vigilancia continua y probar con una acción inofensiva conocida.
7. Probar el aislamiento con el PC y quitarlo. Se deja para el final, con el dueño delante.
8. Copias: la configuración entra en la copia nocturna. Los datos, si crecen, se excluyen.

**Cuándo:** la parte del servidor necesita `sudo`. Hasta el 2026-12-08 a las 22:50 la puede hacer el agente. Después, el dueño con los comandos de la guía. El agente del PC se reinstala tras el formateo en un par de minutos.

## 5. Cómo se quitaría

- **PC:** desinstalar "Velociraptor" en **Aplicaciones instaladas**.
- **Servidor:**
  - quitar el paquete (`dpkg -r`) y `/srv/velociraptor`;
  - borrar las reglas de UFW del 8500;
  - `tailscale serve --https=8889 off`.

## Fuentes

- [Velociraptor](https://docs.velociraptor.app): [versiones](https://github.com/Velocidex/velociraptor/releases), [monitorización](https://docs.velociraptor.app/docs/clients/monitoring/), [aislamiento](https://docs.velociraptor.app/docs/clients/quarantine/), [recursos](https://docs.velociraptor.app/docs/deployment/resources/). Leídas el 2026-12-07.
- [LimaCharlie, precios](https://limacharlie.io/pricing); [Fibratus](https://github.com/rabbitstack/fibratus); [OpenEDR](https://github.com/ComodoSecurity/openedr); [Elastic, suscripciones](https://www.elastic.co/subscriptions). Leídas el 2026-12-07.
