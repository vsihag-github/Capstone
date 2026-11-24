# Screenshots for the report

Status: slot list for the Langfuse evidence (task W12); no screenshot exists yet. Nothing in the report is claimed from them until they do.

`tools/build_report.py` embeds a file here wherever `docs/report/REPORT.md` has `<!-- FIGURE: key | caption -->` and the file name contains
`key` (png, jpg or svg). A missing file makes the directive vanish; nothing is padded.

| key (file name contains) | What to capture (Langfuse, after a dev run with tracing on) |
|---|---|
| `langfuse-trace-list` | the Traces list with several real investigations |
| `langfuse-span-tree` | the span tree of one investigation |
| `langfuse-llm-span` | one `llm:` span with token counts and latency |
| `langfuse-guard-trimmed` | a call the token guard trimmed |

Crop out keys, project ids and e-mail addresses before saving; never commit a screenshot that shows a credential.
