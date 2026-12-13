"""Staff logins, sessions and the clients each person may open."""
import argparse
import getpass
import hashlib
import hmac
import secrets
import time

from app import db

SESSION_SECONDS = 8 * 3600
MAX_FAILURES, WINDOW = 5, 300
_failures: dict[str, list[float]] = {}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
        candidate = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
        return hmac.compare_digest(candidate, bytes.fromhex(digest))
    except ValueError:
        return False


_NO_SUCH_USER = hash_password("no-such-user")


def _fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_user(con, username: str, password: str, client_names=(), is_admin=False):
    if len(password) < 8:
        raise ValueError("Passwords need at least 8 characters.")
    user_id = con.execute("INSERT INTO users(username, password_hash, is_admin) VALUES (?, ?, ?)",
                          (username.strip().lower(), hash_password(password), int(is_admin))).lastrowid
    for name in client_names:
        client = con.execute("SELECT id FROM clients WHERE name = ?", (name,)).fetchone()
        if not client:
            raise ValueError(f"There is no client named {name}.")
        con.execute("INSERT INTO user_clients(user_id, client_id) VALUES (?, ?)", (user_id, client["id"]))


def login(con, username: str, password: str):
    """Return a new session token, or None for a wrong password or too many recent failures."""
    name, now = username.strip().lower(), time.time()
    recent = [t for t in _failures.get(name, []) if now - t < WINDOW]
    if len(recent) >= MAX_FAILURES:
        return None
    user = con.execute("SELECT * FROM users WHERE username = ?", (name,)).fetchone()
    valid = verify_password(password, user["password_hash"] if user else _NO_SUCH_USER)
    if not (user and valid):
        _failures[name] = recent + [now]
        return None
    token = secrets.token_urlsafe(32)
    con.execute("DELETE FROM sessions WHERE expires < ?", (int(now),))
    con.execute("INSERT INTO sessions(token_hash, user_id, expires) VALUES (?, ?, ?)",
                (_fingerprint(token), user["id"], int(now) + SESSION_SECONDS))
    return token


def user_for_token(con, token: str):
    return con.execute("SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
                       "WHERE s.token_hash = ? AND s.expires > ?", (_fingerprint(token), int(time.time()))).fetchone()


def logout(con, token: str):
    con.execute("DELETE FROM sessions WHERE token_hash = ?", (_fingerprint(token),))


def allowed_client_ids(con, user) -> list[int]:
    if user["is_admin"]:
        return [r["id"] for r in con.execute("SELECT id FROM clients")]
    return [r["client_id"] for r in con.execute("SELECT client_id FROM user_clients WHERE user_id = ?",
                                                (user["id"],))]


def main():
    parser = argparse.ArgumentParser(description="Add a staff login.")
    parser.add_argument("username")
    parser.add_argument("--client", action="append", default=[], help="client name; repeat for several")
    parser.add_argument("--admin", action="store_true", help="may open every client")
    args = parser.parse_args()
    db.initialise()
    with db.connect() as con:
        create_user(con, args.username, getpass.getpass("Password (8+ characters): "), args.client, args.admin)
    print(f"Created {args.username.lower()}.")


if __name__ == "__main__":
    main()
