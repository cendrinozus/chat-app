import db

db.ensure_schema()
print("Table chat_users prête (%s)." % ("MySQL" if db.IS_MYSQL else "Postgres"))
