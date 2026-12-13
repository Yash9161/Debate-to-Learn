"""Small network checks used when starting the server."""
from __future__ import annotations

import socket


def port_in_use(host: str, port: int, timeout: float = 0.5) -> bool:
    """True if something already accepts connections on host:port.

    On Windows a second server can bind the same port without an error (SO_REUSEADDR), and the browser then
    keeps talking to the first, older one. Checking before starting avoids two copies of the app running at once.
    A wildcard host (0.0.0.0, "::" or empty) is checked on the loopback address.
    """
    if host in ("", "0.0.0.0"):
        host = "127.0.0.1"
    elif host == "::":
        host = "::1"
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False
