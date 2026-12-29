"""Checks a running copy of BotGuard: the sample shop's planted mistakes must all be caught.

Usage: docker compose up -d --build --wait && python3 scripts/smoke.py
"""

import json
import sys
import time
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000/api"
EXPECTED = {
    "contradicted": 3,
    "not_found": 1,
    "wrong_refusal": 1,
    "supported": 5,
    "correct_refusal": 1,
    "error": 1,
}


def call(method: str, path: str) -> object:
    request = urllib.request.Request(BASE + path, method=method)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


sample = next(bot for bot in call("GET", "/bots") if bot["is_sample"])
run = call("POST", f"/bots/{sample['id']}/runs")
deadline = time.monotonic() + 60
while run["status"] in ("queued", "running"):
    if time.monotonic() > deadline:
        sys.exit("The run did not finish within a minute.")
    time.sleep(1)
    run = call("GET", f"/runs/{run['id']}")
if run["status"] != "completed" or run["counts"] != EXPECTED:
    sys.exit(f"Unexpected result: {run['status']} {run['error']} {run['counts']}")
print(f"All planted mistakes were caught. Score: {run['score']}%")
