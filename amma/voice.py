"""What Amma says, as VobizXML (Speak, Play, Gather, Hangup)."""
import json
from pathlib import Path
from xml.etree import ElementTree as ET

DEMO = Path(__file__).resolve().parent.parent / "demo"
LINES = json.loads((DEMO / "lines.json").read_text(encoding="utf-8"))


class Voice:
    def __init__(self, public_url: str, audio_dir: Path = DEMO / "audio"):
        self.public_url = public_url
        self.audio_dir = audio_dir

    def _say(self, parent, name: str, text: str):
        """Play a recording if demo/audio/<name>.mp3 exists, otherwise use text to speech."""
        if (self.audio_dir / f"{name}.mp3").is_file():
            ET.SubElement(parent, "Play").text = f"{self.public_url}/audio/{name}.mp3"
        else:
            ET.SubElement(parent, "Speak", voice="WOMAN", language="en-IN").text = text

    def _gather(self, root, incident_id: str):
        return ET.SubElement(
            root, "Gather", action=f"{self.public_url}/voice/press/{incident_id}", method="POST",
            inputType="dtmf", numDigits="1", executionTimeout="10",
        )

    def answer(self, incident) -> str:
        root = ET.Element("Response")
        gather = self._gather(root, incident.id)
        level = min(incident.failures, len(LINES["scold"]))
        self._say(gather, f"scold_{level}", LINES["scold"][level - 1])
        details = LINES["details"].format(workflow=incident.workflow[:60], branch=incident.branch[:60])
        ET.SubElement(gather, "Speak", voice="WOMAN", language="en-IN").text = details
        self._say(gather, "menu", LINES["menu"])
        return self._goodbye(root, "no_input")

    def wrong_key(self, incident) -> str:
        root = ET.Element("Response")
        gather = self._gather(root, incident.id)
        self._say(gather, "wrong_key", LINES["wrong_key"])
        self._say(gather, "menu", LINES["menu"])
        return self._goodbye(root, "no_input")

    def reply(self, name: str) -> str:
        return self._goodbye(ET.Element("Response"), name)

    def _goodbye(self, root, name: str) -> str:
        self._say(root, name, LINES[name])
        ET.SubElement(root, "Hangup")
        return '<?xml version="1.0" encoding="UTF-8"?>' + ET.tostring(root, encoding="unicode")
