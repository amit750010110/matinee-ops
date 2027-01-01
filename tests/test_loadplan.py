"""The load plan's arithmetic, on the project's numbers and on bad ones."""
import json

import pytest

from deploy.loadplan import plan, read, report


def changed(group, name, value):
    load = read()
    load[group][name] = value
    return load


def test_the_plan_never_goes_below_the_floor():
    quiet = changed("traffic", "subscribers", 1)
    quiet["traffic"]["peak_seen_per_second"] = 0.001
    assert plan(quiet)["copies"] == quiet["traffic"]["copies_at_least"] + quiet["traffic"]["spare_copies"]


def test_more_traffic_never_means_fewer_copies():
    before = 0
    for subscribers in (1_000, 200_000, 2_000_000, 20_000_000):
        copies = plan(changed("traffic", "subscribers", subscribers))["copies"]
        assert copies >= before
        before = copies


def test_a_model_too_big_for_the_card_is_said_out_loud():
    with pytest.raises(ValueError, match="do not fit"):
        plan(changed("model", "weights_bytes", 10 * 1024 ** 3))


def test_conversations_too_long_for_the_card():
    with pytest.raises(ValueError, match="even one"):
        plan(changed("model", "tokens_per_chat", 10_000_000))


@pytest.mark.parametrize("bad", [0, -1, None, "12", float("nan"), True])
def test_a_number_that_is_not_one_stops_the_run(tmp_path, bad):
    path = tmp_path / "load.json"
    path.write_text(json.dumps(changed("model", "answers_per_second", bad)), encoding="utf-8")
    with pytest.raises(ValueError, match="above zero"):
        read(path)


def test_the_report_says_usher_is_not_live():
    load = read()
    assert "not live" in report(load, plan(load))
