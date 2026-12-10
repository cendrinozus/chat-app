"""Accès base de données : Postgres (prod, base n8n) ou MySQL (dev local).

Configuration, au choix :
  - DATABASE_URL, dont le schéma choisit le pilote :
      postgresql://user:pass@host:5432/base   ou   mysql://user:pass@host:3306/base
  - ou variables séparées (Postgres), sans souci des caractères spéciaux du mot de passe :
      DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD
"""
import os
from urllib.parse import urlparse, unquote

# En dev, charge backend/.env s'il existe (sans effet si python-dotenv est absent).
try:
    from dotenv import load_dotenv

    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
except ImportError:
    pass

DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not DATABASE_URL and not os.environ.get("DB_HOST"):
    raise RuntimeError("Configurer DATABASE_URL ou DB_HOST/DB_NAME/DB_USER/DB_PASSWORD")
_url = urlparse(DATABASE_URL)
IS_MYSQL = _url.scheme.startswith("mysql")


def connect():
    if IS_MYSQL:
        import pymysql

        return pymysql.connect(
            host=_url.hostname or "localhost",
            port=_url.port or 3306,
            user=unquote(_url.username or ""),
            password=unquote(_url.password or ""),
            database=_url.path.lstrip("/"),
            charset="utf8mb4",
        )
    import psycopg2

    if DATABASE_URL:
        return psycopg2.connect(DATABASE_URL)
    return psycopg2.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "5432")),
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ.get("DB_PASSWORD", ""),
    )


CREATE_USERS_TABLE = (
    """
    CREATE TABLE IF NOT EXISTS chat_users (
        id            INT AUTO_INCREMENT PRIMARY KEY,
        username      VARCHAR(150) UNIQUE NOT NULL,
        password_hash VARCHAR(255) NOT NULL,
        is_admin      BOOLEAN NOT NULL DEFAULT FALSE,
        created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """
    if IS_MYSQL
    else """
    CREATE TABLE IF NOT EXISTS chat_users (
        id            SERIAL PRIMARY KEY,
        username      TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        is_admin      BOOLEAN NOT NULL DEFAULT FALSE,
        created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """
)

CREATE_SESSIONS_TABLE = (
    """
    CREATE TABLE IF NOT EXISTS chat_sessions (
        session_id VARCHAR(191) PRIMARY KEY,
        user_id    INT NOT NULL,
        alert_ref  TEXT,
        history    MEDIUMTEXT,
        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_chat_sessions_user (user_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """
    if IS_MYSQL
    else """
    CREATE TABLE IF NOT EXISTS chat_sessions (
        session_id TEXT PRIMARY KEY,
        user_id    INTEGER NOT NULL,
        alert_ref  TEXT,
        history    TEXT,
        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
    """
)

UPSERT_USER = (
    "INSERT INTO chat_users (username, password_hash) VALUES (%s, %s) "
    + (
        "ON DUPLICATE KEY UPDATE password_hash = VALUES(password_hash)"
        if IS_MYSQL
        else "ON CONFLICT (username) DO UPDATE SET password_hash = EXCLUDED.password_hash"
    )
)

DEFAULT_ADMIN_USERNAME = os.environ.get("DEFAULT_ADMIN_USERNAME", "admin")
DEFAULT_ADMIN_PASSWORD = os.environ.get("DEFAULT_ADMIN_PASSWORD", "admin")


def ensure_schema():
    """Crée les tables, ajoute is_admin aux anciennes tables et crée le compte admin par défaut.

    Le compte admin n'est créé que s'il n'existe pas : un mot de passe déjà changé est conservé.
    """
    from passlib.hash import bcrypt

    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(CREATE_USERS_TABLE)
        cur.execute(CREATE_SESSIONS_TABLE)
        conn.commit()
        try:
            cur.execute("ALTER TABLE chat_users ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT FALSE")
            conn.commit()
        except Exception:
            conn.rollback()  # colonne déjà présente
            cur = conn.cursor()
        cur.execute("SELECT id FROM chat_users WHERE username = %s", (DEFAULT_ADMIN_USERNAME,))
        if cur.fetchone() is None:
            cur.execute(
                "INSERT INTO chat_users (username, password_hash, is_admin) VALUES (%s, %s, TRUE)",
                (DEFAULT_ADMIN_USERNAME, bcrypt.hash(DEFAULT_ADMIN_PASSWORD)),
            )
            print(f"Compte administrateur par défaut créé : {DEFAULT_ADMIN_USERNAME}")
        import sessions

        sessions.purge_old(cur)
        conn.commit()
        cur.close()
    finally:
        conn.close()
