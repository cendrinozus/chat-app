#!/bin/sh
# Exécuté par l'image nginx avant le démarrage (/docker-entrypoint.d).
# Crée un certificat auto-signé si aucun certificat n'est fourni dans /etc/ssl/soc-chat.
set -e
DIR=/etc/ssl/soc-chat
CN="${TLS_CN:-172.20.75.98}"
if [ ! -f "$DIR/soc-chat.crt" ] || [ ! -f "$DIR/soc-chat.key" ]; then
  echo "soc-chat : aucun certificat trouvé, génération d'un certificat auto-signé pour $CN"
  mkdir -p "$DIR"
  case "$CN" in
    *[!0-9.]*) SAN="DNS:$CN" ;;
    *)         SAN="IP:$CN" ;;
  esac
  openssl req -x509 -nodes -days 3650 -newkey rsa:2048 \
    -keyout "$DIR/soc-chat.key" -out "$DIR/soc-chat.crt" \
    -subj "/CN=$CN/O=CIPRES/C=FR" -addext "subjectAltName=$SAN"
  chmod 600 "$DIR/soc-chat.key"
fi
