import os
import sqlite3
import secrets
from dotenv import load_dotenv

load_dotenv()
DB_PATH = os.getenv("DB_PATH", "yearbook.db")

def ensure_tables(db):
    db.execute("""
    CREATE TABLE IF NOT EXISTS invite_codes (
        code TEXT PRIMARY KEY,
        used INTEGER NOT NULL DEFAULT 0,
        used_at TEXT,
        used_ip TEXT
    );
    """)
    db.commit()

def gen_code():
    # AB12-CD34 style
    a = secrets.token_hex(2).upper()
    b = secrets.token_hex(2).upper()
    return f"{a}-{b}"

def main():
    import sys
    n = 10
    if len(sys.argv) >= 2:
        n = int(sys.argv[1])

    db = sqlite3.connect(DB_PATH)
    ensure_tables(db)

    created = []
    for _ in range(n):
        while True:
            code = gen_code()
            try:
                db.execute("INSERT INTO invite_codes (code, used) VALUES (?, 0)", (code,))
                db.commit()
                created.append(code)
                break
            except sqlite3.IntegrityError:
                continue

    print("\nCreated invite codes:")
    for c in created:
        print(c)
    print("\nShare links like:")
    print(f"http://127.0.0.1:5050/write?code={created[0]}")
    db.close()

if __name__ == "__main__":
    main()
