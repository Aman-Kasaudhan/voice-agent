import os
from datetime import date, timedelta

from dotenv import load_dotenv

load_dotenv()

LLM_MODE = os.getenv("LLM_MODE", "offline")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_STT_MODEL = os.getenv("GROQ_STT_MODEL", "whisper-large-v3")
POSTGRES_URL = os.getenv("POSTGRES_URL", "postgresql://repair:repair@localhost:5432/repair")
MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "repair")

SLOTS = ["09-11", "11-13", "14-16", "16-18"]
SLOT_LABELS = {"09-11": "9 to 11 AM", "11-13": "11 AM to 1 PM",
               "14-16": "2 to 4 PM", "16-18": "4 to 6 PM"}
TOMORROW = date.today() + timedelta(days=1)

MAX_DIAL_ATTEMPTS = 2   # first call + one retry
MAX_KEY_ATTEMPTS = 3    # menu is replayed twice after a wrong key
