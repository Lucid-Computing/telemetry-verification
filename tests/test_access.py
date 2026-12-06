# The write lock-down (node/access.py, 2026-12-06): reads stay open, every write needs the right key.
import time

ADMIN = {"X-Admin-Key": "test-admin-key"}


def samples(n=10):
    t0 = time.time()
    return [{"t": t0 + i * 0.1, "gpu": 0, "power_w": 300.0} for i in range(n)]


def collect(client, host, headers=None):
    return client.post("/api/collect", json={"host": host, "gpus": {"0": "NVIDIA H200"}, "samples": samples()}, headers=headers or {})


def test_reads_stay_open(client, register):
    for path in ("/api/boxes", "/api/live", "/replay"):
        assert client.get(path).status_code == 200


def test_unregistered_box_is_refused(client, register):
    r = collect(client, "nobody-box")
    assert r.status_code == 401 and r.json()["need_register"]


def test_only_the_registering_key_may_post(client, register):
    auth, _ = register("owned-box")
    assert collect(client, "owned-box", auth).status_code == 200
    other, _ = register("other-box")
    assert collect(client, "owned-box", other).status_code == 403          # someone else's key
    assert collect(client, "owned-box", {"Authorization": "Bearer guess"}).status_code == 403
    assert client.post("/api/hello", json={"host": "owned-box"}, headers=other).status_code == 403


def test_names_are_first_come(client, register):
    register("taken-box")
    r = client.post("/api/boxes/register", json={"name": "taken-box"})
    assert r.status_code == 409 and r.json()["suggest"] == "taken-box-2"


def test_bad_names_are_refused(client, register):
    for bad in ("", "../etc", "a" * 65, "has space", "-dash"):
        assert client.post("/api/boxes/register", json={"name": bad}).status_code == 400


def test_reset_needs_the_admin_key(client, register):
    assert client.post("/api/reset").status_code == 403
    auth, _ = register("reset-box")
    assert client.post("/api/reset", headers=auth).status_code == 403      # a box key isn't enough
    assert client.post("/api/reset", headers=ADMIN).json()["ok"]


def test_recordings_belong_to_their_box(client, register):
    auth, code = register("rec-box")
    owner = {"X-Claim-Token": client.post("/api/claim", json={"code": code}).json()["token"]}
    _, other_code = register("rec-other")
    stranger = {"X-Claim-Token": client.post("/api/claim", json={"code": other_code}).json()["token"]}
    client.post("/api/hello", json={"host": "rec-box", "gpus": [{"index": 0, "name": "NVIDIA H200"}]}, headers=auth)
    assert client.post("/api/recordings/start", json={"host": "rec-box"}).status_code == 403         # no token
    assert client.post("/api/recordings/start", json={"host": "rec-box"}, headers=stranger).status_code == 403
    assert client.post("/api/recordings/start", json={"host": "rec-box", "name": "mine"}, headers=owner).json()["ok"]
    collect(client, "rec-box", auth)
    rec = client.post("/api/recordings/stop", json={"host": "rec-box"}, headers=owner).json()["recording"]
    rid = rec["id"]
    assert client.post(f"/api/recordings/{rid}/rename", json={"name": "x"}, headers=stranger).status_code == 403
    assert client.post(f"/api/recordings/{rid}/delete", headers=stranger).status_code == 403
    assert client.post(f"/api/recordings/{rid}/delete").status_code == 403
    assert client.post(f"/api/recordings/{rid}/rename", json={"name": "renamed"}, headers=owner).json()["recording"]["name"] == "renamed"
    assert client.post(f"/api/recordings/{rid}/delete", headers=ADMIN).json()["ok"]                  # admin may too


def test_pairing_codes_work_once(client, register):
    auth, code = register("pair-box")
    assert client.post("/api/claim", json={"code": code}).status_code == 200
    assert client.post("/api/claim", json={"code": code}).status_code == 404   # used up
    fresh = client.post("/api/boxes/link", json={"host": "pair-box"}, headers=auth).json()["claim"]
    assert client.post("/api/claim", json={"code": fresh.lower()}).status_code == 200   # case doesn't matter


def test_link_needs_the_box_key(client, register):
    register("link-box")
    assert client.post("/api/boxes/link", json={"host": "link-box"}).status_code == 403


def test_declarations_need_the_cluster_key(client, register):
    body = {"cluster": "verify-test", "seq": 1, "jobs": []}
    assert client.post("/api/declare", json=body).status_code == 401
    auth, _ = register("verify-test", kind="cluster")
    assert client.post("/api/declare", json=body, headers=auth).status_code == 200


def test_oversized_requests_are_refused(client, register):
    r = client.post("/api/collect", content=b"x" * (4 * 1024 * 1024 + 1), headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_keys_survive_a_restart(tmp_path):
    import access
    a = access.Access(tmp_path / "access.json")
    key, _ = a.register("box", "persist-box")
    b = access.Access(tmp_path / "access.json")          # a new process reading the same file
    assert b.check("box", "persist-box", key) == "ok" and b.check("box", "persist-box", "nope") == "wrong"
    assert "hash" in (tmp_path / "access.json").read_text() and key not in (tmp_path / "access.json").read_text()
