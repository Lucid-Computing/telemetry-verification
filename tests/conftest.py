# Shared by the test modules: one app (with a throwaway data folder and a known admin key) and a helper that registers a box.
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def client(tmp_path_factory):
    os.environ["TWC_DATA_DIR"] = str(tmp_path_factory.mktemp("data"))   # read when node.app is imported
    os.environ["ADMIN_KEY"] = "test-admin-key"
    sys.path.insert(0, str(ROOT))
    from node.app import app
    with TestClient(app) as c:
        yield c



@pytest.fixture
def register(client):
    def reg(name, kind="box"):
        r = client.post("/api/boxes/register", json={"kind": kind, "name": name})
        assert r.status_code == 200, r.text
        d = r.json()
        return {"Authorization": f"Bearer {d['key']}"}, d["claim"]
    return reg
