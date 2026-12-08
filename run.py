"""Start the DeepLearnEdu server.

    python run.py

Host/port/debug come from .env (HOST, PORT, FLASK_DEBUG). Initialize the
database first with: python database/init_db.py
"""
from backend.app import create_app
from backend.config import Config

if __name__ == "__main__":
    cfg = Config()
    create_app(cfg).run(host=cfg.HOST, port=cfg.PORT, debug=cfg.DEBUG)
