# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Player accounts. There is no administrator flag here to acquire."""
import hashlib
import hmac
import re
import secrets
from threading import BoundedSemaphore, Lock
from time import time
import unicodedata

from store import Refuse

SESSION_DAYS = 30
RESET_HOURS = 24
# No 0/O, 1/I/L or U, so a code survives being read aloud.
ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"
COMMON = set("""
password password1 password12 password123 passw0rd p@ssw0rd p@ssword qwertyui qwertyuiop qwerty12 qwerty123
qwer1234 1qaz2wsx 1qazxsw2 q1w2e3r4 q1w2e3r4t5 zxcvbnm1 zxcvbnm123 asdfghjk asdfghjkl asdf1234 zaq12wsx
abc12345 abc123456 abcd1234 abcdefgh a1234567 a12345678 a123456789 aa123456 aa12345678 aaa123456 qq123456
qq123456789 q123456789 w123456789 z123456789 as123456 asd123456 zxc123456 wang1234 iloveyou iloveyou1
woaini1314 woaini520 woaini521 woaini123 5201314a a5201314 1314520a sunshine princess football baseball superman
batman123 dragon123 master123 welcome1 letmein1 trustno1 admin123 admin1234 administrator civilization
civilization5 civ5civ5 civilization6 steam123 hextech1 hextechmayhem minecraft whatever starwars computer
""".split())


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).digest()


def code(length):
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def tidy(value):
    """Accept a typed code in lower case or with spaces and dashes."""
    return re.sub(r"[\s-]", "", value).upper()


# scrypt uses 16 MB for each guess. Bound the concurrent cost on a small server.
_hashing = BoundedSemaphore(2)


def _hash(password, salt):
    with _hashing:
        return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def _name(value):
    name = unicodedata.normalize("NFKC", value).strip()
    if not re.fullmatch(r"[\w-]{2,16}", name):
        raise Refuse("name_format")
    return name, name.casefold()


def _free(db, key, user=None):
    """Nobody can take a name that another player signs in with or is shown as."""
    for row in db.execute("SELECT id, name, key FROM users"):
        if row["id"] != user and key in (row["key"], row["name"].casefold()):
            raise Refuse("name_taken")


def _password(value, key):
    folded = value.casefold()
    if not 8 <= len(value) <= 128:
        raise Refuse("password_length")
    if folded in COMMON or value.isdigit() or len(set(folded)) < 4:
        raise Refuse("password_common")
    if key in folded:
        raise Refuse("password_name")
    return value


class Brake:
    """Slow repeated failures. A wait expires by itself, so nobody is locked out."""

    def __init__(self, free, ceiling):
        self.free, self.ceiling = free, ceiling
        self.rows, self.lock = {}, Lock()

    def check(self, *keys):
        now = time()
        with self.lock:
            wait = max((self.rows[k][1] - now for k in keys if k in self.rows), default=0)
        if wait > 0:
            raise Refuse("slow_down", 429, seconds=int(wait) + 1)

    def fail(self, *keys):
        now = time()
        with self.lock:
            if len(self.rows) > 10000:
                self.rows = {k: v for k, v in self.rows.items() if v[1] > now}
            for key in keys:
                count, until = self.rows.get(key, (0, now))
                # Forget old mistakes after a quiet hour.
                count = 1 if now - until > 3600 else count + 1
                wait = min(self.ceiling, 2 ** min(count - self.free, 20)) if count > self.free else 0
                self.rows[key] = count, now + wait

    def clear(self, *keys):
        with self.lock:
            for key in keys:
                self.rows.pop(key, None)


class Accounts:
    def __init__(self, store):
        self.store = store
        # Keep the shared address limit generous. Many homes share one address.
        self.by_name, self.by_address = Brake(5, 60), Brake(20, 300)
        self._nobody = secrets.token_bytes(16)

    def _open(self, db, user):
        """Start a session. The device mark lets this browser skip other people's failed guesses."""
        token = secrets.token_urlsafe(32)
        db.execute("DELETE FROM sessions WHERE seen < ?", (time() - SESSION_DAYS * 86400,))
        db.execute("INSERT INTO sessions VALUES (?,?,?)", (digest(token), user, time()))
        # Bound to the current password hash. A reset forgets every other device.
        return token, self._mark(db.execute("SELECT hash FROM users WHERE id=?", (user,)).fetchone())

    @staticmethod
    def _mark(row):
        return hmac.new(row["hash"], b"known device", hashlib.sha256).hexdigest()

    def _set_password(self, db, user, password):
        salt = secrets.token_bytes(16)
        db.execute("UPDATE users SET salt=?, hash=? WHERE id=?", (salt, _hash(password, salt), user))
        db.execute("DELETE FROM sessions WHERE user=?", (user,))
        db.execute("DELETE FROM resets WHERE user=?", (user,))

    def register(self, address, invite, name, password):
        self.by_address.check(address)
        name, key = _name(name)
        _password(password, key)
        invite = tidy(invite)
        with self.store.read() as db:
            row = db.execute("SELECT user FROM invites WHERE code=?", (invite,)).fetchone()
        if not row or row["user"] is not None:
            self.by_address.fail(address)
            raise Refuse("invite_unknown")
        salt = secrets.token_bytes(16)
        hashed = _hash(password, salt)
        with self.store.write() as db:
            _free(db, key)
            # The name that others see begins as the username. Both can change later.
            user = db.execute("INSERT INTO users (name,key,salt,hash,created) VALUES (?,?,?,?,?)",
                              (name, key, salt, hashed, time())).lastrowid
            # Two people can submit the same code at once. Only one row matches.
            if not db.execute("UPDATE invites SET user=?, used=? WHERE code=? AND user IS NULL",
                              (user, time(), invite)).rowcount:
                raise Refuse("invite_unknown")
            return self._open(db, user)

    def login(self, address, name, password, device=None):
        key = unicodedata.normalize("NFKC", name).strip().casefold()[:64]
        with self.store.read() as db:
            row = db.execute("SELECT id, salt, hash, disabled FROM users WHERE key=?", (key,)).fetchone()
        known = bool(row and device and hmac.compare_digest(device.encode(), self._mark(row).encode()))
        bucket = ("device" if known else "name", key)
        self.by_name.check(bucket)
        if not known:
            self.by_address.check(address)
        hashed = _hash(password[:128], row["salt"] if row else self._nobody)
        if not row or not hmac.compare_digest(hashed, row["hash"]):
            self.by_name.fail(bucket)
            self.by_address.fail(address)
            raise Refuse("login_wrong", 403)
        if row["disabled"]:
            raise Refuse("disabled", 403)
        self.by_name.clear(bucket)
        with self.store.write() as db:
            return self._open(db, row["id"])

    def session(self, token):
        if not token:
            return None
        now, key = time(), digest(token)
        with self.store.read() as db:
            row = db.execute("""SELECT users.id, users.name, users.key, sessions.seen FROM sessions
                JOIN users ON users.id = sessions.user WHERE sessions.hash=? AND NOT users.disabled""",
                             (key,)).fetchone()
        if not row or row["seen"] < now - SESSION_DAYS * 86400:
            return None
        if row["seen"] < now - 3600:
            with self.store.write() as db:
                db.execute("UPDATE sessions SET seen=? WHERE hash=?", (now, key))
        return dict(id=row["id"], name=row["name"], username=row["key"])

    def logout(self, token):
        with self.store.write() as db:
            db.execute("DELETE FROM sessions WHERE hash=?", (digest(token),))

    def _confirm(self, user, password):
        """An open page alone cannot change how a player signs in."""
        with self.store.read() as db:
            row = db.execute("SELECT key, salt, hash FROM users WHERE id=?", (user,)).fetchone()
        bucket = ("device", row["key"])
        self.by_name.check(bucket)
        if not hmac.compare_digest(_hash(password[:128], row["salt"]), row["hash"]):
            self.by_name.fail(bucket)
            raise Refuse("password_wrong", 403)
        return row["key"]

    def change_username(self, user, username, password):
        key = _name(username)[1]
        self._confirm(user, password)
        _password(password, key)
        with self.store.write() as db:
            _free(db, key, user)
            db.execute("UPDATE users SET key=? WHERE id=?", (key, user))

    def change_name(self, user, name):
        """The name that others see. Players in a match know each other by the names it began with."""
        name, key = _name(name)
        with self.store.write() as db:
            if db.execute("""SELECT 1 FROM members JOIN rooms ON rooms.id = members.room
                    WHERE members.user=? AND rooms.state='playing'""", (user,)).fetchone():
                raise Refuse("name_in_match", 409)
            _free(db, key, user)
            db.execute("UPDATE users SET name=? WHERE id=?", (name, user))

    def change_password(self, address, user, old, new):
        _password(new, self._confirm(user, old))
        with self.store.write() as db:
            self._set_password(db, user, new)
            return self._open(db, user)

    def reset(self, address, name, reset, password):
        self.by_address.check(address)
        key = unicodedata.normalize("NFKC", name).strip().casefold()
        _password(password, key)
        with self.store.write() as db:
            row = db.execute("""SELECT users.id, resets.hash FROM resets JOIN users ON users.id = resets.user
                WHERE users.key=? AND resets.expires>? AND NOT users.disabled""", (key, time())).fetchone()
            good = row and hmac.compare_digest(row["hash"], digest(tidy(reset)))
            if good:
                self._set_password(db, row["id"], password)
                opened = self._open(db, row["id"])
        if not good:
            self.by_address.fail(address)
            raise Refuse("reset_wrong", 403)
        self.by_name.clear(("name", key), ("device", key))
        return opened


# The functions below are only called from the separate administrator process.
def create_invites(store, count, note):
    codes = [code(12) for _ in range(count)]
    with store.write() as db:
        db.executemany("INSERT INTO invites (code,note,created) VALUES (?,?,?)",
                       [(c, note, time()) for c in codes])
    return codes


def revoke_invite(store, invite):
    with store.write() as db:
        if not db.execute("DELETE FROM invites WHERE code=? AND user IS NULL", (invite,)).rowcount:
            raise Refuse("invite_unknown")


def create_reset(store, user):
    value = code(12)
    with store.write() as db:
        if not db.execute("SELECT 1 FROM users WHERE id=?", (user,)).fetchone():
            raise Refuse("user_unknown", 404)
        db.execute("INSERT OR REPLACE INTO resets VALUES (?,?,?)", (user, digest(value), time() + RESET_HOURS * 3600))
    return value


def rename_user(store, user, name, username):
    """Also during a match, which shows the new name from its next map on."""
    (name, shown), key = _name(name), _name(username)[1]
    with store.write() as db:
        for value in {shown, key}:
            _free(db, value, user)
        if not db.execute("UPDATE users SET name=?, key=? WHERE id=?", (name, key, user)).rowcount:
            raise Refuse("user_unknown", 404)


def update_user(store, user, disabled, host):
    with store.write() as db:
        if not db.execute("UPDATE users SET disabled=?, host=? WHERE id=?", (disabled, host, user)).rowcount:
            raise Refuse("user_unknown", 404)
        if disabled:
            db.execute("DELETE FROM sessions WHERE user=?", (user,))
