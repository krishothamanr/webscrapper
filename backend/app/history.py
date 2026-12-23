import uuid
from dataclasses import dataclass

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from pymongo import ReturnDocument
from pymongo.database import Database

from app.auth import DB, User, guard
from app.db import now
from app.models import LookupRequest, Profile

router = APIRouter(prefix="/api", dependencies=[Depends(guard)])
NOT_FOUND = HTTPException(404, "Not found")


def _oid(id_: str) -> ObjectId:
    try:
        return ObjectId(id_)
    except (InvalidId, TypeError):
        raise NOT_FOUND


def label_for(req: LookupRequest) -> str:
    label = ", ".join(v for v in (req.name, req.role, req.company, req.city) if v)
    return (label or req.email or req.github_url or req.linkedin_url or req.portfolio_url or "")[:200]


def new_search(db: Database, user_id, label: str, req: LookupRequest | None = None) -> str:
    doc = {"user_id": user_id, "label": label[:200], "request": req.model_dump() if req else None, "created_at": now(), "profiles": []}
    return str(db.searches.insert_one(doc).inserted_id)


def owns_search(db: Database, user_id, search_id: str) -> bool:
    return db.searches.count_documents({"_id": _oid(search_id), "user_id": user_id}, limit=1) == 1


def save_profile(db: Database, user_id, search_id: str, key: str, profile: Profile, label: str | None = None) -> None:
    update = {"$push": {"profiles": {"key": key, "profile": profile.model_dump(mode="json")}},
              "$setOnInsert": {"created_at": now(), "request": None}}
    if label:
        update["$set"] = {"label": label[:200]}
    db.searches.update_one({"_id": _oid(search_id), "user_id": user_id}, update, upsert=True)


UNSET = object()


@dataclass
class Copies:
    profile: dict
    before: dict | None
    request: dict | None
    in_search: bool
    pin_id: ObjectId | None


def find_copies(db: Database, user_id, key: str) -> Copies | None:
    """A built profile's saved copies: its search entry (preferred) and its pin."""
    search = db.searches.find_one({"user_id": user_id, "profiles.key": key})
    entry = next((p for p in search["profiles"] if p["key"] == key), None) if search else None
    pin = db.pins.find_one({"user_id": user_id, "key": key})
    src = entry or pin
    if not src:
        return None
    return Copies(src["profile"], src.get("before_github"), search.get("request") if entry else None, bool(entry), pin["_id"] if pin else None)


def write_copies(db: Database, user_id, key: str, profile: dict, before=UNSET) -> None:
    """Set the profile on every copy; `before` sets the version Remove restores (None clears it). Pin notes stay."""
    for coll, query, field in ((db.searches, {"user_id": user_id, "profiles.key": key}, "profiles.$."), (db.pins, {"user_id": user_id, "key": key}, "")):
        update: dict = {"$set": {f"{field}profile": profile}}
        if before is None:
            update["$unset"] = {f"{field}before_github": ""}
        elif before is not UNSET:
            update["$set"][f"{field}before_github"] = before
        coll.update_one(query, update)


def unsaved_search_id() -> str:
    return str(ObjectId())


def new_key() -> str:
    return uuid.uuid4().hex


def _summary(doc: dict) -> dict:
    return {"id": str(doc["_id"]), "label": doc["label"], "created_at": doc["created_at"].isoformat() + "Z",
            "profiles": [{"key": p["key"], "name": p["profile"]["name"]} for p in doc["profiles"]]}


@router.get("/history")
def history(user: User, db: DB):
    docs = db.searches.find({"user_id": user["_id"]}).sort("created_at", -1).limit(200)
    return [_summary(d) for d in docs]


@router.get("/history/{search_id}")
def search_detail(search_id: str, user: User, db: DB):
    if not (doc := db.searches.find_one({"_id": _oid(search_id), "user_id": user["_id"]})):
        raise NOT_FOUND
    return {**_summary(doc), "profiles": doc["profiles"]}


@router.delete("/history/{search_id}", status_code=204)
def delete_search(search_id: str, user: User, db: DB):
    if not db.searches.delete_one({"_id": _oid(search_id), "user_id": user["_id"]}).deleted_count:
        raise NOT_FOUND
    return Response(status_code=204)


class PinBody(BaseModel):
    search_id: str = Field(max_length=24)
    key: str = Field(max_length=32)


class NoteBody(BaseModel):
    note: str = Field(max_length=2000)


def _pin_out(doc: dict, full: bool) -> dict:
    out = {"id": str(doc["_id"]), "key": doc["key"], "name": doc["profile"]["name"], "note": doc["note"], "created_at": doc["created_at"].isoformat() + "Z"}
    return {**out, "profile": doc["profile"]} if full else out


@router.post("/pins", status_code=201)
def pin(body: PinBody, user: User, db: DB):
    if existing := db.pins.find_one({"user_id": user["_id"], "key": body.key}):
        return _pin_out(existing, False)
    search = db.searches.find_one({"_id": _oid(body.search_id), "user_id": user["_id"]}) or {}
    entry = next((p for p in search.get("profiles", []) if p["key"] == body.key), None)
    if not entry:
        raise NOT_FOUND
    doc = {"user_id": user["_id"], "key": body.key, "profile": entry["profile"], "note": "", "created_at": now()}
    if entry.get("before_github"):
        doc["before_github"] = entry["before_github"]
    doc["_id"] = db.pins.insert_one(doc).inserted_id
    return _pin_out(doc, False)


@router.get("/pins")
def pins(user: User, db: DB):
    return [_pin_out(d, False) for d in db.pins.find({"user_id": user["_id"]}).sort("created_at", -1)]


@router.get("/pins/{pin_id}")
def pin_detail(pin_id: str, user: User, db: DB):
    if not (doc := db.pins.find_one({"_id": _oid(pin_id), "user_id": user["_id"]})):
        raise NOT_FOUND
    return _pin_out(doc, True)


@router.patch("/pins/{pin_id}")
def edit_note(pin_id: str, body: NoteBody, user: User, db: DB):
    doc = db.pins.find_one_and_update({"_id": _oid(pin_id), "user_id": user["_id"]}, {"$set": {"note": body.note}}, return_document=ReturnDocument.AFTER)
    if not doc:
        raise NOT_FOUND
    return _pin_out(doc, False)


@router.delete("/pins/{pin_id}", status_code=204)
def unpin(pin_id: str, user: User, db: DB):
    if not db.pins.delete_one({"_id": _oid(pin_id), "user_id": user["_id"]}).deleted_count:
        raise NOT_FOUND
    return Response(status_code=204)
