"""MongoDB: variable-shaped records - transcripts, extracted JSON and agent decision logs."""
from datetime import datetime, timezone
from functools import lru_cache

from pymongo import MongoClient

from app import config


@lru_cache
def db():
    return MongoClient(config.MONGO_URL, serverSelectionTimeoutMS=3000)[config.MONGO_DB]


def reset() -> None:
    for name in ("transcripts", "extractions", "decision_logs"):
        db()[name].drop()


def save(collection: str, document: dict) -> None:
    db()[collection].insert_one({**document, "created_at": datetime.now(timezone.utc)})


def cases_sent_to_human(run_id: str | None = None) -> list:
    query = {"sent_to_human": True, **({"run_id": run_id} if run_id else {})}
    return list(db().decision_logs.find(query, {"_id": 0}).sort("created_at", 1))
