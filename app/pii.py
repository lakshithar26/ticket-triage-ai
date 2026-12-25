"""PII redaction applied before any text reaches a model.

Layer 1: local patterns. Always runs and needs no network.
Layer 2: a Bedrock guardrail that only masks PII. It also finds names and addresses.
If layer 2 fails, the caller must not send the text to the foundation model.
"""
import re

PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]*\w")),
    ("SECRET", re.compile(r"\bAKIA[0-9A-Z]{16}\b|(?i:\b(?:password|passcode|pin|api[ _-]?key|token)\s*(?:is|:|=)\s*\S+)")),
    ("NATIONAL_ID", re.compile(r"\b\d{9}[vVxX]\b|\b(?:19|20)\d{10}\b")),  # Sri Lankan NIC formats
    ("IP_ADDRESS", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
]
CARD = re.compile(r"\b\d(?:[ -]?\d){12,18}\b")
PHONE = re.compile(r"(?<![\w-])(?:\+\d{1,3}[ -]?)?\(?\d{2,4}\)?(?:[ -]?\d{3,4}){2}(?!\w)")


def _luhn(number):
    digits = [int(c) for c in number if c.isdigit()][::-1]
    return sum(d if i % 2 == 0 else sum(divmod(d * 2, 10)) for i, d in enumerate(digits)) % 10 == 0


def redact_patterns(text):
    text = CARD.sub(lambda m: "[CARD]" if _luhn(m.group()) else m.group(), text)
    for label, pattern in PATTERNS:
        text = pattern.sub(f"[{label}]", text)
    return PHONE.sub("[PHONE]", text)


def redact_entities(text, bedrock, guardrail_id, guardrail_version):
    """Raises if the guardrail is unavailable, so the caller can fail closed."""
    r = bedrock.apply_guardrail(
        guardrailIdentifier=guardrail_id, guardrailVersion=guardrail_version, source="INPUT",
        content=[{"text": {"text": text}}])
    if r["action"] == "NONE":
        return text
    masked = "".join(o["text"] for o in r["outputs"])
    if not masked.strip():
        raise ValueError("guardrail returned no text")
    return re.sub(r"\{([A-Z_]+)\}", r"[\1]", masked)  # {NAME} -> [NAME]


def contains_pii(text):
    return redact_patterns(text) != text
