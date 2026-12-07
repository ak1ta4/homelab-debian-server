# ADR 0026: el servidor como nodo de salida de Tailscale, dispositivo a dispositivo

- **Estado:** aceptada, en prueba (2026-12-07)
- **Decide:** el dueño ("dale"), después de ver la latencia y la velocidad esperadas

## Contexto

El dueño esperaba que el servidor hiciera de firewall de toda la casa. Hoy protege su propio tráfico (UFW, Suricata, Fail2ban y Wazuh) y filtra el DNS de la casa (AdGuard). Del resto de equipos solo ve el DNS, porque el tráfico va directo al router. No quiere comprar nada (2026-12-07). Hacer del servidor la puerta de enlace de toda la casa la dejaría sin internet cada vez que el servidor se apagara o se reiniciara.

## Decisión

- **Nodo de salida de Tailscale:** cada dispositivo elige en su app si su tráfico de internet pasa por el servidor. Al resto de la casa no le cambia nada.
- **NAT propio y estrecho:** la regla solo cubre lo que sale de la tailnet hacia el router por `eno1`. El NAT de Tailscale sigue apagado (`--snat-subnet-routes=false`, [ADR 0010](0010-dns-de-casa-con-adguard.md)), para que AdGuard y los contenedores sigan viendo la IP de cada dispositivo.
- **Solo IPv4:** el servidor no tiene IPv6 público en casa, y activar el reenvío IPv6 cambiaría cómo el núcleo trata los anuncios del router.
- **El DNS sigue en AdGuard:** el dueño activa **Use with exit node** en su nameserver. Sin eso, esos dispositivos usarían el DNS de Movistar, que es el que usa el propio servidor.
- **El firewall no cambia:** reenviar sigue cortado por defecto, y solo pasa lo que entra por `tailscale0`.

## Alternativas descartadas

- **El servidor como puerta de enlace de toda la casa:** un punto único de fallo para internet, con el reinicio diario de actualizaciones y una sola tarjeta de 1 Gb.
- **Router propio (OPNsense) o switch con port mirroring:** el dueño no comprará nada.
- **Puerta de enlace puesta a mano en cada dispositivo:** solo sirve en casa, y hay que deshacerla a mano si el servidor cae. Queda para equipos sin Tailscale, como una tele.

## Consecuencias

- **A favor:**
  - Suricata ve todo el tráfico de los dispositivos que lo usen, también fuera de casa.
  - Se activa y se quita en cada dispositivo con un toque, y en el servidor con un script probado en los dos sentidos.
- **En contra:**
  - **Si el servidor cae, esos dispositivos se quedan sin internet** hasta que se quita el nodo de salida en la app.
  - Algo más de latencia (1-3 ms en casa; lo que tarde el móvil en llegar a casa, fuera) y algo menos de velocidad. Se mide con un speedtest antes de dejarlo.
  - Tailscale muestra dos avisos esperados: NAT de subredes apagado y reenvío IPv6 apagado.
  - El contenido de las webs con HTTPS sigue cifrado: Suricata ve destinos, DNS y certificados, no páginas.
- **Siguiente paso, si se queda:** que Suricata escuche también `tailscale0`, para saber de qué dispositivo es cada alerta. En `eno1` ese tráfico sale con la IP del servidor.
- Guía: [acceso remoto, 4.7](../03-acceso-remoto.md#47-nodo-de-salida-el-tráfico-de-un-dispositivo-por-el-servidor).
