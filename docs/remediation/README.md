# Remediation

A foundation only. It is not on the live path and was not part of the evaluation.

- `plan.propose` builds a catalog-only draft plan from a confirmed report, and returns nothing for unconfirmed, incomplete or inactive
  causes. It does not check those inputs itself, so it must not be exposed as an endpoint before something upstream does.
- `grounding.recommend` picks which plan step a retrieved past incident supports. The model may only choose existing steps and cite
  retrieved document ids. See `docs/HANDOFF.md`, Known problems, for why it would fail with the real client today.
- `audit.AuditLog` is an append-only SQLite log (triggers reject updates and deletes), tied to a plan hash.

There is no approval, execution or undo route, so nothing here can change the shop.
