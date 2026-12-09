#!/bin/sh
# Mise à jour du chat SOC sur la VM.
# Le code est dans /opt/n8n/chat-app ; les services soc-chat-api et soc-chat-web
# sont déclarés dans /opt/n8n/docker-compose.yml (pile n8n).
# Usage : /opt/n8n/chat-app/deploy.sh
set -e
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
STACK_DIR="$(dirname "$APP_DIR")"

if ! grep -q "^CHAT_JWT_SECRET=" "$STACK_DIR/.env" 2>/dev/null; then
  echo "Variables CHAT_* absentes de $STACK_DIR/.env : voir chat-app/.env.example." >&2
  exit 1
fi

echo "==> git pull"
git -C "$APP_DIR" pull --ff-only

echo "==> Reconstruction du chat (n8n, postgres et ollama ne sont pas redémarrés)"
cd "$STACK_DIR"
docker compose up -d --build --no-deps soc-chat-api soc-chat-web

echo "==> Etat des conteneurs"
docker compose ps soc-chat-api soc-chat-web

echo "==> Test de l'API"
sleep 3
if docker exec soc-chat-api python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:5000/api/health').read().decode())"; then
  echo "OK : http://172.20.75.98:8090"
else
  echo "L'API ne répond pas : docker compose logs soc-chat-api" >&2
  exit 1
fi
