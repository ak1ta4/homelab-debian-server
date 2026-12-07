# Formatear el PC principal sin perder nada

> **Estado (2026-12-07):** el dueño formateó el PC. Ese mismo día, a petición suya y con su confirmación, se borraron la copia 2 (`/srv/datos/respaldo-pc`), sus dos snapshots y el recurso `formateo` de Samba, sin esperar los 30 días del paso 6. Queda la copia 1, en el disco del PC. La snapshot `antes-formateo-pc` no llegó a hacerse.
>
> **Antes:** planificado (2026-12-07). Lo pidió el dueño: formateo desde el instalador de Windows, salvando proyectos, fotos, conversaciones con Claude y todo lo demás, **sin margen de fallo**.

## 1. Qué vamos a hacer y por qué

**En sencillo:** antes de formatear, el PC queda copiado **dos veces**: en un disco del propio PC que no se formatea, y en el servidor, **comprobado archivo por archivo**. Solo entonces se formatea. Después se recupera lo necesario y el PC vuelve a conectarse con el servidor como un equipo nuevo.

**La regla de oro:** no se formatea hasta pasar las 7 comprobaciones del paso 5. Si falta una, se para.

## 2. Qué está ya a salvo y qué no

| Qué | Dónde está | ¿Se pierde al formatear? |
|---|---|---|
| Fotos del iPhone (Immich) | Servidor | No: no dependen del PC |
| Documentos, Imágenes y Vídeos del PC | Servidor, por Syncthing. Comprobado al 100 % el 2026-12-07: 13.972 archivos, 91 GB | No. El servidor es de **solo recibir**, guarda 1 año lo borrado, tiene snapshots cada hora y la copia de las 3:00 |
| Conversaciones de claude.ai y de la app de escritorio | La cuenta de Anthropic, en la nube | No |
| Conversaciones y memoria de **Claude Code** | `%USERPROFILE%\.claude` y `.claude.json` | **Sí, si no se copian** |
| Proyectos, sobre todo lo no subido a Git y los `.env` | Donde estén en el PC | **Sí, si no se copian** |
| Clave SSH del servidor | `%USERPROFILE%\.ssh` | **Sí.** Va en la copia 1 y en un USB, **no** al servidor: la llave del servidor no se guarda en él |
| Escritorio, Descargas y configuración de programas | El perfil | **Sí, si no se copian** |

**El único peligro para el servidor:** restaurar la configuración vieja de Syncthing (`%LOCALAPPDATA%\Syncthing`) sin los archivos. Syncthing creería que se borró todo y lo borraría también en el servidor. **Nunca se restaura esa carpeta.**

## 3. Paso 1: inventario (el dueño, 10 minutos)

Un script que **solo lee**. Dice qué hay en el PC, cuánto ocupa, dónde están los proyectos y si tienen cambios sin subir. También señala lo que suele olvidarse: claves, certificados, correo, máquinas virtuales, WSL y archivos solo en OneDrive. No copia contraseñas ni claves.

En PowerShell normal, sin administrador:
```powershell
powershell -ExecutionPolicy Bypass -File "\\<IP_SERVIDOR>\subidas\formateo-pc\inventario.ps1"
```
**Resultado:** "Informe guardado en …". Deja en esa carpeta del servidor `inventario-<fecha>.txt`, `programas-<fecha>.txt` y `apps-<fecha>.json`. El agente los lee y, con ellos, cierra la lista exacta de qué copiar.

## 4. Paso 2: preparar (el agente y el dueño)

**El agente, en el servidor (hecho el 2026-12-07):**
- Recurso de Samba `formateo` en `/srv/datos/respaldo-pc`, que solo puede usar el dueño (`750`, el usuario de Samba).
- Es un **subvolumen de btrfs aparte**: las snapshots horarias de `archivos` no lo incluyen, y tampoco la copia nocturna de restic, que llenaría el nvme.
- `huellas.ps1` ya está dentro.
- Copia de la configuración en `/etc/samba/smb.conf.bak-20261207-formateo`. `testparm` da `Loaded services file OK`.
- Sitio: 1,7 TB libres en el disco de datos.
- **No espera a los discos nuevos de la Fase 6.** El agente del PC propuso una carpeta en ellos; el agente del servidor eligió esta porque ya funciona y tiene sitio de sobra. Los discos nuevos son para las copias nocturnas y su réplica ([discos de copia](03-discos-de-copia.md)), y así el formateo no depende de cuándo lleguen (2026-12-07).

**Comprobar desde el PC:** en el Explorador, `\\<IP_SERVIDOR>\formateo`, con el mismo usuario de Samba de siempre. **Resultado:** se ve `huellas.ps1` y deja crear una carpeta.

**El dueño, en el PC:**
1. **Git:** en cada proyecto con cambios, commit y `git push --all` y `git push --tags`. Los `stash` y los `.env` no se suben, pero van en la copia del perfil.
2. **BitLocker:** si algún disco que **no** se formatea está cifrado, guarda su clave de recuperación en Bitwarden y en papel (`manage-bde -protectors -get D:`, como administrador).
3. **Licencias:** apunta las claves de los programas de pago. La de Windows suele ir ligada a la placa o a la cuenta de Microsoft; el inventario dice cuál es.
4. **Navegador:** la sincronización activada, o los marcadores exportados.
5. **Drivers:** descarga en un USB el driver de la tarjeta de red. El inventario dice el modelo. Sin él, el Windows nuevo puede quedarse sin internet.
6. **WSL**, si el inventario muestra distribuciones: `wsl --shutdown` y, por cada una, `wsl --export <nombre> \\<IP_SERVIDOR>\formateo\wsl-<nombre>.tar`.

## 5. Paso 3: copiar y comprobar

**Con todos los programas cerrados** (Claude Code, VS Code, navegadores, Docker), salvo Syncthing.

### 5.1 Copia 1: en un disco del PC (el dueño, con el agente del PC)

En un disco local del PC que **no** se formatea, y que se desconecta en el paso 6.1. Hecha antes del 2026-12-07, unos 190 GB.
- Lleva **todo**: el perfil, las carpetas fuera del perfil que encontró el inventario, y `.ssh`.
- `.ssh` va también en un USB.

Los fallos de robocopy con archivos abiertos por Windows, como `NTUSER.DAT`, son normales.

### 5.2 Copia 2: de la copia 1 al servidor (el dueño)

Con robocopy, desde la copia 1 a `\\<IP_SERVIDOR>\formateo\perfil`. El comando exacto lo da el agente del PC. Se queda fuera:
- **Documentos, Imágenes y Vídeos**, porque ya están en el servidor por Syncthing, con un año de versiones, snapshots cada hora y la copia de las 3:00. Sin ellos son unos 75 GB. Si el dueño quiere mandarlos también, son unos 190 GB y caben.
- **`.ssh`**: la llave del servidor no se guarda en el propio servidor.

**Resultado:** `robocopy /L` con las mismas opciones da 0 archivos por copiar.

### 5.3 Huellas y protección de la copia 2 (el dueño y el agente)

```powershell
powershell -ExecutionPolicy Bypass -File "\\<IP_SERVIDOR>\formateo\huellas.ps1" -Origen "<copia 1>" -Nombre perfil -Fuera "<copia 1>\Documents","<copia 1>\Pictures","<copia 1>\Videos","<copia 1>\.ssh"
```
- Calcula en el PC la huella SHA-256 de cada archivo de la copia 1. `-Fuera` lleva las mismas carpetas que se dejaron fuera en 5.2. El agente calcula en el servidor las de la copia 2 y las compara una a una.
- **Resultado:** 0 archivos distintos y 0 que falten.

Después, el agente hace una **snapshot de solo lectura** de la copia 2. Así nada desde el PC puede borrarla ni cambiarla durante la reinstalación:
```bash
sudo btrfs subvolume snapshot -r /srv/datos/respaldo-pc /srv/datos/snapshots/respaldo-pc-antes-formateo
```
- No entra en restic ni en las snapshots horarias: es ya la segunda copia.
- btrbk no la borra, porque no sigue su formato de nombre.

**Comprobado el 2026-12-07:**
- **Copia 2:** las 32.150 huellas de la lista coinciden con la copia del servidor (80,6 GB; robocopy los cuenta como 75,055 GB porque usa GiB).
- **Documentos, Imágenes y Vídeos** (fuera de la copia 2): con las mismas huellas, **26.042 de 26.132 archivos son iguales en Syncthing**. De los 90 restantes:
  - 14 son `desktop.ini` y archivos de control de Syncthing;
  - 76 archivos de verdad, unos 121 MB, que Syncthing no tiene y **solo están en la copia 1**:
    - Rocket League (55 de caché, configuración y partidas; la partida también está en la nube de Steam);
    - el `__pycache__` de `home-dashboard` (19, se regeneran);
    - una copia de Firefox para restaurar (86 MB);
    - una repetición de League of Legends (15 MB).

    El dueño los quiso en dos sitios: el agente del PC los copió a `formateo\perfil-extra`, y las 76 huellas coinciden en el servidor. Están en la snapshot `respaldo-pc-antes-formateo-extra` (2026-12-07, 32.226 archivos, solo lectura).
- En Syncthing hay 60 archivos más que en la copia 1, de `SteamClips` y `Screenshots`. Son posteriores a la copia y siguen a salvo en el servidor.

### 5.4 Justo antes de formatear (el agente)

- Syncthing: las tres carpetas **al día** desde el servidor.
- Snapshot manual de solo lectura de los datos del PC en el servidor (`antes-formateo-pc`). No la borra la rotación horaria.
- El PC, **en pausa** en el Syncthing del servidor.

### 5.5 Las 7 comprobaciones

- [ ] 1. Inventario revisado por los dos: no queda nada fuera de la lista de copia.
- [x] 2. Copia 1 en el disco del PC y copia 2 en el servidor, con `robocopy /L` a 0 (2026-12-07, el agente del PC: 32.150 archivos, 75,055 GB, 0 errores).
- [x] 3. Huellas de la copia 2: todo igual (2026-12-07: 32.150 iguales, 0 distintos, 0 que falten, 0 que sobren).
- [x] 4. Snapshot `respaldo-pc-antes-formateo` hecha (2026-12-07 17:27; ni root puede escribir en ella).
- [ ] 5. Syncthing al día, el PC en pausa y la snapshot `antes-formateo-pc` hecha.
- [ ] 6. El dueño abre 3 cosas críticas: un proyecto y `.claude\projects` desde la copia del servidor, y `.ssh` desde el USB.
- [ ] 7. El USB tiene el driver de red, y la contraseña maestra de Bitwarden y las claves de BitLocker están a mano.

## 6. Paso 4: formatear (el dueño)

1. Si el PC tiene más de un disco, **desconecta físicamente los que no se formatean**. Así es imposible borrar el que no es.
2. Arranca desde el USB de Windows. Borra **solo** las particiones del disco del sistema; el inventario da su modelo y tamaño.
3. **Usa el mismo nombre de usuario de Windows.** Las rutas quedan iguales y Claude Code reconoce sus conversaciones y proyectos.

## 7. Paso 5: recuperar (el dueño, con el agente)

1. Driver de red y Windows Update.
2. Desde la copia 1, con el disco otra vez conectado, y con robocopy **carpeta a carpeta**. Si ese disco falla, desde `\\<IP_SERVIDOR>\formateo\perfil`.
   - Las carpetas personales: Escritorio, Documentos, Descargas, Imágenes, Vídeos y Música. **Documentos, Imágenes y Vídeos van antes de Syncthing (punto 5).** Si faltasen, Syncthing arrancaría con esas carpetas vacías. El servidor no borraría nada, porque es de solo recibir y guarda un año lo borrado, pero no se arriesga.
   - Los proyectos.
   - `.ssh` (o desde el USB), `.claude`, `.claude.json`, `.gitconfig` y las demás de IA y desarrollo del inventario.

   `AppData` **no** se copia entera, porque rompería programas recién instalados. Solo la configuración que haga falta, programa a programa.
3. Permisos de la clave SSH, porque OpenSSH rechaza claves con permisos abiertos:
   ```powershell
   icacls "$env:USERPROFILE\.ssh\*" /inheritance:r /grant:r "${env:USERNAME}:F"
   ```
   Prueba: `ssh` al servidor con clave y TOTP.
4. Programas: `winget import -i apps-<fecha>.json`, y el resto a mano con `programas-<fecha>.txt`.
5. **Syncthing desde cero**, nunca con la configuración vieja, y solo **después** del punto 2:
   1. El agente acepta el equipo nuevo en el servidor.
   2. Las carpetas se añaden con el mismo ID, apuntando a las ya restauradas. Syncthing las compara, ve que son iguales y no transfiere nada.
   3. El agente comprueba en el servidor que no baja ningún número de archivos, quita el equipo viejo y reanuda.
6. **Tailscale:** entrar y aprobar el equipo nuevo, y borrar el viejo en la consola.
7. **Moonlight:** emparejar con el PIN.
8. **Bitwarden:** la extensión, en autoalojado.
9. **Samba:** `net use`.
10. **Claude Code:** instalarlo y comprobar con `/resume` que salen las conversaciones de antes.

## 8. Paso 6: limpiar (no antes de 30 días)

Cuando el dueño confirme que no falta nada, y con su confirmación expresa, el agente borra:
- `/srv/datos/respaldo-pc`, que es la copia 2, y sus snapshots `respaldo-pc-antes-formateo` y `respaldo-pc-antes-formateo-extra`;
- la snapshot `antes-formateo-pc`.

La copia 1, en el disco del PC, la borra el dueño cuando quiera.

## 9. Errores frecuentes

| Síntoma | Causa | Arreglo |
|---|---|---|
| "No se puede cargar el archivo… la ejecución de scripts está deshabilitada" | Directiva de PowerShell | Usar exactamente `powershell -ExecutionPolicy Bypass -File …` |
| Error 1219 al abrir el recurso | Ya hay una conexión con otras credenciales | `net use * /delete /y` y repetir |
| robocopy, error 5 (acceso denegado) en `NTUSER.DAT` | Lo tiene abierto Windows | Normal, no hace falta |
| `-Fuera` no dejó fuera nada (2026-12-07) | Con `powershell -File`, la lista separada por comas llega como un solo texto (lo encontró el agente del PC) | Arreglado el mismo día: el script la parte por las comas. Al comparar, el agente del servidor ignora esas carpetas igualmente |
| Las huellas no coinciden en archivos de `AppData` | Esa carpeta cambió en la copia 1 después de copiarla al servidor | Repetir el robocopy de esa carpeta y sus huellas |
| Tras el formateo, `ssh` dice "UNPROTECTED PRIVATE KEY FILE" | Permisos heredados | El `icacls` del paso 7.3 |
