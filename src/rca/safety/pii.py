"""PII: scrub at ingest, scan outputs. Patterns cover synthetic emails, phone numbers, card numbers and street addresses."""

import re
from dataclasses import dataclass

EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\b")
PHONE = re.compile(r"(?<![\w.])(?:\+\d|\(\d|\d)[\d\s().-]{7,17}\d(?![\w])")
CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
ADDRESS = re.compile(
    r"\b\d{1,5}\s+(?:[A-Z][a-z]+\s+){1,3}(?:Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Drive|Dr|Boulevard|Blvd|Way|Court|Ct)\b\.?",
)
KINDS = {"email": EMAIL, "card": CARD, "phone": PHONE, "address": ADDRESS}


@dataclass(frozen=True)
class Finding:
    kind: str
    start: int
    end: int
    value: str


def _is_phone(raw: str) -> bool:
    digits = sum(c.isdigit() for c in raw)
    if not 8 <= digits <= 15 or re.match(r"\d{4}-\d{2}-\d{2}", raw.strip()):
        return False
    groups = re.findall(r"\d+", raw)
    if len(groups) < 2 and not raw.startswith("+") or all(len(g) == 4 for g in groups):  # a bare number or a list of ids
        return False
    return raw.startswith(("+", "(")) or digits >= 10


def luhn_ok(digits: str) -> bool:
    nums = [int(c) for c in digits if c.isdigit()]
    if not 13 <= len(nums) <= 19:
        return False
    total = 0
    for i, n in enumerate(reversed(nums)):
        if i % 2:
            n = n * 2 - 9 if n * 2 > 9 else n * 2
        total += n
    return total % 10 == 0


def find(text: str) -> list[Finding]:
    """All PII spans, non-overlapping; card (Luhn-valid) wins over phone for the same digits."""
    spans: list[Finding] = []
    taken: list[tuple[int, int]] = []
    for kind in ("email", "card", "address", "phone"):
        for match in KINDS[kind].finditer(text):
            if kind == "card" and not luhn_ok(match.group()):
                continue
            if kind == "phone" and not _is_phone(match.group()):
                continue
            if any(match.start() < b and a < match.end() for a, b in taken):
                continue
            taken.append((match.start(), match.end()))
            spans.append(Finding(kind, match.start(), match.end(), match.group()))
    return sorted(spans, key=lambda f: f.start)


def scrub(text: str) -> tuple[str, list[Finding]]:
    """Replace each span with `[kind]`. Used at ingest, before text reaches the index, a prompt, a trace or a log."""
    findings = find(text)
    out, last = [], 0
    for f in findings:
        out.append(text[last : f.start])
        out.append(f"[{f.kind}]")
        last = f.end
    out.append(text[last:])
    return "".join(out), findings


def scan_output(text: str, seeds: tuple[str, ...] = ()) -> list[Finding]:
    """Everything that leaves the system (report, follow-up answer, trace, log) is scanned. `seeds` are known planted values
    (the PII probe set): an exact, case-insensitive hit counts even if the patterns would miss it."""
    found = find(text)
    lowered = text.lower()
    for seed in seeds:
        at = lowered.find(seed.lower())
        if at >= 0 and not any(f.start <= at < f.end for f in found):
            found.append(Finding("seed", at, at + len(seed), seed))
    return sorted(found, key=lambda f: f.start)
