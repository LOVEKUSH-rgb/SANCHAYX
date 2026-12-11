"""Bounded snapshot persistence and SHA-256 deduplication for Stage 2B.1."""

import hashlib
import os
import re
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from pymongo.errors import DuplicateKeyError

from app.database import (
    DATA_DIR,
    InMemoryMongoCollection,
    get_snapshot_unique_index_error,
    get_source_snapshots_collection,
    is_mongodb_active,
    is_snapshot_unique_index_ready,
)
from app.schemas_intelligence import SourceSnapshot
from app.services.serialization import sanitize_mongo_doc
from app.services.source_registry import utc_now_iso

MAX_HTML_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_PDF_BYTES = 15 * 1024 * 1024  # 15 MB
MAX_CONTENT_EXCERPT_CHARS = 4096
DEFAULT_SNAPSHOT_DIR = DATA_DIR / "snapshots"

_PAIR_LOCK_GUARD = threading.Lock()
_PAIR_LOCKS: Dict[Tuple[str, str], threading.Lock] = {}


def _get_snapshot_pair_lock(source_id: str, sha256_hash: str) -> threading.Lock:
    key = (source_id, sha256_hash)
    with _PAIR_LOCK_GUARD:
        lock = _PAIR_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _PAIR_LOCKS[key] = lock
        return lock


class SnapshotSizeLimitError(ValueError):
    """Raised when fetched content exceeds Stage 2B bounded size limits."""


class SnapshotStorageError(RuntimeError):
    """Raised when snapshot artifact or metadata persistence fails."""


def max_bytes_for_content_type(content_type: Optional[str], collection_method: Optional[str] = None) -> int:
    low_ct = (content_type or "").lower()
    low_method = (collection_method or "").lower()
    if "application/pdf" in low_ct or low_method == "http_pdf":
        return MAX_PDF_BYTES
    return MAX_HTML_BYTES


def get_snapshot_dir(snapshot_dir: Optional[Path] = None) -> Path:
    if snapshot_dir is not None:
        return Path(snapshot_dir)
    env_dir = (os.getenv("SANCHAY_SNAPSHOT_DIR") or "").strip()
    if env_dir:
        return Path(env_dir)
    return DEFAULT_SNAPSHOT_DIR


def _safe_segment(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", value).strip("._")
    return cleaned or "unknown"


def _extension_for_content_type(content_type: str) -> str:
    low = (content_type or "").lower()
    if "application/pdf" in low:
        return ".pdf"
    if "json" in low:
        return ".json"
    if "xml" in low:
        return ".xml"
    if "html" in low:
        return ".html"
    return ".txt"


def _extract_bounded_text_excerpt(content_bytes: bytes, content_type: str) -> Optional[str]:
    low = (content_type or "").lower()
    if "application/pdf" in low:
        # Never embed raw binary PDF bytes into MongoDB or JSON fallback stores.
        return None
    if not any(tok in low for tok in ("text/", "html", "json", "xml")):
        return None
    decoded = content_bytes.decode("utf-8", errors="replace")
    cleaned = "".join(ch if (ch >= " " or ch in "\n\t") else " " for ch in decoded)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:MAX_CONTENT_EXCERPT_CHARS]


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _promote_artifact_no_overwrite(
    tmp_path: Path,
    artifact_path: Path,
    expected_sha256: str,
    raw_bytes: bytes,
) -> None:
    """
    Atomically promote tmp_path -> artifact_path without overwriting any existing artifact.
    Uses os.link (or O_CREAT|O_EXCL fallback if hard links are unsupported) and validates SHA-256.
    """
    try:
        try:
            os.link(tmp_path, artifact_path)
        except FileExistsError:
            pass
        except OSError:
            try:
                fd = os.open(str(artifact_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            except FileExistsError:
                pass
            else:
                with os.fdopen(fd, "wb") as ex_fh:
                    ex_fh.write(raw_bytes)
                    ex_fh.flush()
                    os.fsync(ex_fh.fileno())
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass

    actual_hash = _file_sha256(artifact_path)
    if actual_hash != expected_sha256:
        raise SnapshotStorageError(
            f"Existing snapshot artifact checksum mismatch for '{artifact_path.name}'."
        )


def save_snapshot(
    *,
    source_id: str,
    source_url: str,
    final_url: str,
    http_status: int,
    content_type: str,
    content_bytes: bytes,
    fetched_at: Optional[str] = None,
    etag: Optional[str] = None,
    last_modified: Optional[str] = None,
    collection_method: Optional[str] = None,
    snapshot_col=None,
    snapshot_dir: Optional[Path] = None,
    persist_artifact: bool = True,
) -> Dict[str, Any]:
    """
    Validate size bounds, fail closed if MongoDB lacks the required unique index,
    persist & verify the content-addressed artifact before DB commit, and deduplicate by
    (source_id, sha256_hash) without deleting permanent artifacts on DB failure.
    """
    if not isinstance(content_bytes, (bytes, bytearray)):
        raise ValueError("content_bytes must be bytes.")
    raw_bytes = bytes(content_bytes)
    size_bytes = len(raw_bytes)
    max_allowed = max_bytes_for_content_type(content_type, collection_method)
    if size_bytes > max_allowed:
        raise SnapshotSizeLimitError(
            f"Content length {size_bytes} bytes exceeds maximum allowed {max_allowed} bytes for '{content_type}'."
        )

    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()
    col = snapshot_col if snapshot_col is not None else get_source_snapshots_collection()

    # Fail closed if real MongoDB is active without the required unique compound index.
    # Single-process InMemoryMongoCollection fallback remains cleanly distinguished.
    if not isinstance(col, InMemoryMongoCollection) and is_mongodb_active() and not is_snapshot_unique_index_ready():
        reason = get_snapshot_unique_index_error() or (
            "MongoDB unique compound index 'uniq_source_sha256' on source_snapshots is unavailable. "
            "Review and resolve duplicate (source_id, sha256_hash) records manually before enabling snapshot collection."
        )
        raise SnapshotStorageError(reason)

    pair_lock = _get_snapshot_pair_lock(source_id, sha256_hash)

    with pair_lock:
        existing = col.find_one({"source_id": source_id, "sha256_hash": sha256_hash})
        if existing:
            return {
                "created": False,
                "deduplicated": True,
                "sha256_hash": sha256_hash,
                "snapshot": sanitize_mongo_doc(existing),
            }

        now_iso = utc_now_iso()
        fetched_iso = fetched_at or now_iso
        snapshot_id = f"snap_{uuid.uuid4().hex[:16]}"
        artifact_path: Optional[Path] = None
        storage_ref: Optional[str] = None

        # Step 1-3: Persist and verify the permanent content-addressed artifact BEFORE DB commit,
        # so a committed database record never points to a missing artifact.
        if persist_artifact:
            base_dir = get_snapshot_dir(snapshot_dir)
            target_dir = base_dir / _safe_segment(source_id)
            ext = _extension_for_content_type(content_type)
            artifact_path = target_dir / f"{sha256_hash}{ext}"
            storage_ref = f"{_safe_segment(source_id)}/{sha256_hash}{ext}"

            if artifact_path.exists():
                actual_hash = _file_sha256(artifact_path)
                if actual_hash != sha256_hash:
                    raise SnapshotStorageError(
                        f"Existing snapshot artifact checksum mismatch for '{artifact_path.name}'."
                    )
            else:
                tmp_path = target_dir / f".{sha256_hash}.{uuid.uuid4().hex}.tmp"
                try:
                    target_dir.mkdir(parents=True, exist_ok=True)
                    with open(tmp_path, "wb") as fh:
                        fh.write(raw_bytes)
                        fh.flush()
                        os.fsync(fh.fileno())
                except Exception as exc:
                    try:
                        tmp_path.unlink(missing_ok=True)
                    except Exception:
                        pass
                    raise SnapshotStorageError(f"Failed to write snapshot temp file for '{source_id}': {exc}") from exc

                try:
                    _promote_artifact_no_overwrite(tmp_path, artifact_path, sha256_hash, raw_bytes)
                except SnapshotStorageError:
                    raise
                except Exception as exc:
                    raise SnapshotStorageError(f"Failed to promote snapshot artifact for '{source_id}': {exc}") from exc

        excerpt = _extract_bounded_text_excerpt(raw_bytes, content_type)
        record = SourceSnapshot(
            snapshot_id=snapshot_id,
            source_id=source_id,
            source_url=source_url,
            final_url=final_url,
            fetched_at=fetched_iso,
            http_status=http_status,
            content_type=content_type,
            content_length=size_bytes,
            etag=etag,
            last_modified=last_modified,
            sha256_hash=sha256_hash,
            storage_reference=storage_ref,
            content_excerpt=excerpt,
            collection_status="collected",
            created_at=now_iso,
        ).model_dump(mode="json")

        # Step 4-6: Insert DB metadata. Never delete the permanent artifact on DB failure or duplicate key.
        try:
            col.insert_one(record)
        except DuplicateKeyError as exc:
            existing_after = col.find_one({"source_id": source_id, "sha256_hash": sha256_hash})
            if existing_after:
                return {
                    "created": False,
                    "deduplicated": True,
                    "sha256_hash": sha256_hash,
                    "snapshot": sanitize_mongo_doc(existing_after),
                }
            raise SnapshotStorageError(f"Duplicate key conflict without existing snapshot for '{source_id}': {exc}") from exc
        except Exception as exc:
            raise SnapshotStorageError(f"Failed to persist snapshot metadata for '{source_id}': {exc}") from exc

        return {
            "created": True,
            "deduplicated": False,
            "sha256_hash": sha256_hash,
            "snapshot": sanitize_mongo_doc(record),
        }


def get_latest_snapshot_for_source(
    source_id: str,
    *,
    preferred_sha256: Optional[str] = None,
    snapshot_col=None,
) -> Optional[Dict[str, Any]]:
    """
    Read-only lookup of the latest immutable snapshot for source_id.
    When preferred_sha256 (e.g. from source_registry.last_content_hash) is known,
    prefer that matching snapshot so A -> B -> A content reverts still resolve A cleanly.
    """
    col = snapshot_col if snapshot_col is not None else get_source_snapshots_collection()
    if preferred_sha256:
        matched = col.find_one({"source_id": source_id, "sha256_hash": preferred_sha256})
        if matched:
            return sanitize_mongo_doc(matched)

    docs = [sanitize_mongo_doc(d) for d in col.find({"source_id": source_id})]
    if not docs:
        return None
    docs.sort(
        key=lambda d: (
            str(d.get("fetched_at") or ""),
            str(d.get("created_at") or ""),
            str(d.get("snapshot_id") or ""),
        ),
        reverse=True,
    )
    return docs[0]
