"""The project must run from any folder on another Windows PC: no machine-specific paths."""
import re
import subprocess
from pathlib import Path

import pytest

from backend.utils import setup_helper

ROOT = Path(__file__).resolve().parents[2]
ABSOLUTE = re.compile(r"[A-Za-z]:[\\/](Users|Documents and Settings|DeepLearnEdu|Program Files|Windows|Python\d)"
                      r"|/home/[a-z]|/Users/[A-Za-z]|AppData[\\/]")


def project_files():
    try:
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout.splitlines()
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git is not available")
    return [ROOT / f for f in out if "assets/vendor/" not in f]


def test_no_absolute_paths_in_project_files():
    hits = []
    for p in project_files():
        if p.suffix.lower() in (".png", ".jpg", ".ico", ".pdf", ".db", ".xlsx") or not p.is_file():
            continue
        for n, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if ABSOLUTE.search(line):
                hits.append(f"{p.relative_to(ROOT)}:{n}: {line.strip()[:80]}")
    assert not hits, hits


def test_batch_files_have_crlf_line_endings():
    for p in ROOT.glob("*.bat"):
        data = p.read_bytes()
        assert data.count(b"\n") == data.count(b"\r\n"), p.name


def test_lock_file_pins_every_direct_requirement():
    lock = {l.split("==")[0].lower() for l in (ROOT / "requirements-lock.txt").read_text(encoding="utf-8").splitlines()
            if "==" in l and not l.startswith("#")}
    direct = [l.split("==")[0].lower() for l in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
              if "==" in l and not l.startswith("#")]
    assert direct and all(d in lock for d in direct), [d for d in direct if d not in lock]


def test_env_helper_creates_and_fills_secret(tmp_path):
    (tmp_path / ".env.example").write_text("SECRET_KEY=\nPORT=5000\n", encoding="utf-8")
    assert "Created" in setup_helper.ensure_env(tmp_path)
    text = (tmp_path / ".env").read_text(encoding="utf-8")
    key = re.search(r"^SECRET_KEY=(\w+)$", text, re.M).group(1)
    assert len(key) == 64 and "PORT=5000" in text
    assert setup_helper.ensure_env(tmp_path) == ".env already configured."       # never overwritten
    assert (tmp_path / ".env").read_text(encoding="utf-8") == text
