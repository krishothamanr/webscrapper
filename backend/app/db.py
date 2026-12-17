from datetime import UTC, datetime
from functools import lru_cache

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database

from app.config import get_settings


def now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def ensure_indexes(db: Database) -> None:
    db.users.create_index("email", unique=True)
    for name in ("sessions", "tokens"):
        db[name].create_index("token_hash", unique=True)
        db[name].create_index("expires_at", expireAfterSeconds=0)
    db.attempts.create_index([("key", ASCENDING), ("at", ASCENDING)])
    db.attempts.create_index("at", expireAfterSeconds=3600)
    db.searches.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    db.pins.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    db.pins.create_index([("user_id", ASCENDING), ("key", ASCENDING)], unique=True)


@lru_cache
def get_db() -> Database:
    s = get_settings()
    db = MongoClient(s.mongodb_uri, serverSelectionTimeoutMS=10_000)[s.mongodb_db]
    ensure_indexes(db)
    return db
