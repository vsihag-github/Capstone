# ruff: noqa: E501
"""A small synthetic report and plan for screens, replay mode and tests. Invented, not the output of any run."""

from rca.ui.report import Report

SAMPLE: dict = {
    "incident_id": "INC-DEMO",
    "investigation_id": "INV-DEMO",
    "outcome": "causes",
    "headline": "Conversion fell after the ranker change; the checkout stage is unaffected.",
    "causes": [
        {"cause": "ranking", "level": "High", "share": 0.72, "claim_ids": ["C1", "C2"]},
        {"cause": "latency", "level": "Low", "share": None, "share_note": "not determined: same stage as ranking", "claim_ids": ["C3"]},
    ],
    "claims": [
        {"id": "C1", "text": "Click share fell from 0.65 to 0.52 right after the ranker config change.", "evidence_id": "E1", "quote": "ranker v42 activated"},
        {"id": "C2", "text": "The drop is concentrated in the search stage.", "evidence_id": "E2", "quote": "search to click"},
        {"id": "C3", "text": "Latency was within its normal range.", "stance": "contradicts", "evidence_id": "E3", "quote": "p95 within baseline"},
    ],
    "evidence": [
        {"id": "E1", "tool": "change_log", "summary": "ranker v42 activated 14 minutes before the drop", "numbers": {"minutes_before": 14},
         "untrusted_text": ["Ranker config updated to v42 (note written by the shop's operator)"]},
        {"id": "E2", "tool": "funnel_compare", "summary": "search to click fell; other stages flat", "numbers": {"click_share_before": 0.65, "click_share_after": 0.52}},
        {"id": "E3", "tool": "latency_stats", "summary": "p95 within baseline", "numbers": {"p95_ms": 212}},
    ],
    "retest": {"status": "confirmed"},
    "validated": True,
    "steps_used": 7,
    "model_calls": 7,
}  # fmt: skip


def sample_report(**changes) -> Report:
    return Report.model_validate({**SAMPLE, **changes})
