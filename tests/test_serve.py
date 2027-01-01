"""The service must check what arrives, say which version answered, and still answer when the model cannot."""
import base64
import shutil

import joblib
import numpy as np
import pytest
from conftest import signed

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from src.booth import registry, router, serve
from src.booth.pipeline import months, train
from src.booth.registry import move, register

VIEWER = {"fee": 499, "profiles": 2, "age": 31, "hours_watched": 3.5, "days_since_visit": 41,
          "support_tickets": 1, "payment_failures": 1, "plan": "Basic", "city": "Pune", "device": "TV"}
MODEL = train(months("2026-01", "2026-03"), 1.0)


@pytest.fixture
def client(tmp_path, monkeypatch):
    (tmp_path / "src/booth").mkdir(parents=True)
    shutil.copy("src/booth/features.py", tmp_path / "src/booth")
    monkeypatch.chdir(tmp_path)
    (tmp_path / "models/churn").mkdir(parents=True)
    router.switch("model", "test", "setting up")
    for loaded in (serve.CHURN, serve.CHALLENGER, serve.TAGGER):
        monkeypatch.setattr(loaded, "version", None)
        monkeypatch.setattr(loaded, "model", None)
        monkeypatch.setattr(loaded, "problem", "nothing is live")
    return TestClient(serve.app)


def release(why="first"):
    joblib.dump(MODEL, "churn.joblib")
    version = register("churn", "ira", why, ["churn.joblib"], settings={"threshold": 0.2},
                       features=serve.fingerprint("src/booth/features.py"))
    move("churn", signed(version), "ira", why, expected=None if version == 1 else version - 1)


def test_alive_is_not_ready(client):
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 503
    said = client.post("/churn", json=VIEWER).json()
    assert (said["source"], said["version"], said["offer"]) == ("rule", None, True)


def test_the_answer_names_its_version_and_follows_the_pointer(client):
    release()
    assert client.post("/churn", json=VIEWER).json()["version"] == 1
    release("second")
    assert client.post("/churn", json=VIEWER).json()["version"] == 2


def test_blanks_are_answered_but_wrong_shapes_are_not(client):
    release()
    assert client.post("/churn", json=dict.fromkeys(VIEWER)).json()["source"] == "model"
    missing = {k: v for k, v in VIEWER.items() if k != "plan"}
    for bad in [missing, VIEWER | {"age": "31"}, VIEWER | {"hours_watched": 3024}, VIEWER | {"nickname": "x"}]:
        assert client.post("/churn", json=bad).status_code == 422
    assert client.post("/churn", json=VIEWER | {"city": "x" * 20_000}).status_code == 413


def test_a_changed_file_is_not_loaded(client):
    release()
    assert client.get("/ready").status_code == 200
    release("second")
    with open("churn.joblib", "ab") as file:
        file.write(b"!")
    assert client.get("/ready").status_code == 503
    assert client.post("/churn", json=VIEWER).json()["version"] == 1      # the old one still answers


def test_a_changed_definition_is_not_served(client):
    release()
    serve.Path("src/booth/features.py").write_text("WINDOW = 7", encoding="utf-8")
    assert client.get("/ready").status_code == 503
    assert client.post("/churn", json=VIEWER).json()["source"] == "rule"
    release("learnt with the new definition")
    assert client.post("/churn", json=VIEWER).json()["version"] == 2


def test_the_service_obeys_the_switch_and_the_share(client):
    release()
    joblib.dump(MODEL, "churn.joblib")
    register("churn", "ira", "challenger", ["churn.joblib"], settings={"threshold": 0.2},
             features=serve.fingerprint("src/booth/features.py"))
    registry.write_json(router.HOME / "router.json", {"challenger": 2, "share": 25})
    few, rest = (next(f"V{n}" for n in range(999) if (router.bucket(f"V{n}") < 25) == side) for side in (True, False))
    assert client.post(f"/churn?id={few}", json=VIEWER).json()["version"] == 2
    assert client.post(f"/churn?id={rest}", json=VIEWER).json()["version"] == 1
    assert client.post("/churn", json=VIEWER).json()["version"] == 1        # no id, no canary
    for place, offered in (("rule", True), ("none", False)):
        router.switch(place, "daniel", "a drill")
        said = client.post(f"/churn?id={few}", json=VIEWER).json()
        assert (said["source"], said["offer"], said["version"]) == (place, offered, None)
        assert client.get("/churn/V1").status_code == 503


def test_a_slow_model_is_given_up_on(client, monkeypatch):
    release()
    monkeypatch.setenv("BOOTH_SLOW_MS", "300")
    monkeypatch.setenv("BOOTH_LIMIT_MS", "50")
    said = client.post("/churn", json=VIEWER).json()
    assert said["source"] == "rule" and "50 ms" in said["why"]


def test_a_model_that_fails_and_a_damaged_table_still_leave_an_answer(client, monkeypatch):
    release()
    monkeypatch.setattr(serve, "model_chance", lambda model, viewer: 1 / 0)
    table = serve.Path("reports/predictions")
    table.mkdir(parents=True)
    (table / "2027-06.csv").write_text("", encoding="utf-8")
    said = client.post("/churn?id=V1", json=VIEWER).json()
    assert said["source"] == "rule" and "ZeroDivisionError" in said["why"]


def test_the_night_table(client):
    assert client.get("/churn/V1").status_code == 503      # no table yet
    release()
    table = serve.Path("reports/predictions")
    table.mkdir(parents=True)
    (table / "2027-06.csv").write_text("viewer,chance,version\nV1,0.31,1\n", encoding="utf-8")
    said = client.get("/churn/V1").json()
    assert (said["offer"], said["version"], said["source"]) == (True, 1, "night table")
    assert client.get("/churn/V2").status_code == 404


def test_the_same_poster_in_training_and_serving():
    images = np.random.default_rng(0).integers(0, 256, (2, 32, 32, 3), dtype=np.uint8)
    planes = serve.poster_planes(images)
    assert planes.shape == (2, 3, 32, 32)
    for colour in range(3):          # each plane is one colour of every pixel, divided by 255
        assert np.allclose(planes[:, colour], images[:, :, :, colour] / 255)


def test_a_short_poster_and_usher(client):
    assert client.post("/poster", json={"pixels": base64.b64encode(b"abc").decode()}).status_code in (422, 503)

def test_every_answer_and_refusal_is_written_down_without_the_columns(client, monkeypatch):
    monkeypatch.setenv("BOOTH_MONTH", "2027-07")
    release()
    client.post("/churn?id=V1", json=VIEWER | {"age": None})
    client.post("/churn", json=VIEWER | {"nickname@example.com": 1})
    answered, refused = serve.watch.served("2027-07")
    assert (answered["viewer"], answered["version"], answered["blank"]) == ("V1", 1, ["age"])
    assert refused == {"status": 422, "wrong": ["unknown"]}
    assert "Pune" not in (serve.watch.SERVED / "2027-07.jsonl").read_text()
