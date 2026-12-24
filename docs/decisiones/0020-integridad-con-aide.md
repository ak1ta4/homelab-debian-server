# ADR 0020: integridad de archivos con AIDE; sin rkhunter ni logwatch

- **Estado:** aceptada (2026-12-05). Actualizada el 2026-12-24: primera comprobación con actualizaciones de apt de por medio (paquete `sudo`) y login TOTP del dueño; alerta benigna resuelta con `criticos: []`.
- **Decide:** el dueño aprueba la 5.8 con AIDE. La 5.9 (Suricata y Falco) la revisará él a mano, más adelante.

## Contexto

El plan original de la 5.8 era logwatch, rkhunter y AIDE. Ya hay un informe diario por Telegram (paso 5.2) que resume el registro, SSH, la red y las actualizaciones. Faltaba saber si alguien cambia archivos del sistema: una clave SSH añadida, una regla de sudo o un binario cambiado.

## Opciones

| Herramienta | A favor | En contra |
|---|---|---|
| **AIDE** (Debian 0.19.1) | Mantenido (0.19.5 arriba, en 2026). Huellas y permisos de cualquier ruta; informe en JSON | Hay que separar los cambios legítimos (apt, despliegues) del ruido |
| rkhunter (Debian 1.4.6) | Busca rootkits conocidos | Sin versiones desde 2018 y con 50 fallos abiertos en Debian. Muchos falsos positivos. Su comprobación de archivos ya la hace AIDE |
| logwatch | Resumen diario del registro | Lo manda por correo, que aquí no hay. El informe de las 9:00 ya resume el registro |
| Tripwire / Samhain | Parecidos a AIDE | Menos usados en Debian; Samhain necesita un servidor |

## Decisión

- **AIDE de Debian** con una configuración propia (sin `aide-common`): `/boot`, `/etc`, `/usr`, `/opt/homelab`, cron, `/root/.ssh` y, de cada cuenta, `~/.ssh` y `~/.google_authenticator`.
- **Cada día a las 8:30**, después de apt y antes del informe. Se compara con la base del día anterior y se renueva, para que cada día salga solo lo nuevo.
- **Clasificación propia** de cada cambio: actualizaciones (paquetes que dpkg tocó en las últimas 26 h y sus disparadores), repositorio (igual que el último commit o que el original del repositorio), **críticos** (claves, TOTP, sudo, cuentas, SSH y PAM: aviso grave al momento) y otros (importante en el informe).
- **Sin rkhunter ni logwatch.**

## Consecuencias

- Un cambio en el acceso (claves, sudo, cuentas) avisa en menos de 24 h, aunque lo haga alguien con root.
- **La base se renueva sola.** Es más cómodo que hacerlo a mano, como recomienda el manual. A cambio, lo que no se mire en el informe de ese día queda aceptado. Compensa que los informes queden en Telegram y que las copias guarden un año de bases.
- **Quien tenga root puede cambiar la base o el script.** AIDE no protege de eso; las copias y los informes enviados lo dejan ver después.
- Lo que instala apt se cuenta como "actualizaciones", sin rutas: un atacante que use apt no sale como "otros".
- La detección en tiempo real queda para la 5.9 (Falco), que el dueño quiere revisar a mano.
