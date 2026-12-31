"""Replace personal details with placeholders such as [PHONE_1].

The same function runs before training, before routing and before Amazon
Bedrock is called, so no model ever receives the raw details.
"""
import re

# Order matters: the most specific patterns run first.
PATTERNS = [
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("CARD", re.compile(r"\b(?:\d[ -]?){12,18}\d\b")),
    ("NIC", re.compile(r"\b(?:\d{9}[VvXx]|(?:19|20)\d{10})\b")),
    ("PHONE", re.compile(r"(?<![\w+])(?:\+94|0094|0)[ -]?\d{2}[ -]?\d{3}[ -]?\d{4}\b")),
    ("ACCOUNT", re.compile(r"\bACC?[- ]?\d{5,}\b", re.I)),
    ("ADDRESS", re.compile(
        r"\bNo\.? ?\d+[A-Za-z]?(?:/\d+)?,? (?:[A-Z][\w.]+ ){1,3}"
        r"(?:Road|Rd|Street|St|Lane|Mawatha|Avenue|Place)\b")),
    ("NUMBER", re.compile(r"\b\d{7,}\b")),  # safety net for anything unusual
]
INTRO = re.compile(r"\b((?:[Mm]y name is|[Tt]his is|I am|I'm) )((?:[A-Z][a-z]+)(?: [A-Z][a-z]+)+)")


def mask(text, customer_name=""):
    """Return (masked_text, {placeholder: count})."""
    seen, counts = {}, {}

    def placeholder(kind, value):
        key = (kind, value.lower())
        if key not in seen:
            number = 1 + sum(1 for k in seen if k[0] == kind)
            seen[key] = "[%s_%d]" % (kind, number)
        counts[seen[key]] = counts.get(seen[key], 0) + 1
        return seen[key]

    for kind, pattern in PATTERNS:
        text = pattern.sub(lambda m, k=kind: placeholder(k, m.group(0)), text)

    # The customer's name is known from the ticket record: mask it whole, then
    # each part of it, so "Nimal Perera", "Nimal" and "Perera" all go.
    name = customer_name.strip()
    if name:
        for part in [name] + [p for p in name.split() if len(p) > 2]:
            text = re.sub(r"\b%s\b" % re.escape(part),
                          lambda m: placeholder("NAME", name), text, flags=re.I)
    text = INTRO.sub(lambda m: m.group(1) + placeholder("NAME", m.group(2)), text)
    return text, counts


def find_pii(text):
    """Names of the personal-data patterns still present in the text."""
    return [kind for kind, pattern in PATTERNS if pattern.search(text)]
