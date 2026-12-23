"""Walk through one full call on this computer. No account and no .env needed.

It starts the real server in dry-run mode, then plays the part of GitHub and of
Vobiz over HTTP, signing requests the way they do.
"""
import json
import logging
import sys
import threading
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dotenv import dotenv_values
from werkzeug.serving import make_server

from amma import signatures
from amma.app import create_app
from amma.clients import GitHub, Vobiz
from amma.config import load
from amma.oncall import OnCall

logging.basicConfig(level=logging.INFO, format="   server: %(message)s")
logging.getLogger("werkzeug").setLevel(logging.ERROR)

PORT = 5055
URL = f"http://127.0.0.1:{PORT}"
config = load({**dotenv_values(ROOT / ".env.example"), "DRY_RUN": "1", "PUBLIC_URL": URL})
oncall = OnCall(config, Vobiz(config), GitHub(config))
server = make_server("127.0.0.1", PORT, create_app(config, oncall))
threading.Thread(target=server.serve_forever, daemon=True).start()


def post(path, data, headers):
    with urllib.request.urlopen(urllib.request.Request(URL + path, data=data, headers=headers), timeout=10) as r:
        return r.read().decode().strip()


def as_vobiz(path, form):
    return post(path, urllib.parse.urlencode(form).encode(), {
        "X-Vobiz-Signature": signatures.vobiz_v1(URL + path, form, config.vobiz_auth_token),
        "X-Vobiz-Signature-V3-Nonce": "1",
        "X-Vobiz-Signature-V3": signatures.vobiz_v3(URL + path, "1", config.vobiz_auth_token),
    })


body = json.dumps({
    "action": "completed", "repository": {"full_name": config.github_repo},
    "workflow_run": {"id": 1, "run_attempt": 1, "name": "CI", "head_branch": config.watch_branch,
                     "conclusion": "failure", "head_repository": {"full_name": config.github_repo}},
}).encode()
print("1. GitHub says the build failed")
print(post("/github/webhook", body, {
    "Content-Type": "application/json", "X-GitHub-Event": "workflow_run",
    "X-Hub-Signature-256": signatures.github(body, config.github_webhook_secret)}))
incident = oncall.current["CI"].id
print("\n2. You answer the phone. Amma's instructions to Vobiz:")
print(as_vobiz(f"/voice/answer/{incident}", {"CallUUID": "local"}))
print("\n3. You press 1:")
print(as_vobiz(f"/voice/press/{incident}", {"CallUUID": "local", "Digits": "1"}))
server.shutdown()
