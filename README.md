# CIPRES SOC — Chat sécurisé (React + Flask + Postgres n8n)

Page de connexion puis chat confortable. Le frontend React parle à un backend Flask
qui authentifie les utilisateurs contre la base Postgres de n8n et relaie les messages
vers le nœud Chat Trigger du workflow n8n. L'URL du webhook n8n reste côté serveur :
le navigateur ne la voit jamais, et le chat n'est accessible qu'après connexion.

## Architecture
- `frontend/` : React (Vite), servi par nginx, qui relaie `/api` vers Flask.
- `backend/`  : Flask (gunicorn), endpoints `/api/login`, `/api/chat`, gestion des comptes, jetons JWT.
- Tables `chat_users` (comptes) et `chat_sessions` (contexte des conversations) créées
  dans la base n8n, séparées des tables n8n (aucune modification de n8n).

### Contexte des conversations
Le backend garde, pour chaque conversation, l'alerte chargée et les 12 derniers échanges
(table `chat_sessions`, purgée après 30 jours). À chaque message il envoie ce contexte
au workflow dans `metadata` (`alertRef`, `premier`, `question`, `history`) ; le workflow
ne stocke plus rien lui-même, ce qui évite les pertes de contexte entre exécutions
simultanées. Le workflow à importer est `n8n/CIPRES_SOC_-_14.json` (hors de ce dépôt, dans le dossier `cipres-soc`)
(nœuds « Contexte session », « Construire prompt » et « Memoire et reponse »).

Une analyse peut durer jusqu'à **15 minutes** (backend, gunicorn et nginx sont réglés en
conséquence) ; au-delà, le chat affiche « l'analyse n'a pas abouti ».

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

Le script (lancé avec sudo si besoin) vérifie les variables `CHAT_*` de `/opt/n8n/.env`,
fait `git pull`, reconstruit uniquement les deux conteneurs du chat
(n8n, postgres et ollama ne redémarrent pas) et vérifie que l'API répond.
Logs : `cd /opt/n8n && docker compose logs -f soc-chat-api`.

Après une modification de `/opt/n8n/.env`, recrée les conteneurs pour qu'ils relisent
les variables : `docker compose up -d --force-recreate soc-chat-api soc-chat-web`.
Si `git pull` refuse le dépôt (« dubious ownership ») : `sudo chown -R cipres:cipres /opt/n8n/chat-app`.

### Workflow n8n
Quand le workflow change, importe-le dans le workflow existant (menu ⋯ → *Import from File*)
pour garder le même webhook (`5ee3f4ac-…`), enregistre, et vérifie qu'il reste **actif**.
Déploie le backend avant le workflow : l'ancien backend n'envoie pas de `metadata`.

Le nœud « Chat log SOC » (Chat Trigger) exige une authentification **Basic Auth** : sans elle,
tout poste joignant le port 5678 pourrait appeler le webhook en contournant la connexion
du chat, y compris pour demander un blocage. Mise en place (une fois) :

1. Dans `/opt/n8n/.env`, ajoute `CHAT_N8N_WEBHOOK_USER=soc-chat` et
   `CHAT_N8N_WEBHOOK_PASSWORD=` suivi d'un mot de passe long (`openssl rand -hex 24`).
2. Dans `/opt/n8n/docker-compose.yml`, service `soc-chat-api`, ajoute :

       N8N_WEBHOOK_USER: ${CHAT_N8N_WEBHOOK_USER}
       N8N_WEBHOOK_PASSWORD: ${CHAT_N8N_WEBHOOK_PASSWORD}

3. Lance `deploy.sh` (le backend envoie alors l'authentification, ce que n8n accepte même
   avant d'être protégé).
4. Dans n8n : *Credentials* → *Basic Auth* nommé « Chat SOC backend », avec les mêmes
   identifiant et mot de passe. Importe le workflow, ouvre « Chat log SOC » :
   *Authentication* = *Basic Auth*, choisis cet identifiant, enregistre, workflow actif.

En dev, renseigne `N8N_WEBHOOK_USER` et `N8N_WEBHOOK_PASSWORD` dans `backend/.env`.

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
Premier message = référence d'alerte (`rule.id:550`, une IP, ou `/load <ref>`),
ensuite tes questions sur cette alerte. Une nouvelle référence remplace l'alerte
chargée ; « Nouvelle session » repart d'une conversation vide.

### Blocage d'IP depuis le chat (administrateurs)

    /bloquer <IP>      # groupe SOC-N8N-BLOCK de la FortiGate, + agent Wazuh de l'alerte chargée
    /debloquer <IP>    # retire l'IP de la FortiGate et des agents où elle avait été bloquée

Rien n'est exécuté tout de suite : le chat affiche les boutons **Exécuter** / **Refuser**,
comme le mail de validation. Après « Exécuter », le workflow applique les mêmes garde-fous
que pour les alertes (IPv4 valide, IP d'infrastructure protégées), exécute l'action,
l'enregistre dans l'index `soc-n8n` (`origine: chat`, `demandeur`) et renvoie le résultat
dans le chat. Les utilisateurs sans droits d'administration reçoivent un refus. Les IP
protégées et l'adresse de la FortiGate sont définies dans « Préparer blocage (chat) » et
« Préparer déblocage (chat) » : garde-les identiques à celles de « Décision et garde-fous ».

Le blocage applique toujours la FortiGate et, si la machine de l'alerte chargée a un agent
Wazuh, une active response sur cet agent (`netsh.exe` sous Windows, `firewall-drop` sous Linux).

Le déblocage :
1. retire l'objet `SOC-BLK-<IP>` du groupe `SOC-N8N-BLOCK` puis supprime l'objet ;
2. cherche dans `soc-n8n` les agents où cette IP a été bloquée (détection ou chat) ;
3. leur envoie l'active response `unblock-ip` : l'API Wazuh ne sait pas annuler une
   active response, un script dédié doit donc être installé **sur chaque agent** concerné
   (dossier `cipres-soc/n8n/ACTIVE RESPONSE`, voir son `LISEZMOI.txt`) :
   - Linux : `unblock-ip.sh` dans `/var/ossec/active-response/bin/`, puis
     `chown root:wazuh` et `chmod 750` ;
   - Windows : `unblock-ip.exe` dans
     `C:\Program Files (x86)\ossec-agent\active-response\bin\`, puis `Unblock-File` sur ce fichier.

   Aucun redémarrage de l'agent n'est nécessaire. Journal du script :
   `/var/ossec/logs/active-responses.log` (Linux), `C:\ProgramData\soc-ar.log` (Windows).
   Sous Windows, le script supprime **toutes** les règles du pare-feu qui visent cette IP
   (`netsh advfirewall firewall delete rule name=all remoteip=<IP>`), y compris une éventuelle
   règle d'autorisation créée à la main.

La FortiGate peut refuser un groupe d'adresses vide : pour pouvoir débloquer la dernière IP,
garde un objet factice dans `SOC-N8N-BLOCK`. L'adresse réservée `192.0.2.255` n'est jamais
débloquée (liste `IP_NON_DEBLOCABLES` dans `backend/sessions.py` et dans le nœud
« Préparer déblocage (chat) »).

Pour voir les IP bloquées sur la FortiGate (tous les utilisateurs, lecture seule) :
`/bloques`, ou une question comme « quelles IP sont bloquées ? ». Le chat liste les membres
du groupe `SOC-N8N-BLOCK`, avec leur commentaire (demandeur, alerte). L'alerte chargée
et la conversation en cours sont conservées.

Attention : en dev, le backend local appelle le n8n de production, un blocage confirmé
est donc réellement appliqué.

## Développement (poste Windows, hors docker)

Le backend tourne sur ton poste avec MySQL local et appelle le n8n de la VM
(port 5678 publié sur `172.20.75.98`). Le frontend Vite relaie `/api` vers ce backend.

Prérequis : Python 3.12, Node.js 18+, MySQL local, accès réseau à `172.20.75.98:5678`,
workflow n8n à jour et **actif**.

1. Base MySQL (une fois) :

       CREATE DATABASE soc_chat CHARACTER SET utf8mb4;

2. Backend (PowerShell, depuis `chat-app`) :

       cd backend
       python -m venv venv            # une fois
       .\venv\Scripts\Activate.ps1
       pip install -r requirements.txt
       copy .env.example .env         # une fois, puis renseigne DATABASE_URL
       python app.py                  # http://localhost:5000

   Dans `backend/.env`, seul le mot de passe MySQL de `DATABASE_URL` est en général à changer
   (caractères `@ : / #` encodés en URL, ex. `@` → `%40`). Les tables et le compte
   `admin` / `admin` sont créés au démarrage. Vérification : `http://localhost:5000/api/health`.

3. Frontend (second terminal) :

       cd frontend
       npm install                    # une fois
       npm run dev                    # http://localhost:5173

Le pilote de base est choisi d'après `DATABASE_URL` (`mysql://` en dev) ; sans
`DATABASE_URL`, le backend lit `DB_HOST`, `DB_NAME`… (Postgres de n8n en prod).
`backend/.env` ne sert qu'en dev : la prod lit les variables `CHAT_*` de `/opt/n8n/.env`
(voir [.env.example](.env.example)).

Problèmes fréquents :
- « l'analyse n'a pas abouti » ou erreur de connexion à n8n : vérifie que le workflow est
  actif et que `http://172.20.75.98:5678` répond depuis ton poste.
- Le chat redemande une référence d'alerte à chaque question : le workflow importé n'est
  pas la version 4, ou le backend lancé est une ancienne version.

## Comptes
- Au démarrage, le backend crée la table `chat_users` et, s'il n'existe pas, le compte
  administrateur **admin / admin** (modifiable via `DEFAULT_ADMIN_USERNAME` / `DEFAULT_ADMIN_PASSWORD`).
  **Change ce mot de passe dès la première connexion.**
- Bouton « Mot de passe » : chaque utilisateur change son propre mot de passe.
- Bouton « Utilisateurs » (administrateurs seulement) : liste, création (avec ou sans
  droits d'administration), réinitialisation du mot de passe et suppression des comptes
  (un administrateur ne peut pas supprimer son propre compte).

## Sécurité
- Le chat est servi en HTTPS (voir plus haut). Restreins l'accès aux ports 443/8090
  à ton réseau d'administration.
- Le webhook n8n du chat est protégé par Basic Auth (voir « Workflow n8n ») ; seul le
  backend en connaît les identifiants. L'éditeur n8n (port 5678) reste à réserver aux
  postes d'administration.
- Les mots de passe sont hachés en bcrypt. `JWT_SECRET` (16 caractères minimum, sinon le
  backend refuse de démarrer) ne doit pas être partagé.
- En ligne de commande : `python create_user.py <identifiant> <mot_de_passe>` crée un compte
  ou change un mot de passe existant (pratique si plus personne ne peut se connecter).
