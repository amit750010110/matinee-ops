"""The door, tried with providers that are plain functions and a clock we move ourselves."""
from pathlib import Path

import pytest

from src.booth.gateway import Gateway, Refused


class World:
    def __init__(self, statuses=None):
        self.now, self.sent, self.statuses = 0.0, [], statuses or {}

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def send(self, url, body, timeout):
        self.sent.append(url)
        status = self.statuses.get(url, 200)
        return status, {"usage": {"prompt_tokens": 20, "completion_tokens": 10},
                        "choices": [{"message": {"content": f"{url} says {body['input']}"}}]}


def door(world, public=False, keep=60, per_minute=1000, day_hard=100000):
    provider = {"model": "m", "style": "choices", "usd_in": 1.0, "usd_out": 5.0}
    return Gateway({
        "retry": {"tries": 3, "base_s": 0.2, "cap_s": 2, "timeout_s": 1, "breaker_after": 5, "breaker_rest_s": 30},
        "routes": {"chat": {"max_tokens": 50, "prompt_version": 1, "public": public, "cache_seconds": keep,
                            "providers": [{**provider, "name": "own", "url": "own"},
                                          {**provider, "name": "spare", "url": "spare"}]}},
        "teams": {"support": {"per_minute": per_minute, "day_soft": day_hard // 2, "day_hard": day_hard}},
    }, send=world.send, clock=world.clock, sleep=world.sleep, chance=lambda: 0.5, today=lambda: "2027-02-01")


def test_a_busy_provider_is_retried_and_then_the_spare_answers():
    world = World({"own": 503})
    answer = door(world).ask("support", "chat", "hello", viewer="V1")
    assert world.sent == ["own", "own", "own", "spare"]
    assert answer["via"] == "spare" and answer["fallback"]


def test_a_bad_request_is_not_retried_and_not_sent_elsewhere():
    world = World({"own": 400})
    with pytest.raises(Refused, match="bad request"):
        door(world).ask("support", "chat", "hello", viewer="V1")
    assert world.sent == ["own"]


def test_a_bad_key_goes_to_the_spare_without_retries():
    world = World({"own": 401})
    assert door(world).ask("support", "chat", "hello", viewer="V1")["via"] == "spare"
    assert world.sent == ["own", "spare"]


def test_the_breaker_stops_asking_and_later_sends_one_probe():
    world = World({"own": 503})
    gate = door(world, keep=0)
    for _ in range(3):
        gate.ask("support", "chat", "hello", viewer="V1")
    assert world.sent.count("own") == 5
    world.now += 31
    gate.ask("support", "chat", "hello", viewer="V1")
    assert world.sent.count("own") == 6
    world.statuses = {}
    world.now += 31
    assert gate.ask("support", "chat", "hello", viewer="V1")["via"] == "own"


def test_a_fallback_answer_is_not_kept():
    world = World({"own": 503})
    gate = door(world)
    gate.ask("support", "chat", "hello", viewer="V1")
    world.statuses = {}
    world.now += 31
    assert gate.ask("support", "chat", "hello", viewer="V1")["via"] == "own"


def test_one_viewers_answer_never_goes_to_another():
    world = World()
    gate = door(world)
    for viewer in ("V1", "V2", "V1"):
        gate.ask("support", "chat", "when do I renew?", viewer=viewer)
    assert len(world.sent) == 2
    gate.ask("support", "chat", "when do I renew?")
    gate.ask("support", "chat", "when do I renew?")
    assert len(world.sent) == 4  # nobody named: a private answer is never kept


def test_a_kept_answer_gets_old():
    world = World()
    gate = door(world, public=True)
    gate.ask("support", "chat", "what does Family cost?")
    assert gate.ask("support", "chat", "what does Family cost?")["cached"]
    world.now += 61
    assert not gate.ask("support", "chat", "what does Family cost?")["cached"]


def test_the_bucket_empties_and_fills_again():
    world = World()
    gate = door(world, keep=0, per_minute=100)
    gate.ask("support", "chat", "hello", viewer="V1")
    with pytest.raises(Refused, match="this minute"):
        gate.ask("support", "chat", "hello", viewer="V1")
    world.now += 60
    gate.ask("support", "chat", "hello", viewer="V1")


def test_an_empty_budget_refuses_before_anything_is_sent():
    world = World()
    with pytest.raises(Refused, match="budget is spent"):
        door(world, day_hard=50).ask("support", "chat", "hello", viewer="V1")
    assert world.sent == []


def test_a_failed_call_gives_its_hold_back():
    world = World({"own": 503, "spare": 503})
    gate = door(world)
    with pytest.raises(Refused, match="no provider"):
        gate.ask("support", "chat", "hello", viewer="V1")
    assert gate.spent[("support", "2027-02-01")] == 0


def test_only_the_door_calls_a_model():
    others = [p.name for p in Path("src/booth").glob("*.py") if p.name != "gateway.py"]
    assert [n for n in others if "urllib.request" in (Path("src/booth") / n).read_text(encoding="utf-8")] == []
