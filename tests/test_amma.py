import json
import shutil
import subprocess
from xml.etree import ElementTree as ET

import pytest

from amma import signatures
from amma.app import create_app
from amma.clients import GitHub, ServiceError, Vobiz
from amma.config import ConfigError, load
from amma.oncall import Incident, OnCall
from amma.voice import DEMO, LINES, Voice

ENV = {
    "VOBIZ_AUTH_ID": "MA_TEST", "VOBIZ_AUTH_TOKEN": "vobiz-token", "VOBIZ_FROM": "+14155550100",
    "MY_PHONE": "+14155550123", "PUBLIC_URL": "https://amma.example", "GITHUB_REPO": "imran/app",
    "GITHUB_WEBHOOK_SECRET": "hook-secret", "GITHUB_TOKEN": "gh-token",
}


NO_RECORDINGS = DEMO / "no-recordings"


class World:
    """The whole app with fake Vobiz, GitHub, clock and timer."""

    def __init__(self, **env):
        self.config = load({**ENV, **env})
        self.posts, self.timers, self.now, self.fail = [], [], 1000.0, None
        self.oncall = OnCall(self.config, Vobiz(self.config, self.post), GitHub(self.config, self.post),
                             clock=lambda: self.now, timer=self.timer)
        self.http = create_app(self.config, self.oncall, Voice(self.config.public_url, NO_RECORDINGS)).test_client()

    def post(self, url, headers, body):
        if self.fail and self.fail in url:
            raise ServiceError("down")
        self.posts.append((url, headers, body))

    def timer(self, seconds, action):
        handle = type("T", (), {"cancelled": False, "cancel": lambda s: setattr(s, "cancelled", True)})()
        self.timers.append((seconds, action, handle))
        return handle

    @property
    def calls(self):
        return [p for p in self.posts if "vobiz" in p[0]]

    @property
    def reruns(self):
        return [p for p in self.posts if "github" in p[0]]

    def github(self, conclusion="failure", run_id=7, attempt=1, secret="hook-secret", kind="workflow_run", **run):
        body = json.dumps({
            "action": "completed", "repository": {"full_name": "imran/app"},
            "workflow_run": {"id": run_id, "run_attempt": attempt, "name": "CI", "head_branch": "main",
                             "conclusion": conclusion, "head_repository": {"full_name": "imran/app"}, **run},
        }).encode()
        return self.http.post("/github/webhook", data=body, content_type="application/json", headers={
            "X-GitHub-Event": kind, "X-Hub-Signature-256": signatures.github(body, secret)})

    def vobiz(self, path, form=None, sent=None, token="vobiz-token"):
        form = form or {"CallUUID": "c1"}
        url = "https://amma.example" + path
        return self.http.post(path, data=sent or form, headers={
            "X-Vobiz-Signature": signatures.vobiz_v1(url, form, token),
            "X-Vobiz-Signature-V3-Nonce": "123", "X-Vobiz-Signature-V3": signatures.vobiz_v3(url, "123", token)})

    @property
    def path(self):
        return self.calls[-1][2]["answer_url"].removeprefix("https://amma.example")

    def press(self, digit):
        return self.vobiz(self.path.replace("answer", "press"), {"CallUUID": "c1", "Digits": digit}).text


@pytest.fixture
def world():
    return World()


def test_failed_build_calls_only_my_phone(world):
    assert world.github().get_json() == {"result": "calling"}
    url, headers, body = world.calls[0]
    assert url == "https://api.vobiz.ai/api/v1/Account/MA_TEST/Call/"
    assert headers == {"X-Auth-ID": "MA_TEST", "X-Auth-Token": "vobiz-token"}
    assert (body["from"], body["to"], body["answer_method"]) == ("14155550100", "14155550123", "POST")


def test_answer_offers_the_menu(world):
    world.github()
    root = ET.fromstring(world.vobiz(world.path).data)
    gather = root.find("Gather")
    assert gather.get("inputType") == "dtmf" and gather.get("numDigits") == "1"
    assert gather.get("action") == "https://amma.example" + world.path.replace("answer", "press")
    assert [s.text for s in gather] == [LINES["scold"][0], "It is CI, on branch main.", LINES["menu"]]
    assert root[-1].tag == "Hangup"


def test_press_1_reruns_once_even_if_vobiz_repeats_the_callback(world):
    world.github()
    assert LINES["rerun_ok"] in world.press("1")
    assert LINES["rerun_ok"] in world.press("1")
    assert [r[0] for r in world.reruns] == ["https://api.github.com/repos/imran/app/actions/runs/7/rerun-failed-jobs"]


def test_press_1_is_honest_when_github_fails(world):
    world.github()
    world.fail = "github"
    assert LINES["rerun_failed"] in world.press("1")


def test_snooze_calls_back_then_runs_out(world):
    world.github()
    for expected_calls in (2, 3):
        assert LINES["snooze"] in world.press("2")
        seconds, action, _ = world.timers[-1]
        assert seconds == 300
        action()
        assert len(world.calls) == expected_calls
    assert LINES["snooze_denied"] in world.press("2")
    assert len(world.timers) == 2


def test_passing_build_cancels_the_snooze_and_resets_the_anger(world):
    world.github()
    world.press("2")
    world.github("success")
    assert world.timers[0][2].cancelled
    world.timers[0][1]()  # even if the timer had already fired
    assert len(world.calls) == 1
    world.github(run_id=8)
    assert LINES["scold"][0] in world.vobiz(world.path).text


def test_amma_gets_angrier_and_stays_angry(world):
    for attempt, line in enumerate([*LINES["scold"], LINES["scold"][-1]], start=1):
        world.github(attempt=attempt)
        assert line in world.vobiz(world.path).text


def test_wrong_key_asks_again(world):
    world.github()
    root = ET.fromstring(world.press("9"))
    assert root.find("Gather")[0].text == LINES["wrong_key"]
    assert not world.reruns
    assert LINES["rerun_ok"] in world.press("1")


def test_repeated_github_delivery_calls_once(world):
    world.github()
    assert world.github().get_json() == {"result": "duplicate"}
    assert len(world.calls) == 1


def test_github_can_redeliver_after_a_vobiz_error(world):
    world.fail = "vobiz"
    assert world.github().status_code == 502
    world.fail = None
    assert world.github().get_json() == {"result": "calling"}


def test_hourly_call_limit():
    world = World(MAX_CALLS_PER_HOUR="2")
    results = [world.github(run_id=i).get_json()["result"] for i in range(3)]
    assert results == ["calling", "calling", "call limit reached"]
    world.now += 3601
    assert world.github(run_id=9).get_json() == {"result": "calling"}


@pytest.mark.parametrize("change", [
    {"head_branch": "feature"}, {"head_repository": {"full_name": "stranger/app"}},
    {"conclusion": "cancelled"}, {"kind": "push"},
])
def test_other_events_are_ignored(world, change):
    assert world.github(**change).get_json() == {"result": "ignored"}
    assert not world.posts


def test_forged_requests_are_rejected(world):
    assert world.github(secret="wrong").status_code == 403
    assert not world.posts
    world.github()
    press = world.path.replace("answer", "press")
    assert world.vobiz(world.path, token="wrong").status_code == 403
    assert world.http.post(world.path).status_code == 403
    changed = world.vobiz(press, form={"Digits": "2"}, sent={"Digits": "1"})
    assert changed.status_code == 403 and not world.reruns
    assert world.vobiz("/voice/answer/unknown").status_code == 404


def test_malformed_signed_payload_is_a_400(world):
    assert world.github(head_repository=None).status_code == 400


def test_branch_name_cannot_inject_xml():
    xml = Voice("https://a.example").answer(Incident(1, "<Dial>1</Dial>", 'x"&', 1))
    assert ET.fromstring(xml).find(".//Dial") is None


def test_recording_replaces_text_to_speech(tmp_path):
    (tmp_path / "scold_1.mp3").write_bytes(b"x")
    gather = ET.fromstring(Voice("https://a.example", tmp_path).answer(Incident(1, "CI", "main", 1))).find("Gather")
    assert [e.tag for e in gather] == ["Play", "Speak", "Speak"]
    assert gather[0].text == "https://a.example/audio/scold_1.mp3"


def test_signature_matches_the_formula_in_the_vobiz_docs():
    # Expected values were computed separately with openssl.
    assert signatures.vobiz_v3("https://your-domain.com/webhook", "12345678901234567890", "secret") == "qRP/yFL4H1hx++pBnH0v//N/rUccYP1ipgwrU5OaNjY="
    assert signatures.vobiz_v1("https://your-domain.com/webhook", {"b": "2", "a": "1"}, "secret") == "Wx8rOptqIJSgO2yeely/kKzzYUM="


def test_config_stops_early():
    with pytest.raises(ConfigError, match="MY_PHONE"):
        load({**ENV, "MY_PHONE": ""})
    with pytest.raises(ConfigError, match="one phone number"):
        load({**ENV, "MY_PHONE": "14155550123<14155550100"})
    with pytest.raises(ConfigError, match="https"):
        load({**ENV, "PUBLIC_URL": "http://amma.example"})


def test_dry_run_posts_nothing():
    world = World(DRY_RUN="1")
    world.github()
    assert not world.posts


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
def test_browser_demo_shows_the_same_xml_as_the_server():
    script = (
        "const f=require(process.argv[1]),l=require(process.argv[2]);"
        "console.log(f.answerXml(l,{publicUrl:'https://a.example',id:'ID',failures:2,workflow:'CI',branch:'main'}));"
        "console.log(f.replyXml(l,'snooze'))"
    )
    out = subprocess.run(["node", "-e", script, str(DEMO / "flow.js"), str(DEMO / "lines.json")],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout.splitlines()
    voice = Voice("https://a.example", NO_RECORDINGS)
    assert out == [voice.answer(Incident(1, "CI", "main", 2, id="ID")), voice.reply("snooze")]


def test_every_recording_the_demo_lists_exists():
    listed = json.loads((DEMO / "audio" / "recordings.json").read_text(encoding="utf-8"))
    assert sorted(f.stem for f in (DEMO / "audio").glob("*.mp3")) == sorted(listed)


def test_a_call_plays_the_recordings_that_come_with_the_app():
    gather = ET.fromstring(Voice("https://a.example").answer(Incident(1, "CI", "main", 3))).find("Gather")
    assert [e.tag for e in gather] == ["Play", "Speak", "Play"]
    assert gather[0].text == "https://a.example/audio/scold_3.mp3"
