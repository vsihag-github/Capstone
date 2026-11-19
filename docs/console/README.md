# Investigator console (step 10: read-only foundation)

`/investigations` and `/investigations/{id}` render stored investigation states and event traces from `investigator.db`, with escaping and semantic tables. Waiting incidents are mirrored into durable `queued` rows on startup and every 30 seconds; the read-only checklist worker processes them sequentially to `incomplete`. Neither state implies a diagnosis. `/events/investigation/{id}` streams persisted events with an SSE sequence ID and a `Last-Event-ID` replay cursor. The browser is not the source of truth. No page offers remediation approval or execution, because step 8 has not yet produced a verified report and step 9's approval/executor safety gates do not exist.

The rest of step 10—ten full screens, live HTMX fragments, charts, operator panel, recorded replay, presentation mode, and WCAG 2.2 AA browser/keyboard checks—is outstanding. This page is a truthful preview of the evidence-only state, not a completed console.
