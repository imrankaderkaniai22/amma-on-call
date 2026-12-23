"""Settings, read from the environment. The app refuses to start if one is missing."""
import os
import re
from dataclasses import dataclass

E164 = re.compile(r"^\+?[1-9]\d{7,14}$")


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    vobiz_auth_id: str
    vobiz_auth_token: str
    vobiz_from: str
    my_phone: str  # the only number this app can ever call
    public_url: str
    github_repo: str
    github_webhook_secret: str
    github_token: str
    watch_branch: str = "main"
    max_calls_per_hour: int = 6
    max_snoozes: int = 2
    snooze_seconds: int = 300
    dry_run: bool = False


REQUIRED = [
    "VOBIZ_AUTH_ID", "VOBIZ_AUTH_TOKEN", "VOBIZ_FROM", "MY_PHONE", "PUBLIC_URL",
    "GITHUB_REPO", "GITHUB_WEBHOOK_SECRET", "GITHUB_TOKEN",
]


def load(env=os.environ) -> Config:
    missing = [name for name in REQUIRED if not env.get(name, "").strip()]
    if missing:
        raise ConfigError("Missing settings: " + ", ".join(missing) + ". See .env.example.")
    values = {name: env[name].strip() for name in REQUIRED}
    dry_run = env.get("DRY_RUN", "0").strip() == "1"

    for name in ("VOBIZ_FROM", "MY_PHONE"):
        if not E164.match(values[name]):
            raise ConfigError(f"{name} must be one phone number with country code, like +91XXXXXXXXXX.")
    if not dry_run and not values["PUBLIC_URL"].startswith("https://"):
        raise ConfigError("PUBLIC_URL must start with https:// so call data stays encrypted.")

    return Config(
        vobiz_auth_id=values["VOBIZ_AUTH_ID"],
        vobiz_auth_token=values["VOBIZ_AUTH_TOKEN"],
        vobiz_from=values["VOBIZ_FROM"],
        my_phone=values["MY_PHONE"],
        public_url=values["PUBLIC_URL"].rstrip("/"),
        github_repo=values["GITHUB_REPO"],
        github_webhook_secret=values["GITHUB_WEBHOOK_SECRET"],
        github_token=values["GITHUB_TOKEN"],
        watch_branch=env.get("WATCH_BRANCH", "main").strip() or "main",
        max_calls_per_hour=int(env.get("MAX_CALLS_PER_HOUR", "6")),
        dry_run=dry_run,
    )
