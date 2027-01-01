"""The one door to every language model: routes, retries, a breaker, team budgets and a careful cache.

    door = load()                                   # the settings in gateway.yaml
    door.ask("support", "usher-chat", "cancel my plan", viewer="V210001")
"""
import hashlib
import json
import random
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

RETRY = {0, 408, 429, 500, 502, 503, 504}  # 0: no answer at all


class Refused(Exception):
    """The door said no, or every provider did. The message says which."""


def post(url, body, timeout):
    request = urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as reply:
            return reply.status, json.load(reply)
    except urllib.error.HTTPError as error:
        return error.code, {}
    except (OSError, ValueError):
        return 0, {}


def read(style, reply):
    """(text, tokens in, tokens out) from either shape a provider answers in."""
    used = reply["usage"]
    if style == "choices":
        return reply["choices"][0]["message"]["content"], used["prompt_tokens"], used["completion_tokens"]
    return reply["output"][0]["text"], used["input_tokens"], used["output_tokens"]


class Gateway:
    def __init__(self, settings, send=post, clock=time.monotonic, sleep=time.sleep, chance=random.random,
                 today=lambda: time.strftime("%Y-%m-%d")):
        self.routes, self.teams, self.rules = settings["routes"], settings["teams"], settings["retry"]
        self.send, self.clock, self.sleep, self.chance, self.today = send, clock, sleep, chance, today
        self.cache, self.broken, self.calls, self.lock = {}, {}, [], threading.Lock()
        self.bucket = {name: (team["per_minute"], clock()) for name, team in self.teams.items()}
        self.spent = {}

    def hold(self, team, tokens):
        """Take the most this call could cost, before it is made. Returns a warning, or ""."""
        limit, day = self.teams[team], (team, self.today())
        with self.lock:
            used = self.spent.get(day, 0)
            if used + tokens > limit["day_hard"]:
                raise Refused(f"{team}: the day's budget is spent ({used} of {limit['day_hard']} tokens)")
            level, at = self.bucket[team]
            level = min(limit["per_minute"], level + (self.clock() - at) * limit["per_minute"] / 60)
            self.bucket[team] = (level, self.clock())
            if tokens > level:
                raise Refused(f"{team}: too many tokens this minute, try again")
            self.bucket[team] = (level - tokens, self.clock())
            self.spent[day] = used + tokens
        return f"{team} is past its soft limit" if used + tokens > limit["day_soft"] else ""

    def settle(self, team, held, used):
        with self.lock:
            day = (team, self.today())
            self.spent[day] = self.spent.get(day, 0) - held + used
            level, at = self.bucket[team]
            self.bucket[team] = (level + held - used, at)

    def call(self, provider, body):
        """One provider, with retries. None: it did not answer. A closed breaker is not tried."""
        fails, until = self.broken.get(provider["name"], (0, 0))
        if fails >= self.rules["breaker_after"] and self.clock() < until:
            return None
        tries = 1 if fails >= self.rules["breaker_after"] else self.rules["tries"]
        for attempt in range(tries):
            status, reply = self.send(provider["url"], {**body, "model": provider["model"]}, self.rules["timeout_s"])
            if status == 200:
                try:
                    answer = read(provider["style"], reply)
                    self.broken[provider["name"]] = (0, 0)
                    return answer
                except (KeyError, IndexError, TypeError):
                    status = 502  # a reply we cannot read is a broken reply
            if status == 400 or status == 413:
                raise Refused(f"bad request ({status}): not retried, not sent elsewhere")
            fails += 1
            self.broken[provider["name"]] = (fails, self.clock() + self.rules["breaker_rest_s"])
            if status not in RETRY or attempt == tries - 1 or fails >= self.rules["breaker_after"]:
                return None
            self.sleep(self.chance() * min(self.rules["cap_s"], self.rules["base_s"] * 2**attempt))

    def ask(self, team, route, message, viewer=None):
        if team not in self.teams or route not in self.routes:
            raise Refused(f"unknown team or route: {team!r}, {route!r}")
        plan = self.routes[route]
        who = None if plan["public"] else viewer  # a private answer is only ever kept for its own viewer
        parts = [route, plan["providers"][0]["model"], plan["prompt_version"], plan["max_tokens"], team, who, message]
        key = hashlib.sha256(json.dumps(parts).encode()).hexdigest()
        keep = plan["cache_seconds"] if plan["public"] or viewer else 0
        if keep and key in self.cache and self.clock() - self.cache[key][0] < keep:
            return {**self.cache[key][1], "cached": True}
        held = len(message) // 3 + 40 + plan["max_tokens"]  # a generous guess at the input, and the longest answer
        warning = self.hold(team, held)
        used = 0
        try:
            for n, provider in enumerate(plan["providers"]):
                got = self.call(provider, {"input": message, "max_tokens": plan["max_tokens"]})
                if got is None:
                    continue
                text, tokens_in, tokens_out = got
                used = tokens_in + tokens_out
                dollars = (tokens_in * provider["usd_in"] + tokens_out * provider["usd_out"]) / 1e6
                self.calls.append((team, route, provider["name"], used, dollars))
                result = {"text": text, "via": provider["name"], "fallback": n > 0, "cached": False, "warning": warning}
                if keep and n == 0:  # a fallback's answer is not kept: it would outlive the outage
                    self.cache[key] = (self.clock(), result)
                return result
            raise Refused(f"{route}: no provider answered")
        finally:
            self.settle(team, held, used)


def load(path="gateway.yaml", **kwargs):
    return Gateway(yaml.safe_load(Path(path).read_text(encoding="utf-8")), **kwargs)
