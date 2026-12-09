# ADR 0029: RTX 3050 solo para cómputo en contenedores mediante CDI

- **Estado:** aceptada (2026-12-09).
- **Decide:** el dueño.

## Contexto

El servidor tiene dos GPU: una AMD integrada (que lleva la pantalla del portátil, Sunshine/Moonlight y la transcodificación VA-API de Jellyfin e Immich) y una **NVIDIA GeForce RTX 3050 Laptop (4 GB)** que permanece en reposo (`suspended`) salvo cuando se necesita cómputo. Para la Fase 7 (IA local en contenedores) hace falta exponer la RTX 3050 a contenedores concretos sin tocar los drivers gráficos (`550.163.01`), sin modificar `/etc/docker/daemon.json` ni reiniciar Docker, y sin alterar Sunshine ni la pantalla del portátil.

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| **A.** `nvidia-container-toolkit` completo modificando `daemon.json` (`nvidia` runtime) | Método clásico muy documentado | Modifica `/etc/docker/daemon.json`, instala más paquetes y obliga a reiniciar Docker |
| **B. `nvidia-container-toolkit-base` con CDI (elegida)** | Un solo paquete sin dependencias, Docker 29 soporta CDI de serie (`--device nvidia.com/gpu=all`), no toca `daemon.json` ni el driver ni reinicia Docker | Requiere generar `/var/run/cdi/nvidia.yaml` (lo hace `nvidia-cdi-refresh.service` automáticamente) |
| **C.** Ejecutar la IA local directamente en el host sin contenedor | Sin capas extra | Pierde el aislamiento de red, capacidades y sistema de archivos del contenedor |

## Decisión

**Opción B:** instalar únicamente `nvidia-container-toolkit-base` (`1.20.2-1`) desde el repositorio oficial de NVIDIA fijado a ese único paquete (con verificación de huella GPG y simulación previa), dejando `nvidia-cdi-refresh.service` activo y usando `--device nvidia.com/gpu=all` en los contenedores de cómputo.

## Consecuencias

- La RTX 3050 queda disponible para contenedores de cómputo sin capacidades, sin red y en modo solo lectura (comprobado el 2026-12-09 con `debian:trixie-slim` y `nvidia-smi -L`).
- El driver gráfico (`550.163.01`), `/etc/docker/daemon.json`, Sunshine y la pantalla del portátil permanecen intactos.
- Cuando ningún contenedor usa la RTX 3050, esta vuelve a estado `suspended`.
- Se revierte con [`stacks/gpu/nvidia-cdi-revertir.sh`](../../stacks/gpu/nvidia-cdi-revertir.sh).
