import db

db.ensure_schema()
print("Tables chat_users et chat_sessions prêtes (%s)." % ("MySQL" if db.IS_MYSQL else "Postgres"))
