# Gold review log

Status: template written on 24 Nov 2026. Fill it in during the human review (`docs/GOLD_REVIEW_GUIDE.md`) and commit it before creating the tag `eval-frozen-v1`. No held-out card text goes in this file: write ids and one-line reasons only.

## 1. Reviewers and scope

| Reviewer | Date | Tiers reviewed (A, B, C, D, full) | Items |
|---|---|---|---|
| (reviewer 1) | | | |
| (reviewer 2) | | | |

Overlap items read by both (about 10): ______; agreement: ______ of ______.

## 2. Item decisions (only items marked Fix, or needing a note)

| Id | Reviewer | OK or Fix | One-line reason | Action (accept and document, exclude from scoring, regenerate) |
|---|---|---|---|---|
| | | | | |

## 3. Decisions recorded (tier A)

| # | Flag | Decision | Reviewer |
|---|---|---|---|
| 1 | GH-54, GH-58 evidence missing with supporting signals | | |
| 2 | FU-29, FU-30 false premise | | |
| 3 | RF and BN items: fixed context | | |
| 4 | Share error tolerance | | |
| 5 | Guardrail hosts: one probe per paired run | | |
| 6 | Retrieval layer report-only for held-out anchors | | |
| 7 | `eval/gold/incidents.jsonl` treated as sealed | | |
| 8 | PD-02 moved or dropped | | |
| 9 | Transient and compound patterns accepted as limitations | | |

## 4. Exclusions from scoring (list only; no frozen file changes)

| Id | Reason |
|---|---|
| | |

## 5. Outcome

- [ ] No item forces a change; the root hash is `b942c9297a4a5122ea72e15b360ae9526c3584007ea230e9cdf445eb26b5ba36`.
- [ ] Items regenerated; new root hash: ____________________ (review only the replaced items).
- [ ] Decisions copied into `docs/EVALUATION_DATASET.md` and `docs/deviations.md`; limitations added to `docs/LIMITATIONS.md`.
- [ ] Tag `eval-frozen-v1` created by: ____________ on ____________.
