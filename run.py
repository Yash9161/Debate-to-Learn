"""Start the DeepLearnEdu server.

    python run.py

Host/port/debug come from .env (HOST, PORT, FLASK_DEBUG). Initialize the
database first with: python database/init_db.py  (run.bat does all of this).
With DLE_OPEN_BROWSER=1 (set by run.bat) the browser opens once the server starts.
While it runs, a background scheduler collects the course catalogue when it is due
(see the admin "Course catalogue" page); set CATALOG_SCHEDULER=0 in .env to turn it off.
"""
import os
import threading
import webbrowser

from backend.app import create_app
from backend.config import Config

if __name__ == "__main__":
    cfg = Config()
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
