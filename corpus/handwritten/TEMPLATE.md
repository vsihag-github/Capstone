# Team-authored incident record guide — NOT a completed record

Copy this template to `hw-001.md` through `hw-050.md` under `corpus/handwritten/`. A team member must write the account in their own words; automated drafts and paraphrases of scripted cases do not count. Include a spread of the seven causes and inconclusive episodes. Do not use a scoring incident, a shop fault, an actual company/person name, or an emoji. Use dates from 2025-01-01 through 2026-09-30 and a distinct change id from RC-1500 through RC-1599. The values below are illustrative placeholders; replace every placeholder before submission.

The historical case is only a retrieval hint, never evidence for today's alert. Put *every measured numeric value* in `[facts]`; include each in the body. Keep the summary under 60 words, 3–6 dated timeline entries and the body roughly 300–450 estimated tokens. Describe the mechanism, what you checked, a rival cause you ruled out and why, and what happened after the proposed fix. Record your author and review metadata in `corpus/PROVENANCE.md` and `corpus/REVIEW.md`, not in a fabricated byline.

```markdown
+++
id = "hw-001"
type = "incident"
title = "REPLACE WITH AN ORIGINAL TITLE"
date = "2025-01-01"
source = "handwritten"
causes = ["ranking"] # or ["none"] if no supported cause
categories = ["home"] # or ["all"]
devices = ["web"] # or ["all"]
query_types = ["head"] # or ["all"]
severity = "minor" # minor, major, critical
outcome = "resolved" # resolved, inconclusive, no_confirmed_drop
change_ids = ["RC-1500"]
[facts]
example_baseline_rate = "10.0" # REPLACE: every number must appear in the text
+++
## Summary
Your own short account, not a pasted scripted record.

## Timeline
- 2025-01-01: how the episode started and why.
- 2025-01-01: the comparison made.
- 2025-01-01: what happened next.

## Evidence
The measured baseline was 10.0. Describe observed signals and what was ruled out.

## Resolution
What changed, the verification, or why the cause remained unknown.
```
