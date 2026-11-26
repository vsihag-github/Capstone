"""Offline model ranking replay. Run from the repository root; never writes to investigator.db.

Prepare while on VPN, run with model access off VPN. Snapshots contain no sealed truth.
Results are private files under data/; inspect before sharing them.
"""

import argparse
import asyncio
import json
import os
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx
from pydantic import ValidationError

from rca.agent.model_ranker import SYSTEM, ranking_packet
from rca.agent.ranking import Ranking, SignalFinding, validate_ranking
from rca.core.config import get_settings
from rca.core.spec import load_spec
from rca.llm.client import ModelClient, strip_thinking
from rca.llm.prompt import Part, fit_prompt
from rca.tools import Evidence


def snapshot(db_path: Path, investigation_id: str) -> dict:
    """Read saved tool responses and labelled signals, never the operator or truth database."""
    with sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        row = db.execute("SELECT id FROM investigations WHERE id=?", (investigation_id,)).fetchone()
        if row is None:
            raise ValueError(f"unknown investigation {investigation_id}")
        evidence = {item["id"]: Evidence.model_validate_json(item["record"]) for item in db.execute(
            "SELECT id,record FROM evidence WHERE investigation_id=? ORDER BY sequence", (investigation_id,)
        )}
        events = [(event["type"], json.loads(event["payload"])) for event in db.execute(
            "SELECT type,payload FROM investigation_events WHERE scope='investigation' AND scope_id=? ORDER BY seq",
            (investigation_id,),
        )]
    findings = {payload["signal"]: SignalFinding.model_validate(payload) for kind, payload in events
                if kind == "evidence_labelled"}
    retest = next((payload["status"] for kind, payload in reversed(events) if kind == "retest_result"), None)
    if retest != "confirmed" or not evidence or not findings:
        raise ValueError("replay needs saved tool outputs, signal labels and a confirmed final-data re-test")
    spec = load_spec()
    packet = ranking_packet(findings, set(evidence), evidence, spec, retest)
    prompt, shortened = fit_prompt([Part(json.dumps(packet, sort_keys=True), priority=50, mandatory=True)])
    if shortened:
        raise ValueError("mandatory ranking packet was shortened")
    return {"format": 1, "investigation_id": investigation_id, "prepared_at": datetime.now(UTC).isoformat(),
            "system": SYSTEM, "prompt": prompt, "packet": packet,
            "findings": {key: value.model_dump() for key, value in findings.items()},
            "evidence_ids": sorted(evidence)}


def next_available(path: Path) -> Path:
    """Pick an unused default output name; explicit --out stays strict."""
    if not path.exists():
        return path
    number = 2
    while True:
        candidate = path.with_name(f"{path.stem}-{number}{path.suffix}")
        if not candidate.exists():
            return candidate
        number += 1


def save_private(path: Path, value: dict) -> None:
    if path.exists():
        raise FileExistsError(f"refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8", opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write("\n")


def compare(ranking: Ranking, truth: dict) -> dict:
    """Exact taxonomy IDs, not fuzzy text similarity or self-reported model confidence."""
    expected = set(truth["causes"])
    predicted = [candidate.cause for candidate in ranking.candidates] if not ranking.abstain else []
    return {"truth_id": truth["id"], "truth_kind": truth["kind"], "expected_causes": sorted(expected),
            "predicted_causes": predicted, "top1_match": bool(predicted and predicted[0] in expected),
            "exact_set_match": set(predicted) == expected, "abstained": ranking.abstain}


def read_truth(path: Path, truth_id: str) -> dict:
    if truth_id == "TRUTH-XXXX":
        raise ValueError("TRUTH-XXXX is a placeholder; use the verified truth ID for this incident (INV-11: TRUTH-0006)")
    with sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True) as db:
        row = db.execute("SELECT id,kind,causes FROM incidents WHERE id=?", (truth_id,)).fetchone()
    if row is None:
        raise ValueError(f"unknown truth ID {truth_id}")
    return {"id": row[0], "kind": row[1], "causes": json.loads(row[2])}


async def replay(prepared: dict, truth: dict, *, client: ModelClient | None = None) -> dict:
    """Request up to two rankings; only code validation decides acceptance."""
    spec = load_spec()
    settings = get_settings() if client is None else None
    if client is None and not settings.llm_configured:
        raise ValueError("model not configured; run 'uv run rca configure-model' locally")
    client = client or ModelClient(settings)
    findings = {key: SignalFinding.model_validate(value) for key, value in prepared["findings"].items()}
    evidence_ids = set(prepared["evidence_ids"])
    history = []
    errors = []
    for attempt in (1, 2):
        prompt = prepared["prompt"] if not errors else (
            prepared["prompt"] + "\nPrevious proposal failed validation. Correct these errors or abstain: "
            + json.dumps(errors, ensure_ascii=True)
        )
        payload = client.payload(prepared["system"], prompt, "rank_causes", prepared["investigation_id"], attempt,
                                 structured=True)
        try:
            reply = await client.complete(payload, timeout=90)
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError, IndexError) as exc:
            history.append({"attempt": attempt, "error": type(exc).__name__})
            break
        entry = {"attempt": attempt, "raw_response": reply.text, "finish_reason": reply.finish_reason,
                 "prompt_tokens": reply.prompt_tokens, "completion_tokens": reply.completion_tokens}
        history.append(entry)
        try:
            if reply.finish_reason == "length":
                raise ValueError("response truncated")
            ranking = Ranking.model_validate_json(strip_thinking(reply.text))
            errors = validate_ranking(ranking, findings, spec, retest_status="confirmed",
                                      investigation_id=prepared["investigation_id"], evidence_ids=evidence_ids)
            entry["ranking"] = ranking.model_dump()
            entry["validation_errors"] = errors
            if not errors:
                return {"format": 1, "investigation_id": prepared["investigation_id"],
                        "prepared_at": prepared["prepared_at"], "model": client.settings.llm_model,
                        "attempts": history, "validated": True, "comparison": compare(ranking, truth)}
        except (ValueError, ValidationError) as exc:
            # Preserve malformed responses for inspection, without treating them as diagnoses.
            errors = [f"invalid structured response: {str(exc)[:300]}"]
            entry["validation_errors"] = errors
    return {"format": 1, "investigation_id": prepared["investigation_id"],
            "prepared_at": prepared["prepared_at"], "model": client.settings.llm_model,
            "attempts": history, "validated": False, "comparison": None}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare", help="export truth-free snapshot from saved investigation")
    prepare.add_argument("investigation_id")
    prepare.add_argument("--db", type=Path, default=Path("data/investigator.db"))
    prepare.add_argument("--out", type=Path)
    run = sub.add_parser("run", help="call model off VPN and compare with explicitly selected sealed truth")
    run.add_argument("snapshot", type=Path)
    run.add_argument("--truth-id", required=True, help="operator-confirmed TRUTH-XXXX; never sent to the model")
    run.add_argument("--truth-db", type=Path, default=Path("data/truth.db"))
    run.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            prepared = snapshot(args.db, args.investigation_id)
            default_path = Path(f"data/replays/{args.investigation_id}-snapshot.json")
            destination = args.out if args.out is not None else next_available(default_path)
            save_private(destination, prepared)
            print(f"Prepared {destination} (truth-free; no network call)")
        else:
            prepared = json.loads(args.snapshot.read_text(encoding="utf-8"))
            if prepared.get("format") != 1 or not all(key in prepared for key in
                ("investigation_id", "prompt", "system", "evidence_ids", "findings", "prepared_at")):
                raise ValueError("invalid snapshot format")
            destination = args.out or Path(f"data/replays/{prepared['investigation_id']}-{args.truth_id}-result.json")
            if destination.exists():
                raise FileExistsError(f"refusing to overwrite {destination}")
            truth = read_truth(args.truth_db, args.truth_id)
            result = asyncio.run(replay(prepared, truth))
            save_private(destination, result)
            print(f"Saved {destination}: validated={result['validated']}; comparison={result['comparison']}")
        return 0
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"Replay failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
