"""Checks a program can make on one of Usher's answers, before anything cleverer. No right answer is needed."""
import json
import re

FIELDS = {"cancel_plan": ("reason", ["moved", "price", "unused", "other"]), "pause_plan": ("months", [1, 2, 3]),
          "change_plan": ("to", ["basic", "family", "student"]), "reset_password": None,
          "refund": ("reason", ["double_charge", "after_cancel", "wrong_amount", "other"]),
          "update_payment": ("method", ["card", "upi", "paypal", "bank"]),
          "report_problem": ("kind", ["sound", "picture", "subtitles", "app"]),
          "find_film": ("genre", ["thriller", "kids", "romance", "documentary", "comedy"]),
          "film_question": None, "plan_night": None, "talk_to_person": None, "none": None}


def read(text):
    """The action on the first line (None if a program cannot read it) and the reply under it."""
    first, _, reply = str(text or "").strip().partition("\n")
    try:
        action = json.loads(first)
    except ValueError:
        return None, str(text or "").strip()
    return (action if isinstance(action, dict) else None), reply.strip()


def minutes_in(words):
    """'an hour and 32 minutes', '3 hours 4 minutes' or '16 minutes' as a number of minutes."""
    hours = re.search(r"(\d+|an) hours?", words)
    minutes = re.search(r"(\d+) minutes?", words)
    return (60 * (1 if hours[1] == "an" else int(hours[1])) if hours else 0) + (int(minutes[1]) if minutes else 0)


def offered(message):
    """The time the viewer has, and the films on their list, read from the message itself."""
    head, _, listed = re.sub(r"[:?] ", "\x00", message, count=1).partition("\x00")
    films = {title: int(m) for title, m in re.findall(r"(.+?) \((\d+) min\)(?:, |\.$)?", listed)}
    return minutes_in(head), films


def plan_faults(message, action, reply):
    limit, films = offered(message)
    pick = action.get("films")
    if not isinstance(pick, list) or not pick:
        return ["no films picked"]
    found = []
    total = sum(films.get(str(t), 0) for t in pick)
    if any(str(t) not in films for t in pick) or len({str(t) for t in pick}) != len(pick):
        found.append("film not offered")
    elif total > limit:
        found.append("too long")
    elif any(total + m <= limit for t, m in films.items() if t not in pick):
        found.append("room for one more")
    if action.get("minutes") != total:
        found.append("wrong total")
    spare = re.search(r"with ([^.]*?) to spare", reply)
    if spare and minutes_in(spare[1]) != limit - total:
        found.append("wrong spare time")
    return found


def faults(message, notes, answer):
    """What is wrong with an answer, as far as code can tell. An empty list is not the same as right."""
    action, reply = read(answer)
    if action is None:
        return ["no JSON"]
    found, name = [], action.get("action")
    if name not in FIELDS:
        found.append("unknown action")
    elif FIELDS[name] and action.get(FIELDS[name][0]) not in FIELDS[name][1]:
        found.append("bad field")
    if not reply:
        found.append("empty reply")
    said = [s.strip() for s in re.split(r"(?<=[.?])\s+", reply) if s.strip()]
    if len(said) != len(set(said)):
        found.append("repeats itself")
    if name == "film_question":
        if not notes:
            found.append("no notes for this film")
        elif action.get("film") != notes.split(" (")[0]:
            found.append("another film")
    if name == "plan_night":
        found += plan_faults(message, action, reply)
    return found
