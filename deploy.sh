#!/bin/sh
# Mise à jour de l'application sur la VM : récupère le code et reconstruit les conteneurs.
# Usage : cd /opt/n8n/chat-app && ./deploy.sh
set -e
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  echo "Fichier .env absent : cp .env.example .env puis renseigne-le." >&2
  exit 1
fi

echo "==> git pull"
git pull --ff-only

echo "==> docker compose up --build"
docker compose up -d --build

echo "==> Etat des conteneurs"
docker compose ps

echo "==> Test de l'API"
sleep 3
if docker exec soc-chat-api python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:5000/api/health').read().decode())"; then
  echo "OK : http://172.20.75.98:${CHAT_PORT:-8090}"
else
  echo "L'API ne répond pas : docker compose logs soc-chat-api" >&2
  exit 1
fi
