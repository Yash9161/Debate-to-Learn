"""Start the DeepLearnEdu server.

    python run.py

Host/port/debug come from .env (HOST, PORT, FLASK_DEBUG). Initialize the
database first with: python database/init_db.py  (run.bat does all of this).
With DLE_OPEN_BROWSER=1 (set by run.bat) the browser opens once the server starts.
"""
import os
import threading
import webbrowser

from backend.app import create_app
from backend.config import Config

if __name__ == "__main__":
    cfg = Config()
    app = create_app(cfg)
    # Open the browser once (not again in the debug reloader's child process).
    if os.environ.get("DLE_OPEN_BROWSER") == "1" and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        host = "127.0.0.1" if cfg.HOST in ("0.0.0.0", "") else cfg.HOST
        threading.Timer(1.5, webbrowser.open, args=(f"http://{host}:{cfg.PORT}",)).start()
    app.run(host=cfg.HOST, port=cfg.PORT, debug=cfg.DEBUG)
