"""`rca` lists every command in plan chapter 10, and a command that is not built yet says so and exits non-zero."""

import pytest

from rca import cli

PLAN_COMMANDS = {
    "setup-model",
    "start",
    "preflight",
    "spec-check",
    "build-catalog",
    "backfill",
    "calibrate",
    "tune-detector",
    "inject",
    "build-corpus",
    "eval-generate",
    "eval-freeze",
    "eval-run",
    "eval-review-pack",
    "eval-judge-pack",
    "eval-judge-collect",
    "eval-report",
    "record",
    "gen-edge-stubs",
    "test-report",
    "kpi",  # not in step 0's list: step 3's "done when" asks for `rca kpi --monitor all --last 12`
}
BUILT = {
    "setup-model",
    "start",
    "preflight",
    "gen-edge-stubs",
    "spec-check",
    "build-catalog",
    "inject",
    "kpi",
    "backfill",
    "calibrate",
    "tune-detector",
    "build-corpus",  # validates the pilot; the full gate still rejects missing team records
    "eval-generate",
    "eval-freeze",
    "eval-run",
    "eval-report",
    "eval-review-pack",
}


def test_the_command_list_is_exactly_the_plans():
    assert {name for name, _, _ in cli.COMMANDS} == PLAN_COMMANDS


def test_help_lists_every_command(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["--help"])
    assert stop.value.code == 0
    out = capsys.readouterr().out
    assert all(name in out for name in PLAN_COMMANDS)


@pytest.mark.parametrize("name,step", [(n, s) for n, s, _ in cli.COMMANDS if n not in BUILT])
def test_unbuilt_commands_say_so_and_exit_nonzero(name, step, capsys):
    assert cli.main([name]) != 0
    assert f"not built yet (step {step})" in capsys.readouterr().err


def test_an_unknown_command_is_refused():
    with pytest.raises(SystemExit) as stop:
        cli.main(["no-such-command"])
    assert stop.value.code != 0


def test_setup_model_reports_failure_with_a_nonzero_exit(tmp_path, monkeypatch, capsys):
    from rca import setup_model

    def fail(*_args, **_kwargs):
        raise setup_model.ModelSetupError("no network")

    monkeypatch.setattr(setup_model, "setup_model", fail)
    assert cli.main(["setup-model", "--models-dir", str(tmp_path)]) == 1
    assert "no network" in capsys.readouterr().err


def test_preflight_runs_and_names_the_missing_model_variables(tmp_path, monkeypatch, capsys):
    for name in ("LLM_API_KEY", "LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RCA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RCA_WORLD_PORT", "0")  # port 0 is never "in use"
    monkeypatch.setenv("RCA_INVESTIGATOR_PORT", "0")
    code = cli.main(["preflight", "--models-dir", str(tmp_path / "no-models-here")])
    out = capsys.readouterr().out
    assert "LLM_API_KEY and LLM_BASE_URL not set" in out and "rca setup-model" in out
    assert code == 1  # the embedding model is missing, which is a required check


def test_eval_freeze_verifies_the_frozen_set_and_prints_the_tag_command_without_running_it(capsys):
    assert cli.main(["eval-freeze", "--verify"]) == 0
    assert "364c44afd69ed5dea0837a7d4bfa255287d8c7c2b6f6444c55602fd2ebe45694" in capsys.readouterr().out
    assert cli.main(["eval-freeze", "--tag-dry-run"]) == 0
    assert "DRY RUN" in capsys.readouterr().out


def test_eval_freeze_refuses_to_overwrite_and_create_tag_needs_confirmation(capsys):
    assert cli.main(["eval-freeze", "--create-tag"]) == 2  # no --confirm-freeze: refused, no tag made
    assert "--confirm-freeze" in capsys.readouterr().out
    assert cli.main(["eval-freeze"]) == 2  # neither truth nor base given


def test_eval_generate_reports_an_unknown_incident(capsys):
    assert cli.main(["eval-generate", "NOPE-1"]) == 2
    assert "unknown gold incident" in capsys.readouterr().out
