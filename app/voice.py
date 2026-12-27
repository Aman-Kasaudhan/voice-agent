"""Voice simulation of the phone line: the agent speaks aloud and you answer into the microphone.

Speaking uses the voice built into Windows or macOS. Listening uses Whisper on Groq (needs GROQ_API_KEY).
"""
import io
import os
import platform
import subprocess
import wave
from array import array

from app import config
from app.channel import InteractivePhone

RATE = 16000
QUIET = 500   # peak loudness below this is treated as silence

WINDOWS_SPEAK = ("Add-Type -AssemblyName System.Speech; "
                 "(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak($env:AGENT_TEXT)")


def speak(text: str) -> None:
    """Read text aloud. It is passed as data, never as part of a command."""
    system = platform.system()
    try:
        if system == "Windows":
            subprocess.run(["powershell", "-NoProfile", "-Command", WINDOWS_SPEAK],
                           env={**os.environ, "AGENT_TEXT": text}, check=True)
        elif system == "Darwin":
            subprocess.run(["say", "--", text], check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"  (could not play audio: {error})")


def record() -> bytes | None:
    """Record from the default microphone until Enter is pressed. Returns WAV bytes, or None if silent."""
    import sounddevice

    chunks = []
    with sounddevice.RawInputStream(samplerate=RATE, channels=1, dtype="int16",
                                    callback=lambda data, *_: chunks.append(bytes(data))):
        input("  recording... press Enter when you finish ")
    frames = b"".join(chunks)
    if not frames or max(map(abs, array("h", frames))) < QUIET:
        return None
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(frames)
    return buffer.getvalue()


def speech_to_text(audio: bytes) -> str:
    from groq import Groq

    return Groq().audio.transcriptions.create(file=("reply.wav", audio), model=config.GROQ_STT_MODEL).text.strip()


class VoicePhone(InteractivePhone):
    def say(self, text: str) -> None:
        super().say(text)
        speak(text)

    def press(self) -> str | None:
        typed = input("  keypad (type a number, or v to speak): ").strip()
        if typed.lower() == "v":
            return self.listen()
        self.turns.append({"who": "customer", "text": typed})
        return typed or None

    def listen(self) -> str | None:
        input("  press Enter, then speak ")
        audio = record()
        text = speech_to_text(audio) if audio else ""
        print(f"  customer: {text or '(silence)'}")
        self.turns.append({"who": "customer", "text": text})
        return text or None
