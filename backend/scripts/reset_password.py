"""Set a new password for an existing ValueLine account.

    cd backend && .venv/bin/python -m scripts.reset_password you@example.com

The password is read with getpass (not echoed, not stored in shell history)
and saved as a bcrypt hash, the same way sign-up does it.
"""
from __future__ import annotations

import getpass
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.security import hash_password  # noqa: E402

DB = Path(__file__).resolve().parent.parent / "data" / "valueline.db"


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python -m scripts.reset_password <email>")
        return 2
    email = sys.argv[1].strip().lower()
    con = sqlite3.connect(DB)
    row = con.execute("select id from users where lower(email) = ?", [email]).fetchone()
    if row is None:
        print(f"No account with email {email}.")
        return 1
    pw = getpass.getpass("New password (8+ characters): ")
    if len(pw) < 8:
        print("Password must be at least 8 characters.")
        return 1
    if pw != getpass.getpass("Repeat: "):
        print("Passwords don't match.")
        return 1
    con.execute("update users set password_hash = ? where id = ?", [hash_password(pw), row[0]])
    con.commit()
    print(f"Password updated for {email}. Sign in at http://localhost:3100/login")
    return 0


if __name__ == "__main__":
    sys.exit(main())
