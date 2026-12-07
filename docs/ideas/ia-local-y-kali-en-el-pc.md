# Idea: IA local y Kali en el PC

**Estado:** idea sin decidir, planteada por el dueño el 2026-12-05. Nada de esto está instalado ni probado. Antes de hacer cada parte: su plan aprobado y, si hay alternativas, su ADR.

## 1. Qué y por qué

El dueño quiere practicar ciberseguridad (CTF y laboratorios propios) con un copiloto de IA que funcione en casa, sin pagar una API y sin depender de una suscripción. Las piezas:

1. **IA local en el PC**, en la RTX 4070, usable desde Windows y desde Kali.
2. **Kali en el PC**, nativo con dual boot y también desde Windows sin reiniciar, con los dos "idénticos".
3. **Almacén de modelos** en casa, para tener varios modelos y ajustes finos sin llenar el disco del PC.
4. **Harness de agentes** en Kali para los laboratorios.
5. Relación con lo que ya está planeado: la Fase 7 (IA) y la 5.5 (Obsidian).

## 2. Equipos

| Equipo | Hardware | Papel en esta idea |
|---|---|---|
| PC | RTX 4070 (12 GB), 32 GB de RAM, Ryzen 9 5900X (sin gráfica integrada) | Sirve el modelo. Windows 11 y Kali en un SSD aparte |
| PC secundario | GTX 1050 Ti (4 GB), 8 GB de RAM, Ryzen 7 1800X | Opcional: Kali siempre encendido o almacén de modelos |
| Servidor | El portátil del homelab | Candidato a almacén de modelos (disco de datos y Samba ya montados) |

## 3. IA local en el PC

### Modelo

- **Principal: `Qwen/Qwen4-35B-A3B`** (oficial, Apache 2.0). Es un MoE: 35B en total y unos 3B activos por token, por eso va rápido en una GPU doméstica.
  - GGUF de repositorios conocidos (`unsloth`, `ggml-org` o `lmstudio-community`), en **Q4** (`Q4_K_M` o `UD-Q4_K_XL`). Unos 20-22 GB: confirmar el tamaño en el repositorio.
  - Nada de Q6 ni Q8: no caben entre la VRAM y la RAM con margen.
- **Alternativa para ciberseguridad: Inkling-2-Mini-Cyber** (`sergiogmn/Inkling-2-Mini-Cyber-GGUF`). Ajuste fino de `thinkingmachines/Inkling-2-Mini`, MoE de 26B con unos 3,4B activos.
  - Contras: lo sube una cuenta personal, está *abliterated* (sin negativas), programa peor que el original según su propia ficha (HumanEval+ de 93 % a 83 %) y necesita un llama.cpp muy reciente.
  - No instalar el fork con "ablation hooks" que enlaza su ficha: no hace falta.
- Datos de Hugging Face leídos el 2026-12-05. Se revisan antes de descargar, porque cambian.
- Solo archivos **GGUF**: nada de `.bin`, `.pkl` ni modelos que pidan `trust_remote_code`.

### Configuración de partida

`llama-server` (llama.cpp) con la capa común en la GPU y parte de los expertos en la RAM:

```
llama-server -m <modelo>.gguf -ngl 99 --n-cpu-moe 24 \
  -c 32768 -fa on -ctk q8_0 -ctv q8_0 -t 12 --jinja \
  --temp 1.0 --top-p 0.95 --top-k 20
```

- `--n-cpu-moe`: capas cuyos expertos van a la RAM. Se baja hasta que `nvidia-smi` marque unos 11,5 GB.
- `--jinja`: imprescindible para que funcione la llamada a herramientas.
- `-t 12`: los 12 núcleos físicos del 5900X.
- Velocidad esperada: 25-50 tok/s (estimación). Se mide con `llama-bench`, no se supone.
- Escucha solo en `127.0.0.1`, salvo que se decida servirlo a la LAN (sección 7).

### En Windows: "modo IA"

Windows en uso normal ocupa unos 15 GB de RAM (sin medir cuánto es "En uso" y cuánto caché). Dos opciones, sin decidir:

- **Scripts ON/OFF:** cierran los programas que sobran, paran servicios prescindibles (indexado, SysMain), ponen el plan de alto rendimiento y arrancan `llama-server`. El OFF lo deshace.
- **Un usuario de Windows solo para la IA**, sin nada en el inicio: se cierra la sesión del usuario normal y se entra en ese.

En los dos casos, en el panel de NVIDIA: **CUDA - Sysmem Fallback Policy** en **Prefer No Sysmem Fallback**. Sin eso, al llenarse la VRAM el modelo pasa a la RAM sin avisar y se vuelve muy lento.

### En Kali: rendimiento máximo

- Sin escritorio cuando se quiera exprimir (`systemctl isolate multi-user.target`): libera los 300-600 MB de VRAM de GNOME.
- CPU en modo `performance`, modo persistente de la GPU (`nvidia-smi -pm 1`) y `--no-mmap --mlock` si el modelo se lee de NTFS.
- `llama.service` de systemd que no arranca solo: se enciende y apaga a mano.
- Diferencia esperada con Windows: un 10-25 % más (estimación, sobre todo por la VRAM del escritorio).

## 4. Kali en el PC: nativo y desde Windows

El dueño **no quiere máquinas virtuales**. Un PC solo ejecuta un sistema nativo a la vez, así que se plantean dos Kali que comparten lo importante:

```
SSD de Kali
├─ /      -> Kali nativo (dual boot)
└─ /home  -> compartido <- Kali nativo
                        <- Kali en WSL2 (wsl --mount desde Windows)
```

- **Kali nativo** en un SSD aparte, con GNOME y su propia partición EFI (GRUB en el disco de Kali, no en el de Windows).
- **Kali en WSL2** para usarlo desde Windows sin reiniciar. Monta la partición del Kali nativo con `wsl --mount` y usa el mismo `/home`.
- **Mismo usuario y mismo UID (1000)** en los dos.
- **Programas de sistema** con un `setup.sh` común, más una parte de cada uno:
  - nativo: driver de NVIDIA, GNOME y llama.cpp con CUDA;
  - WSL: `kali-win-kex`; **sin** `nvidia-driver` (WSL usa el driver de Windows).
- **Imágenes de Docker:** no se comparten (`/var/lib/docker`); se vuelven a descargar.
- **Actualizar los dos a la par** (`apt full-upgrade`): Kali es *rolling* y lo de `/home` depende de las librerías del sistema.
- **Configuración de WSL:** `systemd=true` en `/etc/wsl.conf`; en `.wslconfig`, `memory=8GB` y `networkingMode=mirrored`.
- **Botones para cambiar de sistema:**
  - de Windows a Kali: `bcdedit /set {fwbootmgr} bootsequence` (solo para el siguiente arranque);
  - de Kali a Windows: `efibootmgr --bootnext`.

Lo que solo funciona bien en el nativo: wifi en modo monitor, Bluetooth, hardware USB especial y el rendimiento máximo de la IA. Para CTF, DockerLabs y HTB/THM, los dos sirven igual.

### Reglas para no romperlo

1. **Desmontar con `wsl --unmount` antes de reiniciar en el Kali nativo.** Montado en los dos a la vez, se corrompe. El botón de reinicio lo hace primero.
2. **Inicio rápido de Windows desactivado** (`powercfg /h off`): si no, las particiones quedan bloqueadas para Linux.
3. **Antes de instalar:** apuntar la clave de recuperación de BitLocker si el disco de Windows la tiene. Cambiar el arranque puede pedirla.
4. **Driver de NVIDIA en Kali:** con Secure Boot, registrar la clave MOK al reiniciar.

### Alternativas descartadas por el dueño

- **Arrancar el Kali del disco en una VM** desde Windows: posible con el disco entero en VMware o Hyper-V, pero el dueño no quiere VM.
- **Todo en WSL2, sin dual boot:** sin el rendimiento del nativo.

## 5. Almacén de modelos y ajustes finos

- Los modelos se guardan en casa y **se copian** al PC para usarlos. No se cargan por la red: leerlos por Samba al cargar es mucho más lento. Por gigabit, unos 21 GB tardan 3-4 minutos.
- **Dónde, sin decidir:**
  - en el **servidor**, en el disco de datos y con Samba (ya montados): recomendado, sin equipos nuevos;
  - en el **PC secundario**, si se quiere separar del servidor.
- **Ajustes finos como adaptadores LoRA:** pesan MB, no GB. Un modelo base y muchos adaptadores, aplicados con `llama-server --lora`. El adaptador debe ser del mismo modelo base.
- Entrenar: QLoRA en modelos densos de 7-14B cabe en la 4070. El Qwen4-35B-A3B entero, probablemente no.
- Orden: una carpeta por modelo con un `README.md` (origen, licencia y configuración que funciona) y el SHA256 de cada archivo.
- En el PC, el modelo en una partición NTFS que lean Windows y Kali (`ntfs3` por `fstab`, con `nofail`), o una copia en ext4 en Kali.

## 6. Harness de agentes para los laboratorios

- **Empezar:** OpenCode, apuntando al `llama-server` local, con `mcp-kali-server` (paquete de Kali) para las herramientas.
- **Harness ligero** (2026-12-07): con el modelo en local, cada vuelta relee el prompt de sistema y las herramientas, y con parte del modelo en la CPU eso es lo que más tarda. Por eso, OpenCode (prompt medio, admite MCP) o Pi (el mínimo, solo terminal). Hermes Agent (Nous Research) se probó y queda descartado por ahora: memoria, skills y mensajería pesan demasiado para Qwen, y sin pagar API su ventaja se nota poco.
- **Interfaz:** OpenCode desde T3 Code, junto a Claude Code y Antigravity, en una sola ventana ([idea](t3-code-centralizado.md)).
- **Después, si se quieren varios agentes:** CAI (Alias Robotics), con agentes especializados y modo con confirmación humana.
- **Para aprender a construirlo:** LangGraph.
- Con un solo modelo a 25-50 tok/s, los "varios agentes" son el mismo modelo con distintos prompts, por turnos.
- El contexto se llena rápido con salidas como `nmap -A`: las herramientas devuelven resúmenes y guardan la salida completa en archivos.

### Seguridad del laboratorio

- **Lista de objetivos permitidos:** solo la red del laboratorio (por ejemplo, la red de Docker de DockerLabs). Nada de la red de casa.
- **Aprobación humana** de cada comando que no sea de solo lectura, al menos al principio.
- Las máquinas vulnerables, en una red aislada; sus puertos **nunca** publicados a la LAN.
- **HTB/THM:** solo la red del laboratorio en la lista. Antes de usar IA, leer sus normas: en máquinas activas, rankings o competiciones algunas plataformas la restringen.
- Registro de todo lo que ejecuta el agente.

## 7. Relación con el resto del homelab

- **Fase 7 (IA):** el plan actual pone una IA local en la RTX 3050 (4 GB) del servidor. La 4070 del PC puede con modelos mucho mayores. Por decidir si el PC sirve también a la Fase 7, por ejemplo a "Jarvis" en Telegram. Problemas a resolver antes:
  - el PC no está siempre encendido (¿Wake-on-LAN?);
  - el filtro de salida del agente ([ADR 0007](../decisiones/0007-filtro-de-salida-del-agente.md)) bloquea la LAN, así que hoy el servidor no llegaría al PC. Cambiarlo sería un ADR nuevo;
  - servirlo a la LAN: `--host 0.0.0.0`, `--api-key` y una regla del firewall de Windows solo para los equipos que lo usen. Nunca abierto en el router.
- **Condiciones de uso:** encaja con [el método](../agentes/metodo.md): lo que funcione solo usa la IA local o una clave de API, no una suscripción personal. Conectar Antigravity o Gemini a programas de terceros sigue descartado.
- **5.5 Obsidian (la "hemeroteca"):** el vault con Self-hosted LiveSync, cuando haya HTTPS (5.0). Desde los dos Kali y Windows, con el plugin de LiveSync. Idea a valorar: que la IA local busque y resuma dentro del vault (notas de CTF, writeups).
- **Syncthing** ([ADR 0011](../decisiones/0011-nube-con-syncthing-y-samba.md)): hoy solo PC -> servidor desde Windows. Si se quiere que las notas de Kali lleguen al servidor, habría que añadir una carpeta o usar el vault de Obsidian.

## 8. Pendiente de decidir

1. Windows: scripts del modo IA o usuario aparte.
2. Dónde va el almacén de modelos: servidor o PC secundario.
3. Si la IA del PC se sirve a la LAN y a la Fase 7.
4. Qué hacer con el PC secundario: Kali siempre encendido con acceso remoto, almacén, o nada.
5. Primer harness: OpenCode o CAI.

## 9. Orden propuesto

1. Kali nativo en el SSD, con el driver de NVIDIA funcionando (`nvidia-smi`).
2. llama.cpp con CUDA en Kali y la primera medida con `llama-bench`.
3. Kali en WSL2 con el `/home` compartido y los botones de cambio.
4. Modo IA en Windows.
5. Almacén de modelos.
6. Harness y la primera máquina fácil de DockerLabs, con la lista de objetivos y aprobación.
