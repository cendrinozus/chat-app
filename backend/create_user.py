import sys

from passlib.hash import bcrypt

import db

if len(sys.argv) != 3:
    print("Usage : python create_user.py <identifiant> <mot_de_passe>")
    sys.exit(1)

username, password = sys.argv[1], sys.argv[2]
conn = db.connect()
cur = conn.cursor()
cur.execute(
    db.UPSERT_USER,
    (username, bcrypt.hash(password)),
)
conn.commit()
cur.close()
conn.close()
print(f"Utilisateur '{username}' créé ou mis à jour.")
