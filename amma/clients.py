"""The two outside services: Vobiz places the call, GitHub re-runs the build."""
import json
import logging
import urllib.error
import urllib.request

log = logging.getLogger("amma")


class ServiceError(Exception):
    pass


def _post(url: str, headers: dict, body: dict) -> bytes:
    request = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "amma-on-call", **headers},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.read()
    except urllib.error.HTTPError as err:
        raise ServiceError(f"HTTP {err.code}: {err.read(300).decode(errors='replace')}") from err
    except OSError as err:
        raise ServiceError(str(err)) from err


class Vobiz:
    def __init__(self, config, post=_post):
        self.config, self.post = config, post

    def call_me(self, incident_id: str):
        c = self.config
        body = {
            "from": c.vobiz_from.lstrip("+"),
            "to": c.my_phone.lstrip("+"),
            "answer_url": f"{c.public_url}/voice/answer/{incident_id}",
            "answer_method": "POST",
            "ring_timeout": 30,
            "time_limit": 120,
        }
        if c.dry_run:
            log.info("DRY RUN: would call your phone. answer_url=%s", body["answer_url"])
            return
        self.post(
            f"https://api.vobiz.ai/api/v1/Account/{c.vobiz_auth_id}/Call/",
            {"X-Auth-ID": c.vobiz_auth_id, "X-Auth-Token": c.vobiz_auth_token}, body,
        )


class GitHub:
    def __init__(self, config, post=_post):
        self.config, self.post = config, post

    def rerun(self, run_id: int):
        c = self.config
        if c.dry_run:
            log.info("DRY RUN: would re-run failed jobs of run %s", run_id)
            return
        self.post(
            f"https://api.github.com/repos/{c.github_repo}/actions/runs/{run_id}/rerun-failed-jobs",
            {"Authorization": f"Bearer {c.github_token}", "Accept": "application/vnd.github+json",
             "X-GitHub-Api-Version": "2022-11-28"}, {},
        )
