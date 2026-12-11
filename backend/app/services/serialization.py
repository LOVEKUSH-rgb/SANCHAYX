"""Non-mutating BSON/MongoDB serialization helpers for API responses."""

from typing import Any, Dict

try:
    from bson import ObjectId as _BsonObjectId
except ImportError:  # pragma: no cover
    _BsonObjectId = None


def is_object_id(value: Any) -> bool:
    """Return True if value is a BSON ObjectId instance."""
    if _BsonObjectId is not None and isinstance(value, _BsonObjectId):
        return True
    value_type = type(value)
    return value_type.__name__ == "ObjectId" and value_type.__module__.startswith("bson")


def sanitize_mongo_value(value: Any, *, exclude_id_key: bool = True) -> Any:
    """Recursively convert MongoDB structures to JSON-safe copies without mutating inputs."""
    if is_object_id(value):
        return str(value)
    if isinstance(value, dict):
        cleaned: Dict[Any, Any] = {}
        for key, item in value.items():
            if exclude_id_key and key == "_id":
                continue
            cleaned[key] = sanitize_mongo_value(item, exclude_id_key=exclude_id_key)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [sanitize_mongo_value(item, exclude_id_key=exclude_id_key) for item in value]
    return value


def sanitize_mongo_doc(doc: Any) -> Any:
    """Return a JSON-safe copy of a MongoDB document with internal '_id' excluded."""
    if not isinstance(doc, dict):
        return sanitize_mongo_value(doc)
    return sanitize_mongo_value(doc, exclude_id_key=True)
