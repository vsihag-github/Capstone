"""Offline corpus lint. Never treats historical text as authoritative operational evidence."""

import json
import re
import tomllib
from collections import Counter
from datetime import date
from pathlib import Path

from rca.core.spec import Spec
from rca.corpus.author import reference
from rca.corpus.facts import cards

NUMBER = re.compile(r"(?<![\w.-])\d+(?:\.\d+)?(?![\w.-])")
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]")
HEADINGS = ("## Summary", "## Timeline", "## Evidence", "## Resolution")


def parse_text(text: str) -> tuple[dict, str]:
    parts = text.split("+++", 2)
    if len(parts) != 3 or parts[0].strip():
        raise ValueError("missing TOML +++ front matter")
    return tomllib.loads(parts[1]), parts[2].strip()


def parse(path: Path) -> tuple[dict, str]:
    return parse_text(path.read_text(encoding="utf-8"))


def body_numbers(body: str) -> list[str]:
    scrubbed = re.sub(r"\bRC-\d+\b|\b\d{4}-\d{2}-\d{2}\b|\b(?:19|20)\d{2}\b", "", body)
    return NUMBER.findall(scrubbed)


def check_record(meta: dict, body: str, spec: Spec, scripted: bool) -> list[str]:
    errors = []
    required = {
        "id",
        "type",
        "title",
        "date",
        "source",
        "causes",
        "categories",
        "devices",
        "query_types",
        "severity",
        "outcome",
        "change_ids",
        "facts",
    }
    if missing := required - meta.keys():
        return [f"missing fields: {sorted(missing)}"]
    if not isinstance(meta["causes"], list) or not isinstance(meta["change_ids"], list):
        return ["causes and change_ids must be lists"]
    if meta["type"] != "incident" or meta["source"] != ("scripted" if scripted else "handwritten"):
        errors.append("invalid record type/source")
    if not isinstance(meta["title"], str) or not meta["title"].strip():
        errors.append("missing title")
    pattern = r"inc-\d{4}" if scripted else r"hw-\d{3}"
    limit = spec.documents.corpus.scripted_records if scripted else spec.documents.corpus.hand_written_records
    if not isinstance(meta["id"], str) or not re.fullmatch(pattern, meta["id"]):
        errors.append("invalid record id")
    elif not 1 <= int(meta["id"].split("-")[-1]) <= limit:
        errors.append("record id outside planned range")
    for key, allowed in (
        ("causes", set(spec.causes.cause) | {"none"}),
        ("categories", set(spec.shop.mix.category) | {"all"}),
        ("devices", set(spec.shop.mix.device) | {"all"}),
        ("query_types", set(spec.shop.mix.query) | {"all"}),
    ):
        if (
            not isinstance(meta[key], list)
            or not meta[key]
            or not all(isinstance(v, str) for v in meta[key])
            or set(meta[key]) - allowed
        ):
            errors.append(f"invalid {key}")
    if isinstance(meta["causes"], list) and meta["causes"] == ["none"] and meta["outcome"] == "resolved":
        errors.append("resolved outcome requires cause")
    if isinstance(meta["causes"], list) and "none" in meta["causes"] and len(meta["causes"]) > 1:
        errors.append("none cannot accompany a catalog cause")
    if not isinstance(meta["severity"], str) or meta["severity"] not in {"minor", "major", "critical"}:
        errors.append("invalid severity")
    if not isinstance(meta["outcome"], str) or meta["outcome"] not in {"resolved", "inconclusive", "no_confirmed_drop"}:
        errors.append("invalid outcome")
    if scripted and meta.get("kind") == "transient" and meta["outcome"] != "no_confirmed_drop":
        errors.append("transient outcome mismatch")
    ids = meta["change_ids"]
    low, high = spec.documents.corpus.change_ids["scripted" if scripted else "hand_written"]
    if (
        not isinstance(ids, list)
        or not ids
        or any(
            not isinstance(item, str) or not re.fullmatch(r"RC-\d{4}", item) or not low <= int(item[3:]) <= high for item in ids
        )
    ):
        errors.append("change id outside permitted non-scoring range")
    headings = re.findall(r"^## .+$", body, re.M)
    if headings != list(HEADINGS):
        errors.append("expected four ordered sections")
    summary = body.split("## Timeline")[0].replace("## Summary", "")
    if len(summary.split()) > 60:
        errors.append("summary exceeds 60 words")
    if not 250 <= (len(body) + 2) // 3.2 <= 500:
        errors.append("record estimated token count outside 250..500")
    timeline = re.findall(r"^- (\d{4}-\d{2}-\d{2}):", body, re.M)
    if len(timeline) not in range(3, 7) or any(day != meta["date"] for day in timeline):
        errors.append("timeline requires 3..6 dated lines matching record date")
    facts = meta["facts"]
    if not isinstance(facts, dict) or not facts:
        errors.append("missing facts table")
    else:
        expected = {token for value in facts.values() for token in NUMBER.findall(str(value))}
        actual = set(body_numbers(body))
        if expected - actual:
            errors.append("fact number missing from body")
        if actual - expected:
            errors.append(f"unlisted metric number in body: {sorted(actual - expected)}")
        for value in facts.values():
            if not NUMBER.search(str(value)) and str(value).replace("_", " ") not in body and str(value) not in body:
                errors.append(f"fact value absent from body: {value}")
    if scripted and meta.get("kind") not in {"single", "multi", "inconclusive", "transient", "false_lead"}:
        errors.append("invalid scripted kind")
    return errors


def _path_value(spec: Spec, path: str):
    node = spec
    for part in path.split("."):
        node = node[part] if isinstance(node, dict) else getattr(node, part)
    if hasattr(node, "model_dump"):
        node = node.model_dump()
    if isinstance(node, dict):
        node = {key: value.model_dump() if hasattr(value, "model_dump") else value for key, value in node.items()}
        if path == "ranker.settings":
            node = {key: value.normal for key, value in spec.ranker.settings.items()}
    return node


def _check_reference(meta: dict, body: str, row, spec: Spec) -> list[str]:
    errors = []
    if meta.get("id") != row.id or meta.get("type") != ("config" if row.kind == "configuration" else row.kind):
        errors.append("reference id/type differs from spec")
    if meta.get("title") != row.title or meta.get("source") != "generated":
        errors.append("reference title/source differs from spec")
    if row.kind == "runbook":
        if row.cause:
            expected = [s.id for s in spec.causes.cause[row.cause].signals]
            if meta.get("cause") != row.cause or meta.get("checklist") != expected:
                errors.append("runbook checklist/cause differs from signal specification")
            for signal in spec.causes.cause[row.cause].signals:
                if signal.tool not in spec.tools.tool or f"{signal.id}:" not in body or f"Tool: {signal.tool}" not in body:
                    errors.append(f"missing/unknown signal tool: {signal.id}")
            action = spec.causes.cause[row.cause].action
            if action and (action not in spec.actions.action or action not in body):
                errors.append("missing/unknown catalog action")
        for heading in ("## Ordered checklist", "## Typical fixes", "## Not this cause if", "## Related documents"):
            if heading not in body:
                errors.append(f"missing {heading}")
    else:
        facts = meta.get("facts", {})
        expected_meta = tomllib.loads(reference(row, spec).split("+++", 2)[1])
        if facts.get("spec_path") != expected_meta["facts"]["spec_path"]:
            errors.append("reference spec path differs from declared source")
        try:
            actual = json.loads(facts["spec_value"])
            expected = _path_value(spec, facts["spec_path"])
            if actual != expected:
                errors.append("reference facts differ from specification")
        except (KeyError, ValueError, AttributeError, TypeError):
            errors.append("invalid reference facts path/value")
    return errors


def _fingerprints(spec: Spec) -> set[tuple]:
    """Include checklist and generated scoring families if present; never import sealed truth."""
    incidents = list(spec.checklist.incident)
    return {
        (
            tuple(sorted(fault.cause for fault in row.faults if fault.cause)),
            tuple(
                sorted(
                    (key, tuple(value))
                    for fault in row.faults
                    for key, value in fault.slice.model_dump(exclude_none=True).items()
                )
            ),
            row.change_id,
        )
        for row in incidents
    }


def check(root: Path, spec: Spec, *, require_handwritten: bool = False) -> list[str]:
    errors = []
    seen = set()
    seen_changes = set()
    kind_counts = Counter()
    files = sorted((root / "records" / "scripted").glob("*.md"))
    files += sorted((root / "handwritten").glob("*.md"))
    files = [path for path in files if path.name != "TEMPLATE.md"]
    files += sorted((root / "reference").glob("*.md"))
    fingerprints = _fingerprints(spec)
    scoring_ranges = spec.generator.ids.values()
    shingles = {}
    expected_rows = {r.id: r for r in spec.documents.document}
    expected_cards = {card.id: card for card in cards(spec)}
    for path in files:
        try:
            meta, body = parse(path)
            doc_id = meta.get("id")
            if doc_id in seen or not isinstance(doc_id, str):
                errors.append(f"{path}: duplicate/invalid document id")
            seen.add(doc_id)
            if EMOJI.search(body):
                errors.append(f"{path}: emoji")
            when = date.fromisoformat(meta["date"])
            bounds = spec.documents.corpus
            if not bounds.date_start <= when.isoformat() <= bounds.date_end or when.isoformat() >= bounds.scoring_not_before:
                errors.append(f"{path}: future or out-of-range date")
            if path.parent.name in {"scripted", "handwritten"}:
                scripted = path.parent.name == "scripted"
                errors += [f"{path}: {item}" for item in check_record(meta, body, spec, scripted)]
                if scripted:
                    kind_counts[meta.get("kind")] += 1
                    card = expected_cards.get(doc_id)
                    if card is None:
                        errors.append(f"{path}: unknown scripted scenario")
                    if card and (
                        meta.get("facts") != card.facts
                        or meta.get("kind") != card.kind
                        or meta.get("causes") != (list(card.causes) or ["none"])
                        or meta.get("date") != card.date
                        or meta.get("change_ids") != list(card.change_ids)
                        or meta.get("categories") != list(card.categories)
                        or meta.get("devices") != list(card.devices)
                        or meta.get("query_types") != list(card.query_types)
                        or meta.get("severity") != card.severity
                        or meta.get("outcome") != card.outcome
                    ):
                        errors.append(f"{path}: scripted scenario differs from seeded card")
                for change_id in meta.get("change_ids", []):
                    if (
                        isinstance(change_id, str)
                        and re.fullmatch(r"RC-\d{4}", change_id)
                        and any(low <= int(change_id[3:]) <= high for low, high in scoring_ranges)
                    ):
                        errors.append(f"{path}: scoring change id")
                    if not isinstance(change_id, str):
                        errors.append(f"{path}: malformed change id")
                        continue
                    if change_id in seen_changes:
                        errors.append(f"{path}: duplicate change id")
                    seen_changes.add(change_id)
                    fingerprint = (
                        tuple(sorted(c for c in meta.get("causes", []) if c != "none")),
                        tuple(sorted((key, tuple(meta.get(key, []))) for key in ("categories", "devices", "query_types"))),
                        change_id,
                    )
                    if fingerprint in fingerprints:
                        errors.append(f"{path}: scoring incident fingerprint")
                words = re.findall(r"[a-z]+", body.lower())
                shingles[path] = {tuple(words[i : i + 5]) for i in range(len(words) - 4)}
            elif doc_id in expected_rows:
                errors += [f"{path}: {item}" for item in _check_reference(meta, body, expected_rows[doc_id], spec)]
            else:
                errors.append(f"{path}: unknown reference")
        except (ValueError, KeyError, TypeError, AttributeError, tomllib.TOMLDecodeError) as exc:
            errors.append(f"{path}: invalid document: {exc}")
    expected = {card.id for card in cards(spec)}
    if seen.intersection(expected) != expected:
        errors.append(f"missing scripted records: {len(expected - seen)}")
    mix = spec.documents.corpus.mix
    planned = {
        "single": len(spec.causes.cause) * mix.single_cause_per_cause,
        "multi": mix.multi_cause,
        "inconclusive": mix.inconclusive,
        "transient": mix.transient_dip,
        "false_lead": mix.false_lead,
    }
    if kind_counts != planned:
        errors.append(f"scripted mix mismatch: {dict(kind_counts)}")
    if len(seen.intersection(expected_rows)) != len(expected_rows):
        errors.append("missing reference documents")
    handwritten = {f"hw-{i:03d}" for i in range(1, spec.documents.corpus.hand_written_records + 1)}
    if len(files) != len(expected) + len(expected_rows) + len(seen & handwritten):
        errors.append("unexpected corpus file or duplicate id")
    if any(path.parent.name == "handwritten" and path.stem not in handwritten for path in files):
        errors.append("unexpected handwritten record id")
    if require_handwritten and not handwritten <= seen:
        errors.append(f"missing team-authored records: {len(handwritten - seen)}")
    # Inverted index: only compare records that actually share a five-word sequence.
    indexed = {}
    for path, grams in shingles.items():
        candidates = Counter(other for gram in grams for other in indexed.get(gram, ()))
        for other in candidates:
            if max(candidates[other] / len(grams), candidates[other] / len(shingles[other])) > 0.60:
                errors.append(f"{path}: excessive five-word overlap with {other}")
        for gram in grams:
            indexed.setdefault(gram, []).append(path)
    return errors
