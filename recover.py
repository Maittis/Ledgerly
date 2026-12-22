"""Recover a trusted Ledgerly JSON export to a new offline SQLite database."""
import json
import os
from pathlib import Path
import sys
import secrets
from werkzeug.security import generate_password_hash


def populate(db,data):
    disabled=generate_password_hash(secrets.token_urlsafe(48))
    for row in data.get('business_types',[]):
        db.execute('insert into business_types(id,name) values(:id,:name)',row)
    for row in data["businesses"]:
        db.execute("insert into businesses values(:id,:name,:note)", row)
    for row in data["users"]:
        db.execute("insert into users(id,name,b,active,pw) values(:id,:name,:b,:active,:pw)",
                   dict(row, pw=disabled))
    for row in data["records"]:
        db.execute("insert into records(id,b,k,u,data,created) values(:id,:b,:k,:u,:data,:created)", row)
    for row in data.get("audit", []):
        db.execute("insert into audit values(:id,:stamp,:actor,:b,:event,:details,:device)", row)
    db.execute("update settings set threshold=? where id=1", (data["settings"][0]["threshold"],))

def recover(source, target):
    if os.getenv("DATABASE_URL") or os.getenv("RENDER"):
        raise SystemExit("Run offline without hosted database settings.")
    data = json.loads(Path(source).read_text(encoding="utf-8"))
    if data.get("format") != 1 or data.get("currency") != "ZMW":
        raise ValueError("Unknown Ledgerly backup")
    target = Path(target).resolve()
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    os.environ["LEDGER_DB"] = str(target)
    import server
    with server.connect() as db:
        populate(db,data)
    print("Recovered offline copy. Set LEDGER_DB to this file and run python server.py init.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python recover.py export.json new.sqlite")
    recover(*sys.argv[1:])
