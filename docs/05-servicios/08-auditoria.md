# Fase 5, paso 8: auditoría, integridad de archivos con AIDE

> **Versión usada:** AIDE 0.19.1 (Debian 13, `0.19.1-2+deb13u6`).

## 1. Qué vamos a hacer y por qué

**En sencillo:** cada mañana, el servidor mira si ha cambiado algún archivo importante del sistema desde el día anterior. Lo que cambian las actualizaciones o los parches del repositorio se cuenta y ya está. Lo que cambia sin explicación sale en el informe. Si alguien toca las claves SSH, sudo, las cuentas o la configuración de SSH, el aviso llega al momento.

**Técnicamente:**
- AIDE de Debian, con una configuración propia en `/etc/homelab/aide/aide.conf`. No se instala `aide-common` (su configuración y su cron de Debian).
- **Vigila** `/boot`, `/etc`, `/usr`, `/opt/homelab`, `/var/spool/cron`, `/root/.ssh` y, de cada cuenta, `~/.ssh` y `~/.google_authenticator`. Compara permisos, dueño, tamaño, fechas y SHA-256.
- `integridad.py`, como root y sin red, con `homelab-aide.timer` a las 8:30: después de apt (7:00-8:00, y espera si no ha terminado) y antes del informe (9:00).
- Compara con la base del día anterior y la renueva, así que cada día solo sale lo nuevo.
- Clasifica cada cambio:

  | Tipo | Qué es | Dónde sale |
  |---|---|---|
  | Actualizaciones | Archivos de paquetes que dpkg tocó en las últimas 26 h, o de sus disparadores (initramfs, cachés) | Solo el número, en la línea "Integridad" del informe |
  | Repositorio | Archivos de `/opt/homelab` iguales a su último commit, y scripts, unidades o configuración del homelab idénticos a su original en el repositorio | Solo el número |
  | **Críticos** | `authorized_keys`, `.google_authenticator`, `/root/.ssh`, `/etc/sudoers*`, `passwd`, `shadow`, `group`, `gshadow`, `/etc/ssh`, `/etc/pam.d`, `/etc/security` | **Aviso grave al momento** y en el informe |
  | Otros | Todo lo demás | Importante en el informe, con las rutas |

- El resultado, solo con rutas y sin contenidos, en `/var/lib/homelab-aide/resultado.json`. Lo leen el avisador, el informe y `/seguridad`.
- Decisión: [ADR 0020](../decisiones/0020-integridad-con-aide.md). rkhunter y logwatch se descartan allí.

## 2. Conceptos previos

- **Base de referencia:** la foto de cómo estaban los archivos (huellas, permisos, fechas). AIDE compara con ella.
- **Huella (SHA-256):** si cambia un solo byte del archivo, cambia la huella.
- **Disparadores de dpkg:** tareas que corren al instalar paquetes (regenerar el initramfs, cachés de iconos, librerías). Cambian archivos que no son de ningún paquete.

## 3. Requisitos y estado inicial

- El bot y el avisador del [paso 5.2](02-alertas.md).
- Las copias de la [Fase 6](../06-copias/01-copias-locales.md): la base de AIDE va en el repositorio `sistema`.

## 4. Pasos

### 4.1 Instalar

```bash
sudo bash /opt/homelab/stacks/aide/instalar.sh
```
1. Instala AIDE y copia la configuración, el script y las unidades. Comprueba la configuración.
2. Crea la base de referencia (unos 30 s, con 154.000 archivos).
3. **Prueba de verdad:** crea un archivo en `/etc/homelab/aide` y otro en `/root/.ssh`, comprueba, y después los borra.

   **Resultado:** `PRUEBA BIEN`. El primero sale en "otros" y el segundo en "críticos".
4. Deja el resultado limpio y activa el temporizador de las 8:30.

Para poner al día el script, la configuración y las unidades después de un parche:
```bash
sudo bash /opt/homelab/stacks/avisos/actualizar.sh
```

### 4.2 A mano

```bash
sudo systemctl start homelab-aide.service
```
```bash
cat /var/lib/homelab-aide/resultado.json
```
O `/seguridad` en el bot.

### 4.3 Si sale algo que no esperabas

1. Mira qué cambió: la ruta está en el informe o en `resultado.json`.
2. La base del día anterior queda en `/var/lib/homelab-aide/aide.db.anterior.gz`, y las de días atrás, en las copias de restic (repositorio `sistema`). Para ver el detalle de un archivo:
   ```bash
   sudo aide --config /etc/homelab/aide/aide.conf --compare -B 'database_new=file:/var/lib/homelab-aide/aide.db.gz' -B 'database_in=file:/var/lib/homelab-aide/aide.db.anterior.gz'
   ```
3. Si fuiste tú (o el agente, con un parche), no hay que hacer nada: la base ya se renovó.
4. Si no, trátalo como una intrusión: revisa `journalctl`, `last` y el registro de sudo antes de tocar nada.

## 5. Verificación

- [x] Instalado el 2026-12-05 por el agente, con `sudo` temporal. Base de 153.940 archivos en 28 s; cada comprobación, entre 10 y 27 s.
- [x] Prueba: el archivo de `/etc/homelab/aide` sale en "otros" y el de `/root/.ssh` en "críticos".
- [x] Un archivo sin commit en `/opt/homelab` sale en "otros"; los parches aplicados con `git am` cuentan como "repositorio".
- [x] Probado con el usuario de los avisos y sin enviar nada: un cambio crítico simulado da el aviso grave, y el informe muestra la línea "Integridad".
- **Fallos que encontró la instalación, ya corregidos:**
  - una exclusión sin `/` delante (`!.*/__pycache__`) hace fallar la configuración; ahora es `!/.*/__pycache__`;
  - el enlace que crea `systemctl enable` y los parches recién aplicados salían como "otros". Ahora cuentan como "repositorio".
- [x] La primera comprobación de las 8:30 con actualizaciones de apt de por medio (2026-12-24): la alerta salió por la actualización benigna del paquete `sudo` (04:30) y el login TOTP del dueño (04:01); se relanzó AIDE y `resultado.json` quedó con `criticos: []`. Detalle en Cerebro `raw/t3/2026-12-24-homelab-limpieza-nuphos-ruido.md` y en la sesión del 2026-12-24 de `PROGRESO.md`.

## 6. Errores frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| `unexpected character: '!'` | Las exclusiones tienen que empezar por `/` | `!/ruta` o `!/.*/patrón` |
| El informe en texto, no en JSON | `report_format` va después de `report_url` | `report_format=json` antes de `report_url=stdout` |
| Salen muchos "otros" después de instalar algo a mano | Lo instalado no es de un paquete reciente ni del repositorio | Normal: la base ya se renovó y mañana no sale |
| "La comprobación de integridad no se hace desde hace N h" | El temporizador no corre o el servicio falla | `systemctl status homelab-aide.timer homelab-aide.service` |
| Un archivo que cambia solo cada día sale siempre | Falta excluirlo | Añadir `!/ruta$` en `stacks/aide/aide.conf` |

## 7. Cómo revertirlo

```bash
sudo systemctl disable --now homelab-aide.timer
```
```bash
sudo rm /etc/systemd/system/homelab-aide.* && sudo rm -r /usr/local/lib/homelab-aide /etc/homelab/aide
```
```bash
sudo apt purge aide
```
`/var/lib/homelab-aide` (la base y el resultado) se puede borrar después. Sin el resultado, la línea "Integridad" del informe dice "todavía no se comprueba".

## 8. Seguridad

**Mitiga:**
- Una clave SSH, un usuario o una regla de sudo añadidos sin permiso: aviso en menos de 24 h. El que alguien entre así es justo lo que AIDE quiere ver.
- Binarios o scripts cambiados en `/usr` o en el repositorio sin pasar por apt ni por un commit.
- Solo guarda rutas y huellas: el agente ve qué archivo cambió, no lo que contiene.

**Queda:**
- **Quien tenga root puede cambiar la base o el script.** Las copias de restic guardan un año de bases, y el informe de cada día queda en Telegram, fuera del servidor.
- No es en tiempo real: un cambio se ve a la mañana siguiente. Para eso es el IDS del paso 9 (Falco), que el dueño revisará a mano.
- Renovar la base cada día es cómodo, pero un cambio que nadie mire en el informe de ese día queda aceptado. El manual de AIDE prefiere renovarla a mano.
- Si el intruso usa apt para instalar algo, sus archivos salen como "actualizaciones". El informe de apt lo deja ver igualmente.

<!--
## 9. Para la entrevista

**En 30 segundos:** "Cada mañana AIDE compara los archivos del sistema con los del día anterior. Separo lo que cambian las actualizaciones y mis propios despliegues, que vienen del repositorio, de lo que no tiene explicación. Si cambian las claves SSH, sudo o las cuentas, me llega un aviso grave a Telegram. Lo probé creando archivos a propósito."

**Preguntas posibles:**
- *¿Por qué no rkhunter?* No tiene versiones desde 2018 y da muchos falsos positivos. Lo que aporta (archivos cambiados) ya lo hace AIDE.
- *¿Y si el atacante cambia la base de AIDE?* Necesita root, y aun así las copias tienen un año de bases y los informes ya enviados están fuera del servidor.
-->

## Fuentes

- AIDE: [manual](https://aide.github.io/doc/) y `man aide.conf` (Debian 13).
- Paquete de Debian: [aide en trixie](https://packages.debian.org/trixie/aide).
- rkhunter: [proyecto](https://sourceforge.net/projects/rkhunter/), última versión 1.4.6 de 2018.
