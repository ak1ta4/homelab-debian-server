#!/bin/bash
# Homelab: añade automáticamente a qBittorrent los .torrent que lleguen a la
# carpeta compartida `subidas`. Complemento del stack multimedia para cuando
# el indexador automático todavía no puede buscar ( trackers con reto JS ).
# Lo invoca homelab-torrent-drop.path (systemd), como root.
set -u
SUBIDAS=/srv/datos/archivos/subidas
PROCESADOS="$SUBIDAS/procesados"
LOG=/var/log/homelab-torrent-drop.log
ENVFILE=/etc/homelab-torrent-drop.env
# savepath dentro del contenedor qBittorrent (monta /srv/datos/Videos/descargas)
SAVEPATH=/data/descargas

. "$ENVFILE"
mkdir -p "$PROCESADOS"

log() { printf '%s\n' "$1" >> "$LOG"; }

# Fija COOKIES y CODIGO en el shell actual (no con $(...), que es subshell).
login() {
    COOKIES=$(mktemp)
    CODIGO=$(curl -s --max-time 15 -c "$COOKIES" -o /tmp/qb_login.out -w '%{http_code}' \
        -d "username=${QB_USER}&password=${QB_PASS}" "http://${QB_HOST}:8080/api/v2/auth/login")
}

shopt -s nullglob
FALLA=0
for f in "$SUBIDAS"/*.torrent; do
    NOMBRE=$(basename "$f")
    login
    # qBittorrent devuelve 204 en un login correcto.
    if [ "$CODIGO" != "200" ] && [ "$CODIGO" != "204" ]; then
        log "{\"hora\":\"$(date -Is)\",\"fichero\":\"$NOMBRE\",\"estado\":\"login-fallo\",\"http\":$CODIGO}"
        FALLA=1
        continue
    fi
    RES=$(curl -s --max-time 60 -b "$COOKIES" -F "torrents=@$f" -F "savepath=$SAVEPATH" \
        "http://${QB_HOST}:8080/api/v2/torrents/add")
    rm -f "$COOKIES"
    mv "$f" "$PROCESADOS/$(date +%s)_$NOMBRE"
    if [ "$RES" = "Ok." ]; then
        log "{\"hora\":\"$(date -Is)\",\"fichero\":\"$NOMBRE\",\"estado\":\"añadido\",\"savepath\":\"$SAVEPATH\"}"
    else
        log "{\"hora\":\"$(date -Is)\",\"fichero\":\"$NOMBRE\",\"estado\":\"fallo\",\"respuesta\":\"$RES\"}"
        FALLA=1
    fi
done
exit "$FALLA"