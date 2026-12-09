"""Small helpers called by run.bat (Windows setup). Run from the project folder:

    python -m backend.utils.setup_helper env           create .env from .env.example and fill SECRET_KEY if empty
    python -m backend.utils.setup_helper deps-changed  exit 0 if requirements-lock.txt changed since the last install
    python -m backend.utils.setup_helper deps-done     record that the current lock file is installed
    python -m backend.utils.setup_helper has-admin     exit 0 if the database has an active admin
    python -m backend.utils.setup_helper url           print the address the server will listen on
    python -m backend.utils.setup_helper model         print whether the embedding model folder is installed

Secrets are never printed.
"""
from __future__ import annotations

import hashlib
import secrets
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "requirements-lock.txt"
STAMP = ROOT / ".venv" / "deeplearnedu-deps.sha256"


def ensure_env(root: Path = ROOT) -> str:
    env, example = root / ".env", root / ".env.example"
    created = False
    if not env.exists():
        env.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
        created = True
    lines = env.read_text(encoding="utf-8").splitlines()
    filled = False
    for i, line in enumerate(lines):
        if line.strip() == "SECRET_KEY=" or line.strip() == "SECRET_KEY":
            lines[i] = "SECRET_KEY=" + secrets.token_hex(32)
            filled = True
    if filled:
        env.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if created:
        return "Created .env from .env.example with a new random SECRET_KEY."
    return "Filled the empty SECRET_KEY in .env." if filled else ".env already configured."


def _lock_hash() -> str:
    return hashlib.sha256(LOCK.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def deps_changed() -> bool:
    return not STAMP.exists() or STAMP.read_text(encoding="utf-8").strip() != _lock_hash()


def deps_done() -> None:
    STAMP.write_text(_lock_hash(), encoding="utf-8")


def has_admin() -> bool:
    from backend.config import Config
    db = Config().DATABASE_PATH
    if not Path(db).exists():
        return False
    conn = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    try:
        return conn.execute("SELECT 1 FROM users WHERE role = 'admin' AND is_active = 1 LIMIT 1").fetchone() is not None
    except sqlite3.Error:
        return False
    finally:
        conn.close()


def url() -> str:
    from backend.config import Config
    cfg = Config()
    host = "127.0.0.1" if cfg.HOST in ("0.0.0.0", "") else cfg.HOST
    return f"http://{host}:{cfg.PORT}"


def model_state() -> str:
    from backend.config import Config
    cfg = Config()
    folder = Path(cfg.MODEL_DIR)
    if (folder / "config.json").exists() and any(folder.glob("*.safetensors")):
        return f"Embedding model: installed in {folder.relative_to(ROOT) if folder.is_relative_to(ROOT) else folder}."
    if cfg.ALLOW_MODEL_DOWNLOAD:
        return ("Embedding model: not installed yet. It downloads (about 90 MB) the first time NPTEL matching runs "
                "or when an admin clicks Load now. Offline PCs: see docs/OFFLINE_MODEL.md.")
    return "Embedding model: NOT installed and downloads are off. Matching will not work until you copy it; see docs/OFFLINE_MODEL.md."


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else ""
    if cmd == "env":
        print(ensure_env())
        return 0
    if cmd == "deps-changed":
        return 0 if deps_changed() else 1
    if cmd == "deps-done":
        deps_done()
        return 0
    if cmd == "has-admin":
        return 0 if has_admin() else 1
    if cmd == "model":
        print(model_state())
        return 0
    if cmd == "url":
        print(url())
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
