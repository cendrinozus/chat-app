# CIPRES SOC — Chat sécurisé (React + Flask + Postgres n8n)

Page de connexion puis chat confortable. Le frontend React parle à un backend Flask
qui authentifie les utilisateurs contre la base Postgres de n8n et relaie les messages
vers le nœud Chat Trigger du workflow n8n. L'URL du webhook n8n reste côté serveur :
le navigateur ne la voit jamais, et le chat n'est accessible qu'après connexion.

## Architecture
- `frontend/` : React (Vite), servi par nginx, qui relaie `/api` vers Flask.
- `backend/`  : Flask (gunicorn), endpoints `/api/login` et `/api/chat`, jetons JWT.
- Table `chat_users` créée dans la base n8n (séparée des tables n8n, aucune modification de n8n).

## Déploiement sur la VM (172.20.75.98, à côté de n8n dans /opt/n8n)

La pile n8n (`/opt/n8n`) doit tourner et le workflow n8n doit être **ACTIVÉ**
(sinon le webhook de production répond 404).

### Première installation

    cd /opt/n8n
    git clone <url-du-depot> chat-app
    cd chat-app
    cp .env.example .env
    nano .env            # voir ci-dessous
    chmod +x deploy.sh
    docker network ls    # vérifier le nom du réseau n8n (N8N_NETWORK)
    docker compose up -d --build

À renseigner dans `.env` :
- `DATABASE_URL` : mêmes identifiants que `/opt/n8n/.env` (POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB), hôte `postgres`.
- `JWT_SECRET` : `openssl rand -hex 32`.
- `N8N_CHAT_WEBHOOK_URL` : « Chat URL » du nœud Chat Trigger, hôte remplacé par `n8n:5678`.
- `N8N_NETWORK` : nom réel du réseau `..._n8n_internal` (par défaut `n8n_n8n_internal`).

Au premier démarrage, la table `chat_users` et le compte `admin` / `admin` sont créés.
Connecte-toi sur `http://172.20.75.98:8090` et **change ce mot de passe immédiatement**.

### Mises à jour

Sur le poste de développement : `git commit` puis `git push`. Sur la VM :

    cd /opt/n8n/chat-app && ./deploy.sh

Le script fait `git pull`, reconstruit les conteneurs et vérifie que l'API répond.
Logs : `docker compose logs -f soc-chat-api`.

## Utilisation
Ouvre `http://172.20.75.98:8090`. Connexion, puis chat.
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
- Mets ce service derrière HTTPS (reverse proxy) et restreins l'accès au port 8090
  à ton réseau d'administration.
- Les mots de passe sont hachés en bcrypt. Change `JWT_SECRET` et ne le partage pas.
- Ajoute d'autres comptes avec `create_user.py` ; il met aussi à jour un mot de passe existant.
