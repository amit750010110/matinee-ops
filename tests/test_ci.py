"""A no must publish nothing, and "nothing judged" must not look like a yes."""
import json

from src.booth import ci


def test_a_no_publishes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(ci.gate, "main", lambda args: 1)
    (tmp_path / "release").mkdir()
    (tmp_path / "release/churn.joblib").write_bytes(b"from last week")
    assert ci.release("2027-03", "2027-05", "2027-06", out=tmp_path / "release") == 1
    assert not (tmp_path / "release").exists()


def test_bad_words_are_not_a_yes():
    assert ci.main([]) == 2
    assert ci.main(["release", "march", "may", "june"]) == 2
    assert ci.pair("there-is-no-such-folder") == 2


def test_a_changed_file_breaks_the_pair(tmp_path):
    (tmp_path / "churn.joblib").write_bytes(b"model")
    code = tmp_path / "code.py"
    code.write_bytes(b"days = 1\n")
    (tmp_path / "release.json").write_text(json.dumps({
        "model": ci.fingerprint(tmp_path / "churn.joblib"), "code": {code.as_posix(): ci.fingerprint(code)},
    }), encoding="utf-8")
    assert ci.pair(tmp_path) == 0
    code.write_bytes(b"days = 7\n")
    assert ci.pair(tmp_path) == 1
