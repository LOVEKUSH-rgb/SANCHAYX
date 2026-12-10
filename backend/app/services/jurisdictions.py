"""
Canonical Indian Geographic Jurisdictions Service.

Provides the single authoritative catalog of India's 28 States, 8 Union Territories,
and All India (Central) level for Schemes, Free Benefits, Profile, and Sakhi AI.
"""

import json
from pathlib import Path
from typing import Dict, List, Optional, Any

DATA_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "india_jurisdictions.json"


def _load_catalog() -> Dict[str, Any]:
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


_CATALOG = _load_catalog()
CENTRAL_JURISDICTION: Dict[str, Any] = _CATALOG["central"]
ALL_JURISDICTIONS: List[Dict[str, Any]] = _CATALOG["jurisdictions"]

INDIAN_STATES: List[str] = [j["name"] for j in ALL_JURISDICTIONS if j["level"] == "state"]
INDIAN_UNION_TERRITORIES: List[str] = [j["name"] for j in ALL_JURISDICTIONS if j["level"] == "ut"]
CANONICAL_JURISDICTION_NAMES: List[str] = [j["name"] for j in ALL_JURISDICTIONS]

_ALIAS_TO_JURISDICTION: Dict[str, Dict[str, Any]] = {}
for _j in ALL_JURISDICTIONS:
    _ALIAS_TO_JURISDICTION[_j["name"].strip().lower()] = _j
    _ALIAS_TO_JURISDICTION[_j["code"].strip().lower()] = _j
    for _alias in _j.get("aliases", []):
        _ALIAS_TO_JURISDICTION[str(_alias).strip().lower()] = _j

_CENTRAL_ALIASES = {str(a).strip().lower() for a in CENTRAL_JURISDICTION.get("aliases", [])}


def build_keyword_state_map() -> Dict[str, str]:
    """Return ordered keyword -> canonical state/UT map for NLP text extraction."""
    mapping: Dict[str, str] = {}
    for j in ALL_JURISDICTIONS:
        canonical = j["name"]
        mapping[canonical.lower()] = canonical
        for alias in j.get("aliases", []):
            mapping[str(alias).strip().lower()] = canonical
    return mapping


def normalize_jurisdiction(value: Optional[str]) -> Optional[str]:
    """Normalize a state/UT name, alias, or code into its canonical name."""
    if not value or not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    low = cleaned.lower()
    if low in _CENTRAL_ALIASES:
        return CENTRAL_JURISDICTION["name"]
    match = _ALIAS_TO_JURISDICTION.get(low)
    return match["name"] if match else None


def get_jurisdiction_level(value: Optional[str]) -> Optional[str]:
    """Return 'central', 'state', or 'ut' for a jurisdiction name or alias."""
    if not value or not isinstance(value, str):
        return None
    low = value.strip().lower()
    if low in _CENTRAL_ALIASES:
        return "central"
    match = _ALIAS_TO_JURISDICTION.get(low)
    return match["level"] if match else None


def get_jurisdiction_record(value: Optional[str]) -> Optional[Dict[str, Any]]:
    """Return full canonical jurisdiction record or central record."""
    if not value or not isinstance(value, str):
        return None
    low = value.strip().lower()
    if low in _CENTRAL_ALIASES:
        return CENTRAL_JURISDICTION
    return _ALIAS_TO_JURISDICTION.get(low)
