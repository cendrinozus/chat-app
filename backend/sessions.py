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
_BLOCK = re.compile(r"^/(?:bloquer|block)\b\s*(\S*)\s*(\S*)\s*$", re.IGNORECASE)
_IPV4 = re.compile(r"^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}$")
_UNBLOCK = re.compile(r"^/(?:d[ée]bloquer|unblock)\b\s*(\S*)\s*$", re.IGNORECASE)
BLOCK_MODES = {"fortigate": "bloquer_ip_fortigate", "agent": "bloquer_ip_agent"}
UNBLOCK_ACTION = "debloquer"
# IP réservées, bloquées en permanence : jamais débloquées depuis le chat
# (même liste que IP_NON_DEBLOCABLES du nœud n8n « Préparer déblocage (chat) »).
IP_NON_DEBLOCABLES = {"192.0.2.255"}
USAGE_BLOCK = (
    "Usage : /bloquer <IP>. L'IP est ajoutée au groupe de blocage de la FortiGate et, si une "
    "alerte est chargée et que sa machine a un agent Wazuh, bloquée aussi sur cet agent. "
    "/debloquer <IP> annule un blocage ; /bloques affiche les IP bloquées sur la FortiGate."
)
USAGE_UNBLOCK = (
    "Usage : /debloquer <IP>. L'IP est retirée du groupe de blocage de la FortiGate et débloquée "
    "sur les agents Wazuh où elle avait été bloquée."
)


# Liste des IP bloquées sur la FortiGate : commande courte ou question en langage courant
# (« quelles IP sont bloquées ? », « affiche les IP bloquées sur le fortigate »...).
_LIST_CMD = re.compile(r"^/(?:bloqu[ée]e?s|blocages|blocked)\s*$", re.IGNORECASE)
_LIST_ASK = re.compile(
    r"(liste|affiche|montre|donne|voir|quel(?:le)?s?|combien|lesquelles).{0,40}\b(ip|adresses?)\b.{0,30}bloqu[ée]e?s"
    r"|\b(ip|adresses?)\s+(?:actuellement\s+|d[ée]j[aà]\s+)?bloqu[ée]e?s\s*(?:sur\s+(?:la\s+|le\s+)?forti\w*)?\s*\??$",
    re.IGNORECASE,
)


def is_list_blocks(message):
    return bool(_LIST_CMD.match(message) or _LIST_ASK.search(message))


def is_ipv4(value):
    return bool(_IPV4.match(value or ""))


def parse_block(message):
    """Reconnaît /bloquer <IP> [fortigate|agent].

    Renvoie None si ce n'est pas une commande de blocage, sinon (action, ip, erreur).
    """
    m = _BLOCK.match(message)
    if not m:
        return None
    ip, mode = m.group(1), (m.group(2) or "fortigate").lower()
    if not ip:
        return None, None, USAGE_BLOCK
    if not is_ipv4(ip):
        return None, None, f"« {ip} » n'est pas une adresse IPv4 valide. " + USAGE_BLOCK
    if mode not in BLOCK_MODES:
        return None, None, f"Mode « {mode} » inconnu. " + USAGE_BLOCK
    return BLOCK_MODES[mode], ip, None


def parse_unblock(message):
    """Reconnaît /debloquer <IP>. Renvoie None si ce n'est pas cette commande, sinon (ip, erreur)."""
    m = _UNBLOCK.match(message)
    if not m:
        return None
    ip = m.group(1)
    if not ip:
        return None, USAGE_UNBLOCK
    if not is_ipv4(ip):
        return None, f"« {ip} » n'est pas une adresse IPv4 valide. " + USAGE_UNBLOCK
    if ip in IP_NON_DEBLOCABLES:
        return None, f"L'IP {ip} est réservée et reste bloquée en permanence : déblocage refusé."
    return ip, None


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
