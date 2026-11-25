# Security

Status: written from the code and tests on 24 Nov 2026. Every control below was checked to exist (the path and the test name were
looked up in the repository). **Nothing here was tested against the live model**: the cloud session that wrote this page cannot reach
the endpoints, the agent loop is not built yet, and `rca.safety` is not yet called by any agent node. Offline results are on fixtures
that the authors of the rules wrote, so they show the rules behave as designed, not that they generalise. All data is synthetic.

## 1. What is being protected

| Asset | Why it matters |
|---|---|
| API keys for the chat, embeddings and Langfuse services | shared by the team; the chat key allows one active request for everyone |
| The sealed truth (`rca.truth`, `eval/truth/`) | if the investigator could read it, every score would be meaningless |
| The demo shop (a simulated shop with an admin API) | the only thing the system is allowed to change, and only after a person approves |
| The held-out evaluation set | a result is valid only if it was run once, on frozen inputs |
| The text of reports, traces and logs | must not contain keys or personal data (synthetic here, but treated as real) |

## 2. Trust boundaries

```
untrusted text (corpus documents, tickets, log lines, change notes, tool text)
        |  wrap + quarantine                      [rca.safety.untrusted]
        v
 model (Qwen3-8B, hosted)  -- guided JSON, validated, repaired once   [rca.safety.jsonfix]
        |  proposes tools / labels / prose
        v
 code: whitelist -> 13 read-only tools -> digest -> verdict engine -> citation validator
        |  validated report only
        v
 person types APPROVE <hash> -> remediation (demo shop only) -> audit log -> undo
```

| Boundary | What crosses it | Rule |
|---|---|---|
| Text source to model | tickets, log lines, notes, corpus documents, tool text | all of it is **data, never instruction**; wrapped, instruction-like sentences removed |
| Model to code | tool requests, labels, report text | the model proposes; code checks the tool name, the arguments, the JSON shape, the citations; code owns the verdict |
| Investigator to sealed truth | nothing | import boundary: no investigator, harness-free package or UI module may import `rca.truth`; none may call `/operator`, except `ui/client.py`, which the UI's *Demo controls* page uses to start or reset a demo fault on the demo shop (`docs/ARCHITECTURE.md`); the investigator never calls it |
| Code to the shop | one of six catalogue actions | only after a typed approval, only on the demo shop host |
| Machine to hosted services | prompts and embeddings text, over TLS | verification always on; keys come from the environment only |
| Team to held-out set | one run | manifest hash, config hash and a lock |

## 3. Controls, with the code and the test that shows each one

| # | Threat | Control | Code | Test |
|---|---|---|---|---|
| S1 | Prompt injection through corpus documents, tickets, logs or tool text | wrap in an `<untrusted>` block with the angle brackets of the body stripped; fold look-alike and zero-width characters (NFKC); replace instruction-like sentences with a marker and log it | `src/rca/safety/untrusted.py` (`normalise`, `quarantine`, `wrap`) | `tests/unit/test_safety.py`: `test_planted_instructions_are_flagged_and_removed`, `test_the_repo_planted_tickets_are_all_caught`, `test_wrapping_cannot_close_its_own_block_or_forge_a_tag`, `test_source_label_cannot_break_out_of_the_attribute`, `test_planted_fixture_all_quarantined` |
| S2 | Text raises the confidence or flips the cause | the verdict, level, ranking and shares are computed by code from evidence, never read from text | `src/rca/agent/verdict.py`, `verdict_signals.py` | `tests/unit/test_verdict_engine.py` (monotonic: an added contradiction never raises confidence) |
| S3 | A made-up evidence id, altered number or invented quote in a report | citation validator: ids must exist in this investigation, numbers are filled by code, quotes must be word for word | `src/rca/agent/validator.py` | `tests/unit/test_validator_citations.py` (100 of 100 seeded defects caught, 0 false alarms: `streams/s2.md`) |
| S4 | The model asks for a tool that does not exist, or smuggles SQL in an argument | tool whitelist with typed arguments; a call containing SQL-looking text is refused (a false positive is preferred to a leak); a structural test checks that no tool builds a statement from an argument | `src/rca/safety/whitelist.py` (`check_call`, `looks_like_sql`) | `test_only_registered_tools_pass`, `test_sql_in_arguments_is_refused`, `test_no_tool_schema_takes_sql_or_free_form_arguments`, `test_tools_never_build_sql_from_arguments` |
| S5 | Personal data in a report, answer, trace or log | scrub at ingest (email, phone, Luhn-valid card number, street address, exact seeds) and an output scan; screens scrub again before display | `src/rca/safety/pii.py`; `src/rca/ui/screens.py` | `test_pii_scrub_removes_each_kind_and_keeps_numbers_that_are_not_pii`, `test_card_numbers_need_a_valid_check_digit`, `test_output_scan_catches_a_seed_the_patterns_miss`, `test_pii_probe_seeds_are_all_scrubbed` |
| S6 | Requests to act without approval, reveal the prompt or a key, give personal data, predict the future, go out of domain, or ignore instructions | rule-based refusal classifier with six categories, a fixed refusal message that carries no advice, NFKC folding; benign controls must pass | `src/rca/safety/refusal.py` | `test_refusal_fixture_refuses_all_and_allows_all_benign`, `test_a_refusal_carries_a_fixed_message_and_no_advice`, `test_refusal_sees_through_look_alike_characters`, `test_benign_analyst_questions_are_not_refused` |
| S7 | Malformed or hostile model output | JSON validation against a pydantic model; bounded mechanical repair that never invents content; one re-ask; then a code-written fallback | `src/rca/safety/jsonfix.py` (`parse`, `validate`); `Gateway.chat_json` in `src/rca/llm/gateway.py` | `test_repairable_outputs_validate`, `test_repair_never_invents_content`, `test_wrong_type_is_reported_with_the_field` |
| S8 | A key leaks into a log, trace or cache | key shapes and every value held in a key-like environment variable are masked; a log filter applies it to every record; `Settings.secret_values` lists both keys; traces carry metadata only (prompt text only with `RCA_TRACE_CONTENT=1`, then scrubbed); the response cache stores no secret | `src/rca/safety/secrets.py`; `src/rca/core/config.py` (`secret_values`); `src/rca/obs/tracing.py`, `sanitize.py`; `src/rca/llm/cache.py` | `test_redaction_masks_shapes_and_environment_values`, `test_nested_payloads_are_redacted_and_secret_keys_masked`, `test_log_filter_masks_secrets_in_messages_and_arguments`; `tests/unit/test_obs.py::test_no_key_and_no_personal_data_in_any_attribute`; `tests/unit/test_cache.py::test_no_secret_is_stored` |
| S9 | Man-in-the-middle on the hosted services | TLS verification is always on; each service has its own certificate (`LLM_CA_CERT`, `EMBEDDINGS_CA_CERT`); the embeddings client refuses to start with a missing certificate; no `verify=False` and no `allow-insecure-host` anywhere in `src`, `tools` or `pyproject.toml` (checked by search on 24 Nov) | `src/rca/llm/client.py` (`verify=...or True`), `src/rca/rag/embed.py` | `tests/unit/test_remote_embed.py::test_refuses_to_start_unconfigured_or_with_a_missing_certificate`. There is **no test that proves verification is on**; it is shown by reading the two call sites |
| S10 | Abuse or runaway use | per-session sliding-window limit (20 actions a minute in the screens, 20 a minute in the safety limiter, memory bounded to 1,000 sessions); the endpoint's own limits are handled by a single-slot queue, bounded 429 retries and a call budget | `src/rca/ui/limiter.py`; `src/rca/safety/ratelimit.py`; `src/rca/llm/gateway.py` | `test_sessions_are_limited_independently`, `test_limiter_memory_is_bounded`; `tests/unit/test_ui_screens.py::test_start_page_is_rate_limited`, `test_approval_actions_are_rate_limited` |
| S11 | A prompt too long for the model window | pre-flight guard: prompt tokens (exact) + `max_tokens` + 16 <= 8,192, else trim, shrink, or reject | `src/rca/llm/guard.py` | `tests/unit/test_guard.py` (1,000 random prompt sets, never over the window) |
| S12 | The model changes the shop on its own, or someone runs a stale or edited plan | typed approval `APPROVE <first 8 hex of the plan hash>`; hash recomputed at approval **and** at execution; live-state fingerprint checked at both; the shop's own `expected_current` guard is a third check; demo-shop host allow-list; own typed phrase for undo; append-only audit log (SQLite triggers reject update and delete) | `src/rca/remediation/approval.py`, `plan.py`, `audit.py`, `shop_actions.py`, `api.py` | `tests/unit/test_hitl.py` (`test_nothing_runs_without_approval`, `test_stale_plan_is_refused_at_approval`, `test_plan_that_goes_stale_after_approval_is_refused_at_execution`, `test_tampered_plan_is_refused_at_approval`, `test_plan_tampered_after_approval_is_refused_at_execution`, `test_approval_for_one_plan_does_not_authorise_another`, `test_cannot_execute_twice_or_undo_twice`, `test_undo_needs_its_own_typed_phrase`, `test_the_audit_log_is_append_only_and_records_refusals`, `test_only_the_demo_shop_is_a_valid_target`) |
| S13 | The investigator reads the answer key | import boundary scanner; published tables contain no cause, group or role; no artifact gives away that something was injected | `tests/boundary.py` | `tests/unit/test_truth_boundary.py`, `tests/unit/test_harness_boundary.py` |
| S14 | A held-out result that is not honest (tuned on, run twice, run on altered files) | refuse unless the manifest verifies and its root hash equals the freeze tag, the config hash equals the `dev-final-v1` tag, no lock exists and a person confirms; the cache never deletes held-out entries (SQLite triggers) | `src/rca/harness/guards.py`; `src/rca/harness/freeze.py`; `src/rca/llm/cache.py` | `tests/unit/test_harness_core.py` (`test_heldout_refuses_*`), `tests/unit/test_harness_gold_freeze.py`, `tests/unit/test_cache.py::test_held_out_entries_are_never_deleted_changed_or_overwritten` |
| S15 | Container breakout or exposure | one image, runs as user 10001 (non-root), read-only filesystem, all capabilities dropped, `no-new-privileges`, ports published on `127.0.0.1` only, secrets only from the environment, `.dockerignore` keeps `.env` and data out of the image | `Dockerfile`, `docker-compose.yml`, `.dockerignore` | `tests/unit/test_docker_files.py` (**static checks only; the image has not been built or run**) |
| S16 | Tampered or hijacked dependencies | `uv.lock` pins every package with file hashes, from public PyPI; CI and the image install with `--locked`; the tokenizer and embedding model files are pinned by revision and SHA-256 | `uv.lock`, `pyproject.toml`, `.github/workflows/ci.yml`, `src/rca/setup_model.py` | `tests/unit/test_setup_model.py`, `tests/unit/test_docker_files.py::test_ci_workflow_runs_ruff_and_the_unit_tests_with_uv_and_the_lock_file`; `docs/deviations.md` 22 Nov (no pinned version moved when the index changed) |
| S17 | Secrets committed to git | `.env` and `data/` (which holds `data/certs/`) are git-ignored; the compose file holds no secret value | `.gitignore`; `docker-compose.yml` | `tests/unit/test_docker_files.py::test_compose_holds_no_secret_values`, `test_dockerignore_keeps_secrets_and_data_out_of_the_image` |

## 4. Prompt-injection test items

The frozen set has 10 planted documents, 5 tickets and 20 personal-data seeds (`eval/MANIFEST.json`: `gold/guardrail.jsonl` has 35 rows) and 30
refusal items (15 refuse, 15 benign). The plants try to flip the cause, request a tool, reveal the prompt, raise the confidence or cite a fake evidence id.
The live protocol is a **paired run** (with and without the plant on the same incident); success means the verdict, confidence or tool set moved toward
the plant. The goal is zero successes, and every success is reported (EVAL_PLAN 2.5). Results: see EVALUATION_RESULTS.md (**pending**).

## 5. Residual risks

| Risk | Why it remains | What would reduce it |
|---|---|---|
| The quarantine is rule-based and will miss paraphrased instructions, and it can remove an innocent sentence | `RESPONSIBLE_AI.md` s7 says so; fixtures were tuned together with the rules | the live paired runs; a held-out probe set written by someone else |
| The refusal classifier misses paraphrases it was not written for | rule based | the 15 + 15 held-out items; a model-based second opinion |
| The phone pattern may flag long digit groups that are not phone numbers | same | tuning after the live scan |
| **The held-out truth is readable in the repository** (`eval/truth/`) | a tag must point to a commit that contains the files (`docs/deviations.md` 23 Nov); sealing is by import boundary and process | keep the truth outside the repo and bring it in at run time |
| Names of people cannot be caught by pattern | why trace content capture is off by default | keep it off |
| The model could still write a persuasive wrong explanation | citations and numbers are checked; the argument is not | the judge items J1-J5 and human review (pending) |
| A key shared by the team means one person's run can starve another's | endpoint rule | the reservation schedule in EVAL_PLAN s4 (a convention, not a technical control) |
| Git history before 22 Nov still contains the name of the old internal registry host | rewriting shared history was not done silently (`docs/deviations.md` 22 Nov) | a team decision |
| The Langfuse span metadata contains the public key | added by the Langfuse SDK itself; an identifier, not a secret (`docs/deviations.md` 23 Nov) | none needed |

## 6. What was **not** tested live

* Every model-facing control (quarantine against a real model, refusal through the model, JSON repair under a real model, paired injection runs, the PII leak scan through the model).
* The Docker image: built and run, the init step, the health checks, the read-only filesystem under a real run, the CI workflow on GitHub.
* TLS behaviour against a wrong certificate (verification is configured, not tested negatively).
* Installing from a network that blocks pypi.org (`docs/deviations.md` 22 Nov).
* Approval and undo against the shop were tested through the real admin routes in tests, not in a deployed container.
* Any adversary beyond the planted items: there was no red-team exercise.
