"""`rca inject`: a thin client of the operator API, with readable errors (plan step 2)."""

import pytest

from rca import inject
from rca.cli import main


def test_a_shop_that_is_not_running_gets_advice_not_a_traceback(capsys):
    assert main(["inject", "--list", "--port", "1"]) == 1
    err = capsys.readouterr().err
    assert "cannot reach the shop" in err and "rca start" in err


def test_no_arguments_says_what_to_give(capsys):
    assert main(["inject"]) == 2
    assert "--list" in capsys.readouterr().err


@pytest.fixture
def fake_call(monkeypatch):
    calls = []

    def respond(status, body):
        monkeypatch.setattr(
            inject, "call", lambda method, path, port=None, sent=None: (calls.append((method, path, sent)), (status, body))[1]
        )
        return calls

    return respond


def test_list_prints_one_line_per_incident(fake_call, capsys):
    fake_call(200, [{"id": "CL-01", "kind": "single", "size": "large", "title": "Ranker v42", "demo_role": "B"}])
    assert main(["inject", "--list"]) == 0
    assert "CL-01" in capsys.readouterr().out


def test_an_incident_is_injected_with_a_post_and_previewed_with_a_get(fake_call, capsys):
    calls = fake_call(
        200,
        {"id": "CL-01", "title": "t", "changes": [{"when_minutes": 0, "what": "x"}], "decoys": [], "quirks": [], "artifacts": []},
    )
    assert main(["inject", "CL-01", "--preview"]) == 0 and calls[-1] == ("GET", "/operator/preview/CL-01", None)
    assert main(["inject", "CL-01"]) == 0 and calls[-1] == ("POST", "/operator/inject", {"incident": "CL-01"})
    assert main(["inject", "--reset"]) == 0 and calls[-1] == ("POST", "/operator/reset", None)


def test_a_refusal_is_reported_with_the_reason(fake_call, capsys):
    fake_call(409, {"error": "an incident is in progress"})
    assert main(["inject", "CL-01"]) == 1
    assert "an incident is in progress" in capsys.readouterr().err
