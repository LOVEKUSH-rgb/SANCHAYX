"""Bounded, deterministic HTML/PDF document extraction for Stage 2B.2a."""

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import unicodedata
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from pymongo.errors import DuplicateKeyError
from pypdf import PdfReader

from app.database import (
    InMemoryMongoCollection,
    get_audit_logs_collection,
    get_extracted_docs_unique_index_error,
    get_extracted_documents_collection,
    is_extracted_docs_unique_index_ready,
    is_mongodb_active,
)
from app.schemas_intelligence import (
    ExtractedDocument,
    ExtractedSection,
    ExtractionStatus,
)
from app.services.jurisdictions import CANONICAL_JURISDICTION_NAMES, CENTRAL_JURISDICTION
from app.services.serialization import sanitize_mongo_doc
from app.services.snapshot_store import MAX_HTML_BYTES, MAX_PDF_BYTES, get_snapshot_dir
from app.services.source_registry import (
    _is_official_domain_pattern,
    record_audit_event,
    utc_now_iso,
    validate_and_normalize_source_url,
)

EXTRACTOR_NAME = "sanchay-deterministic-extractor"
EXTRACTOR_VERSION = "2H.1.0"

# Explicit resource limits matching Stage 2B.1 artifact limits and bounded DB storage.
MAX_PDF_PAGES = 100
MAX_NORMALIZED_TEXT_CHARS = 128_000
MAX_SECTIONS = 150
MAX_SECTION_TEXT_CHARS = 4_000
MAX_DISCOVERED_URLS = 50
MAX_SIGNALS_PER_CATEGORY = 20
MIN_SCANNED_PDF_CHARS_PER_PAGE = 25

_BOILERPLATE_TAGS = ("script", "style", "noscript", "template", "iframe", "svg", "canvas", "nav", "header", "footer", "aside", "form")
_BOILERPLATE_ROLES = {"navigation", "banner", "contentinfo", "complementary", "search"}
_BOILERPLATE_ATTR_RE = re.compile(
    r"(?:^|[\s_-])(?:breadcrumb|navbar|nav-menu|site-header|site-footer|cookie|marquee|social-share|visitor-counter|skip-link|sidebar)(?:$|[\s_-])",
    re.IGNORECASE,
)
_VOLATILE_CHROME_LINE_RE = re.compile(
    r"^(?:last\s+updated\s*(?:on|:).*|visitors?\s*(?:count|:)\s*\d+.*|copyright\s*©.*all\s+rights\s+reserved\.?|total\s+visitors\s*:.*)$",
    re.IGNORECASE,
)

# Indian government scheme extraction patterns
_AMOUNT_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:crore|lakh|lakhs|thousand|per\s+month|per\s+annum|/\s*month|/\s*year|/\s*annum|pm|pa))?|\d+(?:\.\d+)?\s*%\s*(?:p\.?a\.?|per\s+annum|interest)",
    re.IGNORECASE,
)
_AGE_RE = re.compile(
    r"(?:aged?\s+(?:between\s+)?\d{1,2}\s*(?:-|to|and)\s*\d{1,3}\s*(?:years|yrs)?|minimum\s+age\s*(?:is|of|:)?\s*\d{1,2}\s*(?:years|yrs)?|maximum\s+age\s*(?:is|of|:)?\s*\d{1,3}\s*(?:years|yrs)?|upper\s+age\s+limit\s*(?:of|:)?\s*\d{1,3}\s*(?:years|yrs)?|\d{1,2}\s+years\s+(?:and\s+above|or\s+above|or\s+more))",
    re.IGNORECASE,
)
_INCOME_RE = re.compile(
    r"(?:annual\s+(?:family\s+|household\s+)?income|family\s+income|income\s+limit|income\s+ceiling)\s*(?:up\s+to|should\s+not\s+exceed|not\s+exceeding|below|less\s+than|under|of|:)?\s*(?:₹|rs\.?|inr)?\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:lakh|lakhs|crore|thousand))?",
    re.IGNORECASE,
)
_DEADLINE_RE = re.compile(
    r"(?:(?:last\s+date|closing\s+date|deadline|open(?:s|ing)?\s+(?:from|date)|extended\s+(?:till|up\s+to|to)|w\.?e\.?f\.?)\s*(?:is|:|for\s+[a-z\s]+)?\s*(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2}))",
    re.IGNORECASE,
)
_LIFECYCLE_RE = re.compile(
    r"(?:closed\s+to\s+new\s+(?:applicants|subscriptions|enrollments?|accounts?)|discontinued|withdrawn|suspended|no\s+longer\s+accepting|superseded\s+by|replaced\s+by|merged\s+into|subsumed\s+under|last\s+date\s+extended)",
    re.IGNORECASE,
)
_BENEFIT_CONTEXT_RE = re.compile(
    r"\b(?:benefit|assistance|pension|grant|subsidy|scholarship|stipend|aid|payout|monthly|per\s+month|per\s+annum|installment|allowance|honorarium|corpus|interest|insurance\s+cover|sum\s+assured)\b",
    re.IGNORECASE,
)
_FEE_CONTEXT_RE = re.compile(
    r"\b(?:application\s+fee|registration\s+fee|processing\s+fee|late\s+fee|exam(?:ination)?\s+fee|fee|fees|penalty|fine|charges?)\b",
    re.IGNORECASE,
)
_INCOME_CONTEXT_RE = re.compile(
    r"\b(?:income|earning|bpl|turnover|salary)\b",
    re.IGNORECASE,
)
_APPLY_LINK_CUE_RE = re.compile(
    r"(?:apply|application|register|registration|enrol|enroll|portal|guideline|notification|circular|scheme|\.pdf(?:\?|$))",
    re.IGNORECASE,
)
_DEPARTMENT_RE = re.compile(
    r"(?:\b(?:Ministry|Department)\s+of\s+[A-Z][A-Za-z&\-\s]{2,55}?(?=\s*(?:,|;|\.|across\b|under\b|scheme\b|portal\b|in\b|for\b|$))|\b(?:National\s+Savings\s+Institute|NSI|PFRDA|EPFO|NABARD|SIDBI|NSDC)\b|\bGovernment\s+of\s+(?:India|"
    + "|".join(re.escape(name) for name in CANONICAL_JURISDICTION_NAMES)
    + r")\b)",
)
_CENTRAL_GEO_RE = re.compile(
    r"\b(?:All\s+India|Pan[\s-]+India|across\s+India|Central\s+Government|Government\s+of\s+India|Resident\s+Indian)\b",
    re.IGNORECASE,
)
_STATE_GEO_RE = re.compile(
    r"\b(" + "|".join(re.escape(name) for name in sorted(CANONICAL_JURISDICTION_NAMES, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
_STATE_GEO_CANONICAL_MAP = {name.lower(): name for name in CANONICAL_JURISDICTION_NAMES}
_ELIGIBILITY_LINE_RE = re.compile(
    r"\b(?:eligib(?:le|ility)|who\s+can\s+apply|applicable\s+to|applicant\s+(?:must|should)|citizen\s+of\s+india|resident\s+indian|girl\s+child|senior\s+citizen|small\s+and\s+marginal\s+farmers?|below\s+poverty\s+line|bpl\s+famil(?:y|ies)|not\s+eligible|inapplicabl(?:e|ility)|exclu(?:ded|sion))\b",
    re.IGNORECASE,
)
_PROCESS_LINE_RE = re.compile(
    r"\b(?:how\s+to\s+apply|application\s+process|apply\s+online|submit\s+(?:the\s+)?(?:application|form)|authorized\s+bank|post\s+office|nearest\s+(?:branch|csc|kendra)|e-?kyc|enrol(?:l)?ment\s+process|online\s+registration|official\s+portal)\b",
    re.IGNORECASE,
)
_DOCUMENT_KEYWORDS = (
    "Aadhaar",
    "PAN Card",
    "Ration Card",
    "Income Certificate",
    "Caste Certificate",
    "Domicile Certificate",
    "Bank Passbook",
    "Birth Certificate",
    "Disability Certificate",
    "UDID",
    "BPL Card",
    "Voter ID",
    "Passport Size Photograph",
)


class DocumentExtractionError(RuntimeError):
    """Raised when snapshot loading, fail-closed index check, or isolated parsing fails."""


def _detect_scripts(text: str) -> List[str]:
    scripts: List[str] = []
    seen = set()

    def _mark(name: str):
        if name not in seen:
            seen.add(name)
            scripts.append(name)

    for ch in text:
        code = ord(ch)
        if 0x0041 <= code <= 0x007A:
            _mark("Latin")
        elif 0x0900 <= code <= 0x097F:
            _mark("Devanagari")
        elif 0x0980 <= code <= 0x09FF:
            _mark("Bengali")
        elif 0x0A00 <= code <= 0x0A7F:
            _mark("Gurmukhi")
        elif 0x0A80 <= code <= 0x0AFF:
            _mark("Gujarati")
        elif 0x0B00 <= code <= 0x0B7F:
            _mark("Odia")
        elif 0x0B80 <= code <= 0x0BFF:
            _mark("Tamil")
        elif 0x0C00 <= code <= 0x0C7F:
            _mark("Telugu")
        elif 0x0C80 <= code <= 0x0CFF:
            _mark("Kannada")
        elif 0x0D00 <= code <= 0x0D7F:
            _mark("Malayalam")
        if len(seen) >= 6:
            break
    return scripts


def _normalize_text(raw_text: str) -> str:
    nfkc = unicodedata.normalize("NFKC", raw_text or "")
    lines: List[str] = []
    for raw_line in nfkc.splitlines():
        collapsed = re.sub(r"\s+", " ", raw_line).strip()
        if not collapsed:
            continue
        if _VOLATILE_CHROME_LINE_RE.match(collapsed):
            continue
        lines.append(collapsed)
    return "\n".join(lines)


def _strip_boilerplate_elements(root: Tag) -> None:
    for tag in list(root.find_all(_BOILERPLATE_TAGS)):
        tag.decompose()
    for elem in list(root.find_all(True)):
        if not isinstance(elem, Tag) or getattr(elem, "attrs", None) is None:
            continue
        # Never decompose elements containing an explicit <main> or <article>
        if elem.name in {"html", "body", "main", "article"} or elem.find(["main", "article"]) is not None:
            continue
        role = str(elem.get("role") or "").strip().lower()
        if role in _BOILERPLATE_ROLES:
            elem.decompose()
            continue
        classes = " ".join(elem.get("class") or []) if isinstance(elem.get("class"), list) else str(elem.get("class") or "")
        attr_str = f"{elem.get('id') or ''} {classes}".strip()
        if attr_str and _BOILERPLATE_ATTR_RE.search(attr_str):
            elem.decompose()


def _table_to_lines(table_tag: Tag) -> List[str]:
    rows = table_tag.find_all("tr")
    if not rows:
        return []
    headers: List[str] = []
    first_ths = rows[0].find_all("th")
    start_idx = 0
    if first_ths:
        headers = [re.sub(r"\s+", " ", th.get_text(" ", strip=True)).strip() for th in first_ths]
        start_idx = 1

    out_lines: List[str] = []
    for row in rows[start_idx:]:
        cells = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in row.find_all(["th", "td"])]
        cells = [c for c in cells if c]
        if not cells:
            continue
        if headers and len(headers) == len(cells):
            paired = [f"{h}: {c}" for h, c in zip(headers, cells) if h or c]
            out_lines.append(" | ".join(paired))
        else:
            out_lines.append(" | ".join(cells))
    return out_lines


def _spans_overlap(start_a: int, end_a: int, spans: List[Tuple[int, int]]) -> bool:
    return any(start_a < end_b and end_a > start_b for start_b, end_b in spans)


def _extract_signals_from_sections(
    sections: List[Dict[str, Any]],
    *,
    max_per_category: int = MAX_SIGNALS_PER_CATEGORY,
) -> Dict[str, Any]:
    """Extract deterministic rule-based facts with context classification and truncation tracking."""
    amounts: List[Dict[str, Any]] = []
    fees: List[Dict[str, Any]] = []
    ambiguous_amounts: List[Dict[str, Any]] = []
    ages: List[Dict[str, Any]] = []
    incomes: List[Dict[str, Any]] = []
    deadlines: List[Dict[str, Any]] = []
    lifecycle_cues: List[Dict[str, Any]] = []
    documents: List[Dict[str, Any]] = []
    departments: List[Dict[str, Any]] = []
    jurisdictions: List[Dict[str, Any]] = []
    eligibility_criteria: List[Dict[str, Any]] = []
    application_process: List[Dict[str, Any]] = []
    truncated_categories: List[str] = []

    def _mark_truncated(cat_name: str):
        if cat_name not in truncated_categories:
            truncated_categories.append(cat_name)

    def _append_bounded(target: List[Dict[str, Any]], cat_name: str, item: Dict[str, Any]) -> bool:
        if len(target) >= max_per_category:
            _mark_truncated(cat_name)
            return False
        target.append(item)
        return True

    def _collect(pattern: re.Pattern, target: List[Dict[str, Any]], cat_name: str, sec: Dict[str, Any]) -> List[Tuple[int, int]]:
        text = sec["text"]
        matched_spans: List[Tuple[int, int]] = []
        for m in pattern.finditer(text):
            matched_spans.append((m.start(), m.end()))
            val = re.sub(r"\s+", " ", m.group(0)).strip()
            start = max(0, m.start() - 120)
            end = min(len(text), m.end() + 180)
            _append_bounded(
                target,
                cat_name,
                {
                    "value": val,
                    "excerpt": text[start:end].strip(),
                    "page_number": sec.get("page_number"),
                    "section_heading": sec.get("heading"),
                },
            )
        return matched_spans

    seen_docs = set()
    for sec in sections:
        text = sec["text"]
        # Match incomes FIRST so currency thresholds inside income criteria are never misclassified as benefit amounts.
        income_spans = _collect(_INCOME_RE, incomes, "incomes", sec)
        _collect(_AGE_RE, ages, "ages", sec)
        _collect(_DEADLINE_RE, deadlines, "deadlines", sec)
        _collect(_LIFECYCLE_RE, lifecycle_cues, "lifecycle_cues", sec)

        for m in _AMOUNT_RE.finditer(text):
            if _spans_overlap(m.start(), m.end(), income_spans):
                continue
            val = re.sub(r"\s+", " ", m.group(0)).strip()
            # Restrict context window to the same clause/sentence so adjacent fees and benefits never cross-contaminate.
            clause_start = max(
                0,
                m.start() - 65,
                text.rfind(".", max(0, m.start() - 65), m.start()) + 1,
                text.rfind(";", max(0, m.start() - 65), m.start()) + 1,
                text.rfind("|", max(0, m.start() - 65), m.start()) + 1,
                text.rfind("\n", max(0, m.start() - 65), m.start()) + 1,
            )
            next_stops = [pos for pos in (
                text.find(".", m.end()),
                text.find(";", m.end()),
                text.find("|", m.end()),
                text.find("\n", m.end()),
            ) if pos != -1]
            clause_end = min([min(len(text), m.end() + 65)] + next_stops)
            local_ctx = text[clause_start:clause_end]
            ex_start = max(0, m.start() - 120)
            ex_end = min(len(text), m.end() + 180)
            item = {
                "value": val,
                "excerpt": text[ex_start:ex_end].strip(),
                "page_number": sec.get("page_number"),
                "section_heading": sec.get("heading"),
            }
            if _INCOME_CONTEXT_RE.search(local_ctx):
                # Contextual income reference not matched by _INCOME_RE: skip from benefit_amount
                continue
            elif _FEE_CONTEXT_RE.search(local_ctx):
                _append_bounded(fees, "fees", item)
            elif _BENEFIT_CONTEXT_RE.search(local_ctx):
                _append_bounded(amounts, "amounts", item)
            else:
                _append_bounded(ambiguous_amounts, "ambiguous_amounts", item)

        seen_depts = set()
        for dm in _DEPARTMENT_RE.finditer(text):
            dept_val = re.sub(r"\s+", " ", dm.group(0)).strip(" ,.;:")
            if len(dept_val) >= 3 and dept_val.lower() not in seen_depts:
                seen_depts.add(dept_val.lower())
                start = max(0, dm.start() - 80)
                end = min(len(text), dm.end() + 140)
                _append_bounded(
                    departments,
                    "departments",
                    {
                        "value": dept_val,
                        "excerpt": text[start:end].strip(),
                        "page_number": sec.get("page_number"),
                        "section_heading": sec.get("heading"),
                    },
                )

        seen_geos = set()
        if _CENTRAL_GEO_RE.search(text):
            m_cen = _CENTRAL_GEO_RE.search(text)
            if m_cen and "all india" not in seen_geos:
                seen_geos.add("all india")
                start = max(0, m_cen.start() - 80)
                end = min(len(text), m_cen.end() + 140)
                _append_bounded(
                    jurisdictions,
                    "jurisdictions",
                    {
                        "value": CENTRAL_JURISDICTION["name"],
                        "excerpt": text[start:end].strip(),
                        "page_number": sec.get("page_number"),
                        "section_heading": sec.get("heading"),
                    },
                )
        for gm in _STATE_GEO_RE.finditer(text):
            canon_geo = _STATE_GEO_CANONICAL_MAP.get(gm.group(1).lower())
            if canon_geo and canon_geo.lower() not in seen_geos:
                seen_geos.add(canon_geo.lower())
                start = max(0, gm.start() - 80)
                end = min(len(text), gm.end() + 140)
                _append_bounded(
                    jurisdictions,
                    "jurisdictions",
                    {
                        "value": canon_geo,
                        "excerpt": text[start:end].strip(),
                        "page_number": sec.get("page_number"),
                        "section_heading": sec.get("heading"),
                    },
                )

        for raw_line in text.splitlines():
            clean_line = raw_line.strip()
            if len(clean_line) < 12:
                continue
            bounded_line = clean_line[:240]
            if _ELIGIBILITY_LINE_RE.search(clean_line):
                _append_bounded(
                    eligibility_criteria,
                    "eligibility_criteria",
                    {
                        "value": bounded_line,
                        "excerpt": clean_line[:320],
                        "page_number": sec.get("page_number"),
                        "section_heading": sec.get("heading"),
                    },
                )
            if _PROCESS_LINE_RE.search(clean_line):
                _append_bounded(
                    application_process,
                    "application_process",
                    {
                        "value": bounded_line,
                        "excerpt": clean_line[:320],
                        "page_number": sec.get("page_number"),
                        "section_heading": sec.get("heading"),
                    },
                )

        low_sec = text.lower()
        for doc_kw in _DOCUMENT_KEYWORDS:
            if doc_kw.lower() in low_sec and doc_kw not in seen_docs:
                seen_docs.add(doc_kw)
                idx = low_sec.find(doc_kw.lower())
                start = max(0, idx - 80)
                end = min(len(text), idx + 160)
                _append_bounded(
                    documents,
                    "documents",
                    {
                        "value": doc_kw,
                        "excerpt": text[start:end].strip(),
                        "page_number": sec.get("page_number"),
                        "section_heading": sec.get("heading"),
                    },
                )

    return {
        "amounts": amounts,
        "fees": fees,
        "ambiguous_amounts": ambiguous_amounts,
        "ages": ages,
        "incomes": incomes,
        "deadlines": deadlines,
        "lifecycle_cues": lifecycle_cues,
        "documents": documents,
        "departments": departments,
        "jurisdictions": jurisdictions,
        "eligibility_criteria": eligibility_criteria,
        "application_process": application_process,
        "signals_truncated": len(truncated_categories) > 0,
        "truncated_signal_categories": truncated_categories,
    }


def _build_normalized_scheme_summary(
    *,
    title: Optional[str],
    sections: List[Dict[str, Any]],
    signals: Dict[str, Any],
    discovered_links: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compile normalized scheme fields strictly from extracted evidence without fabrication."""
    scheme_name = title
    if not scheme_name and sections:
        scheme_name = sections[0].get("heading")

    def _vals(key: str, limit: int = 10) -> List[str]:
        out: List[str] = []
        seen = set()
        for item in signals.get(key) or []:
            val = str(item.get("value") or "").strip()
            if val and val.lower() not in seen:
                seen.add(val.lower())
                out.append(val)
            if len(out) >= limit:
                break
        return out

    depts = _vals("departments", 5)
    official_urls: List[str] = []
    seen_urls = set()
    for lk in discovered_links or []:
        url_val = str(lk.get("url") or "").strip()
        if url_val and lk.get("is_official_domain") and url_val not in seen_urls:
            seen_urls.add(url_val)
            official_urls.append(url_val)
            if len(official_urls) >= 10:
                break

    return {
        "scheme_name": scheme_name,
        "department": depts[0] if depts else None,
        "departments": depts,
        "eligibility_criteria": _vals("eligibility_criteria", 10),
        "age_restrictions": _vals("ages", 10),
        "income_restrictions": _vals("incomes", 10),
        "benefits": _vals("amounts", 10),
        "required_documents": _vals("documents", 15),
        "application_process": _vals("application_process", 10),
        "official_application_urls": official_urls,
        "start_end_dates": _vals("deadlines", 10),
        "scheme_status": _vals("lifecycle_cues", 5),
        "geographic_applicability": _vals("jurisdictions", 10),
    }


def _assess_extraction_quality(
    *,
    extraction_status: str,
    sections: List[Dict[str, Any]],
    stored_text: str,
    signals: Dict[str, Any],
    scripts: List[str],
    needs_ocr_review: bool,
    text_truncated: bool,
    sections_truncated: bool,
    signals_truncated: bool,
) -> Tuple[float, List[str]]:
    """Compute deterministic extraction confidence/quality indicator and review warnings."""
    warnings: List[str] = []
    if extraction_status != ExtractionStatus.EXTRACTED.value:
        if needs_ocr_review or extraction_status == ExtractionStatus.SCANNED_PDF_NO_TEXT.value:
            warnings.append("scanned_pdf_requires_ocr_review")
            return 0.25, warnings
        warnings.append(f"non_extractable_{extraction_status}")
        return 0.0, warnings

    score = 0.45
    if len(stored_text) >= 120 and len(sections) >= 1:
        score += 0.15
    structured_hits = sum(
        1
        for key in (
            "amounts",
            "ages",
            "incomes",
            "deadlines",
            "lifecycle_cues",
            "documents",
            "departments",
            "jurisdictions",
            "eligibility_criteria",
            "application_process",
        )
        if signals.get(key)
    )
    score += min(0.35, structured_hits * 0.06)
    if structured_hits == 0:
        warnings.append("low_structured_signal_density")

    if text_truncated or sections_truncated:
        warnings.append("document_truncated_at_storage_bounds")
        score -= 0.10
    if signals_truncated:
        warnings.append("signal_extraction_truncated")
        score -= 0.05
    if any(s != "Latin" for s in scripts):
        warnings.append("non_latin_content_requires_manual_translation_review")
        score -= 0.10

    return round(max(0.05, min(1.0, score)), 2), list(dict.fromkeys(warnings))


def _bound_sections_and_text(
    raw_sections: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], str, str, bool, bool, Optional[str]]:
    full_lines = [s["text"] for s in raw_sections if s.get("text")]
    full_normalized = "\n".join(full_lines)
    full_hash = hashlib.sha256(full_normalized.encode("utf-8")).hexdigest()

    text_truncated = False
    sections_truncated = False
    reasons: List[str] = []

    bounded_sections: List[Dict[str, Any]] = []
    for idx, sec in enumerate(raw_sections):
        if len(bounded_sections) >= MAX_SECTIONS:
            sections_truncated = True
            reasons.append(f"Section count exceeded MAX_SECTIONS ({MAX_SECTIONS}).")
            break
        txt = sec["text"]
        sec_trunc = False
        if len(txt) > MAX_SECTION_TEXT_CHARS:
            txt = txt[:MAX_SECTION_TEXT_CHARS]
            sec_trunc = True
            text_truncated = True
            reasons.append(f"Section '{sec.get('section_id')}' exceeded MAX_SECTION_TEXT_CHARS ({MAX_SECTION_TEXT_CHARS}).")
        bounded_sections.append(
            {
                "section_id": sec.get("section_id") or f"sec_{idx + 1}",
                "heading": sec.get("heading"),
                "page_number": sec.get("page_number"),
                "text": txt,
                "char_count": len(txt),
                "truncated": sec_trunc,
            }
        )

    if len(full_normalized) > MAX_NORMALIZED_TEXT_CHARS:
        stored_text = full_normalized[:MAX_NORMALIZED_TEXT_CHARS]
        text_truncated = True
        reasons.append(f"Normalized text ({len(full_normalized)} chars) exceeded MAX_NORMALIZED_TEXT_CHARS ({MAX_NORMALIZED_TEXT_CHARS}).")
    else:
        stored_text = full_normalized

    reason_str = "; ".join(dict.fromkeys(reasons)) if reasons else None
    return bounded_sections, stored_text, full_hash, text_truncated, sections_truncated, reason_str


def _parse_html_bytes(raw_bytes: bytes, *, final_url: str) -> Dict[str, Any]:
    if len(raw_bytes) > MAX_HTML_BYTES:
        return {
            "extraction_status": ExtractionStatus.EXTRACTION_FAILED.value,
            "error_message": f"HTML input ({len(raw_bytes)} bytes) exceeds MAX_HTML_BYTES ({MAX_HTML_BYTES}).",
            "sections": [],
            "discovered_urls": [],
        }
    decoded = raw_bytes.decode("utf-8", errors="replace").strip()
    if not decoded:
        return {
            "extraction_status": ExtractionStatus.EMPTY_DOCUMENT.value,
            "error_message": "HTML document is empty.",
            "sections": [],
            "discovered_urls": [],
        }

    soup = BeautifulSoup(decoded, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else None
    if title:
        title = _normalize_text(title) or None

    _strip_boilerplate_elements(soup)
    content_root = soup.find("main") or soup.find("article") or soup.find(attrs={"role": "main"})
    if content_root is None or len(content_root.get_text(" ", strip=True)) < 80:
        content_root = soup.body or soup

    discovered_links: List[Dict[str, Any]] = []
    discovered_urls: List[str] = []
    seen_urls = set()

    raw_sections: List[Dict[str, Any]] = []
    current_heading: Optional[str] = title
    current_lines: List[str] = []
    sec_counter = 0

    def _flush_section():
        nonlocal sec_counter
        joined = _normalize_text("\n".join(current_lines))
        current_lines.clear()
        if not joined:
            return
        sec_counter += 1
        raw_sections.append(
            {
                "section_id": f"html_sec_{sec_counter}",
                "heading": current_heading,
                "page_number": None,
                "text": joined,
            }
        )

    for node in content_root.find_all(["h1", "h2", "h3", "h4", "p", "li", "table", "a"]):
        if node.name == "a":
            href = str(node.get("href") or "").strip()
            if not href or href.startswith("#"):
                continue
            abs_url = urljoin(final_url, href)
            try:
                norm_link, host = validate_and_normalize_source_url(abs_url, declared_official_domain=None)
            except ValueError:
                continue
            if norm_link not in seen_urls and len(discovered_links) < MAX_DISCOVERED_URLS:
                seen_urls.add(norm_link)
                anchor_txt = _normalize_text(node.get_text(" ", strip=True))[:120]
                is_official = _is_official_domain_pattern(host)
                has_apply_cue = bool(_APPLY_LINK_CUE_RE.search(f"{anchor_txt} {norm_link}"))
                discovered_urls.append(norm_link)
                discovered_links.append(
                    {
                        "url": norm_link,
                        "host": host,
                        "anchor_text": anchor_txt,
                        "section_heading": current_heading,
                        "is_official_domain": is_official,
                        "has_apply_cue": has_apply_cue,
                    }
                )
            continue

        # Avoid double-counting <p>/<li> nested inside tables already processed
        if node.name in ("p", "li") and node.find_parent("table") is not None:
            continue
        if node.name in ("h1", "h2", "h3", "h4"):
            _flush_section()
            current_heading = _normalize_text(node.get_text(" ", strip=True)) or current_heading
        elif node.name == "table":
            current_lines.extend(_table_to_lines(node))
        else:
            txt = _normalize_text(node.get_text(" ", strip=True))
            if txt:
                current_lines.append(txt)

    _flush_section()
    if not raw_sections:
        fallback_txt = _normalize_text(content_root.get_text("\n", strip=True))
        if fallback_txt:
            raw_sections.append({"section_id": "html_sec_1", "heading": title, "page_number": None, "text": fallback_txt})

    if not raw_sections:
        return {
            "extraction_status": ExtractionStatus.EMPTY_DOCUMENT.value,
            "title": title,
            "error_message": "HTML yielded no meaningful text after boilerplate removal.",
            "sections": [],
            "discovered_urls": discovered_urls,
            "discovered_links": discovered_links,
        }

    return {
        "extraction_status": ExtractionStatus.EXTRACTED.value,
        "title": title,
        "page_count": None,
        "sections": raw_sections,
        "discovered_urls": discovered_urls,
        "discovered_links": discovered_links,
    }


def _parse_pdf_bytes(raw_bytes: bytes) -> Dict[str, Any]:
    if len(raw_bytes) > MAX_PDF_BYTES:
        return {
            "extraction_status": ExtractionStatus.EXTRACTION_FAILED.value,
            "error_message": f"PDF input ({len(raw_bytes)} bytes) exceeds MAX_PDF_BYTES ({MAX_PDF_BYTES}).",
            "sections": [],
            "discovered_urls": [],
        }
    if not raw_bytes.strip():
        return {
            "extraction_status": ExtractionStatus.EMPTY_DOCUMENT.value,
            "error_message": "PDF file is empty.",
            "sections": [],
            "discovered_urls": [],
        }

    try:
        reader = PdfReader(io.BytesIO(raw_bytes), strict=False)
        if getattr(reader, "is_encrypted", False):
            return {
                "extraction_status": ExtractionStatus.UNSUPPORTED_FORMAT.value,
                "error_message": "PDF is encrypted/password-protected and cannot be parsed safely.",
                "sections": [],
                "discovered_urls": [],
            }
        total_pages = len(reader.pages)
    except Exception as exc:
        return {
            "extraction_status": ExtractionStatus.EXTRACTION_FAILED.value,
            "error_message": f"Malformed or unreadable PDF: {exc}",
            "sections": [],
            "discovered_urls": [],
        }

    if total_pages == 0:
        return {
            "extraction_status": ExtractionStatus.EMPTY_DOCUMENT.value,
            "page_count": 0,
            "error_message": "PDF contains zero pages.",
            "sections": [],
            "discovered_urls": [],
        }

    pages_to_read = min(total_pages, MAX_PDF_PAGES)
    raw_sections: List[Dict[str, Any]] = []
    printable_chars = 0
    trunc_note = (
        f"PDF page count ({total_pages}) exceeded MAX_PDF_PAGES ({MAX_PDF_PAGES})."
        if total_pages > MAX_PDF_PAGES
        else None
    )

    try:
        meta = getattr(reader, "metadata", None)
        title = _normalize_text(str(getattr(meta, "title", "") or "")) or None if meta else None
    except Exception:
        title = None

    for idx in range(pages_to_read):
        page_num = idx + 1
        try:
            page_txt = reader.pages[idx].extract_text() or ""
        except Exception as exc:
            return {
                "extraction_status": ExtractionStatus.EXTRACTION_FAILED.value,
                "page_count": total_pages,
                "error_message": f"PDF page {page_num} text extraction failed: {exc}",
                "sections": [],
                "discovered_urls": [],
            }
        norm_page = _normalize_text(page_txt)
        printable_chars += sum(1 for ch in norm_page if not ch.isspace())
        if norm_page:
            raw_sections.append(
                {
                    "section_id": f"pdf_page_{page_num}",
                    "heading": f"Page {page_num}",
                    "page_number": page_num,
                    "text": norm_page,
                }
            )

    chars_per_page = printable_chars / max(1, pages_to_read)
    if chars_per_page < MIN_SCANNED_PDF_CHARS_PER_PAGE:
        return {
            "extraction_status": ExtractionStatus.SCANNED_PDF_NO_TEXT.value,
            "title": title,
            "page_count": total_pages,
            "needs_ocr_review": True,
            "sections": raw_sections,
            "discovered_urls": [],
            "error_message": "PDF appears image-based/scanned with insufficient selectable text (OCR deferred).",
        }

    return {
        "extraction_status": ExtractionStatus.EXTRACTED.value,
        "title": title,
        "page_count": total_pages,
        "needs_ocr_review": False,
        "sections": raw_sections,
        "discovered_urls": [],
        "extra_truncation_reason": trunc_note,
    }


def _parse_bytes_in_process(raw_bytes: bytes, *, content_type: str, final_url: str) -> Dict[str, Any]:
    low_ct = (content_type or "").split(";", 1)[0].strip().lower()
    if "application/pdf" in low_ct:
        return _parse_pdf_bytes(raw_bytes)
    if low_ct in {"text/html", "application/xhtml+xml"} or "html" in low_ct:
        return _parse_html_bytes(raw_bytes, final_url=final_url)
    if low_ct in {"application/json", "application/problem+json", "text/plain", "application/xml", "text/xml", "application/rss+xml", "application/atom+xml"}:
        decoded = _normalize_text(raw_bytes[:MAX_HTML_BYTES].decode("utf-8", errors="replace"))
        if not decoded:
            return {"extraction_status": ExtractionStatus.EMPTY_DOCUMENT.value, "error_message": "Document is empty.", "sections": [], "discovered_urls": []}
        return {
            "extraction_status": ExtractionStatus.EXTRACTED.value,
            "sections": [{"section_id": "text_sec_1", "heading": None, "page_number": None, "text": decoded}],
            "discovered_urls": [],
        }
    return {
        "extraction_status": ExtractionStatus.UNSUPPORTED_FORMAT.value,
        "error_message": f"Unsupported Content-Type '{content_type}'.",
        "sections": [],
        "discovered_urls": [],
    }


def _parse_bytes_isolated_subprocess(
    raw_bytes: bytes,
    *,
    content_type: str,
    final_url: str,
    timeout_seconds: float,
) -> Dict[str, Any]:
    """
    Execute parsing inside an isolated OS child process so stuck or pathological parsers
    are forcibly terminated with proc.kill() on wall-clock timeout.
    """
    backend_root = str(Path(__file__).resolve().parent.parent.parent)
    env = dict(os.environ)
    env["PYTHONPATH"] = backend_root
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.setdefault("MONGODB_URI", "")

    cmd = [
        sys.executable,
        "-m",
        "app.services.document_extractor",
        "--worker",
        "--content-type",
        content_type,
        "--final-url",
        final_url,
    ]
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=backend_root,
        env=env,
    )
    try:
        stdout_data, stderr_data = proc.communicate(input=raw_bytes, timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        return {
            "extraction_status": ExtractionStatus.EXTRACTION_FAILED.value,
            "error_message": f"Isolated parser process exceeded hard timeout ({timeout_seconds}s) and was killed.",
            "sections": [],
            "discovered_urls": [],
        }

    if proc.returncode != 0:
        err_txt = stderr_data.decode("utf-8", errors="replace").strip()[-400:]
        return {
            "extraction_status": ExtractionStatus.EXTRACTION_FAILED.value,
            "error_message": f"Isolated parser failed (exit {proc.returncode}): {err_txt}",
            "sections": [],
            "discovered_urls": [],
            "discovered_links": [],
        }
    try:
        parsed_out = json.loads(stdout_data.decode("utf-8"))
        if not isinstance(parsed_out, dict):
            raise ValueError("Worker stdout JSON was not an object.")
        return parsed_out
    except Exception as exc:
        return {
            "extraction_status": ExtractionStatus.EXTRACTION_FAILED.value,
            "error_message": f"Isolated parser returned invalid JSON output: {exc}",
            "sections": [],
            "discovered_urls": [],
            "discovered_links": [],
        }


def extract_snapshot_document(
    snapshot: Dict[str, Any],
    *,
    raw_bytes: Optional[bytes] = None,
    snapshot_dir: Optional[Path] = None,
    extraction_col=None,
    audit_col=None,
    hard_timeout_seconds: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Deterministically extract text and structured signals from an immutable Stage 2B.1 snapshot.
    Does not claim ordinary in-process parsing can interrupt stuck parsers unless hard_timeout_seconds is used.
    """
    if not isinstance(snapshot, dict) or not snapshot.get("snapshot_id"):
        raise ValueError("Valid snapshot metadata with snapshot_id is required.")

    snapshot_id = str(snapshot["snapshot_id"])
    source_id = str(snapshot.get("source_id") or "")
    content_type = str(snapshot.get("content_type") or "")
    final_url = str(snapshot.get("final_url") or snapshot.get("source_url") or "")
    source_url = str(snapshot.get("source_url") or final_url)
    fetched_at = str(snapshot.get("fetched_at") or utc_now_iso())
    sha256_hash = str(snapshot.get("sha256_hash") or "")

    col = extraction_col if extraction_col is not None else get_extracted_documents_collection()
    if not isinstance(col, InMemoryMongoCollection) and is_mongodb_active() and not is_extracted_docs_unique_index_ready():
        reason = get_extracted_docs_unique_index_error() or (
            "MongoDB unique index 'uniq_extracted_snapshot_id' on extracted_documents is unavailable."
        )
        raise DocumentExtractionError(reason)

    existing = col.find_one({"snapshot_id": snapshot_id})
    if existing:
        return {"created": False, "deduplicated": True, "extraction": sanitize_mongo_doc(existing)}

    payload_bytes = raw_bytes
    missing_or_inaccessible_parsed: Optional[Dict[str, Any]] = None
    if payload_bytes is None:
        storage_ref = snapshot.get("storage_reference")
        if storage_ref is not None:
            if not isinstance(storage_ref, str) or not storage_ref.strip() or "\x00" in storage_ref:
                raise DocumentExtractionError("Invalid empty or malformed snapshot storage_reference.")
            if Path(storage_ref).is_absolute():
                raise DocumentExtractionError("Absolute snapshot storage_reference paths are prohibited.")
            base_dir = get_snapshot_dir(snapshot_dir).resolve()
            raw_candidate = base_dir / storage_ref
            candidate_path = raw_candidate.resolve()
            if candidate_path == base_dir or not candidate_path.is_relative_to(base_dir):
                raise DocumentExtractionError("Snapshot storage_reference escapes configured snapshot directory.")
            if not candidate_path.exists() or not candidate_path.is_file():
                missing_or_inaccessible_parsed = {
                    "extraction_status": ExtractionStatus.EXTRACTION_FAILED.value,
                    "error_message": f"missing_snapshot_artifact: '{storage_ref}' was not found inside snapshot store.",
                    "sections": [],
                    "discovered_urls": [],
                    "discovered_links": [],
                }
            else:
                try:
                    payload_bytes = candidate_path.read_bytes()
                except OSError as exc:
                    missing_or_inaccessible_parsed = {
                        "extraction_status": ExtractionStatus.EXTRACTION_FAILED.value,
                        "error_message": f"inaccessible_snapshot_artifact: {exc}",
                        "sections": [],
                        "discovered_urls": [],
                        "discovered_links": [],
                    }
        elif snapshot.get("content_excerpt"):
            payload_bytes = str(snapshot["content_excerpt"]).encode("utf-8")

    if missing_or_inaccessible_parsed is not None:
        parsed = missing_or_inaccessible_parsed
    elif payload_bytes is None:
        parsed = {
            "extraction_status": ExtractionStatus.EMPTY_DOCUMENT.value,
            "error_message": "No snapshot bytes or artifact available for extraction.",
            "sections": [],
            "discovered_urls": [],
            "discovered_links": [],
        }
    elif hard_timeout_seconds is not None:
        parsed = _parse_bytes_isolated_subprocess(
            payload_bytes,
            content_type=content_type,
            final_url=final_url,
            timeout_seconds=float(hard_timeout_seconds),
        )
    else:
        parsed = _parse_bytes_in_process(payload_bytes, content_type=content_type, final_url=final_url)

    raw_sections = parsed.get("sections") or []
    bounded_sections, stored_text, norm_hash, text_trunc, sec_trunc, trunc_reason = _bound_sections_and_text(raw_sections)
    extra_trunc = parsed.get("extra_truncation_reason")
    if extra_trunc:
        text_trunc = True
        sec_trunc = True
        trunc_reason = f"{extra_trunc}; {trunc_reason}" if trunc_reason else extra_trunc

    # Extract deterministic signals from full parsed sections before truncation so no signal/evidence is dropped.
    if raw_sections:
        signals = _extract_signals_from_sections(raw_sections)
    else:
        signals = {
            "amounts": [],
            "fees": [],
            "ambiguous_amounts": [],
            "ages": [],
            "incomes": [],
            "deadlines": [],
            "lifecycle_cues": [],
            "documents": [],
            "departments": [],
            "jurisdictions": [],
            "eligibility_criteria": [],
            "application_process": [],
            "signals_truncated": False,
            "truncated_signal_categories": [],
        }
    signals_trunc = bool(signals.get("signals_truncated"))
    trunc_sig_cats = list(signals.get("truncated_signal_categories") or [])
    if signals_trunc:
        sig_note = f"Per-category signal limit ({MAX_SIGNALS_PER_CATEGORY}) reached for: {', '.join(trunc_sig_cats)}."
        trunc_reason = f"{trunc_reason}; {sig_note}" if trunc_reason else sig_note
    scripts = _detect_scripts(" ".join(s["text"][:4000] for s in raw_sections[:10])) if raw_sections else []
    bounded_links = list(parsed.get("discovered_links") or [])[:MAX_DISCOVERED_URLS]
    normalized_summary = _build_normalized_scheme_summary(
        title=parsed.get("title"),
        sections=bounded_sections,
        signals=signals,
        discovered_links=bounded_links,
    )
    quality_score, quality_warnings = _assess_extraction_quality(
        extraction_status=str(parsed["extraction_status"]),
        sections=bounded_sections,
        stored_text=stored_text,
        signals=signals,
        scripts=scripts,
        needs_ocr_review=bool(parsed.get("needs_ocr_review", False)),
        text_truncated=text_trunc,
        sections_truncated=sec_trunc,
        signals_truncated=signals_trunc,
    )

    if not sha256_hash and payload_bytes is not None:
        sha256_hash = hashlib.sha256(payload_bytes).hexdigest()

    extraction_doc = ExtractedDocument(
        extraction_id=f"ext_{uuid.uuid4().hex[:16]}",
        snapshot_id=snapshot_id,
        source_id=source_id,
        source_url=source_url,
        final_url=final_url,
        fetched_at=fetched_at,
        content_type=content_type,
        sha256_hash=sha256_hash or ("0" * 64),
        extractor_name=EXTRACTOR_NAME,
        extractor_version=EXTRACTOR_VERSION,
        extraction_status=ExtractionStatus(parsed["extraction_status"]),
        pipeline_stage="extracted",
        needs_ocr_review=bool(parsed.get("needs_ocr_review", False)),
        detected_scripts=scripts,
        title=parsed.get("title"),
        page_count=parsed.get("page_count"),
        extracted_char_count=len(stored_text),
        normalized_text=stored_text,
        normalized_text_hash=norm_hash,
        text_truncated=text_trunc,
        sections_truncated=sec_trunc,
        signals_truncated=signals_trunc,
        truncated_signal_categories=trunc_sig_cats,
        truncation_reason=trunc_reason,
        sections=[ExtractedSection(**s) for s in bounded_sections],
        discovered_urls=list(parsed.get("discovered_urls") or [])[:MAX_DISCOVERED_URLS],
        discovered_links=bounded_links,
        extracted_signals=signals,
        normalized_summary=normalized_summary,
        extraction_quality_score=quality_score,
        extraction_warnings=quality_warnings,
        error_message=parsed.get("error_message"),
        last_observed_at=utc_now_iso(),
        intelligence_processing_status="pending",
        intelligence_completed_pairs=[],
        created_at=utc_now_iso(),
    ).model_dump(mode="json")

    try:
        col.insert_one(extraction_doc)
    except DuplicateKeyError:
        existing_after = col.find_one({"snapshot_id": snapshot_id})
        if existing_after:
            return {"created": False, "deduplicated": True, "extraction": sanitize_mongo_doc(existing_after)}
        raise

    resolved_audit = audit_col if audit_col is not None else get_audit_logs_collection()
    try:
        record_audit_event(
            action="snapshot_extracted",
            target_type="extracted_document",
            target_id=extraction_doc["extraction_id"],
            actor_type="collector_worker",
            change_summary={
                "snapshot_id": snapshot_id,
                "source_id": source_id,
                "extraction_status": extraction_doc["extraction_status"],
                "needs_ocr_review": extraction_doc["needs_ocr_review"],
                "normalized_text_hash": extraction_doc["normalized_text_hash"],
                "signals_truncated": signals_trunc,
            },
            audit_col=resolved_audit,
        )
    except Exception as exc:
        try:
            col.delete_one({"extraction_id": extraction_doc["extraction_id"]})
        except Exception:
            pass
        raise DocumentExtractionError(
            f"Audit persistence failed during extraction of '{snapshot_id}': {exc}"
        ) from exc

    return {"created": True, "deduplicated": False, "extraction": sanitize_mongo_doc(extraction_doc)}


def get_extraction_by_snapshot_id(
    snapshot_id: str,
    *,
    extraction_col=None,
) -> Optional[Dict[str, Any]]:
    col = extraction_col if extraction_col is not None else get_extracted_documents_collection()
    doc = col.find_one({"snapshot_id": snapshot_id})
    return sanitize_mongo_doc(doc) if doc else None


def get_latest_extracted_document(
    source_id: str,
    *,
    exclude_snapshot_id: Optional[str] = None,
    only_usable: bool = True,
    extraction_col=None,
) -> Optional[Dict[str, Any]]:
    """
    Retrieve the most recently observed extracted document for source_id, optionally
    excluding current_snapshot_id and filtering to usable ('extracted') baselines.
    """
    col = extraction_col if extraction_col is not None else get_extracted_documents_collection()
    query: Dict[str, Any] = {"source_id": source_id}
    if only_usable:
        query["extraction_status"] = ExtractionStatus.EXTRACTED.value
    docs = [sanitize_mongo_doc(d) for d in col.find(query)]
    if exclude_snapshot_id:
        docs = [d for d in docs if d.get("snapshot_id") != exclude_snapshot_id]
    if not docs:
        return None
    docs.sort(
        key=lambda d: (
            str(d.get("last_observed_at") or d.get("fetched_at") or ""),
            str(d.get("fetched_at") or ""),
            str(d.get("created_at") or ""),
            str(d.get("extraction_id") or ""),
        ),
        reverse=True,
    )
    return docs[0]


def mark_extraction_observed(
    extraction_id: str,
    *,
    observed_at: Optional[str] = None,
    extraction_col=None,
) -> Optional[Dict[str, Any]]:
    """Update last_observed_at on an existing ExtractedDocument (without mutating SourceSnapshot)."""
    col = extraction_col if extraction_col is not None else get_extracted_documents_collection()
    ts = observed_at or utc_now_iso()
    col.update_one({"extraction_id": extraction_id}, {"$set": {"last_observed_at": ts}}, upsert=False)
    updated = col.find_one({"extraction_id": extraction_id})
    return sanitize_mongo_doc(updated) if updated else None


def mark_extraction_intelligence_outcome(
    extraction_id: str,
    *,
    processing_status: str,
    comparison_pair_key: Optional[str] = None,
    previous_snapshot_id: Optional[str] = None,
    error_message: Optional[str] = None,
    extraction_col=None,
) -> Optional[Dict[str, Any]]:
    """Record comparison-pair completion or failure checkpoint on ExtractedDocument."""
    col = extraction_col if extraction_col is not None else get_extracted_documents_collection()
    existing = col.find_one({"extraction_id": extraction_id})
    if not existing:
        return None
    clean = sanitize_mongo_doc(existing)
    now_iso = utc_now_iso()
    completed_pairs = list(clean.get("intelligence_completed_pairs") or [])
    if processing_status == "completed" and comparison_pair_key and comparison_pair_key not in completed_pairs:
        completed_pairs.append(comparison_pair_key)

    updates: Dict[str, Any] = {
        "intelligence_processing_status": processing_status,
        "intelligence_previous_snapshot_id": previous_snapshot_id,
        "intelligence_completed_pairs": completed_pairs,
        "intelligence_error": error_message,
    }
    if processing_status == "completed":
        updates["intelligence_completed_at"] = now_iso
        updates["intelligence_error"] = None

    col.update_one({"extraction_id": extraction_id}, {"$set": updates}, upsert=False)
    refreshed = col.find_one({"extraction_id": extraction_id})
    return sanitize_mongo_doc(refreshed) if refreshed else sanitize_mongo_doc({**clean, **updates})


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Isolated parser worker for Stage 2B.2a")
    parser.add_argument("--worker", action="store_true", required=True)
    parser.add_argument("--content-type", required=True)
    parser.add_argument("--final-url", default="https://india.gov.in/")
    args = parser.parse_args()
    raw = sys.stdin.buffer.read()
    res = _parse_bytes_in_process(raw, content_type=args.content_type, final_url=args.final_url)
    sys.stdout.write(json.dumps(res, ensure_ascii=False))
