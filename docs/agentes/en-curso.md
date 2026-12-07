# Trabajo en curso de los agentes

Tablón para que dos agentes no toquen lo mismo a la vez ([ADR 0024](../decisiones/0024-coordinacion-entre-agentes.md)). Cada agente lo lee **antes de empezar** y apunta aquí su trabajo en el primer commit de su rama. Al terminar (rama fusionada o descartada), borra su fila en el último commit.

Si una fila toca los archivos o la zona que vas a cambiar, **no empieces**: díselo al dueño. Una fila con más de 7 días sin cambios se le pregunta al dueño antes de ignorarla.

| Agente y dónde | Rama | Qué | Archivos o zona | Desde |
|---|---|---|---|---|
| Claude Code en el PC (Windows) | `docs/ideas-ia-local-y-kali` | Ideas de IA local y Kali en el PC y de T3 Code centralizado, esta coordinación y la reinstalación del PC | `docs/ideas/`, `docs/agentes/`, `AGENTS.md`, ADR 0024, `PROGRESO.md` (Mantenimiento y 5.3) | 2026-12-05 |

## Zonas

| Zona | Agente que la lleva | Lo revisa |
|---|---|---|
| Servidor: fases, `stacks/`, `scripts/` | El del servidor (`homelab-agent`) | El del PC, si el dueño lo pide |
| PC: IA local, Kali, Windows (`docs/ideas/ia-local-y-kali-en-el-pc.md`) | El del PC | El del servidor, si el dueño lo pide |
| Lo que cruza las dos (Fase 7, almacén de modelos, red entre equipos) | Quien lo plantee, como plan | **Siempre** el otro, antes de aprobarlo |
