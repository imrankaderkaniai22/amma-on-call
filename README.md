# Amma On-Call

Your build breaks. Your phone rings. It is Amma.

> "Kanna, the build broke. Did you eat? First fix this, then eat."

When a GitHub Actions build fails on your main branch, this app calls your phone through the [Vobiz](https://www.vobiz.ai) Voice API. Amma tells you what broke, and you deal with it from the keypad:

- **1** re-runs the failed jobs
- **2** snoozes for 5 minutes, twice at most

She gets angrier each time the build fails. When it passes, she stops calling.

## Try it without a phone

**[Open the browser demo](https://amma-on-call.vercel.app/)** and press **Break the build**. It needs no account, and no real call is made.

<a href="amma-on-call-reel.mp4"><img src="amma-on-call-reel.jpg" width="240" alt="Amma, drawn as a cartoon, on a phone call"></a>

**[Watch the 48-second reel](amma-on-call-reel.mp4)** (simulated call, AI voice from elevenlabs.io)

It is plain HTML and JavaScript in [demo/](demo/). To run it on your own computer:

```
py -3 -m http.server 8000 --directory demo
```

Then open http://localhost:8000.

## Status

| Part | Checked how |
| --- | --- |
| Call rules, keypad, signatures, limits | Automated tests (`pytest`) |
| Full flow over HTTP | `scripts/try_locally.py`, with no outside services |
| Browser demo | Clicked through on desktop and phone-size screens |
| A real call through Vobiz | **Not tested yet** |
| A real GitHub webhook and re-run | **Not tested yet** |

## How it works

```
GitHub Actions fails
   -> POST /github/webhook        signature checked
   -> Vobiz "make call" API       calls MY_PHONE only
You answer
   -> POST /voice/answer/<id>     app replies with VobizXML: Gather + Speak
You press 1 or 2
   -> POST /voice/press/<id>      re-run on GitHub, or start the 5 minute timer
```

| File | Job |
| --- | --- |
| `amma/app.py` | Web routes |
| `amma/oncall.py` | The rules: when to call, what each key does |
| `amma/voice.py` | Builds the VobizXML |
| `amma/clients.py` | Talks to Vobiz and GitHub |
| `amma/signatures.py` | Checks who sent a request |
| `demo/lines.json` | Everything Amma says. Edit this to change the jokes |

## Run it (Windows PowerShell)

```
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest
.venv\Scripts\python scripts\try_locally.py
```

## Get a real call

1. Create a Vobiz account and get a number that can make outbound calls. Indian numbers need KYC.
2. Copy `.env.example` to `.env` and fill it in. Set `DRY_RUN=0`.
3. Give the server a public https address, for example with a tunnel to port 5001. Put it in `PUBLIC_URL`.
4. Start it: `.venv\Scripts\python -m amma`
5. In your GitHub repo, open Settings > Webhooks > Add webhook. Use `<PUBLIC_URL>/github/webhook`, content type `application/json`, the same secret as in `.env`, and only the **Workflow runs** event.
6. Break the build.

`python -m amma` uses Flask's development server. That is fine for a demo, not for production.

### Use a real voice

Vobiz text to speech has no Tamil voice, so this repo has MP3 files in `demo/audio/`, made with [elevenlabs.io](https://elevenlabs.io). The app and the demo play them instead of the robot voice. To use your own, replace: `scold_1.mp3`, `scold_2.mp3`, `scold_3.mp3`, `menu.mp3`, `rerun_ok.mp3`, `rerun_failed.mp3`, `snooze.mp3`, `snooze_denied.mp3`, `wrong_key.mp3`, `no_input.mp3`. For the browser demo, also list the names in `demo/audio/recordings.json`, for example `["scold_1", "menu"]`. The demo can play `details.mp3` too. Any line without a recording uses the browser's own voice. Ask before you use someone's voice.

## Safety choices

- The app can call one number, `MY_PHONE`. Nothing in a web request can change it.
- Requests without a valid GitHub or Vobiz signature are rejected.
- It places at most 6 calls an hour (`MAX_CALLS_PER_HOUR`).
- Forks and other branches are ignored.

## Limits

- State is in memory. Restarting the app forgets snoozes and the failure count.
- If you don't pick up, Amma does not call again until the next failure.

## Credits

Made with help from Claude Code. Amma's voice is AI, made with [elevenlabs.io](https://elevenlabs.io) on its free plan, so the MP3 files in `demo/audio/` are for non-commercial use only. Unofficial: not made or endorsed by Vobiz.
