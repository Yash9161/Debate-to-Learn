import importlib.util
import io

import pytest

from backend.app import create_app
from backend.config import PROJECT_ROOT, Config
from backend.database.db import connect
from backend.database.migrate import apply_migrations

TEST_PASSWORD = "test-only-sample-pw"


def _load_seed_module():
    spec = importlib.util.spec_from_file_location(
        "seed_sample_data", PROJECT_ROOT / "database" / "seed_sample_data.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def seed_mod():
    return _load_seed_module()


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "test.db"
    apply_migrations(path)
    return path


@pytest.fixture
def conn(db_path):
    c = connect(db_path)
    yield c
    c.close()


@pytest.fixture
def seeded_conn(conn, seed_mod):
    seed_mod.seed(conn, TEST_PASSWORD)
    return conn


def make_app(db_path, **overrides):
    # Uploads go to a temp folder next to the test DB, never into the project's uploads/.
    cfg = Config(DATABASE_PATH=db_path, TESTING=True, SECRET_KEY="test-secret", SECRET_KEY_IS_EPHEMERAL=False,
                 UPLOAD_DIR=db_path.parent / "uploads", **overrides)
    return create_app(cfg)


def make_pdf(pages: list[str], *, encrypt: bool = False) -> bytes:
    """Build a real PDF with one text block per page (empty string = blank page)."""
    import pymupdf
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_textbox(pymupdf.Rect(40, 40, 560, 800), text, fontsize=10)
    kwargs = {}
    if encrypt:
        kwargs = {"encryption": pymupdf.PDF_ENCRYPT_AES_256, "user_pw": "secret", "owner_pw": "owner"}
    data = doc.tobytes(**kwargs)
    doc.close()
    return data


@pytest.fixture
def client(db_path):
    return make_app(db_path).test_client()


# ---------------------------------------------------------------- signed-in clients
PW = "Correct-horse-1"


def new_client(app, ip="10.0.0.1"):
    c = app.test_client()
    c.environ_base["REMOTE_ADDR"] = ip
    return c


def csrf(client):
    return client.get("/api/auth/me").get_json()["csrf_token"]


def sign_in(app, username, password=PW):
    c = new_client(app)
    res = c.post("/api/auth/login", json={"username": username, "password": password},
                 headers={"X-CSRF-Token": csrf(c)})
    assert res.status_code == 200, res.get_json()
    return c


class Api:
    """Signed-in JSON client: api.get/post/patch/put/delete(path, body)."""

    def __init__(self, client):
        self.c = client

    def _send(self, method, path, body=None, **kw):
        headers = {} if method == "GET" else {"X-CSRF-Token": csrf(self.c)}
        return self.c.open(path, method=method, json=body, headers=headers, **kw)

    def get(self, path):
        return self._send("GET", path)

    def post(self, path, body=None):
        return self._send("POST", path, body if body is not None else {})

    def patch(self, path, body):
        return self._send("PATCH", path, body)

    def put(self, path, body):
        return self._send("PUT", path, body)

    def delete(self, path):
        return self._send("DELETE", path)

    def upload(self, path, data: bytes, filename="data.csv", form=None):
        payload = {"file": (io.BytesIO(data), filename), **(form or {})}
        return self.c.post(path, data=payload, content_type="multipart/form-data",
                           headers={"X-CSRF-Token": csrf(self.c)})


@pytest.fixture
def app3(db_path):
    """App with one user per role (no profiles)."""
    from backend.services.auth_service import create_user
    c = connect(db_path)
    for username, role in {"admin1": "admin", "fac1": "faculty", "stu1": "student"}.items():
        create_user(c, username=username, password=PW, role=role, full_name=f"{role} user")
    c.close()
    return make_app(db_path)


@pytest.fixture
def admin(app3):
    return Api(sign_in(app3, "admin1"))
