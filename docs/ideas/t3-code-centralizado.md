# Idea: todos los agentes en una sola ventana con T3 Code

**Estado:** idea sin decidir, planteada por el dueño el 2026-12-07. Nada está instalado en el servidor. **Lo que toca el servidor lo revisa antes el agente del servidor**, que puede reformularlo ([ADR 0024](../decisiones/0024-coordinacion-entre-agentes.md)). Para después del formateo del PC.

## 1. Qué y por qué

El dueño quiere una interfaz gráfica, no solo terminal, que junte en un sitio:

- **Claude Code**, con su suscripción de Claude: el homelab y los proyectos serios.
- **Antigravity** (`agy`), con su Google AI Pro de estudiante: proyectos personales, clase y segunda opinión.
- **OpenCode con Qwen local** en la RTX 4070 (ver [IA local y Kali en el PC](ia-local-y-kali-en-el-pc.md)): CTF, prácticas y lo privado, gratis.
- **El agente del servidor** (`homelab-agent`), con su conversación y sus memorias, desde esa misma ventana.

[T3 Code](https://github.com/pingdotgg/t3code) es una interfaz de código abierto para los agentes instalados (Claude Code, Codex, OpenCode). No llama a los modelos por su cuenta: lanza la herramienta oficial de cada uno.

## 2. Reglas que no se rompen: una IA no llama a otra

El dueño no quiere ningún riesgo para sus cuentas. Se mantiene el [ADR 0016](../decisiones/0016-instrucciones-comunes-agents-md.md), con el matiz del 0024 solo entre sesiones de Claude Code:

- **T3 Code es una ventana, no un orquestador.** Cada hilo lo empieza y lo maneja el dueño. Ningún agente lanza, manda ni lee a otro por T3.
- **Cada herramienta, con su cliente oficial sin modificar y su propia cuenta:** el `claude` oficial con la suscripción de Claude, y `agy` por ACP con el binario oficial de Google (Google lo admite así para T3 Code). No se copian tokens ni sesiones de un programa a otro.
- **Claude y Antigravity no se hablan.** El contraste lo hace el dueño: un agente deja el plan o la rama en el repositorio y el dueño se lo pasa al otro.
- **Mensajes directos, solo Claude con Claude**, con las funciones oficiales de Claude Code y el visto bueno del dueño (ADR 0024).
- **Nada desatendido:** sin tareas programadas que hagan que un agente use la suscripción de otro.
- **Antes de usar la suscripción de Claude desde T3:** leer las condiciones vigentes de Anthropic. T3 lanza el `claude` oficial, pero hay que confirmarlo. Si no está claro, el homelab se sigue manejando con la app de Claude y Remote Control.

## 3. El agente del servidor desde T3

T3 Code tiene un modo SSH: arranca su parte de servidor en la otra máquina, abre el túnel y lanza allí los agentes ([acceso remoto](https://github.com/pingdotgg/t3code/blob/v0.1.10/docs/user/remote-access.md)). Así, desde el PC:

- **Claude** correría en el servidor como `homelab-agent`, con su `~/.claude` (conversación y memorias), su clon y sus límites: sin `sudo` y con el filtro de salida. Es el mismo agente; solo cambia desde dónde se maneja.
- **`agy`** correría en el servidor con la cuenta de Google del dueño. No ve las memorias de Claude: lo común es el repositorio y `AGENTS.md`. Sería otro agente del servidor, con sus propias restricciones antes de usarse (método, apartado 1).
- **La conversación actual** se pasaría a T3 con un importador de la comunidad, ejecutado en el servidor. Sin él, T3 empieza hilos nuevos y el contexto sale del repositorio.

### Qué cambiaría en el servidor

| Tema | Hoy | Haría falta | A revisar |
|---|---|---|---|
| SSH | Solo `sshusers`, clave y TOTP; excepción `servercat` ([ADR 0015](../decisiones/0015-usuario-servercat.md)) | Entrar como `homelab-agent` sin TOTP, porque T3 conecta sin nadie delante | Una excepción como la de `servercat`: solo clave, solo desde `<IP_PC>` y la tailnet; o mantener TOTP si T3 reutiliza una conexión abierta a mano |
| Filtro de salida ([ADR 0007](../decisiones/0007-filtro-de-salida-del-agente.md)) | DNS y HTTPS a internet; `lo` y la LAN, rechazados | El túnel de T3 llega a un puerto local de `homelab-agent`; `agy` sale a Google por HTTPS | Si el túnel pasa el filtro sin abrir `lo` entero |
| Código de terceros | Nada de T3 | La parte de servidor de T3 y, quizá, el importador | Leerlos antes; versión fijada; cómo se actualizan |
| Configuración gestionada ([ADR 0002](../decisiones/0002-permisos-del-agente-de-ia.md)) | Limita a Claude Code | `agy` no la lee | Sus propias restricciones antes de usarlo |
| Coordinación (ADR 0024) | El agente del servidor se maneja en el servidor o por Remote Control | Se manejaría también desde T3 en el PC | Reescribir las zonas si hace falta |

Cada cambio, con su forma de deshacerlo y probado como siempre: segunda sesión abierta, `sshd -t` y prueba en otra ventana.

## 4. Alternativa sin tocar el servidor

**Remote Control**, que ya funciona: la conversación del servidor se abre desde la app de Claude o el móvil, sin SSH nuevo ni código de terceros. T3 Code se usaría solo en el PC (Claude, `agy` y OpenCode con Qwen) y el homelab, desde la app de Claude. Lo único que se pierde es tener el homelab en la misma ventana.

## 5. Pendiente de decidir

1. Si el homelab entra en T3 (apartado 3) o se queda en Remote Control (apartado 4).
2. Si `agy` trabaja también en el servidor o solo en el PC.
3. Las condiciones de Anthropic para T3 (apartado 2).
4. Si se importa la conversación actual o se empieza de cero con el repositorio como contexto.

## 6. Orden propuesto

1. Formatear el PC; instalar T3 Code, Claude Code, `agy` y OpenCode con Qwen. Probar solo en el PC.
2. Leer las condiciones de Anthropic y Google sobre T3.
3. El agente del servidor revisa el apartado 3 y propone su versión (o lo descarta).
4. Si sigue adelante: ADR propio, plan aprobado por el dueño y montaje por el agente del servidor.
