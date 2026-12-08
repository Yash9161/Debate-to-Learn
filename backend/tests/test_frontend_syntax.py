"""Catch JavaScript syntax errors in the frontend (found once only in the browser)."""
import shutil
import subprocess

import pytest

from backend.config import PROJECT_ROOT

JS_FILES = sorted((PROJECT_ROOT / "frontend" / "js").glob("*.js"))
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed; JavaScript syntax not checked")
@pytest.mark.parametrize("path", JS_FILES, ids=lambda p: p.name)
def test_javascript_parses(path):
    r = subprocess.run([NODE, "--check", str(path)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr


def test_every_script_tag_points_to_an_existing_file():
    import re
    for html in (PROJECT_ROOT / "frontend").rglob("*.html"):
        for src in re.findall(r'<script src="(/[^"]+)"', html.read_text(encoding="utf-8")):
            assert (PROJECT_ROOT / "frontend" / src.lstrip("/")).exists(), f"{html.name}: missing {src}"
