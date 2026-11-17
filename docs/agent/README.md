# Investigator foundation (step 8, partial)

`rca.agent.checklist` reads seven runbooks from the dated corpus and checks their ordered signals against `spec/causes.toml`. It constructs typed, code-owned tool arguments and deduplicates identical calls. Version-specific replay and config diff are intentionally deferred until published versions are known; text extraction awaits validated model findings. `without_rag=True` omits historical hints for the planned retrieval-free baseline.

`rca.agent.store` holds investigation checkpoints, an append-only event log and evidence records in `investigator.db`. `rca.agent.runner.collect` exercises this foundation on published telemetry, but **does not produce a diagnosis or report**. It records the missing re-test and labels explicitly. This is not yet the resumable end-to-end state machine: step 8 still needs label rules, the post-trigger re-test, verdict, reporting, text validation, extra checks, settling and queue lifecycle. Never treat historical incident matches as current evidence.

The step-6 corpus still lacks 50 genuinely team-authored records and human sign-off. The step-7 gateway has not yet been checked against the real model, and its stream callback does not deliver incremental text.
