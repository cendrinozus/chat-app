#!/bin/sh
# Mise à jour du chat SOC sur la VM.
# Le code est dans /opt/n8n/chat-app ; les services soc-chat-api et soc-chat-web
# sont déclarés dans /opt/n8n/docker-compose.yml (pile n8n).
# Usage (sans sudo, il est demandé au besoin) : /opt/n8n/chat-app/deploy.sh
set -e
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
STACK_DIR="$(dirname "$APP_DIR")"
ENV_FILE="$STACK_DIR/.env"

# docker et /opt/n8n/.env demandent les droits root.
SUDO=""
[ "$(id -u)" -ne 0 ] && SUDO="sudo"

if ! $SUDO test -f "$ENV_FILE"; then
  echo "Fichier $ENV_FILE introuvable." >&2
  exit 1
fi

MISSING=""
for VAR in CHAT_JWT_SECRET CHAT_N8N_WEBHOOK_URL CHAT_N8N_WEBHOOK_USER CHAT_N8N_WEBHOOK_PASSWORD; do
  if ! $SUDO grep -q "^$VAR=." "$ENV_FILE"; then
    MISSING="$MISSING $VAR"
  fi
done
if [ -n "$MISSING" ]; then
  echo "Variables absentes ou vides dans $ENV_FILE :$MISSING" >&2
  echo "Voir $APP_DIR/.env.example (anciens noms JWT_SECRET, N8N_CHAT_WEBHOOK_URL... à renommer en CHAT_*)." >&2
  exit 1
fi

echo "==> git pull"
git -C "$APP_DIR" pull --ff-only

echo "==> Reconstruction du chat (n8n, postgres et ollama ne sont pas redémarrés)"
cd "$STACK_DIR"
$SUDO docker compose up -d --build --no-deps soc-chat-api soc-chat-web

echo "==> Etat des conteneurs"
$SUDO docker compose ps soc-chat-api soc-chat-web

echo "==> Test de l'API"
sleep 3
if $SUDO docker exec soc-chat-api python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:5000/api/health').read().decode())"; then
  echo "OK : https://172.20.75.98"
else
  echo "L'API ne répond pas : cd $STACK_DIR && sudo docker compose logs soc-chat-api" >&2
  exit 1
fi
