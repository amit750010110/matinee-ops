"""Deletion is a job with a check: every copy goes, and a copy it cannot clean is an error."""
import json
from pathlib import Path

import pytest

from src.booth import forget


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("data").mkdir()
    Path("data/a.csv").write_bytes(b"viewer,plan\r\nV210005,Basic\r\nV210006,Mobile\r\n")
    Path("data/traces.jsonl").write_text('{"trace": "q7", "viewer": "u6569", "input": "hi"}\n', encoding="utf-8")
    Path("data/golden.jsonl").write_text('{"case": "g1", "trace": "q7", "input": "hi"}\n{"trace": "q8"}\n', encoding="utf-8")


def test_every_copy_goes_and_other_viewers_stay(folder):
    assert forget.main(["V210005", "u6569", "--who", "daniel"]) == 0
    assert Path("data/a.csv").read_bytes() == b"viewer,plan\r\nV210006,Mobile\r\n"
    assert Path("data/golden.jsonl").read_text(encoding="utf-8") == '{"trace": "q8"}\n'


def test_a_copy_it_cannot_clean_is_an_error(folder):
    Path("data/old.bak").write_text("V210005,Basic\n", encoding="utf-8")
    assert forget.main(["V210005", "--who", "daniel"]) == 1


def test_words_kept_under_a_trace_id_are_counted(folder):
    Path("data/traces.jsonl").write_text('{"trace": "q007", "viewer": "u6569"}\n', encoding="utf-8")
    Path("data/note.txt").write_text("the words of q007\n", encoding="utf-8")
    assert forget.main(["u6569", "--who", "daniel"]) == 1          # a file it may not edit still holds them


def test_a_viewer_who_comes_back_is_noticed(folder):
    forget.main(["V210005", "--who", "daniel"])
    assert forget.main(["--check"]) == 0
    Path("data/b.csv").write_text("V210005,Basic\n", encoding="utf-8")
    assert forget.main(["--check"]) == 1


def test_no_list_is_not_a_clean_bill(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert forget.main(["--check"]) == 2


def test_bad_words_delete_nothing(folder):
    assert forget.main(["--who", "daniel"]) == 2
    assert forget.main(["plan", "--who", "daniel"]) == 2
    assert b"V210005" in Path("data/a.csv").read_bytes()


def test_our_own_papers_name_no_viewer():
    papers = [Path("README.md"), *Path("reports").rglob("*.md"), *Path("runbooks").glob("*.md")]
    assert {p.as_posix(): forget.ID.findall(p.read_text(encoding="utf-8")) for p in papers if forget.ID.search(p.read_text(encoding="utf-8"))} == {}
