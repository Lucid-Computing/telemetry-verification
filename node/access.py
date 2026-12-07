"""Who may write to the node (2026-12-06, his go: "lock down the write endpoints").

Reading stays open to anyone. Writing needs one of three secrets:

  box key       Made by POST /api/boxes/register the first time a box (or a Slurm cluster) connects. The box keeps it in
                its own config file and sends it with every write (Authorization: Bearer <key>). Only the key that
                registered a name may post as that name, so nobody can pose as someone else's box.
                A box joins a Slurm cluster by sending that cluster's key in its hello; only the cluster it joined can
                declare its jobs (2026-12-07).
  claim token   Lets a browser control a box's recordings (start, stop, rename, delete). Got by opening the one-time
                pairing link the collector prints (/replay?claim=<code>) or by running `collector.py link` again.
  admin key     ADMIN_KEY in the environment (a Fly secret). Can do everything, including /api/reset.

Only hashes of keys and tokens are stored, in TWC_DATA_DIR/access.json (the Fly volume), so a restart or a deploy keeps
every box's identity. Names are first come, first served. What this can't stop: in an open demo anyone can register a
box of their own and send it made-up numbers. It shows up under its own name and can't touch anyone else's.
"""
import hashlib
import json
import os
import re
import secrets
import threading
import time
from collections import deque
from pathlib import Path

NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
CLAIM_TTL_S = 24 * 3600         # a pairing link works once, within a day
MAX_CLAIMS = 10                 # browsers paired to one box at a time; the oldest is dropped
REGISTER_PER_HOUR = 20          # new names per client address per hour
WRITES_PER_MIN = 900            # writes per client address per minute (a split box on two nodes sends ~8 a second)
MAX_BODY = 4 * 1024 * 1024      # bytes; a 1 s batch from 8 GPUs is ~20 KB, a Slurm report a few KB


def _h(secret):
    return hashlib.sha256(secret.encode()).hexdigest()


def valid_name(name):
    return isinstance(name, str) and bool(NAME_RE.fullmatch(name))


class Access:
    def __init__(self, path, admin_key=None):
        self.path, self.admin = Path(path), admin_key or None
        self.lock = threading.Lock()
        self.db = {"names": {}, "codes": {}}   # names: "box:<host>" / "cluster:<name>" -> {hash, created, claims: [hash]}
        if self.path.exists():
            try:
                self.db = json.loads(self.path.read_text())
            except Exception:
                pass
        self.recent = {}                         # client address -> deque of write times (last minute)
        self.registered = {}                     # client address -> deque of register times (last hour)

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.db))
        tmp.replace(self.path)

    # ------------------------------------------------------------ admin
    def is_admin(self, key):
        return bool(self.admin and key and secrets.compare_digest(key, self.admin))

    # ------------------------------------------------------------ names and keys
    def suggest(self, kind, name):
        for i in range(2, 100):
            alt = f"{name[:58]}-{i}"
            if f"{kind}:{alt}" not in self.db["names"]:
                return alt
        return None

    def register(self, kind, name):
        """A new key for an unused name: (key, claim code) or (None, None) if the name is taken."""
        with self.lock:
            k = f"{kind}:{name}"
            if k in self.db["names"]:
                return None, None
            key = secrets.token_urlsafe(32)
            self.db["names"][k] = {"hash": _h(key), "created": time.time(), "claims": []}
            code = self._new_code(k)
            self._save()
            return key, code

    def check(self, kind, name, key):
        """'ok', 'unknown' (name never registered here) or 'wrong' (registered with another key)."""
        rec = self.db["names"].get(f"{kind}:{name}")
        if not rec:
            return "unknown"
        return "ok" if isinstance(key, str) and key and secrets.compare_digest(_h(key), rec["hash"]) else "wrong"

    # ------------------------------------------------------------ pairing browsers (claim codes -> tokens)
    def _new_code(self, k):
        code = "-".join(secrets.token_hex(2).upper() for _ in range(3))   # e.g. 7KQ2-M9XD-31AF: easy to read and type
        now = time.time()
        self.db["codes"] = {c: v for c, v in self.db["codes"].items() if v["exp"] > now}
        self.db["codes"][_h(code)] = {"name": k, "exp": now + CLAIM_TTL_S}
        return code

    def new_code(self, kind, name):
        with self.lock:
            code = self._new_code(f"{kind}:{name}")
            self._save()
            return code

    def claim(self, code):
        """Swap a one-time code for a browser token: (name, token) or (None, None)."""
        with self.lock:
            c = self.db["codes"].pop(_h(str(code).strip().upper()), None)
            if not c or c["exp"] < time.time() or c["name"] not in self.db["names"]:
                self._save()
                return None, None
            token = secrets.token_urlsafe(24)
            rec = self.db["names"][c["name"]]
            rec["claims"] = (rec["claims"] + [_h(token)])[-MAX_CLAIMS:]
            self._save()
            return c["name"].split(":", 1)[1], token

    def owns(self, host, token):
        rec = self.db["names"].get(f"box:{host}")
        return bool(rec and token and _h(token) in rec["claims"])

    # ------------------------------------------------------------ rate limits
    def _allow(self, store, ip, limit, window):
        now = time.time()
        q = store.setdefault(ip, deque())
        while q and q[0] < now - window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True

    def allow_write(self, ip):
        return self._allow(self.recent, ip, WRITES_PER_MIN, 60)

    def allow_register(self, ip):
        return self._allow(self.registered, ip, REGISTER_PER_HOUR, 3600)


def bearer(request):
    """The key in 'Authorization: Bearer <key>', or None."""
    v = request.headers.get("authorization", "")
    return v[7:].strip() if v.lower().startswith("bearer ") else None


def client_ip(request):
    return request.headers.get("fly-client-ip") or (request.client.host if request.client else "?")


def from_env(data_dir):
    return Access(Path(data_dir) / "access.json", os.environ.get("ADMIN_KEY"))
