"""Start the DeepLearnEdu server.

    python run.py

Host/port/debug come from .env (HOST, PORT, FLASK_DEBUG). Initialize the
database first with: python database/init_db.py  (run.bat does all of this).
With DLE_OPEN_BROWSER=1 (set by run.bat) the browser opens once the server starts.
While it runs, a background scheduler collects the course catalogue when it is due
(see the admin "Course catalogue" page); set CATALOG_SCHEDULER=0 in .env to turn it off.
"""
import os
import sys
import threading
import webbrowser

from backend.app import create_app
from backend.config import Config

if __name__ == "__main__":
    cfg = Config()
    # Refuse to start a second copy: on Windows it would bind the same port silently while the browser keeps
    # talking to the old copy (old code, e.g. "method not allowed" on new API routes). The debug reloader's child
    # process skips this check, because its parent is the one holding the port.
    if os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        from backend.utils.net import port_in_use
        if port_in_use(cfg.HOST, cfg.PORT):
            print(f"\nPort {cfg.PORT} is already in use: DeepLearnEdu (or another program) is already running there.\n"
                  f"Close the other DeepLearnEdu window (or press Ctrl+C in it), then start again.\n"
                  f"To run a second copy on purpose, set a different PORT in .env.", file=sys.stderr)
            sys.exit(3)   # run.bat keeps its window open on exit code 3
    app = create_app(cfg)
    serving_process = not cfg.DEBUG or os.environ.get("WERKZEUG_RUN_MAIN") == "true"
    # Scheduled catalogue collection (NPTEL, MIT OCW) while the app runs. CATALOG_SCHEDULER=0 in .env turns it off.
    if serving_process and os.environ.get("CATALOG_SCHEDULER", "1").strip() != "0":
        from backend.services.catalog_runner import start_scheduler
        start_scheduler(app)
    # Open the browser once (not again in the debug reloader's child process).
    if os.environ.get("DLE_OPEN_BROWSER") == "1" and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        host = "127.0.0.1" if cfg.HOST in ("0.0.0.0", "") else cfg.HOST
        threading.Timer(1.5, webbrowser.open, args=(f"http://{host}:{cfg.PORT}",)).start()
    app.run(host=cfg.HOST, port=cfg.PORT, debug=cfg.DEBUG)
