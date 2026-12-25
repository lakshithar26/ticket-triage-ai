import pytest

from app.pii import redact_entities, redact_patterns


@pytest.mark.parametrize("text,label", [
    ("mail nimal@example.com now", "[EMAIL]"),
    ("call +94 77 123 4567 now", "[PHONE]"),
    ("call 0771234567 now", "[PHONE]"),
    ("card 4111 1111 1111 1111 ok", "[CARD]"),
    ("NIC 881234567V ok", "[NATIONAL_ID]"),
    ("NIC 198812345678 ok", "[NATIONAL_ID]"),
    ("my password is Hunter2! ok", "[SECRET]"),
    ("from 10.0.0.12 ok", "[IP_ADDRESS]"),
])
def test_patterns(text, label):
    out = redact_patterns(text)
    assert label in out
    assert not any(c.isdigit() for c in out) and "nimal" not in out


@pytest.mark.parametrize("text", ["error 500 on every request", "invoice INV-20931", "version 2.14.3", "since 2026-12-30"])
def test_ordinary_numbers_are_kept(text):
    assert redact_patterns(text) == text


class FakeGuardrail:
    def __init__(self, **response):
        self.response = response

    def apply_guardrail(self, **_):
        return self.response


def test_guardrail_masks_are_applied():
    fake = FakeGuardrail(action="GUARDRAIL_INTERVENED", outputs=[{"text": "I am {NAME} at [EMAIL]"}])
    assert redact_entities("I am Nimal at [EMAIL]", fake, "g", "1") == "I am [NAME] at [EMAIL]"


def test_clean_text_is_unchanged():
    assert redact_entities("no personal data", FakeGuardrail(action="NONE", outputs=[]), "g", "1") == "no personal data"


def test_empty_guardrail_answer_is_an_error():
    with pytest.raises(ValueError):
        redact_entities("I am Nimal", FakeGuardrail(action="GUARDRAIL_INTERVENED", outputs=[]), "g", "1")
