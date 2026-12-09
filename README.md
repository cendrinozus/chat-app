# CIPRES SOC — Chat sécurisé (React + Flask + Postgres n8n)

Page de connexion puis chat confortable. Le frontend React parle à un backend Flask
qui authentifie les utilisateurs contre la base Postgres de n8n et relaie les messages
vers le nœud Chat Trigger du workflow n8n. L'URL du webhook n8n reste côté serveur :
le navigateur ne la voit jamais, et le chat n'est accessible qu'après connexion.

## Architecture
- `frontend/` : React (Vite), servi par nginx, qui relaie `/api` vers Flask.
- `backend/`  : Flask (gunicorn), endpoints `/api/login` et `/api/chat`, jetons JWT.
- Table `chat_users` créée dans la base n8n (séparée des tables n8n, aucune modification de n8n).

## Déploiement sur la VM (172.20.75.98, intégré à la pile n8n de /opt/n8n)

Le chat n'a pas de docker-compose propre : ses services `soc-chat-api` et `soc-chat-web`
sont déclarés dans `/opt/n8n/docker-compose.yml`, à côté de postgres, n8n, ollama et
mitre-pgvector, et construits depuis `/opt/n8n/chat-app` (ce dépôt).
Le workflow n8n doit être **ACTIVÉ** (sinon le webhook de production répond 404).

### Première installation

    cd /opt/n8n
    git clone <url-du-depot> chat-app

1. Ajoute les services `soc-chat-api` et `soc-chat-web` dans `/opt/n8n/docker-compose.yml`
   (avec `build: ./chat-app/backend` et `build: ./chat-app/frontend`).
2. Ajoute à `/opt/n8n/.env` les variables `CHAT_*` de [.env.example](.env.example)
   (`CHAT_JWT_SECRET` : `openssl rand -hex 32`). Les identifiants Postgres de n8n sont réutilisés.
3. Démarre seulement le chat :

       cd /opt/n8n
       docker compose up -d --build soc-chat-api soc-chat-web

Au premier démarrage, la table `chat_users` et le compte `admin` / `admin` sont créés.
Connecte-toi sur `https://172.20.75.98` et **change ce mot de passe immédiatement**.

### Mises à jour

Sur le poste de développement : `git commit` puis `git push`. Sur la VM :

    /opt/n8n/chat-app/deploy.sh

Le script fait `git pull`, reconstruit uniquement les deux conteneurs du chat
(n8n, postgres et ollama ne redémarrent pas) et vérifie que l'API répond.
Logs : `cd /opt/n8n && docker compose logs -f soc-chat-api`.

### HTTPS

Le chat est servi en HTTPS sur `https://172.20.75.98` (port 443) ; `http://172.20.75.98:8090`
redirige vers HTTPS. Le certificat est lu dans `/etc/ssl/soc-chat` sur la VM :
- s'il est absent, un certificat **auto-signé** est généré au premier démarrage
  (le navigateur affiche un avertissement à accepter une fois) ;
- pour un certificat de l'AD CA, sans avertissement :

      sudo cp soc-chat.crt soc-chat.key /etc/ssl/soc-chat/
      sudo chmod 600 /etc/ssl/soc-chat/soc-chat.key
      cd /opt/n8n && docker compose restart soc-chat-web

  Le certificat doit couvrir l'adresse utilisée (IP `172.20.75.98` ou nom DNS en SAN).
  Pour un nom DNS, renseigne aussi `CHAT_TLS_CN` et `CHAT_CORS_ORIGINS` dans `/opt/n8n/.env`.

## Utilisation
Ouvre `https://172.20.75.98`. Connexion, puis chat.
Première ligne = référence d'alerte (`rule.id:550`, une IP, ou `/load <ref>`),
ensuite tes questions.

## Développement (hors docker)
Backend :

    cd backend && pip install -r requirements.txt
    cp .env.example .env    # puis renseigne DATABASE_URL (MySQL local), JWT_SECRET...
    python init_db.py && python create_user.py analyste motdepasse
    python app.py

En dev, le backend utilise MySQL local : `DATABASE_URL=mysql://root:mdp@localhost:3306/soc_chat`
(crée d'abord la base : `CREATE DATABASE soc_chat CHARACTER SET utf8mb4;`).
Le pilote est choisi d'après le schéma de l'URL (`mysql://` ou `postgresql://`),
la prod docker reste donc sur Postgres sans changement. `backend/.env` est chargé
automatiquement au démarrage.

Frontend :

    cd frontend && npm install && npm run dev
    # http://localhost:5173, /api relayé vers le Flask local par Vite.

## Comptes
- Au démarrage, le backend crée la table `chat_users` et, s'il n'existe pas, le compte
  administrateur **admin / admin** (modifiable via `DEFAULT_ADMIN_USERNAME` / `DEFAULT_ADMIN_PASSWORD`).
  **Change ce mot de passe dès la première connexion.**
- Bouton « Mot de passe » : chaque utilisateur change son propre mot de passe.
- Bouton « Utilisateurs » (administrateurs seulement) : liste et création de comptes,
  avec ou sans droits d'administration.

## Sécurité
- Le chat est servi en HTTPS (voir plus haut). Restreins l'accès aux ports 443/8090
  à ton réseau d'administration.
- Les mots de passe sont hachés en bcrypt. Change `JWT_SECRET` et ne le partage pas.
- Ajoute d'autres comptes avec `create_user.py` ; il met aussi à jour un mot de passe existant.
