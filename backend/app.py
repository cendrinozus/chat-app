import os
import uuid
import datetime
import traceback
from functools import wraps

import jwt
import requests
from flask import Flask, request, jsonify
from flask_cors import CORS
from werkzeug.exceptions import HTTPException
from passlib.hash import bcrypt

import db as database
import sessions

JWT_SECRET = os.environ.get("JWT_SECRET", "")
if len(JWT_SECRET) < 16:
    # Un secret vide ou court permettrait de forger des jetons de session.
    raise RuntimeError("JWT_SECRET absent ou trop court (16 caractères minimum, ex. openssl rand -hex 32)")
N8N_CHAT_WEBHOOK_URL = os.environ.get("N8N_CHAT_WEBHOOK_URL", "").strip()
if not N8N_CHAT_WEBHOOK_URL:
    print("ATTENTION : N8N_CHAT_WEBHOOK_URL n'est pas définie, le chat ne pourra pas joindre n8n.", flush=True)
# Identifiants Basic Auth du nœud Chat Trigger : sans eux, n'importe quel poste joignant
# n8n pourrait appeler le webhook directement, sans passer par l'authentification du chat.
N8N_WEBHOOK_USER = os.environ.get("N8N_WEBHOOK_USER", "").strip()
N8N_WEBHOOK_PASSWORD = os.environ.get("N8N_WEBHOOK_PASSWORD", "")
N8N_AUTH = (N8N_WEBHOOK_USER, N8N_WEBHOOK_PASSWORD) if N8N_WEBHOOK_USER and N8N_WEBHOOK_PASSWORD else None
if not N8N_AUTH:
    print("ATTENTION : N8N_WEBHOOK_USER / N8N_WEBHOOK_PASSWORD non définies, le webhook n8n est appelé sans authentification.", flush=True)
TOKEN_TTL_HOURS = int(os.environ.get("TOKEN_TTL_HOURS", "8"))
# Une analyse par le LLM (Ollama sur CPU) peut prendre plusieurs minutes.
N8N_TIMEOUT = int(os.environ.get("N8N_TIMEOUT", "900"))
CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "*")

app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": CORS_ORIGINS.split(",")}})


@app.errorhandler(Exception)
def handle_unexpected(exc):
    """Toute exception non gérée renvoie un JSON lisible (au lieu de « Erreur serveur »)
    et sa trace complète va dans les logs du conteneur (docker compose logs soc-chat-api)."""
    if isinstance(exc, HTTPException):
        return jsonify({"error": exc.description}), exc.code
    traceback.print_exc()
    return jsonify({"error": f"erreur interne du backend : {type(exc).__name__}: {exc}"}), 500

# Table et compte admin par défaut (admin/admin) créés au démarrage si absents.
database.ensure_schema()

MIN_PASSWORD_LENGTH = 4


def db():
    return database.connect()


def make_token(user):
    payload = {
        "sub": user["id"],
        "username": user["username"],
        "is_admin": bool(user["is_admin"]),
        "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=TOKEN_TTL_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def auth_required(f):
    @wraps(f)
    def wrap(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return jsonify({"error": "non authentifié"}), 401
        try:
            request.user = jwt.decode(header[7:], JWT_SECRET, algorithms=["HS256"])
        except jwt.PyJWTError:
            return jsonify({"error": "session expirée"}), 401
        # Un compte supprimé perd l'accès immédiatement, même avec un jeton encore valide.
        conn = db()
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM chat_users WHERE id = %s", (request.user["sub"],))
        exists = cur.fetchone()
        cur.close()
        conn.close()
        if not exists:
            return jsonify({"error": "compte supprimé"}), 401
        return f(*args, **kwargs)
    return wrap


def admin_required(f):
    """Vérifie le rôle en base (et non dans le jeton) pour qu'un retrait de droits soit immédiat."""
    @wraps(f)
    @auth_required
    def wrap(*args, **kwargs):
        conn = db()
        cur = conn.cursor()
        cur.execute("SELECT is_admin FROM chat_users WHERE id = %s", (request.user["sub"],))
        row = cur.fetchone()
        cur.close()
        conn.close()
        if not row or not row[0]:
            return jsonify({"error": "réservé à l'administrateur"}), 403
        return f(*args, **kwargs)
    return wrap


@app.post("/api/login")
def login():
    data = request.get_json(force=True, silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    if not username or not password:
        return jsonify({"error": "identifiants manquants"}), 400
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT id, username, password_hash, is_admin FROM chat_users WHERE username = %s", (username,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row or not bcrypt.verify(password, row[2]):
        return jsonify({"error": "identifiant ou mot de passe invalide"}), 401
    user = {"id": row[0], "username": row[1], "is_admin": bool(row[3])}
    return jsonify({"token": make_token(user), "username": user["username"], "is_admin": user["is_admin"]})


@app.get("/api/me")
@auth_required
def me():
    return jsonify({"username": request.user["username"], "is_admin": request.user.get("is_admin", False)})


@app.post("/api/me/password")
@auth_required
def change_own_password():
    data = request.get_json(force=True, silent=True) or {}
    current = data.get("current_password") or ""
    new = data.get("new_password") or ""
    if len(new) < MIN_PASSWORD_LENGTH:
        return jsonify({"error": f"nouveau mot de passe trop court ({MIN_PASSWORD_LENGTH} caractères minimum)"}), 400
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT password_hash FROM chat_users WHERE id = %s", (request.user["sub"],))
    row = cur.fetchone()
    if not row or not bcrypt.verify(current, row[0]):
        cur.close()
        conn.close()
        return jsonify({"error": "mot de passe actuel incorrect"}), 400
    cur.execute("UPDATE chat_users SET password_hash = %s WHERE id = %s", (bcrypt.hash(new), request.user["sub"]))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"status": "ok"})


@app.get("/api/users")
@admin_required
def list_users():
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT id, username, is_admin, created_at FROM chat_users ORDER BY username")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify([
        {"id": r[0], "username": r[1], "is_admin": bool(r[2]), "created_at": r[3].isoformat() if r[3] else None}
        for r in rows
    ])


@app.post("/api/users")
@admin_required
def create_user():
    data = request.get_json(force=True, silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    is_admin = bool(data.get("is_admin"))
    if not username:
        return jsonify({"error": "identifiant manquant"}), 400
    if len(password) < MIN_PASSWORD_LENGTH:
        return jsonify({"error": f"mot de passe trop court ({MIN_PASSWORD_LENGTH} caractères minimum)"}), 400
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT id FROM chat_users WHERE username = %s", (username,))
    if cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"error": "cet identifiant existe déjà"}), 409
    cur.execute(
        "INSERT INTO chat_users (username, password_hash, is_admin) VALUES (%s, %s, %s)",
        (username, bcrypt.hash(password), is_admin),
    )
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"username": username, "is_admin": is_admin}), 201


@app.post("/api/users/<int:user_id>/password")
@admin_required
def reset_user_password(user_id):
    data = request.get_json(force=True, silent=True) or {}
    password = data.get("password") or ""
    if len(password) < MIN_PASSWORD_LENGTH:
        return jsonify({"error": f"mot de passe trop court ({MIN_PASSWORD_LENGTH} caractères minimum)"}), 400
    conn = db()
    cur = conn.cursor()
    cur.execute("UPDATE chat_users SET password_hash = %s WHERE id = %s", (bcrypt.hash(password), user_id))
    found = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()
    if not found:
        return jsonify({"error": "utilisateur introuvable"}), 404
    return jsonify({"status": "ok"})


@app.delete("/api/users/<int:user_id>")
@admin_required
def delete_user(user_id):
    # Interdit de supprimer son propre compte : il reste donc toujours au moins un administrateur.
    if user_id == request.user["sub"]:
        return jsonify({"error": "impossible de supprimer votre propre compte"}), 400
    conn = db()
    cur = conn.cursor()
    cur.execute("DELETE FROM chat_users WHERE id = %s", (user_id,))
    found = cur.rowcount
    sessions.delete_for_user(cur, user_id)
    conn.commit()
    cur.close()
    conn.close()
    if not found:
        return jsonify({"error": "utilisateur introuvable"}), 404
    return jsonify({"status": "ok"})


def call_n8n(session_id, message, metadata):
    """Envoie un message au Chat Trigger n8n et renvoie (texte de la réponse, None) ou (None, réponse d'erreur)."""
    if not N8N_CHAT_WEBHOOK_URL:
        return None, (jsonify({"error": "URL du webhook n8n non configurée (N8N_CHAT_WEBHOOK_URL / CHAT_N8N_WEBHOOK_URL)"}), 500)
    payload = {"action": "sendMessage", "sessionId": session_id, "chatInput": message, "metadata": metadata}
    try:
        r = requests.post(N8N_CHAT_WEBHOOK_URL, json=payload, auth=N8N_AUTH, timeout=(10, N8N_TIMEOUT))
        if r.status_code in (401, 403):
            return None, (jsonify({"error": "n8n refuse l'authentification du chat : vérifier CHAT_N8N_WEBHOOK_USER / "
                                            "CHAT_N8N_WEBHOOK_PASSWORD et l'identifiant Basic Auth du nœud Chat Trigger"}), 502)
        r.raise_for_status()
    except requests.ReadTimeout:
        return None, (jsonify({"error": f"l'analyse n'a pas abouti en {N8N_TIMEOUT // 60} min (workflow n8n trop long)"}), 504)
    except requests.RequestException as exc:
        return None, (jsonify({"error": f"n8n injoignable : {exc}"}), 502)

    try:
        body = r.json()
    except ValueError:
        body = {"output": r.text}
    output = None
    if isinstance(body, dict):
        output = body.get("output")
    elif isinstance(body, list) and body and isinstance(body[0], dict):
        output = body[0].get("output")
    # output peut être absent, vide, ou (selon le nœud final) un objet : on renvoie toujours une chaîne.
    if output is None or (isinstance(output, str) and not output.strip()):
        return "(réponse vide)", None
    return (output if isinstance(output, str) else str(output)), None


def is_admin_in_db(user_id):
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT is_admin FROM chat_users WHERE id = %s", (user_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return bool(row and row[0])


def session_key(data):
    # La session n8n est préfixée par l'id utilisateur : chaque analyste a son fil isolé.
    client_session = data.get("sessionId") or str(uuid.uuid4())
    return f'{request.user["sub"]}:{client_session}'


@app.post("/api/chat")
@auth_required
def chat():
    data = request.get_json(force=True, silent=True) or {}
    message = (data.get("message") or "").strip()
    if not message:
        return jsonify({"error": "message vide"}), 400
    session_id = session_key(data)

    # /bloquer <IP> [fortigate|agent] : rien n'est exécuté ici, le navigateur demande d'abord
    # une confirmation (comme les boutons Exécuter / Refuser du mail de validation).
    block = sessions.parse_block(message)
    if block is not None:
        action, ip, erreur = block
        if erreur:
            return jsonify({"output": erreur})
        if not is_admin_in_db(request.user["sub"]):
            return jsonify({"output": "Le blocage d'IP est réservé aux administrateurs du chat."})
        current_ref, _ = sessions.load(session_id)
        if action == "bloquer_ip_agent" and not current_ref:
            return jsonify({"output": "Le blocage sur un agent Wazuh utilise l'agent de l'alerte chargée : "
                                      "charge d'abord une alerte, ou bloque sur la FortiGate (/bloquer " + ip + ")."})
        cible = "la FortiGate (groupe de blocage)"
        if current_ref:
            cible += f" et sur l'agent Wazuh de l'alerte {current_ref}, s'il y en a un"
        return jsonify({
            "output": f"Bloquer l'IP {ip} sur {cible} ? Confirme ou refuse ci-dessous.",
            "confirm": {"action": action, "ip": ip},
        })

    # /debloquer <IP> : même principe, confirmation dans le navigateur avant toute action.
    unblock = sessions.parse_unblock(message)
    if unblock is not None:
        ip, erreur = unblock
        if erreur:
            return jsonify({"output": erreur})
        if not is_admin_in_db(request.user["sub"]):
            return jsonify({"output": "Le déblocage d'IP est réservé aux administrateurs du chat."})
        return jsonify({
            "output": f"Débloquer l'IP {ip} sur la FortiGate et sur les agents Wazuh où elle a été bloquée ? "
                      "Confirme ou refuse ci-dessous.",
            "confirm": {"action": sessions.UNBLOCK_ACTION, "ip": ip},
        })

    # Le contexte (alerte chargée, historique) est tenu ici et transmis à n8n à chaque message.
    current_ref, history = sessions.load(session_id)

    # Liste des IP bloquées sur la FortiGate : lecture seule, ouverte à tous les utilisateurs.
    # L'alerte chargée et l'historique sont conservés pour la suite de la conversation.
    if sessions.is_list_blocks(message):
        output, error = call_n8n(session_id, message, {
            "commande": "lister_blocages",
            "alertRef": None,
            "premier": False,
            "question": "",
            "history": [],
        })
        if error:
            return error
        history.append("Utilisateur: " + message)
        history.append("Analyste: " + output)
        sessions.save(session_id, request.user["sub"], current_ref, history)
        return jsonify({"output": output})
    alert_ref, premier, question = sessions.parse_message(message, current_ref)
    if premier:
        history = []
    output, error = call_n8n(session_id, message, {
        "alertRef": alert_ref,
        "premier": premier,
        "question": question,
        "history": history[-sessions.MAX_HISTORY:],
    })
    if error:
        return error

    if question:
        history.append("Utilisateur: " + question)
    history.append("Analyste: " + output)
    sessions.save(session_id, request.user["sub"], alert_ref, history)
    return jsonify({"output": output})


@app.post("/api/block")
@admin_required
def block_ip():
    """Exécute un blocage ou un déblocage confirmé dans le chat : le workflow n8n applique ses garde-fous puis agit."""
    data = request.get_json(force=True, silent=True) or {}
    action = data.get("action")
    ip = (data.get("ip") or "").strip()
    unblock = action == sessions.UNBLOCK_ACTION
    if not (unblock or action in sessions.BLOCK_MODES.values()) or not sessions.is_ipv4(ip):
        return jsonify({"error": "action ou IP invalide"}), 400
    if unblock and ip in sessions.IP_NON_DEBLOCABLES:
        return jsonify({"error": f"l'IP {ip} est réservée et ne peut pas être débloquée"}), 403
    session_id = session_key(data)
    alert_ref, history = sessions.load(session_id)
    if action == "bloquer_ip_agent" and not alert_ref:
        return jsonify({"error": "aucune alerte chargée pour désigner l'agent Wazuh"}), 400

    output, error = call_n8n(session_id, f"/{'debloquer' if unblock else 'bloquer'} {ip}", {
        "commande": "debloquer" if unblock else "bloquer",
        "action": action,
        "cible": ip,
        "demandeur": request.user["username"],
        "alertRef": alert_ref,
        "premier": False,
        "question": "",
        "history": history[-sessions.MAX_HISTORY:],
    })
    if error:
        return error
    history.append(f"Utilisateur: {'déblocage' if unblock else 'blocage'} de l'IP {ip} confirmé")
    history.append("Analyste: " + output)
    sessions.save(session_id, request.user["sub"], alert_ref, history)
    return jsonify({"output": output})


@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
