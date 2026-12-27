"""The "phone line". Swap these classes for a Twilio or Exotel adapter; the agents do not change."""
from app import config


class ScriptedPhone:
    """Plays mock customers. script = {customer_id: {"ring": [...], "keys": [...], "replies": [...]}}"""

    DEFAULT = {"keys": ["1"], "replies": ["It is not cooling properly", "Near the city post office",
                                          "Same time is fine"]}

    def __init__(self, script: dict | None = None, echo: bool = False):
        self.script, self.echo = script or {}, echo
        self.turns, self._customer = [], {}

    def start(self, customer_id: str, name: str) -> None:
        source = self.script.get(customer_id, self.DEFAULT)
        self._customer = {k: list(v) for k, v in source.items()}
        self.turns = []
        if self.echo:
            print(f"\n=== Calling {name} ({customer_id}) ===")

    def _log(self, who: str, text: str) -> None:
        self.turns.append({"who": who, "text": text})
        if self.echo:
            print(f"  {who:8}: {text}")

    def _take(self, key: str, default=None):
        items = self._customer.get(key)
        return items.pop(0) if items else default

    def dial(self) -> bool:
        answered = self._take("ring", True)
        if not answered:
            self._log("system", "No answer")
        return answered

    def say(self, text: str) -> None:
        self._log("agent", text)

    def press(self) -> str | None:
        key = self._take("keys")
        self._log("customer", key if key is not None else "(no input)")
        return key

    def listen(self) -> str | None:
        reply = self._take("replies")
        self._log("customer", reply if reply is not None else "(silence)")
        return reply


class InteractivePhone(ScriptedPhone):
    """You type as the customer. Type audio:clip.wav to send speech (needs GROQ_API_KEY)."""

    def __init__(self):
        super().__init__(echo=True)

    def dial(self) -> bool:
        return input("  Answer the call? [Y/n] ").strip().lower() != "n"

    def press(self) -> str | None:
        text = input("  press    : ").strip()
        self.turns.append({"who": "customer", "text": text})
        return text or None

    def listen(self) -> str | None:
        text = input("  you      : ").strip()
        if text.startswith("audio:"):
            text = transcribe(text[6:].strip())
            print(f"  (heard)  : {text}")
        self.turns.append({"who": "customer", "text": text})
        return text or None


def transcribe(path: str) -> str:
    """Speech to text (Hindi or English) with Whisper on Groq."""
    from groq import Groq

    with open(path, "rb") as audio:
        return Groq().audio.transcriptions.create(file=(path, audio.read()), model=config.GROQ_STT_MODEL).text
