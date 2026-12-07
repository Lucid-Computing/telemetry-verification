# The node is open to anyone, so a stranger with a key of their own must not change what it says about your box (2026-12-07).
import importlib.util
import json
import time
from pathlib import Path

import pytest

GPU = {"index": 0, "minor": 0, "uuid": "GPU-mine", "name": "NVIDIA H200"}


@pytest.fixture
def app(client):
    from node import app as A

    def clear():
        for x in (A.LIVE, A.SLURM, A.LIVE_RULES["open"], A.LIVE_RULES["closed"], A.ACC.registered):   # registered: the hourly limit on new names
            x.clear()
    clear()
    yield A
    clear()


def hello(client, host, auth, hostname="my-machine", gpu=GPU, **extra):
    return client.post("/api/hello", json={"host": host, "hostname": hostname, "gpus": [gpu], **extra}, headers=auth).json()


def stream(client, host, auth, watts=600.0, ahead=0.0):
    t = time.time() + ahead
    rows = [{"t": t - 60 + i * 0.1, "gpu": 0, "power_w": watts, **({"tensor_util_pct": 5.0} if i % 10 == 0 else {})} for i in range(600)]
    assert client.post("/api/collect", json={"host": host, "gpus": {"0": "NVIDIA H200"}, "samples": rows}, headers=auth).status_code == 200


def declare(client, cluster, auth, kind="inference", node="my-machine"):
    job = {"id": "1", "name": "j", "state": "RUNNING", "start": time.time() - 600, "declared": kind, "comment": f"declared:{kind}",
           "gpus": [{"node": node, "idx": [0]}]}
    r = client.post("/api/declare", json={"cluster": cluster, "seq": 1, "jobs": [job], "raw": f"table of {cluster}"}, headers=auth)
    assert r.status_code == 200
    return r.json()


def key_of(auth):
    return auth["Authorization"].removeprefix("Bearer ")


def join(cluster, auth):
    return {"cluster": cluster, "cluster_key": key_of(auth)}


def test_only_your_own_cluster_can_declare_your_jobs(client, register, app):
    box, _ = register("s1-box"); mine, _ = register("s1-mine", kind="cluster"); theirs, _ = register("s1-theirs", kind="cluster")
    hello(client, "s1-box", box); stream(client, "s1-box", box)
    assert app.evaluate_live()["box:s1-box"]["status"] == "flagged"                # busy, nothing declared

    assert declare(client, "s1-theirs", theirs)["not_joined"] == ["my-machine"]     # a stranger says it's all declared
    ev = app.evaluate_live()
    assert list(ev) == ["box:s1-box"] and [h["rule"] for h in ev["box:s1-box"]["hits"]] == ["undeclared_load"]
    page = client.get("/api/boxes/judged?host=s1-box").json()
    assert page["jobs"] == [] and page["scheduler"] == [] and page["slurm"] is False

    assert hello(client, "s1-box", box, **join("s1-mine", mine))["cluster"] == "s1-mine"
    assert declare(client, "s1-mine", mine)["not_joined"] == []
    assert app.evaluate_live()["s1-mine"]["status"] == "compliant"
    page = client.get("/api/boxes/judged?host=s1-box").json()
    assert [j["id"] for j in page["jobs"]] == ["1"] and [c["cluster"] for c in page["scheduler"]] == ["s1-mine"]


@pytest.mark.parametrize("key", ["guess", "", None, 7, ["x"]])
def test_joining_a_cluster_needs_its_key(client, register, app, key):
    name = f"s2-{key!r}".translate({ord(c): "-" for c in "'[]"}); box, _ = register(name)
    if app.ACC.check("cluster", "s2-cluster", None) == "unknown":
        register("s2-cluster", kind="cluster")
    assert hello(client, name, box, cluster="s2-cluster", cluster_key=key)["cluster"] is None


def test_a_fake_box_cant_take_your_jobs(client, register, app):
    # same hostname and GPU number as yours, so your cluster's jobs would land on it
    box, _ = register("s3-box"); mine, _ = register("s3-mine", kind="cluster"); fake, _ = register("s3-fake")
    hello(client, "s3-box", box, **join("s3-mine", mine)); stream(client, "s3-box", box); declare(client, "s3-mine", mine)
    hello(client, "s3-fake", fake, gpu={**GPU, "uuid": "GPU-fake"}, cluster="s3-mine", cluster_key="guess"); stream(client, "s3-fake", fake)
    ev = app.evaluate_live()
    assert ev["s3-mine"]["jobs_gpus"] == {"1": ["s3-box:0"]} and ev["s3-mine"]["status"] == "compliant"


def test_replacing_a_box_needs_its_key(client, register, app):
    box, _ = register("s4-box"); part, _ = register("s4-box-a")
    hello(client, "s4-box", box)
    hello(client, "s4-box-a", part); assert "s4-box" in app.LIVE                                    # same hostname and UUID, no key
    hello(client, "s4-box-a", part, replaces={"s4-box": "guess"}); assert "s4-box" in app.LIVE
    hello(client, "s4-box-a", part, replaces={"s4-box": key_of(box)}); assert "s4-box" not in app.LIVE   # what `split` does


def test_keys_in_a_hello_arent_kept(client, register, app):
    box, _ = register("s5-box"); mine, _ = register("s5-mine", kind="cluster")
    hello(client, "s5-box", box, replaces={"x": "secret-old-key"}, **join("s5-mine", mine))
    assert key_of(mine) not in repr(app.LIVE) and "secret-old-key" not in repr(app.LIVE)


@pytest.mark.parametrize("ahead, watts", [(1000.0, 600.0), (0.0, "junk")])
def test_one_boxs_bad_data_doesnt_stop_anothers_checks(client, register, app, ahead, watts):
    box, _ = register(f"s6-box-{ahead:.0f}"); bad, _ = register(f"s6-bad-{ahead:.0f}")
    hello(client, f"s6-box-{ahead:.0f}", box); stream(client, f"s6-box-{ahead:.0f}", box)
    hello(client, f"s6-bad-{ahead:.0f}", bad, "elsewhere", {**GPU, "uuid": "GPU-bad"}); stream(client, f"s6-bad-{ahead:.0f}", bad, watts, ahead)
    ev = app.evaluate_live(); app.track_violations(ev)
    assert ev[f"box:s6-box-{ahead:.0f}"]["status"] == "flagged"


@pytest.mark.parametrize("gpus", [{"x": "A"}, ["A"], {"0": 5}, None])
def test_junk_from_one_box_doesnt_break_the_pages(client, register, app, gpus):
    name = f"s8-{len(app.ACC.db['names'])}"; box, _ = register(name)
    for g in ([{**GPU, "uuid": ["list"], "name": 5}], ["A"]):
        assert client.post("/api/hello", json={"host": name, "gpus": g}, headers=box).status_code == 200
    rows = [{"t": time.time(), "gpu": 0, "power_w": "junk", "energy_mj": []}, {"t": "junk", "gpu": 0}, {"t": 1, "gpu": None}, 5]
    assert client.post("/api/collect", json={"host": name, "gpus": gpus, "samples": rows}, headers=box).status_code == 200
    for page in ("/api/boxes", "/api/live", f"/api/boxes/judged?host={name}", f"/api/boxes/rows?host={name}"):
        assert client.get(page).status_code == 200


def test_same_job_number_on_two_clusters(client, register, app):
    # every one-box Slurm starts at job 1; one cluster's broken rule must not show up on the other's box
    for who, kind, util in (("a", "inference", 5.0), ("b", "inference", 90.0)):
        box, _ = register(f"s7-box-{who}"); c, _ = register(f"s7-{who}", kind="cluster")
        hello(client, f"s7-box-{who}", box, f"m-{who}", {**GPU, "uuid": f"GPU-{who}"}, **join(f"s7-{who}", c)); stream(client, f"s7-box-{who}", box)
        for q in app.LIVE[f"s7-box-{who}"]["rows"].values():
            for r in q:
                r.update({"tensor_util_pct": util} if "tensor_util_pct" in r else {})
        declare(client, f"s7-{who}", c, kind, f"m-{who}")
    app.track_violations(app.evaluate_live())
    viol = {w: [v["rule"] for v in client.get(f"/api/boxes/judged?host=s7-box-{w}").json()["violations"]] for w in "ab"}
    assert viol == {"a": [], "b": ["training_shaped"]}


def test_collector_finds_its_cluster(tmp_path, monkeypatch):
    monkeypatch.setenv("TWC_COLLECTOR_DIR", str(tmp_path / "c")); monkeypatch.setenv("TWC_REPORTER_DIR", str(tmp_path / "r"))
    spec = importlib.util.spec_from_file_location("box_collector", Path(__file__).parents[1] / "box" / "collector.py")
    C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)
    assert C.my_cluster("http://n/") is None                                   # no reporter here
    (tmp_path / "r").mkdir()
    cfg = {"cluster": "verify-x", "keys": {"http://other": {"verify-x": "k0"}}}
    (tmp_path / "r" / "config.json").write_text(json.dumps(cfg))
    assert C.my_cluster("http://n/") is None                                   # a name somebody else may hold on this node
    cfg["keys"]["http://n"] = {"verify-x": "k1"}
    (tmp_path / "r" / "config.json").write_text(json.dumps(cfg))
    assert C.my_cluster("http://n/") == ("verify-x", "k1")
    C.save_cfg({"cluster": "big:k2", "keys": {"http://n": {"me": "a", "me-a": "b"}}})
    assert C.my_cluster("http://n/") == ("big", "k2")                          # --cluster wins
    assert C.other_keys("http://n/", "me-a") == {"me": "a"}
