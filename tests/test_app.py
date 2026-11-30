# Smoke tests for the verification node: the site is public, a box can connect and stream, and a recording round-trips.
import os
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    os.environ["TWC_DATA_DIR"] = str(tmp_path_factory.mktemp("data"))   # read when node.app is imported
    sys.path.insert(0, str(ROOT))
    from node.app import app
    with TestClient(app) as c:
        yield c


@pytest.mark.parametrize("path", ["/healthz", "/overview", "/replay", "/byog", "/api/boxes", "/api/live", "/collector.py"])
def test_public_without_login(client, path):
    r = client.get(path, follow_redirects=False)
    assert r.status_code == 200, (path, r.status_code, r.headers.get("location"))


def test_no_login_page(client):
    assert client.get("/login").status_code == 404


def test_collector_script_is_served(client):
    assert b"def install" in client.get("/collector.py").content


def test_box_streams_and_records(client):
    host = "test-box"
    hello = {"host": host, "gpus": [{"index": 0, "name": "NVIDIA H200"}], "driver": "test"}
    assert client.post("/api/hello", json=hello).json()["ok"]
    assert client.post("/api/recordings/start", json={"host": host, "name": "smoke"}).json()["ok"]
    t0 = time.time()
    samples = [{"t": t0 + i * 0.1, "gpu": 0, "power_w": 500.0 + i, "tensor_util_pct": 30.0} for i in range(30)]
    r = client.post("/api/collect", json={"host": host, "gpus": {"0": "NVIDIA H200"}, "samples": samples}).json()
    assert r["ok"] and not r["need_hello"]

    boxes = client.get("/api/boxes").json()
    assert host in str(boxes)

    rec = client.post("/api/recordings/stop", json={"host": host}).json()["recording"]
    assert rec["name"] == "smoke" and rec["gpus"] == 1
    body = client.get(f"/api/recordings/{rec['id']}").json()
    assert body["s"]["power"][0][0] >= 500
    assert client.post(f"/api/recordings/{rec['id']}/delete").json()["ok"]
    assert client.get(f"/api/recordings/{rec['id']}").status_code == 404
