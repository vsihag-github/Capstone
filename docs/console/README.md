# Investigator console

The investigator's own pages, served on port 8200:

- `/investigations` and `/investigations/{id}`: stored investigations with their event trace. The detail page groups each tool call with
  its result, shows the code-assigned labels, the fresh-data re-test, the model's ranking attempts and why the gate accepted or rejected
  them, and the report when there is one. Raw requests and responses sit in a collapsed technical trace.
- `/events/investigation/{id}`: the same events as a server-sent stream, with a replay cursor.
- `/investigations/{id}/review` and `/retry-model`: the human-review note and a retry after the model was not configured. Both are
  local-only (loopback, same origin, per-process token).
- `/api/incidents`, `/api/monitors`, `/api/events`: JSON for the Streamlit viewer.

Top candidates are shown as unverified. Nothing here approves or runs a remediation. Closing a detector incident by hand for a demo:
`uv run rca close-incident <id>` previews, and adding `--reason "..." --confirm` closes it.
