"""Atomic collector lease locking across MongoDB and JSON fallback storage."""

import datetime
import uuid
from typing import Optional

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.database import get_collector_locks_collection
from app.schemas_intelligence import CollectorLock


def acquire_collector_lock(
    lock_id: str = "stage2b_collector_global",
    *,
    owner_token: Optional[str] = None,
    ttl_seconds: int = 600,
    purpose: str = "collector_run",
    lock_col=None,
    now_dt: Optional[datetime.datetime] = None,
) -> Optional[CollectorLock]:
    """
    Atomically acquire an exclusive lease lock, replacing it only if vacant or expired.
    Returns CollectorLock if acquired, or None if another unexpired lease holds the lock.
    """
    if ttl_seconds < 1:
        raise ValueError("ttl_seconds must be >= 1.")

    col = lock_col if lock_col is not None else get_collector_locks_collection()
    now = now_dt if now_dt is not None else datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    now_iso = now.isoformat()
    expires_iso = (now + datetime.timedelta(seconds=ttl_seconds)).isoformat()
    token = owner_token or uuid.uuid4().hex

    lease_doc = {
        "lock_id": lock_id,
        "owner_token": token,
        "acquired_at": now_iso,
        "expires_at": expires_iso,
        "purpose": purpose,
    }

    try:
        doc = col.find_one_and_update(
            {"lock_id": lock_id, "expires_at": {"$lte": now_iso}},
            {"$set": lease_doc},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError:
        return None

    if not doc or doc.get("owner_token") != token:
        return None

    clean_doc = {k: v for k, v in doc.items() if k != "_id"}
    return CollectorLock(**clean_doc)


def renew_collector_lock(
    lock_id: str,
    owner_token: str,
    *,
    ttl_seconds: int = 600,
    lock_col=None,
    now_dt: Optional[datetime.datetime] = None,
) -> Optional[CollectorLock]:
    """
    Atomically renew an unexpired lease ONLY if currently held by owner_token.
    Returns updated CollectorLock if still owned and unexpired, or None if lease was lost or expired.
    """
    if not owner_token or ttl_seconds < 1:
        return None
    col = lock_col if lock_col is not None else get_collector_locks_collection()
    now = now_dt if now_dt is not None else datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    now_iso = now.isoformat()
    new_expires_iso = (now + datetime.timedelta(seconds=ttl_seconds)).isoformat()

    doc = col.find_one_and_update(
        {
            "lock_id": lock_id,
            "owner_token": owner_token,
            "expires_at": {"$gt": now_iso},
        },
        {"$set": {"expires_at": new_expires_iso}},
        upsert=False,
        return_document=ReturnDocument.AFTER,
    )
    if not doc or doc.get("owner_token") != owner_token:
        return None
    clean_doc = {k: v for k, v in doc.items() if k != "_id"}
    return CollectorLock(**clean_doc)


def release_collector_lock(
    lock_id: str,
    owner_token: str,
    *,
    lock_col=None,
) -> bool:
    """Release the lock only if held by owner_token."""
    if not owner_token:
        return False
    col = lock_col if lock_col is not None else get_collector_locks_collection()
    res = col.delete_one({"lock_id": lock_id, "owner_token": owner_token})
    return bool(getattr(res, "deleted_count", 0) == 1)
