import os
import re
import copy
import json
import uuid
import threading
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from dotenv import load_dotenv
from pymongo.errors import DuplicateKeyError

BACKEND_DIR = Path(__file__).resolve().parent.parent
root_env = BACKEND_DIR.parent / ".env"
backend_env = BACKEND_DIR / ".env"


def load_configured_env_file() -> Optional[Path]:
    """Load explicit SANCHAY_ENV_FILE cleanly without mixing ordinary .env, or fall back to standard .env."""
    explicit = (os.getenv("SANCHAY_ENV_FILE") or "").strip()
    if explicit:
        cand = Path(explicit)
        if not cand.is_absolute():
            rel_backend = BACKEND_DIR / cand
            rel_root = BACKEND_DIR.parent / cand
            cand = rel_backend if rel_backend.exists() else rel_root
        if not cand.exists() or not cand.is_file():
            raise FileNotFoundError(f"Configured SANCHAY_ENV_FILE does not exist: '{explicit}'")
        load_dotenv(cand, override=False)
        return cand

    # Cloud/System environment variables (e.g. Render dashboard) take highest priority.
    # Load root .env first, then backend .env as secondary, but NEVER override existing env vars.
    if root_env.exists():
        load_dotenv(root_env, override=False)
    if backend_env.exists():
        load_dotenv(backend_env, override=False)
    load_dotenv(override=False)
    return None


load_configured_env_file()


def get_mongodb_uri() -> Optional[str]:
    """Read MONGODB_URI dynamically, prioritizing cloud/system environment variables."""
    uri = os.getenv("MONGODB_URI")
    if uri and uri.strip():
        cleaned = uri.strip().strip("'\"")
        if cleaned:
            return cleaned
    return None


def get_database_name() -> str:
    """Read DATABASE_NAME dynamically from environment."""
    return os.getenv("DATABASE_NAME", "sanchay_db").strip().strip("'\"")


def mask_mongo_uri(uri: str) -> str:
    """Sanitize MongoDB connection string to ensure credentials are never exposed in logs."""
    if not uri:
        return "None"
    # Matches ://username:password@ and replaces with ://username:****@
    masked = re.sub(r'://([^:]+):([^@]+)@', r'://\1:****@', uri)
    # Also mask any password embedded in error traces matching :<password>@
    masked = re.sub(r'(?<=:)[^:@/\s]+(?=@)', '****', masked)
    return masked


MONGODB_URI = get_mongodb_uri()
DATABASE_NAME = get_database_name()

# Path for persistent local fallback storage if MongoDB service is not running
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)
FALLBACK_SCHEMES_FILE = DATA_DIR / "schemes_store.json"
FALLBACK_LOGS_FILE = DATA_DIR / "logs_store.json"
FALLBACK_USERS_FILE = DATA_DIR / "users_store.json"
FALLBACK_LIC_PLANS_FILE = DATA_DIR / "lic_plans_store.json"
FALLBACK_LIC_INFO_FILE = DATA_DIR / "lic_information_store.json"
FALLBACK_FREE_BENEFITS_FILE = DATA_DIR / "free_benefits_store.json"
FALLBACK_SOURCE_REGISTRY_FILE = DATA_DIR / "source_registry_store.json"
FALLBACK_SOURCE_SNAPSHOTS_FILE = DATA_DIR / "source_snapshots_store.json"
FALLBACK_EXTRACTED_DOCS_FILE = DATA_DIR / "extracted_documents_store.json"
FALLBACK_CANDIDATE_UPDATES_FILE = DATA_DIR / "candidate_updates_store.json"
FALLBACK_SCHEME_VERSIONS_FILE = DATA_DIR / "scheme_versions_store.json"
FALLBACK_COLLECTOR_RUNS_FILE = DATA_DIR / "collector_runs_store.json"
FALLBACK_AUDIT_LOGS_FILE = DATA_DIR / "audit_logs_store.json"
FALLBACK_COLLECTOR_LOCKS_FILE = DATA_DIR / "collector_locks_store.json"
FALLBACK_TRANSLATION_CACHE_FILE = DATA_DIR / "translation_cache_store.json"

_PRIMARY_KEY_ORDER: Tuple[str, ...] = (
    "source_id",
    "snapshot_id",
    "extraction_id",
    "candidate_id",
    "version_id",
    "run_id",
    "audit_id",
    "lock_id",
    "user_id",
    "benefit_id",
    "plan_id",
    "scheme_id",
    "id",
)

_mongo_client = None
_db = None
_use_fallback = False
_snapshot_unique_index_ready = False
_snapshot_unique_index_error: Optional[str] = None
_extracted_docs_unique_index_ready = False
_extracted_docs_unique_index_error: Optional[str] = None
_candidate_updates_unique_index_ready = False
_candidate_updates_unique_index_error: Optional[str] = None
_scheme_versions_unique_index_ready = False
_scheme_versions_unique_index_error: Optional[str] = None


class InMemoryMongoCollection:
    """
    High-fidelity MongoDB collection emulator used for zero-downtime fallback
    and test environments where MongoDB service is optional.
    Implements standard MongoDB query operators ($regex, $in, $gte, $lte, $eq, $ne, $or, $and).
    """
    def __init__(
        self,
        filename: Path,
        default_master: Optional[Path] = None,
        primary_key: Optional[str] = None,
        enforce_unique_key: bool = False,
        unique_compound_indexes: Optional[List[Tuple[str, ...]]] = None,
        partial_unique_indexes: Optional[List[Tuple[Tuple[str, ...], Dict[str, Any]]]] = None,
        max_docs: Optional[int] = None,
        compact_json: bool = False,
    ):
        self.filename = filename
        self.default_master = default_master
        self.primary_key = primary_key
        self.enforce_unique_key = enforce_unique_key
        self.max_docs = max_docs
        self.compact_json = compact_json
        self.unique_compound_indexes: List[Tuple[str, ...]] = [
            tuple(fields) for fields in (unique_compound_indexes or []) if fields
        ]
        self.partial_unique_indexes: List[Tuple[Tuple[str, ...], Dict[str, Any]]] = [
            (tuple(fields), dict(cond)) for fields, cond in (partial_unique_indexes or []) if fields
        ]
        self._lock = threading.RLock()
        self._data: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _get_nested_field(self, doc: Dict[str, Any], field: str) -> Any:
        curr: Any = doc
        for part in field.split("."):
            if isinstance(curr, dict) and part in curr:
                curr = curr[part]
            else:
                return None
        return curr

    def _check_compound_uniques(self, doc: Dict[str, Any], ignore_key: Optional[str] = None) -> None:
        for fields in self.unique_compound_indexes:
            vals = tuple(self._get_nested_field(doc, f) for f in fields)
            if any(v is None for v in vals):
                continue
            for existing_key, existing_doc in self._data.items():
                if ignore_key is not None and existing_key == ignore_key:
                    continue
                if tuple(self._get_nested_field(existing_doc, f) for f in fields) == vals:
                    raise DuplicateKeyError(
                        f"Duplicate compound key {fields}={vals} in collection '{self.filename.name}'."
                    )
        for fields, cond in self.partial_unique_indexes:
            if not self._match_doc(doc, cond):
                continue
            vals = tuple(self._get_nested_field(doc, f) for f in fields)
            if any(v is None for v in vals):
                continue
            for existing_key, existing_doc in self._data.items():
                if ignore_key is not None and existing_key == ignore_key:
                    continue
                if not self._match_doc(existing_doc, cond):
                    continue
                if tuple(self._get_nested_field(existing_doc, f) for f in fields) == vals:
                    raise DuplicateKeyError(
                        f"Duplicate partial unique key {fields}={vals} matching {cond} in '{self.filename.name}'."
                    )

    def _extract_doc_key(self, doc: Dict[str, Any], fallback_idx: Optional[int] = None) -> str:
        if self.primary_key and doc.get(self.primary_key) not in (None, ""):
            return str(doc[self.primary_key])
        for field in _PRIMARY_KEY_ORDER:
            val = doc.get(field)
            if val not in (None, ""):
                return str(val)
        if fallback_idx is not None:
            return str(fallback_idx)
        return uuid.uuid4().hex

    def _load(self):
        docs = []
        # Priority 1: load persistent fallback file if it already exists on disk (preserves non-destructive updates)
        if self.filename.exists():
            try:
                with open(self.filename, "r", encoding="utf-8") as f:
                    docs = json.load(f)
            except Exception as e:
                print(f"Notice: Failed loading fallback dataset {self.filename}: {e}")

        # Priority 2: initialize from master file only when no local store exists yet or it was empty
        if not docs and self.default_master and self.default_master.exists():
            try:
                with open(self.default_master, "r", encoding="utf-8") as f:
                    docs = json.load(f)
            except Exception as e:
                print(f"Notice: Failed loading master dataset {self.default_master}: {e}")

        if isinstance(docs, list):
            if self.max_docs and len(docs) > self.max_docs:
                docs = docs[-self.max_docs:]
            if self.compact_json:
                for doc in docs:
                    if isinstance(doc, dict):
                        for bucket_key in ("exact_matches", "closest_matches"):
                            if isinstance(doc.get(bucket_key), list):
                                for m in doc[bucket_key]:
                                    if isinstance(m, dict) and "scheme" in m:
                                        m.pop("scheme", None)
                        if isinstance(doc.get("rejected_schemes"), list):
                            doc.setdefault("rejected_count", len(doc["rejected_schemes"]))
                            doc.pop("rejected_schemes", None)
                        if isinstance(doc.get("review_required"), list):
                            doc.setdefault("review_required_count", len(doc["review_required"]))
                            doc.pop("review_required", None)
            self._data = {self._extract_doc_key(doc, idx): doc for idx, doc in enumerate(docs) if isinstance(doc, dict)}
        elif isinstance(docs, dict):
            self._data = docs
        else:
            self._data = {}

    def _save(self):
        tmp_path = None
        try:
            self.filename.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.filename.parent / f".{self.filename.name}.{uuid.uuid4().hex}.tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                if self.compact_json:
                    json.dump(list(self._data.values()), f, separators=(",", ":"), ensure_ascii=False)
                else:
                    json.dump(list(self._data.values()), f, indent=2, ensure_ascii=False)
            os.replace(tmp_path, self.filename)
            tmp_path = None
        except Exception as e:
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except Exception:
                    pass
            print(f"Warning: Failed to save store to {self.filename}: {e}")

    def _match_doc(self, doc: Dict[str, Any], query: Dict[str, Any]) -> bool:
        if not query:
            return True
        for k, v in query.items():
            if k == "$or":
                if not any(self._match_doc(doc, sub_q) for sub_q in v):
                    return False
                continue
            if k == "$and":
                if not all(self._match_doc(doc, sub_q) for sub_q in v):
                    return False
                continue
            if k == "$nor":
                if any(self._match_doc(doc, sub_q) for sub_q in v):
                    return False
                continue

            # Nested field resolution (e.g., "eligibility.gender")
            curr = doc
            parts = k.split(".")
            found = True
            for part in parts:
                if isinstance(curr, dict) and part in curr:
                    curr = curr[part]
                else:
                    found = False
                    break

            if not found:
                if isinstance(v, dict) and "$exists" in v:
                    if bool(v["$exists"]):
                        return False
                    continue
                if v is None:
                    continue
                return False

            # Evaluate Operators
            if isinstance(v, dict):
                for op, op_val in v.items():
                    if op == "$exists":
                        if bool(op_val) is False:
                            return False
                    elif op == "$regex":
                        pattern = re.compile(str(op_val), re.IGNORECASE)
                        if not pattern.search(str(curr or "")):
                            return False
                    elif op == "$in":
                        if isinstance(curr, list):
                            if not any(x in op_val for x in curr):
                                return False
                        elif curr not in op_val:
                            return False
                    elif op == "$nin":
                        if curr in op_val:
                            return False
                    elif op == "$gte":
                        if curr is None or curr < op_val:
                            return False
                    elif op == "$lte":
                        if curr is None or curr > op_val:
                            return False
                    elif op == "$gt":
                        if curr is None or curr <= op_val:
                            return False
                    elif op == "$lt":
                        if curr is None or curr >= op_val:
                            return False
                    elif op == "$ne":
                        if curr == op_val:
                            return False
                    elif op == "$eq":
                        if curr != op_val:
                            return False
            else:
                # Direct equality or element in list
                if isinstance(curr, list) and not isinstance(v, list):
                    if v not in curr:
                        return False
                elif curr != v:
                    return False
        return True

    def _apply_update_operators(self, target_doc: Dict[str, Any], update: Dict[str, Any]) -> bool:
        modified = False
        if "$set" in update and isinstance(update["$set"], dict):
            for k, v in update["$set"].items():
                parts = k.split(".")
                target = target_doc
                for part in parts[:-1]:
                    if part not in target or not isinstance(target[part], dict):
                        target[part] = {}
                    target = target[part]
                target[parts[-1]] = copy.deepcopy(v)
            modified = True
        if "$inc" in update and isinstance(update["$inc"], dict):
            for k, delta in update["$inc"].items():
                parts = k.split(".")
                target = target_doc
                for part in parts[:-1]:
                    if part not in target or not isinstance(target[part], dict):
                        target[part] = {}
                    target = target[part]
                curr_val = target.get(parts[-1], 0)
                if curr_val is None:
                    curr_val = 0
                target[parts[-1]] = curr_val + delta
            modified = True
        return modified

    @staticmethod
    def _sort_key_value(doc: Dict[str, Any], field: str):
        curr: Any = doc
        for part in field.split("."):
            if isinstance(curr, dict) and part in curr:
                curr = curr[part]
            else:
                curr = None
                break
        if curr is None:
            return (0, 0, 0.0, "")
        if isinstance(curr, (int, float)) and not isinstance(curr, bool):
            return (1, 0, float(curr), "")
        return (1, 1, 0.0, str(curr))

    def find(self, query: Optional[Dict[str, Any]] = None, projection: Optional[Dict[str, Any]] = None):
        query = query or {}
        with self._lock:
            results = [copy.deepcopy(doc) for doc in self._data.values() if self._match_doc(doc, query)]

        class Cursor:
            def __init__(self, items):
                self._items = items

            def sort(self, key, direction=1):
                if isinstance(key, (list, tuple)):
                    for field_name, dir_val in reversed(key):
                        self._items.sort(
                            key=lambda x, f=field_name: InMemoryMongoCollection._sort_key_value(x, f),
                            reverse=(dir_val < 0),
                        )
                else:
                    reverse = direction < 0
                    self._items.sort(
                        key=lambda x: InMemoryMongoCollection._sort_key_value(x, key),
                        reverse=reverse,
                    )
                return self

            def skip(self, n):
                self._items = self._items[n:]
                return self

            def limit(self, n):
                if n > 0:
                    self._items = self._items[:n]
                return self

            def to_list(self, length=None):
                if length is not None:
                    return self._items[:length]
                return self._items

            def __iter__(self):
                return iter(self._items)

            def __len__(self):
                return len(self._items)

        return Cursor(results)

    def find_one(self, query: Dict[str, Any]):
        with self._lock:
            for doc in self._data.values():
                if self._match_doc(doc, query):
                    return copy.deepcopy(doc)
        return None

    def insert_one(self, doc: Dict[str, Any]):
        with self._lock:
            doc_copy = copy.deepcopy(doc)
            key = self._extract_doc_key(doc_copy)
            if self.enforce_unique_key and key in self._data:
                raise DuplicateKeyError(f"Duplicate key '{key}' in collection '{self.filename.name}'.")
            self._check_compound_uniques(doc_copy)
            self._data[key] = doc_copy
            if self.max_docs and len(self._data) > self.max_docs:
                excess = len(self._data) - self.max_docs
                for _ in range(excess):
                    oldest_key = next(iter(self._data), None)
                    if oldest_key is None:
                        break
                    self._data.pop(oldest_key, None)
            self._save()
            class Result:
                inserted_id = key
            return Result()

    def insert_many(self, docs: List[Dict[str, Any]]):
        with self._lock:
            staged: List[Tuple[str, Dict[str, Any]]] = []
            for doc in docs:
                doc_copy = copy.deepcopy(doc)
                key = self._extract_doc_key(doc_copy)
                if self.enforce_unique_key and (key in self._data or any(sk == key for sk, _ in staged)):
                    raise DuplicateKeyError(f"Duplicate key '{key}' in collection '{self.filename.name}'.")
                self._check_compound_uniques(doc_copy)
                staged.append((key, doc_copy))
            for key, doc_copy in staged:
                self._data[key] = doc_copy
            if self.max_docs and len(self._data) > self.max_docs:
                excess = len(self._data) - self.max_docs
                for _ in range(excess):
                    oldest_key = next(iter(self._data), None)
                    if oldest_key is None:
                        break
                    self._data.pop(oldest_key, None)
            self._save()
            class Result:
                inserted_ids = [key for key, _ in staged]
            return Result()

    def update_one(self, query: Dict[str, Any], update: Dict[str, Any], upsert: bool = False):
        with self._lock:
            matched_key = None
            doc = None
            for k, candidate in self._data.items():
                if self._match_doc(candidate, query):
                    matched_key = k
                    doc = candidate
                    break
            if doc is not None:
                candidate_copy = copy.deepcopy(doc)
                modified = 1 if self._apply_update_operators(candidate_copy, update) else 0
                if modified:
                    self._check_compound_uniques(candidate_copy, ignore_key=matched_key)
                    self._data[matched_key] = candidate_copy
                    self._save()
                class Result:
                    matched_count = 1
                    modified_count = modified
                    upserted_id = None
                return Result()
            elif upsert:
                new_doc: Dict[str, Any] = {}
                if "$setOnInsert" in update and isinstance(update["$setOnInsert"], dict):
                    new_doc.update(copy.deepcopy(update["$setOnInsert"]))
                self._apply_update_operators(new_doc, update)
                ins = self.insert_one(new_doc)
                class Result:
                    matched_count = 0
                    modified_count = 1
                    upserted_id = ins.inserted_id
                return Result()
            class Result:
                matched_count = 0
                modified_count = 0
                upserted_id = None
            return Result()

    def find_one_and_update(
        self,
        query: Dict[str, Any],
        update: Dict[str, Any],
        upsert: bool = False,
        return_document: Any = False,
    ):
        with self._lock:
            matched_key = None
            doc = None
            for k, candidate in self._data.items():
                if self._match_doc(candidate, query):
                    matched_key = k
                    doc = candidate
                    break

            if doc is not None:
                before = copy.deepcopy(doc)
                candidate_copy = copy.deepcopy(doc)
                if self._apply_update_operators(candidate_copy, update):
                    self._check_compound_uniques(candidate_copy, ignore_key=matched_key)
                    self._data[matched_key] = candidate_copy
                    self._save()
                return copy.deepcopy(candidate_copy) if bool(return_document) else before

            if upsert:
                new_doc: Dict[str, Any] = {}
                if self.primary_key and isinstance(query.get(self.primary_key), (str, int)):
                    new_doc[self.primary_key] = query[self.primary_key]
                if "$setOnInsert" in update and isinstance(update["$setOnInsert"], dict):
                    new_doc.update(copy.deepcopy(update["$setOnInsert"]))
                self._apply_update_operators(new_doc, update)
                key = self._extract_doc_key(new_doc)
                if self.enforce_unique_key and key in self._data:
                    raise DuplicateKeyError(f"Duplicate key '{key}' during atomic upsert.")
                self._check_compound_uniques(new_doc)
                self._data[key] = copy.deepcopy(new_doc)
                self._save()
                return copy.deepcopy(new_doc) if bool(return_document) else None

            return None

    def delete_one(self, query: Dict[str, Any]):
        with self._lock:
            doc = None
            for candidate in self._data.values():
                if self._match_doc(candidate, query):
                    doc = candidate
                    break
            if doc is not None:
                key = self._extract_doc_key(doc)
                if key not in self._data:
                    for k, v in self._data.items():
                        if v is doc:
                            key = k
                            break
                if key in self._data:
                    del self._data[key]
                    self._save()
                    class Result:
                        deleted_count = 1
                    return Result()
            class Result:
                deleted_count = 0
            return Result()

    def delete_many(self, query: Dict[str, Any]):
        with self._lock:
            keys_to_delete = [k for k, doc in self._data.items() if self._match_doc(doc, query)]
            for k in keys_to_delete:
                del self._data[k]
            self._save()
            class Result:
                deleted_count = len(keys_to_delete)
            return Result()

    def count_documents(self, query: Dict[str, Any]) -> int:
        with self._lock:
            return len([doc for doc in self._data.values() if self._match_doc(doc, query)])

    def distinct(self, key: str, query: Optional[Dict[str, Any]] = None) -> List[Any]:
        with self._lock:
            docs = [doc for doc in self._data.values() if self._match_doc(doc, query or {})]
        vals = set()
        for doc in docs:
            curr = doc
            for part in key.split("."):
                if isinstance(curr, dict) and part in curr:
                    curr = curr[part]
                else:
                    curr = None
                    break
            if curr is not None:
                if isinstance(curr, list):
                    vals.update(curr)
                else:
                    vals.add(curr)
        return sorted(list(vals), key=lambda x: str(x))

    def create_index(self, keys, *args, **kwargs):
        if kwargs.get("unique"):
            if isinstance(keys, (list, tuple)) and len(keys) >= 1:
                fields = tuple(item[0] if isinstance(item, (list, tuple)) else str(item) for item in keys)
                with self._lock:
                    if fields not in self.unique_compound_indexes:
                        self.unique_compound_indexes.append(fields)
            elif isinstance(keys, str):
                if keys == self.primary_key:
                    self.enforce_unique_key = True
                else:
                    with self._lock:
                        if (keys,) not in self.unique_compound_indexes:
                            self.unique_compound_indexes.append((keys,))


class MongoDatabaseWrapper:
    def __init__(self, real_db=None):
        self.real_db = real_db
        self._fallback_schemes = InMemoryMongoCollection(FALLBACK_SCHEMES_FILE, default_master=DATA_DIR / "master_schemes.json", primary_key="scheme_id")
        self._fallback_logs = InMemoryMongoCollection(FALLBACK_LOGS_FILE, max_docs=200, compact_json=True)
        self._fallback_users = InMemoryMongoCollection(FALLBACK_USERS_FILE, primary_key="user_id")
        self._fallback_lic_plans = InMemoryMongoCollection(FALLBACK_LIC_PLANS_FILE, default_master=DATA_DIR / "lic_master_plans.json", primary_key="plan_id")
        self._fallback_lic_info = InMemoryMongoCollection(FALLBACK_LIC_INFO_FILE, default_master=DATA_DIR / "lic_information.json")
        self._fallback_free_benefits = InMemoryMongoCollection(FALLBACK_FREE_BENEFITS_FILE, default_master=DATA_DIR / "free_benefits_master.json", primary_key="benefit_id")
        self._fallback_source_registry = InMemoryMongoCollection(FALLBACK_SOURCE_REGISTRY_FILE, primary_key="source_id")
        self._fallback_source_snapshots = InMemoryMongoCollection(
            FALLBACK_SOURCE_SNAPSHOTS_FILE,
            primary_key="snapshot_id",
            enforce_unique_key=True,
            unique_compound_indexes=[("source_id", "sha256_hash")],
        )
        self._fallback_extracted_documents = InMemoryMongoCollection(
            FALLBACK_EXTRACTED_DOCS_FILE,
            primary_key="extraction_id",
            enforce_unique_key=True,
            unique_compound_indexes=[("snapshot_id",)],
        )
        self._fallback_candidate_updates = InMemoryMongoCollection(
            FALLBACK_CANDIDATE_UPDATES_FILE,
            primary_key="candidate_id",
            enforce_unique_key=True,
            unique_compound_indexes=[("candidate_key",)],
            partial_unique_indexes=[(("equivalence_key",), {"approval_status": "pending_review"})],
        )
        self._fallback_scheme_versions = InMemoryMongoCollection(
            FALLBACK_SCHEME_VERSIONS_FILE,
            primary_key="version_id",
            enforce_unique_key=True,
            unique_compound_indexes=[("candidate_id",)],
        )
        self._fallback_collector_runs = InMemoryMongoCollection(FALLBACK_COLLECTOR_RUNS_FILE, primary_key="run_id")
        self._fallback_audit_logs = InMemoryMongoCollection(FALLBACK_AUDIT_LOGS_FILE, primary_key="audit_id")
        self._fallback_collector_locks = InMemoryMongoCollection(
            FALLBACK_COLLECTOR_LOCKS_FILE,
            primary_key="lock_id",
            enforce_unique_key=True,
        )
        self._fallback_translation_cache = InMemoryMongoCollection(
            FALLBACK_TRANSLATION_CACHE_FILE,
            primary_key="cache_key",
            enforce_unique_key=True,
        )
        self._collection_map = {
            "schemes": self._fallback_schemes,
            "users": self._fallback_users,
            "lic_plans": self._fallback_lic_plans,
            "lic_information": self._fallback_lic_info,
            "free_benefits": self._fallback_free_benefits,
            "source_registry": self._fallback_source_registry,
            "source_snapshots": self._fallback_source_snapshots,
            "extracted_documents": self._fallback_extracted_documents,
            "candidate_updates": self._fallback_candidate_updates,
            "scheme_versions": self._fallback_scheme_versions,
            "collector_runs": self._fallback_collector_runs,
            "audit_logs": self._fallback_audit_logs,
            "collector_locks": self._fallback_collector_locks,
            "translation_cache": self._fallback_translation_cache,
        }

    def get_collection(self, name: str):
        if self.real_db is not None:
            return self.real_db[name]
        return self._collection_map.get(name, self._fallback_logs)

    def __getitem__(self, name: str):
        return self.get_collection(name)


def _detect_existing_duplicates(
    col: Any,
    fields: Tuple[str, ...],
    match_filter: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """
    Non-destructive check for pre-existing duplicate key values before unique index creation.
    Returns an actionable error summary if duplicates exist OR if aggregation fails unexpectedly.
    """
    if not hasattr(col, "aggregate"):
        return None
    try:
        base_match: Dict[str, Any] = {f: {"$exists": True, "$ne": None} for f in fields}
        if match_filter:
            base_match.update(match_filter)
        pipeline = [
            {"$match": base_match},
            {"$group": {"_id": {f: f"${f}" for f in fields}, "cnt": {"$sum": 1}}},
            {"$match": {"cnt": {"$gt": 1}}},
            {"$limit": 1},
        ]
        dups = list(col.aggregate(pipeline))
        if dups:
            return f"Duplicate values already exist for {fields}: {dups[0].get('_id')}"
    except Exception as exc:
        return f"Duplicate pre-check aggregation failed for {fields}: {mask_mongo_uri(str(exc))}"
    return None


def _ensure_unique_index_safe(
    col: Any,
    keys: Any,
    *,
    fields: Tuple[str, ...],
    name: Optional[str] = None,
    partial_filter: Optional[Dict[str, Any]] = None,
    match_filter: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, Optional[str]]:
    dup_msg = _detect_existing_duplicates(col, fields, match_filter=match_filter or partial_filter)
    if dup_msg:
        return False, dup_msg
    try:
        kwargs: Dict[str, Any] = {"unique": True}
        if name:
            kwargs["name"] = name
        if partial_filter:
            kwargs["partialFilterExpression"] = partial_filter
        col.create_index(keys, **kwargs)
        return True, None
    except Exception as exc:
        return False, mask_mongo_uri(str(exc))


def init_db():
    global _mongo_client, _db, _use_fallback
    global _snapshot_unique_index_ready, _snapshot_unique_index_error
    global _extracted_docs_unique_index_ready, _extracted_docs_unique_index_error
    global _candidate_updates_unique_index_ready, _candidate_updates_unique_index_error
    global _scheme_versions_unique_index_ready, _scheme_versions_unique_index_error
    mongo_uri = get_mongodb_uri()
    db_name = get_database_name()

    if not mongo_uri:
        print(f"Notice: MONGODB_URI not configured. Activating persistent zero-downtime database driver ({db_name}).")
        _use_fallback = True
        _snapshot_unique_index_ready = False
        _snapshot_unique_index_error = None
        _extracted_docs_unique_index_ready = False
        _extracted_docs_unique_index_error = None
        _candidate_updates_unique_index_ready = False
        _candidate_updates_unique_index_error = None
        _scheme_versions_unique_index_ready = False
        _scheme_versions_unique_index_error = None
        _db = MongoDatabaseWrapper()
        return

    masked_uri = mask_mongo_uri(mongo_uri)
    try:
        from pymongo import MongoClient
        try:
            import certifi
            ca_file = certifi.where()
        except Exception:
            ca_file = None

        client_kwargs = {
            "serverSelectionTimeoutMS": 4000,
            "connectTimeoutMS": 4000,
            "retryWrites": True,
        }
        # Provide certifi CA bundle for Atlas SRV or TLS connections when available
        if ca_file and ("mongodb+srv://" in mongo_uri or "ssl=true" in mongo_uri.lower() or "tls=true" in mongo_uri.lower()):
            client_kwargs["tlsCAFile"] = ca_file

        client = MongoClient(mongo_uri, **client_kwargs)
        # Test connection by running admin ping command
        client.admin.command('ping')
        _mongo_client = client
        _db = client[db_name]
        _use_fallback = False
        _snapshot_unique_index_ready = False
        _snapshot_unique_index_error = None
        _extracted_docs_unique_index_ready = False
        _extracted_docs_unique_index_error = None
        _candidate_updates_unique_index_ready = False
        _candidate_updates_unique_index_error = None
        _scheme_versions_unique_index_ready = False
        _scheme_versions_unique_index_error = None
        print(f"Connected successfully to MongoDB at {masked_uri}/{db_name}")

        # Setup Indexes for schemes
        schemes_col = _db["schemes"]
        schemes_col.create_index("scheme_id", unique=True)
        schemes_col.create_index("name")
        schemes_col.create_index("category")
        schemes_col.create_index("sub_category")
        schemes_col.create_index("verified")
        schemes_col.create_index("verification_status")
        schemes_col.create_index("authority")
        schemes_col.create_index("active")
        schemes_col.create_index("goals")
        schemes_col.create_index("life_stages")
        schemes_col.create_index([("name", "text"), ("short_description", "text"), ("full_description", "text")])

        # Setup Indexes for users
        users_col = _db["users"]
        users_col.create_index("email", unique=True)
        users_col.create_index("user_id", unique=True)

        # Setup Indexes for lic_plans
        lic_col = _db["lic_plans"]
        lic_col.create_index("plan_id", unique=True)
        lic_col.create_index("plan_number")
        lic_col.create_index("uin")
        lic_col.create_index("category")
        lic_col.create_index("active_status")

        # Setup Indexes for lic_information
        lic_info_col = _db["lic_information"]
        lic_info_col.create_index("organization_name")

        # Setup Indexes for free_benefits
        fb_col = _db["free_benefits"]
        fb_col.create_index("benefit_id", unique=True)
        fb_col.create_index("name")
        fb_col.create_index("level")
        fb_col.create_index("state")
        fb_col.create_index("category")
        fb_col.create_index("benefit_type")
        fb_col.create_index("status")

        # Setup Indexes for Stage 2 Intelligence Engine collections
        src_col = _db["source_registry"]
        src_col.create_index("source_id", unique=True)
        src_col.create_index("jurisdiction.code")
        src_col.create_index("source_status")
        src_col.create_index("source_type")
        src_col.create_index("official_domain")
        src_col.create_index("backoff_until")
        src_col.create_index("last_http_status")

        snap_col = _db["source_snapshots"]
        snap_col.create_index("snapshot_id", unique=True)
        snap_col.create_index("source_id")
        snap_col.create_index("sha256_hash")
        snap_col.create_index([("source_id", 1), ("fetched_at", -1), ("created_at", -1)])
        snap_ok, snap_err = _ensure_unique_index_safe(
            snap_col,
            [("source_id", 1), ("sha256_hash", 1)],
            fields=("source_id", "sha256_hash"),
            name="uniq_source_sha256",
        )
        if snap_ok:
            _snapshot_unique_index_ready = True
            _snapshot_unique_index_error = None
        else:
            _snapshot_unique_index_ready = False
            _snapshot_unique_index_error = (
                "MongoDB unique compound index 'uniq_source_sha256' on source_snapshots is unavailable "
                f"({snap_err}). Review and resolve duplicate (source_id, sha256_hash) "
                "records manually before enabling snapshot collection."
            )
            print(f"Error: {_snapshot_unique_index_error}")

        ext_col = _db["extracted_documents"]
        ext_col.create_index("extraction_id", unique=True)
        ext_col.create_index("source_id")
        ext_col.create_index("normalized_text_hash")
        ext_col.create_index("extraction_status")
        ext_col.create_index([("source_id", 1), ("extraction_status", 1), ("fetched_at", -1), ("created_at", -1)])
        ext_col.create_index([("source_id", 1), ("intelligence_processing_status", 1)])
        ext_ok, ext_err = _ensure_unique_index_safe(
            ext_col,
            "snapshot_id",
            fields=("snapshot_id",),
            name="uniq_extracted_snapshot_id",
        )
        if ext_ok:
            _extracted_docs_unique_index_ready = True
            _extracted_docs_unique_index_error = None
        else:
            _extracted_docs_unique_index_ready = False
            _extracted_docs_unique_index_error = (
                "MongoDB unique index 'uniq_extracted_snapshot_id' on extracted_documents is unavailable "
                f"({ext_err}). Review and resolve duplicate snapshot_id extraction records manually before proceeding."
            )
            print(f"Error: {_extracted_docs_unique_index_error}")

        cand_col = _db["candidate_updates"]
        cand_col.create_index("candidate_id", unique=True)
        cand_col.create_index("scheme_id")
        cand_col.create_index("approval_status")
        cand_col.create_index("source_id")
        cand_col.create_index("current_snapshot_id")
        cand_col.create_index("equivalence_key")
        cand_col.create_index([("approval_status", 1), ("review_substatus", 1), ("created_at", -1)])
        cand_col.create_index([("source_id", 1), ("created_at", -1)])
        cand_ok, cand_err = _ensure_unique_index_safe(
            cand_col,
            "candidate_key",
            fields=("candidate_key",),
            name="uniq_candidate_key",
            partial_filter={"candidate_key": {"$type": "string"}},
            match_filter={"candidate_key": {"$type": "string"}},
        )
        eq_ok, eq_err = _ensure_unique_index_safe(
            cand_col,
            "equivalence_key",
            fields=("equivalence_key",),
            name="uniq_pending_equivalence",
            partial_filter={"approval_status": "pending_review", "equivalence_key": {"$type": "string"}},
            match_filter={"approval_status": "pending_review", "equivalence_key": {"$type": "string"}},
        )
        if cand_ok and eq_ok:
            _candidate_updates_unique_index_ready = True
            _candidate_updates_unique_index_error = None
        else:
            err_parts = [p for p in (cand_err, eq_err) if p]
            _candidate_updates_unique_index_ready = False
            _candidate_updates_unique_index_error = (
                "MongoDB required unique indexes ('uniq_candidate_key' / 'uniq_pending_equivalence') on "
                f"candidate_updates are unavailable ({'; '.join(err_parts)}). "
                "Review and resolve duplicate candidate records manually before generating candidates."
            )
            print(f"Error: {_candidate_updates_unique_index_error}")

        ver_col = _db["scheme_versions"]
        ver_col.create_index("version_id", unique=True)
        ver_col.create_index("scheme_id")
        ver_col.create_index([("scheme_id", 1), ("created_at", -1)])
        ver_ok, ver_err = _ensure_unique_index_safe(
            ver_col,
            "candidate_id",
            fields=("candidate_id",),
            name="uniq_version_candidate_id",
            partial_filter={"candidate_id": {"$type": "string"}},
            match_filter={"candidate_id": {"$type": "string"}},
        )
        if ver_ok:
            _scheme_versions_unique_index_ready = True
            _scheme_versions_unique_index_error = None
        else:
            _scheme_versions_unique_index_ready = False
            _scheme_versions_unique_index_error = (
                "MongoDB unique partial index 'uniq_version_candidate_id' on scheme_versions is unavailable "
                f"({ver_err}). Review and resolve duplicate candidate_id version records manually before approving changes."
            )
            print(f"Error: {_scheme_versions_unique_index_error}")

        run_col = _db["collector_runs"]
        run_col.create_index("run_id", unique=True)
        run_col.create_index([("started_at", -1), ("run_id", -1)])
        run_col.create_index("status")

        translation_col = _db["translation_cache"]
        translation_col.create_index("cache_key", unique=True)
        translation_col.create_index([("content_type", 1), ("content_id", 1), ("language", 1)])
        translation_col.create_index("status")

        audit_col = _db["audit_logs"]
        audit_col.create_index("audit_id", unique=True)
        audit_col.create_index("target_type")
        audit_col.create_index("target_id")

        lock_col = _db["collector_locks"]
        lock_col.create_index("lock_id", unique=True)
    except Exception as e:
        err_msg = mask_mongo_uri(str(e))
        print(f"MongoDB connection notice ({masked_uri}): {err_msg}. Activating persistent zero-downtime database driver.")
        _use_fallback = True
        _snapshot_unique_index_ready = False
        _snapshot_unique_index_error = None
        _extracted_docs_unique_index_ready = False
        _extracted_docs_unique_index_error = None
        _candidate_updates_unique_index_ready = False
        _candidate_updates_unique_index_error = None
        _scheme_versions_unique_index_ready = False
        _scheme_versions_unique_index_error = None
        _db = MongoDatabaseWrapper()


def is_mongodb_active() -> bool:
    """Return True when real MongoDB is initialized and fallback driver is not active."""
    return (not _use_fallback) and (_db is not None) and (not isinstance(_db, MongoDatabaseWrapper))


def is_snapshot_unique_index_ready() -> bool:
    """Return True only when real MongoDB verified unique index 'uniq_source_sha256'."""
    return bool(_snapshot_unique_index_ready)


def get_snapshot_unique_index_error() -> Optional[str]:
    return _snapshot_unique_index_error


def is_extracted_docs_unique_index_ready() -> bool:
    """Return True only when real MongoDB verified unique index 'uniq_extracted_snapshot_id'."""
    return bool(_extracted_docs_unique_index_ready)


def get_extracted_docs_unique_index_error() -> Optional[str]:
    return _extracted_docs_unique_index_error


def is_candidate_updates_unique_index_ready() -> bool:
    """Return True only when real MongoDB verified unique index 'uniq_candidate_key'."""
    return bool(_candidate_updates_unique_index_ready)


def get_candidate_updates_unique_index_error() -> Optional[str]:
    return _candidate_updates_unique_index_error


def is_scheme_versions_unique_index_ready() -> bool:
    """Return True only when real MongoDB verified unique index 'uniq_version_candidate_id'."""
    return bool(_scheme_versions_unique_index_ready)


def get_scheme_versions_unique_index_error() -> Optional[str]:
    return _scheme_versions_unique_index_error


def get_mongo_client():
    return _mongo_client


def supports_mongo_transactions(client=None) -> Tuple[bool, Optional[str]]:
    """
    Detect actual MongoDB server topology support for multi-document ACID transactions.
    Standalone mongod returns (False, reason); replica sets and mongos return (True, None).
    """
    eff_client = client if client is not None else _mongo_client
    if eff_client is None or not is_mongodb_active():
        return False, "Active MongoDB client is not connected."
    try:
        info = eff_client.admin.command("hello")
    except Exception:
        try:
            info = eff_client.admin.command("ismaster")
        except Exception as exc:
            return False, f"Failed inspecting MongoDB topology for transaction support: {mask_mongo_uri(str(exc))}"
    if isinstance(info, dict) and (bool(info.get("setName")) or info.get("msg") == "isdbgrid"):
        return True, None
    return (
        False,
        "MongoDB deployment is standalone and does not support multi-document ACID transactions "
        "(replica set or mongos required for catalog-mutating candidate approvals).",
    )


def get_db():
    global _db
    if _db is None:
        init_db()
    return _db


def get_schemes_collection():
    db = get_db()
    return db["schemes"]


def get_logs_collection():
    db = get_db()
    return db["recommendation_logs"]


def get_users_collection():
    db = get_db()
    return db["users"]


def get_lic_plans_collection():
    db = get_db()
    return db["lic_plans"]


def get_lic_information_collection():
    db = get_db()
    return db["lic_information"]


def get_free_benefits_collection():
    db = get_db()
    return db["free_benefits"]


def get_source_registry_collection():
    db = get_db()
    return db["source_registry"]


def get_source_snapshots_collection():
    db = get_db()
    return db["source_snapshots"]


def get_extracted_documents_collection():
    db = get_db()
    return db["extracted_documents"]


def get_candidate_updates_collection():
    db = get_db()
    return db["candidate_updates"]


def get_scheme_versions_collection():
    db = get_db()
    return db["scheme_versions"]


def get_collector_runs_collection():
    db = get_db()
    return db["collector_runs"]


def get_audit_logs_collection():
    db = get_db()
    return db["audit_logs"]


def get_collector_locks_collection():
    db = get_db()
    return db["collector_locks"]


def get_translation_cache_collection():
    """Return isolated persistent translations; never the approved catalog."""
    db = get_db()
    return db["translation_cache"]

