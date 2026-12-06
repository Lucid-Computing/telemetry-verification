# Smoke tests for the verification node: the site is public to read, a registered box can stream, and a recording round-trips.
import time

import pytest


@pytest.mark.parametrize("path", ["/healthz", "/overview", "/replay", "/byog", "/api/boxes", "/api/live", "/collector.py"])
def test_public_without_login(client, path):
    r = client.get(path, follow_redirects=False)
    assert r.status_code == 200, (path, r.status_code, r.headers.get("location"))


def test_no_login_page(client):
    assert client.get("/login").status_code == 404


def test_collector_script_is_served(client):
    assert b"def install" in client.get("/collector.py").content


def test_box_streams_and_records(client, register):
    host = "test-box"
    auth, code = register(host)
    token = client.post("/api/claim", json={"code": code}).json()["token"]   # the browser that opened the pairing link
    owner = {"X-Claim-Token": token}
    hello = {"host": host, "gpus": [{"index": 0, "name": "NVIDIA H200"}], "driver": "test"}
    assert client.post("/api/hello", json=hello, headers=auth).json()["ok"]
    assert client.post("/api/recordings/start", json={"host": host, "name": "smoke"}, headers=owner).json()["ok"]
    t0 = time.time()
    samples = [{"t": t0 + i * 0.1, "gpu": 0, "power_w": 500.0 + i, "tensor_util_pct": 30.0} for i in range(30)]
    r = client.post("/api/collect", json={"host": host, "gpus": {"0": "NVIDIA H200"}, "samples": samples}, headers=auth).json()
    assert r["ok"] and not r["need_hello"]

    boxes = client.get("/api/boxes").json()
    assert host in str(boxes)

    rec = client.post("/api/recordings/stop", json={"host": host}, headers=owner).json()["recording"]
    assert rec["name"] == "smoke" and rec["gpus"] == 1
    body = client.get(f"/api/recordings/{rec['id']}").json()
    assert body["s"]["power"][0][0] >= 500
    assert client.post(f"/api/recordings/{rec['id']}/delete", headers=owner).json()["ok"]
    assert client.get(f"/api/recordings/{rec['id']}").status_code == 404
