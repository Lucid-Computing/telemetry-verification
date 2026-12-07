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


def test_static_uses_the_ready_made_gzip_copy(client, tmp_path):
    # the image holds <file>.json.gz beside the Replay data, so a crowd doesn't make the node compress it over and over
    import gzip

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from node.app import SiteStatic
    (tmp_path / "replay-data").mkdir()
    (tmp_path / "replay-data" / "a.json").write_text('{"x": "from the plain file"}')
    (tmp_path / "replay-data" / "a.json.gz").write_bytes(gzip.compress(b'{"x": "from the gz copy"}'))
    (tmp_path / "replay-data" / "b.json").write_text('{"x": 2}')
    site = FastAPI()
    site.mount("/static", SiteStatic(directory=tmp_path))
    c = TestClient(site)
    r = c.get("/static/replay-data/a.json", headers={"Accept-Encoding": "gzip"})
    assert r.json() == {"x": "from the gz copy"} and r.headers["content-encoding"] == "gzip" and r.headers["content-type"] == "application/json"
    again = c.get("/static/replay-data/a.json", headers={"Accept-Encoding": "gzip", "If-None-Match": r.headers["etag"]})
    assert again.status_code == 304
    assert c.get("/static/replay-data/a.json", headers={"Accept-Encoding": "identity"}).json() == {"x": "from the plain file"}
    assert c.get("/static/replay-data/b.json", headers={"Accept-Encoding": "gzip"}).json() == {"x": 2}   # no copy: the plain file
    assert c.get("/static/replay-data/none.json", headers={"Accept-Encoding": "gzip"}).status_code == 404


def test_static_cache_times(client):
    from node.app import static_cache
    assert static_cache("replay-data/p1b.json", live=True) == "public, max-age=600"
    assert static_cache("link-preview.png", live=True) == "public, max-age=3600"
    assert static_cache("nav.js", live=True) == "no-cache"
    assert static_cache("replay-data/p1b.json", live=False) == "no-store"
