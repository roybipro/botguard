"""Checks a new copy of BotGuard: the sample shop's planted mistakes must all be caught.

Usage: docker compose up -d --build --wait && python3 scripts/smoke.py

It creates the first account and deletes it at the end, so it refuses to run on a copy that
already has accounts or bots of its own.
"""

import json
import secrets
import sys
import time
import urllib.request
from http.cookiejar import CookieJar

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000/api"
EXPECTED = {
    "contradicted": 3,
    "not_found": 1,
    "wrong_refusal": 1,
    "supported": 5,
    "correct_refusal": 1,
    "error": 1,
}
browser = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))


def call(method: str, path: str, body: object = None) -> object:
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json"} if data else {}
    request = urllib.request.Request(BASE + path, data, headers, method=method)
    with browser.open(request, timeout=30) as response:
        return json.loads(response.read() or "null")


if call("GET", "/meta")["has_accounts"]:
    sys.exit("This copy already has accounts, so nothing was checked. Use a new copy.")
password = secrets.token_urlsafe()
account = {"email": "smoke@botguard.example", "password": password, "agency_name": "Smoke test"}
call("POST", "/account", account)
bots = call("GET", "/bots")
if [bot["is_sample"] for bot in bots] != [True]:
    # The first account takes over older bots, and deleting it would delete them.
    sys.exit(
        "This copy has bots of its own, so nothing was checked or deleted. To use the account made "
        "for this check, run: docker compose exec api botguard reset-password " + account["email"]
    )
run = call("POST", f"/bots/{bots[0]['id']}/runs")
deadline = time.monotonic() + 60
while run["status"] in ("queued", "running"):
    if time.monotonic() > deadline:
        sys.exit("The run did not finish within a minute.")
    time.sleep(1)
    run = call("GET", f"/runs/{run['id']}")
if run["status"] != "completed" or run["counts"] != EXPECTED:
    sys.exit(f"Unexpected result: {run['status']} {run['error']} {run['counts']}")
call("POST", "/account/delete", {"password": password})
print(f"All planted mistakes were caught. Score: {run['score']}%")
