"""Three bad days for the door, against two small providers on this machine. Run: python -m tests.gateway_drill"""
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from src.booth.gateway import Refused, load


def provider(port, style, state):
    names = ("prompt_tokens", "completion_tokens") if style == "choices" else ("input_tokens", "output_tokens")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["content-length"]))
            state["hits"] += 1
            reply = {"usage": dict(zip(names, (82, 41)))}
            if style == "choices":
                reply["choices"] = [{"message": {"content": "ok"}}]
            else:
                reply["output"] = [{"type": "text", "text": "ok"}]
            data = json.dumps(reply).encode()
            self.send_response(state["status"])
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def ask(door, team, n):
    try:
        return door.ask(team, "usher-chat", f"message {n}", viewer=f"V{n}")["via"]
    except Refused as no:
        return "refused: " + str(no).split(" (")[0]


def tally(results):
    return ", ".join(f"{results.count(r)} x {r}" for r in sorted(set(results)))


def main():
    own, spare = {"status": 200, "hits": 0}, {"status": 200, "hits": 0}
    servers = [provider(9830, "choices", own), provider(9831, "output", spare)]
    own["status"] = 503
    door = load()
    print("outage, 20 messages:", tally([ask(door, "support", n) for n in range(20)]))
    print("  calls that reached the dead provider:", own["hits"])

    own.update(status=200, hits=0)
    door = load()
    with ThreadPoolExecutor(100) as pool:
        burst = list(pool.map(lambda n: ask(door, "support", n), range(100)))
    print("burst, 100 at once:", tally(burst))

    door = load()
    door.teams["offers"] = {**door.teams["offers"], "day_hard": 600}
    print("empty budget, offers:", tally([ask(door, "offers", n) for n in range(6)]))
    print("the same minute, support:", tally([ask(door, "support", n) for n in range(3)]))
    for server in servers:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
