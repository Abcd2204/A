import pytest
from fastapi.testclient import TestClient

from backend.app import app
from research import DEFAULTS
from research.registry import trial


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QF_HOME", str(tmp_path))
    monkeypatch.delenv("QF_STOP_TOKEN", raising=False)
    return TestClient(app, base_url="http://localhost")


def test_synthetic_api(client):
    config = DEFAULTS | {"end": "2020-06-01"}
    r = client.post("/api/run", json=config)
    assert r.status_code == 200 and r.json()["source"] == "synthetic"
    assert r.headers["cache-control"] == "no-store"
    rid = r.json()["id"]
    assert client.get("/api/history/" + rid).json() == r.json()
    prop = client.post("/api/prop/" + rid).json()
    assert prop["simulation"]["source"] == "synthetic_or_unverified"
    assert prop["official_screen"]["probabilities"] is None
    hidden = trial("csv", {}, "hidden", lambda: {})
    assert client.get("/api/history/" + hidden["id"]).status_code == 404
    assert len(client.get("/api/history").json()) == 1
    assert client.post("/api/run", json=config | {"mode": "live"}).status_code == 422
    assert (
        client.post("/api/run", json=config, headers={"sec-fetch-site": "cross-site"}).status_code
        == 403
    )
    assert client.get("/api/demo", headers={"host": "attacker.invalid"}).status_code == 400
    assert client.post("/api/run", content="x" * 9000).status_code == 413


def test_stop_local_only(client, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert client.post("/api/stop").status_code == 403
    token = "t" * 40
    monkeypatch.setenv("QF_STOP_TOKEN", token)
    assert client.post("/api/stop", headers={"Authorization": "Bearer wrong"}).status_code == 403
    assert client.get("/api/status").json() == {"halted": False}
    assert client.post("/api/stop", headers={"Authorization": "Bearer " + token}).json() == {
        "halted": True
    }
    assert client.get("/api/status").json() == {"halted": True}


def test_operator_selected_panel(client, tmp_path, monkeypatch):
    from research.pipeline import dataset
    from research import Run
    from data.storage import save_daily

    cfg = Run(**(DEFAULTS | dict(end="2021-12-31")))
    panel = dataset(cfg)
    data = tmp_path / "fixture.parquet"
    save_daily(panel, data)
    path = tmp_path / "config.json"
    path.write_text(cfg.model_dump_json())
    monkeypatch.setenv("QF_CONFIG", str(path))
    monkeypatch.setenv("QF_PANEL", str(data))
    r = client.get("/api/demo").json()
    assert r["phase"] == "validation" and r["daily"][-1]["date"] < str(cfg.end)
    assert client.post("/api/run", json=DEFAULTS).status_code == 422
    assert client.get("/api/history/" + r["id"]).status_code == 200
    monkeypatch.delenv("QF_PANEL")
    assert client.get("/api/history/" + r["id"]).status_code == 404
