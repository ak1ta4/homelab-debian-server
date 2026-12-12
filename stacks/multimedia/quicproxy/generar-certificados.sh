#!/usr/bin/env bash
# Genera la CA local y el certificado del proxy para los dominios de los
# trackers, y crea el fichero combinado de CA que Jackett usará vía
# SSL_CERT_FILE (CA del sistema + nuestra CA).
#
# Uso: bash generar-certificados.sh   (en el servidor, dentro de /srv/multimedia)
set -eu
cd "$(dirname "$0")"
mkdir -p certs
cd certs

if [ ! -f ca.crt ]; then
    openssl req -x509 -newkey rsa:2048 -nodes \
        -keyout ca.key -out ca.crt -days 3650 \
        -subj "/CN=homelab-quicproxy-ca/O=homelab" 2>/dev/null
    echo "CA generada: ca.crt (10 años)"
fi

if [ ! -f server.crt ]; then
    openssl req -newkey rsa:2048 -nodes \
        -keyout server.key -out server.csr \
        -subj "/CN=www48.mejortorrent.eu/O=homelab" 2>/dev/null
    cat > san.cnf <<'EOF'
[req]
distinguished_name = req_distinguished_name
EOF
    openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
        -days 825 -out server.crt \
        -extfile <(printf 'subjectAltName=DNS:mejortorrent.eu,DNS:*.mejortorrent.eu\n') \
        2>/dev/null
    rm -f server.csr san.cnf
    echo "Certificado del servidor generado: server.crt"
fi

# CA combinada: bundle del sistema + nuestra CA (para SSL_CERT_FILE).
cat /etc/ssl/certs/ca-certificates.crt ca.crt > ca-combined.crt
chmod 644 ca.crt server.crt ca-combined.crt
chmod 600 ca.key server.key
echo "BIEN: certificados listos en $(pwd)"