"""Web server: GitHub tells us a build broke, Vobiz asks us what Amma should say."""
import logging

from flask import Flask, Response, abort, jsonify, request, send_from_directory

from . import signatures
from .clients import GitHub, ServiceError, Vobiz
from .oncall import OnCall
from .voice import DEMO, Voice

log = logging.getLogger("amma")


def create_app(config, oncall=None, voice=None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
    oncall = oncall or OnCall(config, Vobiz(config), GitHub(config))
    voice = voice or Voice(config.public_url)

    def xml(body: str) -> Response:
        return Response(body, mimetype="application/xml")

    def incident_for(incident_id: str):
        # PUBLIC_URL, not request.url: behind a tunnel or proxy the two differ.
        url = config.public_url + request.path
        if not signatures.vobiz_ok(url, request.form.to_dict(), request.headers, config.vobiz_auth_token):
            abort(403)
        return oncall.find(incident_id) or abort(404)

    @app.post("/github/webhook")
    def github_webhook():
        if not signatures.github_ok(
            request.get_data(), request.headers.get("X-Hub-Signature-256", ""), config.github_webhook_secret
        ):
            abort(403)
        event = request.get_json(silent=True)
        if request.headers.get("X-GitHub-Event") != "workflow_run" or not isinstance(event, dict):
            return jsonify(result="ignored")
        try:
            run = event["workflow_run"]
            # The second check stops a fork whose branch is also called "main".
            ours = (
                event["action"] == "completed"
                and event["repository"]["full_name"] == config.github_repo
                and run["head_repository"]["full_name"] == config.github_repo
                and run["head_branch"] == config.watch_branch
            )
            if not ours:
                return jsonify(result="ignored")
            if run["conclusion"] == "success":
                return jsonify(result=oncall.build_passed(run["name"]))
            if run["conclusion"] not in ("failure", "timed_out"):
                return jsonify(result="ignored")
            args = (run["id"], run["run_attempt"], run["name"], run["head_branch"])
        except (KeyError, TypeError):
            abort(400)
        try:
            return jsonify(result=oncall.build_failed(*args))
        except ServiceError as err:
            log.error("Vobiz call failed: %s", err)
            return jsonify(error="could not place the call"), 502

    @app.post("/voice/answer/<incident_id>")
    def answer(incident_id):
        return xml(voice.answer(incident_for(incident_id)))

    @app.post("/voice/press/<incident_id>")
    def press(incident_id):
        incident = incident_for(incident_id)
        line = oncall.press(incident, request.form.get("Digits", ""))
        return xml(voice.wrong_key(incident) if line == "wrong_key" else voice.reply(line))

    @app.get("/")
    def demo():
        return send_from_directory(DEMO, "index.html")

    @app.get("/<path:name>")
    def demo_file(name):
        return send_from_directory(DEMO, name)

    return app
