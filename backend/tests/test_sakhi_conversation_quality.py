import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.services.gemini_adapter import (
    normalize_gemini_history, extract_conversation_name, detect_sakhi_clarification
)


def test_gemini_history_discards_initial_assistant_welcome_and_keeps_turn_order():
    history = [
        {"sender": "sakhi", "text": "Hello! I am Sakhi."},
        {"sender": "user", "text": "Hi, my name is Lovekush."},
        {"sender": "sakhi", "text": "Nice to meet you."},
        {"sender": "user", "text": "What schemes can help me?"},
    ]
    assert normalize_gemini_history(history) == [
        {"role": "user", "text": "Hi, my name is Lovekush."},
        {"role": "model", "text": "Nice to meet you."},
    ]


def test_gemini_history_merges_consecutive_same_role_messages():
    history = [
        {"sender": "user", "text": "First question"},
        {"sender": "user", "text": "Additional detail"},
        {"sender": "assistant", "text": "Answer"},
        {"sender": "user", "text": "Current question"},
    ]
    assert normalize_gemini_history(history) == [
        {"role": "user", "text": "First question\n\nAdditional detail"},
        {"role": "model", "text": "Answer"},
    ]


def test_name_is_reused_only_when_explicitly_given_by_user():
    history = [{"sender": "user", "text": "hi my name is lovekush"}]
    assert extract_conversation_name("What can you help with?", history) == "Lovekush"
    assert extract_conversation_name("I am a worker", []) is None


def test_broad_worker_request_asks_what_kind_of_work():
    assert detect_sakhi_clarification("I am a worker which scheme would be best for me") == "WORKER_TYPE"
    assert detect_sakhi_clarification("I am a construction worker, which schemes are available?") is None


def test_broad_senior_citizen_request_asks_age_and_state():
    assert detect_sakhi_clarification("and for old age people what is best") == "SENIOR_DETAILS"
    assert detect_sakhi_clarification("my father is 68, which senior citizen schemes are available?") is None
