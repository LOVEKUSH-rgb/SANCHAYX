"""Regression tests ensuring MongoDB BSON ObjectId values serialize cleanly."""

import copy
import json
import os
import sys
from typing import Any, Dict, List

import pytest
from bson import ObjectId
from fastapi.encoders import jsonable_encoder
from fastapi.testclient import TestClient

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.database import InMemoryMongoCollection, get_schemes_collection
from app.engine import evaluate_scheme_fit
from app.main import app
from app.routers import recommendations as recommendations_router
from app.routers import schemes as schemes_router
from app.schemas import UserGoal, UserPreferences, UserProfile
from app.services import scheme_search
from app.services.serialization import is_object_id, sanitize_mongo_doc

client = TestClient(app)


class _Cursor:
    """Minimal MongoDB-compatible cursor supporting iteration, sort, skip, and limit."""

    def __init__(self, items: List[Dict[str, Any]]):
        self._items = list(items)

    def sort(self, key: str, direction: int = 1):
        self._items.sort(key=lambda d: d.get(key, ""), reverse=direction < 0)
        return self

    def skip(self, n: int):
        self._items = self._items[n:]
        return self

    def limit(self, n: int):
        if n > 0:
            self._items = self._items[:n]
        return self

    def __iter__(self):
        return iter(self._items)

    def __len__(self):
        return len(self._items)


class _MongoObjectIdCollection:
    """Wraps InMemoryMongoCollection and attaches real bson.ObjectId '_id' fields to documents."""

    def __init__(self, base_col: InMemoryMongoCollection, include_nested_oid: bool = False):
        self._docs: List[Dict[str, Any]] = []
        for doc in base_col.find({}):
            cloned = copy.deepcopy(doc)
            cloned["_id"] = ObjectId()
            if include_nested_oid and cloned.get("scheme_id") == "ppf_001":
                cloned["audit_ref"] = ObjectId()
                cloned["freshness"] = {
                    **(cloned.get("freshness") or {}),
                    "sync_batch_id": ObjectId(),
                }
            self._docs.append(cloned)
        self._base = base_col

    def _matches(self, doc: Dict[str, Any], query: Dict[str, Any]) -> bool:
        return self._base._match_doc(doc, query)

    def find(self, query: Dict[str, Any] = None, *_args, **_kwargs):
        query = query or {}
        return _Cursor([doc for doc in self._docs if self._matches(doc, query)])

    def find_one(self, query: Dict[str, Any] = None, *_args, **_kwargs):
        query = query or {}
        for doc in self._docs:
            if self._matches(doc, query):
                return doc
        return None

    def count_documents(self, query: Dict[str, Any] = None) -> int:
        return len(self.find(query or {}))

    def distinct(self, key: str):
        vals = set()
        for doc in self._docs:
            val = doc.get(key)
            if val is not None:
                vals.add(val)
        return list(vals)


class _InMemoryLogsCollection:
    def __init__(self):
        self.records: List[Dict[str, Any]] = []

    def insert_one(self, doc: Dict[str, Any]):
        self.records.append(copy.deepcopy(doc))


def _assert_no_object_id(payload: Any, path: str = "root") -> None:
    assert not is_object_id(payload), f"BSON ObjectId leaked at {path}"
    if isinstance(payload, dict):
        assert "_id" not in payload, f"Internal '_id' key leaked at {path}"
        for k, v in payload.items():
            _assert_no_object_id(v, f"{path}.{k}")
    elif isinstance(payload, list):
        for i, item in enumerate(payload):
            _assert_no_object_id(item, f"{path}[{i}]")


@pytest.fixture
def mongo_oid_env(monkeypatch):
    base_col = get_schemes_collection()
    wrapped_col = _MongoObjectIdCollection(base_col, include_nested_oid=True)
    logs_col = _InMemoryLogsCollection()

    monkeypatch.setattr(schemes_router, "get_schemes_collection", lambda: wrapped_col)
    monkeypatch.setattr(scheme_search, "get_schemes_collection", lambda: wrapped_col)
    monkeypatch.setattr(recommendations_router, "get_schemes_collection", lambda: wrapped_col)
    monkeypatch.setattr(recommendations_router, "get_logs_collection", lambda: logs_col)
    return wrapped_col, logs_col


def test_sanitize_mongo_doc_does_not_mutate_original_document():
    oid = ObjectId()
    nested_oid = ObjectId()
    original = {
        "_id": oid,
        "scheme_id": "ppf_001",
        "nested": {"ref": nested_oid, "items": [ObjectId(), "keep"]},
    }

    cleaned = sanitize_mongo_doc(original)

    assert "_id" in original and isinstance(original["_id"], ObjectId)
    assert original["_id"] == oid
    assert isinstance(original["nested"]["ref"], ObjectId)
    assert "_id" not in cleaned
    assert cleaned["scheme_id"] == "ppf_001"
    assert cleaned["nested"]["ref"] == str(nested_oid)
    assert isinstance(cleaned["nested"]["items"][0], str)
    assert cleaned["nested"]["items"][1] == "keep"
    json.dumps(cleaned)


def test_get_schemes_list_with_bson_objectid(mongo_oid_env):
    wrapped_col, _ = mongo_oid_env
    original_ids = {d["scheme_id"]: d["_id"] for d in wrapped_col.find({})}

    res = client.get("/api/schemes?limit=10")
    assert res.status_code == 200
    payload = res.json()
    assert len(payload) == 10
    _assert_no_object_id(payload)

    res_ppf = client.get("/api/schemes?search=ppf")
    assert res_ppf.status_code == 200
    ppf_items = res_ppf.json()
    _assert_no_object_id(ppf_items)
    ppf_item = next(item for item in ppf_items if item["scheme_id"] == "ppf_001")
    assert "raw" in ppf_item and isinstance(ppf_item["raw"], dict)
    assert "_id" not in ppf_item["raw"]
    assert isinstance(ppf_item["raw"]["audit_ref"], str)
    assert isinstance(ppf_item["raw"]["freshness"]["sync_batch_id"], str)

    # Confirm original MongoDB docs were not mutated in place
    for doc in wrapped_col.find({}):
        assert isinstance(doc["_id"], ObjectId)
        assert doc["_id"] == original_ids[doc["scheme_id"]]


def test_get_scheme_detail_with_bson_objectid(mongo_oid_env):
    wrapped_col, _ = mongo_oid_env
    ppf_doc = wrapped_col.find_one({"scheme_id": "ppf_001"})
    assert ppf_doc is not None and isinstance(ppf_doc["_id"], ObjectId)
    original_oid = ppf_doc["_id"]

    res = client.get("/api/schemes/ppf_001")
    assert res.status_code == 200
    detail = res.json()
    _assert_no_object_id(detail)

    assert detail["scheme_id"] == "ppf_001"
    assert detail["verified"] is True
    assert detail["active"] is True
    assert detail["legacy"] is False
    assert detail["eligibility"]
    assert detail["raw"]["scheme_id"] == "ppf_001"
    assert "_id" not in detail["raw"]
    assert isinstance(detail["raw"]["audit_ref"], str)
    assert isinstance(detail["raw"]["freshness"]["sync_batch_id"], str)

    # Confirm original document retained its BSON ObjectId
    assert isinstance(ppf_doc["_id"], ObjectId)
    assert ppf_doc["_id"] == original_oid


def test_post_recommendations_with_bson_objectid(mongo_oid_env):
    wrapped_col, logs_col = mongo_oid_env
    res = client.post(
        "/api/recommendations",
        json={
            "profile": {
                "age": 62,
                "gender": "all",
                "residency": "Resident Indian",
                "occupation": "retired",
                "annual_income": 300000,
                "state": "Maharashtra",
            },
            "goal": {"goal": "retirement", "horizon_years": 10},
            "preferences": {
                "monthly_budget": 5000,
                "horizon_years": 10,
                "liquidity_preference": "medium",
                "tax_preference": True,
            },
        },
    )
    assert res.status_code == 200
    data = res.json()
    _assert_no_object_id(data)

    assert data["status"] == "success"
    assert len(data["exact_matches"]) >= 2
    assert len(data["recommendations"]) >= 2
    assert all("_id" not in m["scheme"] for m in data["exact_matches"])
    assert all("_id" not in m["scheme"] for m in data["closest_matches"])

    # Session log should also contain sanitized copies only
    assert len(logs_col.records) == 1
    _assert_no_object_id(logs_col.records[0])

    # Original documents must remain untouched with BSON ObjectId
    assert all(isinstance(d["_id"], ObjectId) for d in wrapped_col.find({}))


def test_evaluate_scheme_fit_produces_json_safe_scored_scheme():
    base_col = get_schemes_collection()
    ppf = copy.deepcopy(base_col.find_one({"scheme_id": "ppf_001"}))
    oid = ObjectId()
    ppf["_id"] = oid

    scored = evaluate_scheme_fit(
        ppf,
        UserProfile(age=30, gender="all", residency="Resident Indian", occupation="salaried", annual_income=400000),
        UserGoal(goal="long_term_savings", horizon_years=15),
        UserPreferences(monthly_budget=5000, horizon_years=15, liquidity_preference="medium", tax_preference=True),
    )

    assert scored.status == "ELIGIBLE"
    assert isinstance(ppf["_id"], ObjectId) and ppf["_id"] == oid
    encoded = jsonable_encoder(scored)
    _assert_no_object_id(encoded)
    json.dumps(encoded)
