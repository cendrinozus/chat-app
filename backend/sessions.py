"""Contexte des conversations : alerte chargée et historique, par session.

Le contexte est conservé ici (table chat_sessions) et envoyé à n8n avec chaque message,
dans le champ « metadata ». Le workflow n8n ne garde donc plus d'état : plusieurs
conversations ou alertes traitées en même temps ne s'écrasent plus.
"""
import datetime
import json
import re

import db as database

MAX_HISTORY = 12          # tours conservés (questions et réponses)
RETENTION_DAYS = 30       # sessions inactives supprimées au démarrage

_IP = re.compile(r"^(\d{1,3}\.){3}\d{1,3}$")
_NUM = re.compile(r"^\d{1,10}$")
_FIELD = re.compile(r"^[a-z0-9_.]+:\S", re.IGNORECASE)
_LOAD = re.compile(r"^/load\s+", re.IGNORECASE)


def parse_message(message, current_ref):
    """Reconnaît une référence d'alerte : /load <ref>, une IP, un numéro de règle, ou champ:valeur.

    Renvoie (référence d'alerte, premier message de l'alerte ?, question).
    """
    if _LOAD.match(message):
        return _LOAD.sub("", message).strip(), True, ""
    if _NUM.match(message) or _IP.match(message) or _FIELD.match(message):
        return message, True, ""
    return current_ref, False, message


def load(session_id):
    conn = database.connect()
    try:
        cur = conn.cursor()
        cur.execute("SELECT alert_ref, history FROM chat_sessions WHERE session_id = %s", (session_id,))
        row = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    if not row:
        return None, []
    try:
        history = json.loads(row[1] or "[]")
    except ValueError:
        history = []
    return row[0], history


def save(session_id, user_id, alert_ref, history):
    history = history[-MAX_HISTORY:]
    conn = database.connect()
    try:
        cur = conn.cursor()
        data = json.dumps(history, ensure_ascii=False)
        cur.execute("SELECT 1 FROM chat_sessions WHERE session_id = %s", (session_id,))
        if cur.fetchone():
            cur.execute(
                "UPDATE chat_sessions SET alert_ref = %s, history = %s, updated_at = CURRENT_TIMESTAMP "
                "WHERE session_id = %s",
                (alert_ref, data, session_id),
            )
        else:
            cur.execute(
                "INSERT INTO chat_sessions (session_id, user_id, alert_ref, history) VALUES (%s, %s, %s, %s)",
                (session_id, user_id, alert_ref, data),
            )
        conn.commit()
        cur.close()
    finally:
        conn.close()


def delete_for_user(cur, user_id):
    cur.execute("DELETE FROM chat_sessions WHERE user_id = %s", (user_id,))


def purge_old(cur):
    cutoff = datetime.datetime.utcnow() - datetime.timedelta(days=RETENTION_DAYS)
    cur.execute("DELETE FROM chat_sessions WHERE updated_at < %s", (cutoff,))
