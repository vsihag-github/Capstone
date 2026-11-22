# Handoff: verify the upGrad endpoints from VS Code, then continue the review

Branch: `feature/upgrad-endpoints` on the fork (`main` is untouched). Written 22 Nov 2026. Submission: Fri 27 Nov 2026.
Nothing here contains a key. Keys live only in your local `.env` (git-ignored).

## 1. Why this has to run on your machine

The two upGrad services are on a raw IP and a non-443 port (`103.42.50.41:1034` chat, `:1035` embeddings). The cloud sandbox this
was written in blocks those, so the code is tested against mocked servers only. **Nobody has yet called the real services.** The
smoke test below is that first real call.

## 2. Set up in VS Code (about 5 minutes)

1. Clone the fork and open the folder:
   ```bash
   git clone https://github.com/deepak-m1shra/agentic-ai-capstone.git
   cd agentic-ai-capstone
   git checkout feature/upgrad-endpoints
   code .
   ```
2. Create the environment with uv (install it once: https://docs.astral.sh/uv/). The lock file now points at public PyPI, so this
   works anywhere:
   ```bash
   uv sync --group ui        # creates .venv with the pinned dependencies, the dev tools and Streamlit
   ```
   On an office network or company laptop, read `docs/OFFICE_NETWORK.md` first. Then in VS Code: Command Palette,
   "Python: Select Interpreter", pick `.venv`. If you cannot use uv, plain pip also works:
   `python3.12 -m venv .venv`, activate it, then `pip install -e . pytest pytest-asyncio ruff` (add `-r requirements-ui.txt` for the UI).
3. Put the two certificates in `data/certs/` (create the folder; git ignores it):
   - `vm04-ca.crt` (chat): the "CA Certificate" link in the 6 Nov upGrad email.
   - `vm02-ca.crt` (embeddings): inside `VM02_Embeddings_Access.zip`, from the link in the 13 Nov upGrad email.
   The two files are different. Using one for both fails the TLS check, and verification must stay on.
4. Create `.env`: copy `.env.example` to `.env` and fill in only the two keys: `LLM_API_KEY` (the 6 Nov email) and
   `EMBEDDINGS_API_KEY` (the file in the zip). The URLs, model names and certificate paths are already filled in for groups 046-065.
5. Optional, for the parity check against the local model: `rca setup-model` (downloads about 130 MB once from Hugging Face).

## 3. Run the check

Run and Debug (F5), choose **"Smoke test: upGrad chat + embeddings"**. Or in a terminal: `python tools/smoke_endpoints.py`.
Add `--context-probe` (or pick that configuration) once, to spend about 7k tokens calibrating the token estimator.

Pass looks like: `RESULT: chat PASS, embeddings PASS`. Paste the output (never `.env`) into the team channel.

| Output | Meaning | Fix |
|---|---|---|
| `certificate file not found` | Wrong path in `.env` | Check `data/certs/` names |
| `onnxruntime ... doesn't have a source distribution or wheel for the current platform` (CPython 3.15) | uv picked a Python newer than the libraries support | Pull the latest (`.python-version` pins 3.12), `rm -rf .venv`, `uv sync --group ui`; or `uv sync --python 3.12 --group ui` |
| TLS / `SSLError` | Wrong certificate for that service | chat = vm04, embeddings = vm02 |
| `key rejected` / HTTP 401 | Wrong key, or wrong URL for your group | Re-copy the key; groups 046-065 use port 1034 |
| `cannot reach the endpoint` / timeout | Not on a network that can reach the IP | Try another network or VPN; ask upGrad support |
| HTTP 429 | A teammate is using the shared key right now (1 active request per key) | Wait and rerun |
| `parameter ...: HTTP 400` | The server rejects that optional setting | Tell us which one: the gateway must stop sending it |
| `ESTIMATOR UNDERCOUNTS` | Real tokens exceed our estimate | Lower the prompt limit in `rca/llm/prompt.py` |
| parity cosine below 0.98 | Hosted and local vectors differ | Keep `RCA_EMBEDDER=local` and tell us |

With the `EMBEDDINGS_*` settings present, `rca build-corpus --allow-incomplete` builds the index with the hosted embeddings
(`RCA_EMBEDDER=auto`, the default; `local` forces the offline model).
Unit tests (no network): `pytest tests/unit -m "not owed" -q`, or the VS Code Testing panel.

## 4. Context for a fresh Claude session on your machine

Open the repo in VS Code (or the terminal) with Claude Code, check out this branch, and say: "Read `docs/HANDOFF.md` and
`docs/review/PHASE1_GAP_REPORT.md`, then continue." What it needs to know:

- **Project:** Autonomous RCA Investigator, Track B (hosted Qwen3-8B), upGrad capstone. Repo = a simulated shop, a CUSUM detector,
  13 read-only evidence tools, a hybrid-retrieval corpus, a careful model gateway. Honest state: **no LLM agent yet**; the
  investigator collects evidence and ends "incomplete". See `docs/review/PHASE1_GAP_REPORT.md` (gaps, severities, owners, cut list).
- **Track B rules (from the programme template):** at most 10 agent steps per query; corpus 500-2,000 documents; 60-100 gold items
  frozen before agent code; Streamlit or React front end; Docker; tracing (LangSmith, Langfuse or OpenTelemetry); rate limiting and
  caching; prompt-injection tests against the corpus; PII handling; refusals; human-in-the-loop for consequential actions; no
  frontier model in the evaluated system. "What did we do to compensate for a small model?" is a graded section.
- **Endpoint facts:** chat limits are 1 active request per key across the team, 60 requests/minute, 8,192 tokens in plus out,
  `max_tokens` 1-1,024. Embeddings: 16 texts per request, 512 tokens per chunk. Details and how the code meets them:
  `docs/llm/README.md`.
- **Mentor's latest notes (from the team):** think about guardrails and evals. Evals have three layers: **retrieval** (recall,
  precision), **reasoning** (LLM-as-judge) and **final result**, each with its own metrics. Improve the gold data with a guided
  round and a critique round. The report must give **design choices with the alternatives and why one was chosen**, and call out any
  special setting or data point and why it was used.
- **Phases still to do:** 2 evaluation plan by stage, 3 guardrails, 4 day-by-day plan (full wording in the original handoff prompt the
  team holds). Phase 1 is done.
- **Open decisions (need the team):**
  1. Does "gold dataset" mean the 450 corpus records, or the 60-100 frozen evaluation set? (Preview finding: the 450 are generated
     from one script; 289 distinct fingerprints, 38% of sentences are repeated boilerplate, every record names its corrective
     action, and the corpus change-id range RC-1000..1599 caps the generator at 600 records, so 1,000 needs a wider range.)
  2. (Decided: hosted embeddings are the default when configured; local is the offline fallback.)
  3. Keep the repo's architecture and add the agent layer on top (recommended), or realign to the design pack?
  4. UI: the template requires Streamlit or React; the repo has an HTMX console.
- **Known failing test at HEAD:** `tests/integration/test_console_foundation.py::test_read_only_investigations_page_and_escaping`
  (asserts old page text "step started"; the page now says "Checklist started"). One-line fix, not yet made.
- **Rules to keep:** no keys in commits, chat, logs or screenshots; verification of TLS stays on; every departure from the plan goes in
  `docs/deviations.md`; report only measured numbers.
