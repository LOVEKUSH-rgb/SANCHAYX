"""
Central SANCHAY dynamic-content translation service.

Translations are stored separately from official catalog records. Generated text is
never written back to schemes, LIC plans, or free-benefit source documents.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, Optional

from app.database import get_translation_cache_collection

SUPPORTED_TRANSLATION_LANGUAGES = ("en", "hi", "mr", "bn", "te")
LANGUAGE_NAMES = {
    "en": "English",
    "hi": "Hindi",
    "mr": "Marathi",
    "bn": "Bengali",
    "te": "Telugu",
}

# Match currency expressions before generic numbers. Currency amounts are treated
# as indivisible tokens so localized text cannot change their notation or value.
_CURRENCY_PATTERN = re.compile(
    r"(?<!\w)(?:₹\s?\d+(?:,\d{2,3})*(?:\.\d+)?|(?:INR|Rs\.?)\s?\d+(?:,\d{2,3})*(?:\.\d+)?)(?![\w.])",
    re.IGNORECASE,
)

# Keep dates, amounts, percentages, plan numbers, identifiers and URLs unchanged.
# Currency must be first; _protected_tokens ignores overlapping lower-priority matches.
_PROTECTED_PATTERNS = (
    _CURRENCY_PATTERN,
    re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE),
    re.compile(r"(?<!\w)[A-Z]{2,}[A-Z0-9_-]*(?!\w)"),
    re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b"),
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"\b\d[\d,]*(?:\.\d+)?\s?%"),
    re.compile(r"\b\d[\d,]*(?:\.\d+)?\b"),
)


def _normalize_digits(value: str) -> str:
    """Normalize Unicode decimal digits to ASCII for safety comparisons only."""
    normalized = []
    for character in value:
        try:
            normalized.append(str(unicodedata.decimal(character)))
        except (TypeError, ValueError):
            normalized.append(character)
    return "".join(normalized)


def _protected_tokens(value: str) -> list[str]:
    """Return normalized protected tokens, preferring complete higher-priority spans.

    Unicode decimal digits are normalized only in these comparison tokens. The
    translated text itself is never modified, so native-language digits remain
    available for display.
    """
    matches = []
    occupied = []
    for pattern in _PROTECTED_PATTERNS:
        for match in pattern.finditer(value):
            start, end = match.span()
            if any(start < used_end and end > used_start for used_start, used_end in occupied):
                continue
            occupied.append((start, end))
            matches.append(_normalize_digits(match.group(0)))
    # Preserve occurrence counts while making comparison independent of text order.
    return sorted(matches, key=lambda item: (item.lower(), item))


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _cache_key(content_type: str, content_id: str, language: str,
               field_name: str, source_hash: str) -> str:
    raw = "|".join((content_type, content_id, language, field_name, source_hash))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _gemini_translate(text: str, language: str, official_terms: Iterable[str] = ()) -> str:
    # Reuse the already-configured Sakhi Gemini client; do not create a second provider.
    from app.services.gemini_adapter import sakhi_adapter

    client = sakhi_adapter.get_client()
    if client is None:
        raise RuntimeError("Gemini is not configured; translation was not generated.")

    # Replace each complete currency expression with an opaque placeholder. Gemini
    # must preserve the placeholder; restoring it guarantees exact source notation.
    currency_values = []

    def protect_currency(match: re.Match) -> str:
        token = f"SANCHAYCURRENCYTOKEN{len(currency_values):03d}END"
        currency_values.append((token, match.group(0)))
        return token

    protected_text = _CURRENCY_PATTERN.sub(protect_currency, text)

    terms = [str(term).strip() for term in official_terms if str(term).strip()]
    prompt = f"""
You are SANCHAY's careful Indian public-service and financial-content translator.
Translate the SOURCE TEXT into {LANGUAGE_NAMES[language]}.
Rules:
- Return only the translated text. No explanation, quotes, markdown fences, or labels.
- Preserve every protected placeholder exactly, including all SANCHAYCURRENCYTOKEN...END tokens.
- Preserve every number, amount, percentage, date, URL, acronym, plan number and identifier exactly.
- Preserve official product, scheme, institution and legal names when listed as protected terms.
- Do not add, remove, infer, simplify, or change eligibility, conditions, benefits, rates,
  deadlines, risks, legal meaning, or financial advice.
- If a phrase is ambiguous, keep the original phrase rather than guessing.
Protected official terms: {json.dumps(terms, ensure_ascii=False)}
SOURCE TEXT:
{protected_text}
""".strip()
    response = client.generate_content(
        prompt,
        generation_config={"temperature": 0.0, "max_output_tokens": 1800},
        request_options={"timeout": 20.0},
    )
    result = getattr(response, "text", None)
    if not result or not result.strip():
        raise RuntimeError("Gemini returned an empty translation.")

    translated = result.strip()
    for token, original_currency in currency_values:
        if token not in translated:
            # Do not silently accept a provider response that dropped or altered
            # a protected currency placeholder. The outer validator will fail closed.
            continue
        translated = translated.replace(token, original_currency)
    return translated


def _has_suspicious_whitespace(text: str) -> bool:
    """Reject formatting corruption without attempting to repair translated words."""
    value = str(text or "")
    return bool(re.search(r"[ \t]{2,}|\r|\n", value))


def _is_servable_cached_translation(cached: Optional[Dict[str, Any]]) -> bool:
    """Only serve generated translations that remain explicitly unapproved."""
    if not isinstance(cached, dict):
        return False

    translated = cached.get("translated_text")
    return bool(
        isinstance(translated, str)
        and translated.strip()
        and cached.get("status") == "generated_unreviewed"
        and cached.get("review_required") is True
        and not _has_suspicious_whitespace(translated.strip())
    )


def get_cached_translation(
    text: str, *, target_language: str, content_type: str, content_id: str, field_name: str
) -> Optional[Dict[str, Any]]:
    """Return a valid source-version cache entry without invoking a translator."""
    source = str(text or "")
    language = (target_language or "en").lower().strip()
    if language not in SUPPORTED_TRANSLATION_LANGUAGES:
        raise ValueError(f"Unsupported translation language: {language}")
    if language == "en" or not source.strip():
        return None
    source_hash = _content_hash(source)
    key = _cache_key(content_type, content_id, language, field_name, source_hash)
    cached = get_translation_cache_collection().find_one({"cache_key": key})
    if not _is_servable_cached_translation(cached):
        return None
    return {
        "text": cached["translated_text"].strip(),
        "language": language,
        "cache_hit": True,
        "status": cached.get("status", "generated_unreviewed"),
        "review_required": True,
        "source_hash": source_hash,
    }


def translate_content(
    text: str,
    *,
    target_language: str,
    content_type: str,
    content_id: str,
    field_name: str,
    source_version: Optional[str] = None,
    official_terms: Iterable[str] = (),
    translator: Optional[Callable[[str, str, Iterable[str]], str]] = None,
    sensitive: bool = False,
) -> Dict[str, Any]:
    """
    Translate one text field and cache it separately from source catalog data.

    The cache identity includes a hash of the source text, so source updates naturally
    invalidate old translations without deleting historical cache entries.
    """
    source = str(text or "")
    language = (target_language or "en").lower().strip()
    if language not in SUPPORTED_TRANSLATION_LANGUAGES:
        raise ValueError(f"Unsupported translation language: {language}")
    if not content_type or not content_id or not field_name:
        raise ValueError("content_type, content_id and field_name are required.")
    if language == "en" or not source.strip():
        return {
            "text": source,
            "language": language,
            "cache_hit": False,
            "status": "source",
            "review_required": False,
            "source_hash": _content_hash(source),
        }

    source_hash = _content_hash(source)
    key = _cache_key(content_type, content_id, language, field_name, source_hash)
    cache = get_translation_cache_collection()
    cached = cache.find_one({"cache_key": key})
    if _is_servable_cached_translation(cached):
        return {
            "text": cached["translated_text"].strip(),
            "language": language,
            "cache_hit": True,
            "status": cached.get("status", "generated_unreviewed"),
            "review_required": True,
            "source_hash": source_hash,
        }

    engine = translator or _gemini_translate
    translated = engine(source, language, official_terms)
    if not isinstance(translated, str) or not translated.strip():
        raise RuntimeError("Translation provider returned no usable text.")

    expected = _protected_tokens(source)
    actual = _protected_tokens(translated)
    whitespace_clean = not _has_suspicious_whitespace(translated)
    valid = expected == actual and whitespace_clean
    status = "generated_unreviewed" if valid else "validation_failed"
    review_required = True  # Human approval is required before translations are trusted.
    now = datetime.now(timezone.utc).isoformat()
    record = {
        "cache_key": key,
        "content_type": content_type,
        "content_id": str(content_id),
        "field_name": field_name,
        "language": language,
        "source_hash": source_hash,
        "source_version": source_version,
        "translated_text": translated.strip() if valid else source,
        "status": status,
        "review_required": review_required,
        "sensitive": bool(sensitive),
        "validation": {
            "protected_tokens_match": expected == actual,
            "whitespace_clean": whitespace_clean,
            "expected_token_count": len(expected),
            "actual_token_count": len(actual),
        },
        "created_at": now,
        "updated_at": now,
    }
    cache.update_one({"cache_key": key}, {"$set": record}, upsert=True)
    return {
        "text": record["translated_text"],
        "language": language,
        "cache_hit": False,
        "status": status,
        "review_required": review_required,
        "source_hash": source_hash,
        "validation": record["validation"],
    }
