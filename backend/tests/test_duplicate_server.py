"""Starting a second copy of the app on a port that is already in use is refused with a clear message."""
import os
import socket
import subprocess
import sys
from pathlib import Path

from backend.utils.net import port_in_use

ROOT = Path(__file__).resolve().parents[2]


def _listening_socket():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    return s


def test_port_in_use_detects_a_listener_and_a_free_port():
    s = _listening_socket()
    port = s.getsockname()[1]
    try:
        assert port_in_use("127.0.0.1", port) is True
        assert port_in_use("0.0.0.0", port) is True          # wildcard host is checked on loopback
    finally:
        s.close()
    assert port_in_use("127.0.0.1", port) is False


def test_run_py_refuses_to_start_when_the_port_is_taken(tmp_path):
    s = _listening_socket()
    port = s.getsockname()[1]
    env = {**os.environ, "HOST": "127.0.0.1", "PORT": str(port), "DATABASE_PATH": str(tmp_path / "x.db"),
           "CATALOG_SCHEDULER": "0", "DLE_OPEN_BROWSER": "0"}
    env.pop("WERKZEUG_RUN_MAIN", None)
    try:
        res = subprocess.run([sys.executable, "run.py"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    finally:
        s.close()
    assert res.returncode == 3
    assert f"Port {port} is already in use" in res.stderr
