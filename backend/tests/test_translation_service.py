import pytest
from types import SimpleNamespace

from app.services import translation_service as service


class FakeCache:
    def __init__(self):
        self.items = {}

    def find_one(self, query):
        return self.items.get(query["cache_key"])

    def update_one(self, query, update, upsert=False):
        assert upsert is True
        self.items[query["cache_key"]] = dict(update["$set"])


def test_translation_is_cached_and_source_catalog_is_not_touched(monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)
    calls = []

    def translator(text, language, terms):
        calls.append((text, language, list(terms)))
        return "मासिक लाभ ₹1,000"

    first = service.translate_content(
        "Monthly benefit ₹1,000",
        target_language="hi",
        content_type="scheme",
        content_id="scheme-1",
        field_name="summary",
        translator=translator,
    )
    second = service.translate_content(
        "Monthly benefit ₹1,000",
        target_language="hi",
        content_type="scheme",
        content_id="scheme-1",
        field_name="summary",
        translator=translator,
    )

    assert first["text"] == "मासिक लाभ ₹1,000"
    assert first["cache_hit"] is False
    assert second["cache_hit"] is True
    assert len(calls) == 1
    assert second["review_required"] is True
    assert len(cache.items) == 1


def test_validation_failed_cache_entry_is_retried_and_replaced(monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)
    calls = []
    source = "Monthly pension is Rs 1,000 from age 60"

    def first_attempt(text, language, terms):
        calls.append("failed-attempt")
        return "????? ????? Rs 2,000 ???? 61"

    failed = service.translate_content(
        source,
        target_language="hi",
        content_type="scheme",
        content_id="scheme-retry-test",
        field_name="description",
        translator=first_attempt,
    )
    assert failed["status"] == "validation_failed"
    assert failed["text"] == source

    def second_attempt(text, language, terms):
        calls.append("successful-retry")
        return "????? ????? Rs 1,000 ???? 60"

    retried = service.translate_content(
        source,
        target_language="hi",
        content_type="scheme",
        content_id="scheme-retry-test",
        field_name="description",
        translator=second_attempt,
    )

    assert calls == ["failed-attempt", "successful-retry"]
    assert retried["status"] == "generated_unreviewed"
    assert retried["cache_hit"] is False
    assert retried["text"] == "????? ????? Rs 1,000 ???? 60"
    assert len(cache.items) == 1
    stored = next(iter(cache.items.values()))
    assert stored["status"] == "generated_unreviewed"
    assert stored["translated_text"] == "????? ????? Rs 1,000 ???? 60"



def test_repeated_whitespace_fails_validation(monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)
    source = "Monthly pension Rs 1,000"

    result = service.translate_content(
        source,
        target_language="hi",
        content_type="scheme",
        content_id="whitespace-repeat",
        field_name="description",
        translator=lambda text, language, terms: "?????  Rs 1,000",
    )

    assert result["status"] == "validation_failed"
    assert result["text"] == source
    stored = next(iter(cache.items.values()))
    assert stored["validation"]["protected_tokens_match"] is True
    assert stored["validation"]["whitespace_clean"] is False


def test_indented_line_break_fails_validation(monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)
    source = "Monthly pension Rs 1,000"

    result = service.translate_content(
        source,
        target_language="hi",
        content_type="scheme",
        content_id="whitespace-newline",
        field_name="description",
        translator=lambda text, language, terms: "?????\n Rs 1,000",
    )

    assert result["status"] == "validation_failed"
    assert result["text"] == source


def test_malformed_cached_translation_is_retried(monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)
    source = "Monthly pension Rs 1,000"
    calls = []

    first = service.translate_content(
        source,
        target_language="hi",
        content_type="scheme",
        content_id="whitespace-cache-retry",
        field_name="description",
        translator=lambda text, language, terms: "????? ??? Rs 1,000",
    )
    assert first["status"] == "generated_unreviewed"

    key = next(iter(cache.items))
    cache.items[key]["translated_text"] = "?????  ??? Rs 1,000"

    cached = service.get_cached_translation(
        source,
        target_language="hi",
        content_type="scheme",
        content_id="whitespace-cache-retry",
        field_name="description",
    )
    assert cached is None

    def retry(text, language, terms):
        calls.append("retry")
        return "????? ??? Rs 1,000"

    result = service.translate_content(
        source,
        target_language="hi",
        content_type="scheme",
        content_id="whitespace-cache-retry",
        field_name="description",
        translator=retry,
    )

    assert calls == ["retry"]
    assert result["status"] == "generated_unreviewed"
    assert result["cache_hit"] is False
    assert result["text"] == "????? ??? Rs 1,000"


def test_source_change_creates_new_cache_entry(monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)

    def translator(text, language, terms):
        return "अनुवाद " + ("पहला" if "first" in text else "दूसरा")

    service.translate_content(
        "first source", target_language="hi", content_type="lic",
        content_id="plan-1", field_name="description", translator=translator
    )
    service.translate_content(
        "second source", target_language="hi", content_type="lic",
        content_id="plan-1", field_name="description", translator=translator
    )
    assert len(cache.items) == 2


def test_number_or_url_mismatch_fails_closed(monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)

    result = service.translate_content(
        "Interest is 7.1% at https://example.gov.in",
        target_language="mr",
        content_type="scheme",
        content_id="scheme-2",
        field_name="rate",
        translator=lambda *_: "व्याजदर 8% आहे https://example.gov.in",
        sensitive=True,
    )
    assert result["status"] == "validation_failed"
    assert result["text"] == "Interest is 7.1% at https://example.gov.in"
    assert result["review_required"] is True


def test_english_returns_original_without_provider(monkeypatch):
    result = service.translate_content(
        "Original", target_language="en", content_type="scheme",
        content_id="scheme-1", field_name="summary",
        translator=lambda *_: pytest.fail("English must not call provider"),
    )
    assert result["text"] == "Original"
    assert result["status"] == "source"


def test_unsupported_language_is_rejected():
    with pytest.raises(ValueError):
        service.translate_content(
            "Hello", target_language="fr", content_type="scheme",
            content_id="scheme-1", field_name="summary",
        )


def test_rupee_symbol_mismatch_fails_closed(monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)
    rupee = chr(0x20B9)
    source = "Premium is " + rupee + "1,000"

    result = service.translate_content(
        source,
        target_language="hi",
        content_type="lic",
        content_id="plan-rupee-test",
        field_name="description",
        translator=lambda *_: "Premium 1,000",
        sensitive=True,
    )

    assert result["status"] == "validation_failed"
    assert result["text"] == source
    assert result["review_required"] is True
    assert result["validation"]["protected_tokens_match"] is False


def test_cached_translation_lookup_never_calls_provider(monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)
    source = "Monthly benefit ₹1,000"
    key = service._cache_key(
        "scheme", "scheme-cache-only", "hi", "description", service._content_hash(source)
    )
    cache.items[key] = {
        "cache_key": key,
        "translated_text": "मासिक लाभ ₹1,000",
        "status": "generated_unreviewed",
        "review_required": True,
    }

    result = service.get_cached_translation(
        source,
        target_language="hi",
        content_type="scheme",
        content_id="scheme-cache-only",
        field_name="description",
    )

    assert result["text"] == "मासिक लाभ ₹1,000"
    assert result["cache_hit"] is True
    assert result["review_required"] is True


def test_cached_translation_lookup_does_not_generate_missing_translation(monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)

    result = service.get_cached_translation(
        "A new scheme description",
        target_language="mr",
        content_type="scheme",
        content_id="scheme-not-cached",
        field_name="description",
    )

    assert result is None
    assert cache.items == {}


def test_currency_amounts_are_single_protected_tokens():
    source = "Pension of Rs 1,000 to Rs 5,000 from age 60"
    assert service._protected_tokens(source) == ["60", "Rs 1,000", "Rs 5,000"]



def test_currency_amount_does_not_absorb_following_punctuation():
    source = "Pension from Rs 1,000 to Rs 5,000, with age 60."
    assert service._protected_tokens(source) == ["60", "Rs 1,000", "Rs 5,000"]

def test_rupee_amount_is_single_protected_token():
    rupee = chr(0x20B9)
    assert service._protected_tokens(f"Premium {rupee}1,000") == [f"{rupee}1,000"]


def test_gemini_translation_preserves_original_currency_notation(monkeypatch):
    from app.services.gemini_adapter import sakhi_adapter

    source = "Guaranteed pension of Rs 1,000 to Rs 5,000 from age 60"
    captured = {}

    class FakeClient:
        def generate_content(self, prompt, **kwargs):
            captured["prompt"] = prompt
            # Simulate Gemini translating surrounding text but retaining placeholders.
            return SimpleNamespace(
                text="हमीशीर पेन्शन SANCHAYCURRENCYTOKEN000END ते "
                     "SANCHAYCURRENCYTOKEN001END वय 60 पासून"
            )

    monkeypatch.setattr(sakhi_adapter, "get_client", lambda: FakeClient())
    translated = service._gemini_translate(source, "mr")

    assert "SANCHAYCURRENCYTOKEN000END" in captured["prompt"]
    assert "SANCHAYCURRENCYTOKEN001END" in captured["prompt"]
    assert "Rs 1,000" in translated
    assert "Rs 5,000" in translated
    assert service._protected_tokens(source) == service._protected_tokens(translated)


@pytest.mark.parametrize("bad_translation", [
    "Pension of Rs 1,000 to Rs 4,000 from age 60",
    "Pension of Rs 1,000 from age 60",
    "Pension of Rs 1,000 to Rs 5,000 from age 61",
])
def test_currency_amount_or_age_mismatch_still_fails_closed(monkeypatch, bad_translation):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)
    source = "Pension of Rs 1,000 to Rs 5,000 from age 60"

    result = service.translate_content(
        source,
        target_language="mr",
        content_type="scheme",
        content_id="currency-safety-test",
        field_name="description",
        translator=lambda *_: bad_translation,
        sensitive=True,
    )

    assert result["status"] == "validation_failed"
    assert result["text"] == source
    assert result["review_required"] is True


@pytest.mark.parametrize(
    ("target_language", "native_age", "localized_text"),
    [
        ("hi", "६०", "पेंशन Rs 1,000 से Rs 5,000 तक, उम्र ६० से"),
        ("mr", "६०", "पेन्शन Rs 1,000 ते Rs 5,000, वय ६० पासून"),
        ("bn", "৬০", "পেনশন Rs 1,000 থেকে Rs 5,000, বয়স ৬০ থেকে"),
        ("te", "౬౦", "పెన్షన్ Rs 1,000 నుండి Rs 5,000, వయస్సు ౬౦ నుండి"),
    ],
)
def test_native_language_digits_match_ascii_numbers_without_changing_display(
    monkeypatch, target_language, native_age, localized_text
):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)
    source = "Guaranteed pension of Rs 1,000 to Rs 5,000 from age 60"

    result = service.translate_content(
        source,
        target_language=target_language,
        content_type="scheme",
        content_id=f"native-digits-{target_language}",
        field_name="description",
        translator=lambda *_: localized_text,
        sensitive=True,
    )

    assert result["status"] == "generated_unreviewed"
    assert result["text"] == localized_text
    assert native_age in result["text"]
    assert result["validation"]["protected_tokens_match"] is True


@pytest.mark.parametrize(
    ("native_age",),
    [
        ("६१",),  # Devanagari 61, not 60
        ("৬১",),  # Bengali 61, not 60
        ("౬౧",),  # Telugu 61, not 60
    ],
)
def test_changed_native_language_age_still_fails_closed(
    monkeypatch, native_age
):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)
    source = "Pension from age 60"

    result = service.translate_content(
        source,
        target_language="mr",
        content_type="scheme",
        content_id=f"changed-native-age-{ord(native_age[0])}",
        field_name="description",
        translator=lambda *_: f"पेन्शन वय {native_age} पासून",
        sensitive=True,
    )

    assert result["status"] == "validation_failed"
    assert result["text"] == source
    assert result["validation"]["protected_tokens_match"] is False


def test_native_language_percentage_digits_are_normalized_for_validation(
    monkeypatch,
):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)
    source = "Interest rate is 7.1%"
    translated = "व्याजदर ७.१% आहे"

    result = service.translate_content(
        source,
        target_language="hi",
        content_type="scheme",
        content_id="native-percentage-digits",
        field_name="rate",
        translator=lambda *_: translated,
        sensitive=True,
    )

    assert result["status"] == "generated_unreviewed"
    assert result["text"] == translated


def test_cached_translation_trims_edge_whitespace_without_modifying_cache(monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)

    source = "Monthly pension Rs 1,000"
    key = service._cache_key(
        "scheme", "trim-cache-test", "hi", "description",
        service._content_hash(source),
    )
    original = "  ????? ??? Rs 1,000  "
    cache.items[key] = {
        "cache_key": key,
        "translated_text": original,
        "status": "generated_unreviewed",
        "review_required": True,
    }

    result = service.get_cached_translation(
        source,
        target_language="hi",
        content_type="scheme",
        content_id="trim-cache-test",
        field_name="description",
    )

    assert result["text"] == "????? ??? Rs 1,000"
    assert result["cache_hit"] is True
    assert cache.items[key]["translated_text"] == original


def test_translate_content_trims_cached_text_without_modifying_cache(monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)

    source = "Monthly pension Rs 1,000"
    key = service._cache_key(
        "scheme", "trim-content-test", "hi", "description",
        service._content_hash(source),
    )
    original = "  ????? ??? Rs 1,000  "
    cache.items[key] = {
        "cache_key": key,
        "translated_text": original,
        "status": "generated_unreviewed",
        "review_required": True,
    }

    result = service.translate_content(
        source,
        target_language="hi",
        content_type="scheme",
        content_id="trim-content-test",
        field_name="description",
        translator=lambda *_: pytest.fail("Cached translation should be reused"),
    )

    assert result["text"] == "????? ??? Rs 1,000"
    assert result["cache_hit"] is True
    assert cache.items[key]["translated_text"] == original



def test_embedded_newline_inside_telugu_word_fails_validation(monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)

    source = "Guaranteed monthly pension of Rs 1,000 from age 60"
    malformed = "????? ??????????????? ?\n???????????? Rs 1,000"

    result = service.translate_content(
        source,
        target_language="te",
        content_type="scheme",
        content_id="telugu-embedded-newline",
        field_name="description",
        translator=lambda *_: malformed,
    )

    assert result["status"] == "validation_failed"
    assert result["text"] == source
    assert result["validation"]["whitespace_clean"] is False


def test_single_spaces_remain_valid_after_newline_validation_change(monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)

    source = "Monthly pension Rs 1,000"
    translated = "??????? ??????? Rs 1,000"

    result = service.translate_content(
        source,
        target_language="te",
        content_type="scheme",
        content_id="telugu-normal-spacing",
        field_name="description",
        translator=lambda *_: translated,
    )

    assert result["status"] == "generated_unreviewed"
    assert result["text"] == translated
    assert result["validation"]["whitespace_clean"] is True



@pytest.mark.parametrize(
    ("status", "review_required"),
    [
        ("validation_failed", True),
        ("unknown_status", True),
        ("generated_unreviewed", False),
        ("generated_unreviewed", None),
        (None, True),
    ],
)
def test_cached_translation_rejects_untrusted_cache_records(
    monkeypatch, status, review_required
):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)

    text = "Monthly pension Rs 1,000"
    content_id = "cache-hardening-lookup"
    key = service._cache_key(
        "scheme", content_id, "hi", "description",
        service._content_hash(text),
    )

    cache.items[key] = {
        "cache_key": key,
        "translated_text": "????? ????? Rs 1,000",
        "status": status,
        "review_required": review_required,
    }

    result = service.get_cached_translation(
        text,
        target_language="hi",
        content_type="scheme",
        content_id=content_id,
        field_name="description",
    )

    assert result is None


@pytest.mark.parametrize(
    ("status", "review_required"),
    [
        ("validation_failed", True),
        ("unknown_status", True),
        ("generated_unreviewed", False),
        ("generated_unreviewed", None),
        (None, True),
    ],
)
def test_translate_content_regenerates_untrusted_cache_records(
    monkeypatch, status, review_required
):
    cache = FakeCache()
    monkeypatch.setattr(service, "get_translation_cache_collection", lambda: cache)

    text = "Monthly pension Rs 1,000"
    content_id = "cache-hardening-regenerate"
    key = service._cache_key(
        "scheme", content_id, "hi", "description",
        service._content_hash(text),
    )

    cache.items[key] = {
        "cache_key": key,
        "translated_text": "????? ????? Rs 1,000",
        "status": status,
        "review_required": review_required,
    }

    calls = []

    def translator(*args):
        calls.append(args)
        return "????? ????? Rs 1,000"

    result = service.translate_content(
        text,
        target_language="hi",
        content_type="scheme",
        content_id=content_id,
        field_name="description",
        translator=translator,
    )

    assert len(calls) == 1
    assert result["status"] == "generated_unreviewed"
    assert result["review_required"] is True
    assert result["cache_hit"] is False
    assert cache.items[key]["review_required"] is True
