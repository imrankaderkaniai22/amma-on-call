"""The rules: when Amma calls, and what each key does. State lives in memory."""
import logging
import secrets
import threading
import time
from dataclasses import dataclass, field

from .clients import ServiceError

log = logging.getLogger("amma")


def start_timer(seconds, action):
    timer = threading.Timer(seconds, action)
    timer.daemon = True
    timer.start()
    return timer


@dataclass
class Incident:
    run_id: int
    workflow: str
    branch: str
    failures: int
    id: str = field(default_factory=lambda: secrets.token_urlsafe(16))
    snoozes: int = 0
    reply: str | None = None  # set once a key was handled, so a repeated callback does nothing new
    timer: object = None


class OnCall:
    def __init__(self, config, vobiz, github, clock=time.time, timer=start_timer):
        self.config, self.vobiz, self.github = config, vobiz, github
        self.clock, self.timer = clock, timer
        self.lock = threading.RLock()
        self.current: dict[str, Incident] = {}  # workflow name -> open incident
        self.seen: set[tuple[int, int]] = set()
        self.calls: list[float] = []

    def build_failed(self, run_id: int, attempt: int, workflow: str, branch: str) -> str:
        with self.lock:
            if (run_id, attempt) in self.seen:
                return "duplicate"
            previous = self.current.get(workflow)
            if previous:
                self._cancel(previous)
            incident = Incident(run_id, workflow, branch, previous.failures + 1 if previous else 1)
            result = self._call(incident)  # raises ServiceError; then GitHub can redeliver
            self.seen.add((run_id, attempt))
            self.current[workflow] = incident
            return result

    def build_passed(self, workflow: str) -> str:
        with self.lock:
            incident = self.current.pop(workflow, None)
            if incident:
                self._cancel(incident)
            return "calm"

    def find(self, incident_id: str) -> Incident | None:
        with self.lock:
            return next((i for i in self.current.values() if i.id == incident_id), None)

    def press(self, incident: Incident, digit: str) -> str:
        """Returns the name of the line Amma says next."""
        with self.lock:
            if incident.reply:
                return incident.reply
            if digit == "1":
                try:
                    self.github.rerun(incident.run_id)
                    incident.reply = "rerun_ok"
                except ServiceError as err:
                    log.error("GitHub re-run failed: %s", err)
                    incident.reply = "rerun_failed"
            elif digit == "2":
                if incident.snoozes >= self.config.max_snoozes:
                    incident.reply = "snooze_denied"
                else:
                    incident.snoozes += 1
                    incident.timer = self.timer(self.config.snooze_seconds, lambda: self._snooze_over(incident))
                    incident.reply = "snooze"
            else:
                return "wrong_key"
            return incident.reply

    def _snooze_over(self, incident: Incident):
        with self.lock:
            if self.current.get(incident.workflow) is not incident:
                return
            try:
                self._call(incident)
            except ServiceError as err:
                log.error("Call after snooze failed: %s", err)

    def _call(self, incident: Incident) -> str:
        now = self.clock()
        self.calls = [t for t in self.calls if now - t < 3600]
        if len(self.calls) >= self.config.max_calls_per_hour:
            log.warning("Hourly call limit reached. Not calling.")
            return "call limit reached"
        incident.reply = None
        self.vobiz.call_me(incident.id)
        self.calls.append(now)
        return "calling"

    @staticmethod
    def _cancel(incident: Incident):
        if incident.timer:
            incident.timer.cancel()
