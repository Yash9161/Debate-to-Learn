import importlib.util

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


def make_app(db_path):
    cfg = Config(DATABASE_PATH=db_path, TESTING=True, SECRET_KEY="test-secret", SECRET_KEY_IS_EPHEMERAL=False)
    return create_app(cfg)


@pytest.fixture
def client(db_path):
    return make_app(db_path).test_client()
