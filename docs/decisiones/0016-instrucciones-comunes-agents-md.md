# ADR 0016: instrucciones comunes para varios agentes en `AGENTS.md`

- **Estado:** aceptada (2026-11-29).
- **Decide:** el dueño.

## Contexto

El dueño quiere trabajar con varias IAs desde la terminal: Claude Code y, con su plan de estudiante, Antigravity con Gemini y Claude. La idea es contrastar entre ellas, de modo que una revise lo que propone la otra. Hasta ahora las reglas estaban en `CLAUDE.md`, que solo lee Claude Code, y parte del método solo estaba en la memoria privada de Claude.

Según la documentación oficial vigente:
- **Claude Code** lee `CLAUDE.md`. `AGENTS.md` solo lo lee si no hay `CLAUDE.md`, y recomienda un `CLAUDE.md` que lo importe con `@AGENTS.md`.
- **Antigravity**, también su versión de terminal (`agy`), lee `AGENTS.md`, `GEMINI.md` y `.agents/rules/`. Límite: 24 000 bytes por archivo.
- **Gemini CLI:** su página de configuración no cargaba. Se comprobará al instalarlo.

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| Un archivo por herramienta (`CLAUDE.md`, `GEMINI.md`…) | Cada una con lo suyo | Copias que acaban diciendo cosas distintas |
| **`AGENTS.md` como fuente única y `CLAUDE.md` que lo importa** | Una sola fuente; es el estándar común | Lo propio de cada herramienta va aparte |
| Enlaces simbólicos | Un solo archivo | Git y algunas herramientas los tratan mal |

## Decisión

- **`AGENTS.md`** con las reglas obligatorias, corto. **`CLAUDE.md`** solo con `@AGENTS.md` y lo propio de Claude Code.
- **[`docs/agentes/metodo.md`](../agentes/metodo.md)** con el método y su porqué, para que otro agente trabaje igual.
- Los valores reales de la casa, en un archivo privado del agente, fuera del repositorio.
- Cada agente firma sus commits con su nombre y modelo.
- Hasta la Fase 7, cualquier agente trabaja como `homelab-agent`, cada uno en su propio clon.

## Consecuencias

- Una regla nueva se escribe en `AGENTS.md` y la leen todos.
- **Antes de usar otro agente**, hay que darle restricciones equivalentes a la configuración gestionada de Claude Code ([ADR 0002](0002-permisos-del-agente-de-ia.md)): sin modo automático, sin aprobar órdenes solo y sin conectores. El filtro de salida y la falta de `sudo` ya le afectan, porque dependen del usuario y no de la herramienta.
- La memoria de cada herramienta no la ve ninguna otra: lo que importe va al repositorio.
- **Las IAs no se llaman entre sí.** Las condiciones de Anthropic y de Antigravity limitan el uso de las suscripciones desde otros programas y de forma automática. El contraste lo hace el dueño, pasando el plan o el parche del repositorio a la otra IA ([método, apartado 9](../agentes/metodo.md#9-varios-agentes-a-la-vez)).
- Usuarios separados por agente y la orquestación: en la Fase 7. La aprobación externa por TOTP con ayudante root quedó descartada el 2026-12-24; el homelab va con bots de Orca.

## Actualización (2026-12-07): Antigravity CLI

- `agy` **no tiene configuración gestionada** por root: sus permisos están en un archivo del usuario y tiene modos que lo aprueban todo. "Restricciones equivalentes" no se puede cumplir del todo con su configuración.
- Lo que se hace:
  - **la frontera es el usuario de Linux**, con el filtro de salida ([ADR 0007](0007-filtro-de-salida-del-agente.md)); desde el 2026-12-09 y actualizado el 2026-12-21, `homelab-agent` conserva un `sudo` temporal y `orca` tiene `sudo` completo ([ADR 0030](0030-sudo-para-orca-y-homelab-agent.md), que sustituye a la [ADR 0028](0028-sudo-para-antigravity.md)): lo que se ejecuta con `sudo` queda fuera de esa frontera;
  - el dueño aprueba cada orden (`request-review`);
  - las reglas `deny` de `agy` son una segunda capa;
  - la excepción de `sudo` para Antigravity de la ADR 0028 quedó sustituida por la [ADR 0030](0030-sudo-para-orca-y-homelab-agent.md) (2026-12-21).
- Guía: [`agentes/antigravity.md`](../agentes/antigravity.md).

