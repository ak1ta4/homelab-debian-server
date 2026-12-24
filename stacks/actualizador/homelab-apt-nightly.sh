#!/usr/bin/env bash
# Homelab: actualizacion APT nocturna (04:30) con recuperacion de Dozzle.
# - Actualiza paquetes del sistema con apt-get (update, dist-upgrade sin
#   preguntas, autoremove y autoclean).
# - Despues comprueba si cambiaron docker-ce, docker-ce-cli o containerd.io.
#   Si cambiaron, o si Dozzle no responde 200 en su healthcheck, reinicia
#   dozzle_proxy (es el unico que monta el socket de Docker y con live-restore
#   se queda enganchado al socket antiguo). Espera a que
#   http://127.0.0.1:8080/healthcheck vuelva a dar 200; si no, reinicia
#   dozzle y vuelve a esperar.
# - No toca nada mas ni aborta la actualizacion APT si falla Dozzle: todo
#   queda en el log y el script termina con exito.
# Ejecutar con: sudo /usr/local/sbin/homelab-apt-nightly.sh (lo lanza
# homelab-apt-nightly.timer). Variables solo para pruebas: HOMELAB_APT_LOG y
# HOMELAB_DOZZLE_URL.
set -euo pipefail

LOG=${HOMELAB_APT_LOG:-/var/log/homelab-apt-nightly.log}
DOZZLE_URL=${HOMELAB_DOZZLE_URL:-http://127.0.0.1:8080/healthcheck}
PAQUETES_DOCKER=(docker-ce docker-ce-cli containerd.io)

exec >>"$LOG" 2>&1

log() { printf '%s %s\n' "$(date -Is)" "$*"; }

versiones_docker() {
  local p v salida=""
  for p in "${PAQUETES_DOCKER[@]}"; do
    v=$(dpkg-query -W -f='${Version}' "$p" 2>/dev/null || true)
    salida+="${p}=${v:--} "
  done
  printf '%s' "${salida% }"
}

dozzle_salud() {
  local codigo=""
  if command -v curl >/dev/null 2>&1; then
    codigo=$(curl -sS -o /dev/null -w '%{http_code}' --max-time 5 "$DOZZLE_URL" 2>/dev/null || true)
  fi
  printf '%s' "${codigo:-000}"
}

esperar_dozzle() {
  local limite=$1 transcurrido=0 codigo=000
  while [ "$transcurrido" -lt "$limite" ]; do
    codigo=$(dozzle_salud)
    if [ "$codigo" = "200" ]; then
      log "Dozzle responde 200 en $DOZZLE_URL tras ${transcurrido}s"
      return 0
    fi
    sleep 3
    transcurrido=$((transcurrido + 3))
  done
  log "AVISO: Dozzle no responde 200 en $DOZZLE_URL tras ${limite}s (ultimo codigo: $codigo)"
  return 1
}

post_actualizacion_dozzle() {
  local docker_cambiado=$1 codigo
  codigo=$(dozzle_salud)
  log "post-APT: Dozzle HTTP $codigo; paquetes Docker cambiados=$docker_cambiado"
  if [ "$docker_cambiado" = "0" ] && [ "$codigo" = "200" ]; then
    log "post-APT: Dozzle sano y Docker sin cambios; no reinicio nada"
    return 0
  fi
  if ! command -v docker >/dev/null 2>&1; then
    log "AVISO: docker no esta disponible; no puedo reiniciar dozzle_proxy"
    return 0
  fi
  log "post-APT: reinicio dozzle_proxy para renovar el socket de Docker"
  if ! timeout 60 docker restart dozzle_proxy; then
    log "AVISO: fallo al reiniciar dozzle_proxy; sigo con la comprobacion"
  fi
  if esperar_dozzle 60; then
    return 0
  fi
  log "post-APT: reinicio dozzle tras seguir sin 200"
  if ! timeout 60 docker restart dozzle; then
    log "AVISO: fallo al reiniciar dozzle"
  fi
  if esperar_dozzle 120; then
    return 0
  fi
  log "AVISO: Dozzle sigue sin responder 200; no se aborta la actualizacion APT"
  return 0
}

log "=== $(date -Is) inicio actualizacion APT ==="
antes=$(versiones_docker)
log "versiones Docker antes: $antes"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get -y -o Dpkg::Options::="--force-confdef" -o Dpkg::Options::="--force-confold" dist-upgrade
apt-get -y autoremove
apt-get -y autoclean
despues=$(versiones_docker)
log "versiones Docker despues: $despues"
if [ "$antes" = "$despues" ]; then
  docker_cambiado=0
else
  docker_cambiado=1
fi
post_actualizacion_dozzle "$docker_cambiado" || log "AVISO: fallo inesperado en el post-paso de Dozzle"
log "=== $(date -Is) fin actualizacion APT ==="
