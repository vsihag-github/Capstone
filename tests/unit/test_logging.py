"""The logging filter hides the key and bearer tokens. This is the start of edge case EC-G3 (plan step 0)."""

import json
import logging

import pytest

from rca.core.logging import REDACTED, redact, setup_logging

KEY = "sk-live-0123456789abcdef"


@pytest.fixture
def logger(tmp_path):
    secrets = {"value": KEY}
    log = setup_logging(tmp_path / "logs", "world", secrets=lambda: [secrets["value"]], to_console=False)
    log.secrets = secrets
    yield log
    for handler in list(log.handlers):
        log.removeHandler(handler)
        handler.close()


def lines(tmp_path):
    return [json.loads(line) for line in (tmp_path / "logs" / "world.jsonl").read_text().splitlines()]


def test_redact_hides_the_key_and_bearer_tokens():
    assert KEY not in redact(f"calling with {KEY}", [KEY])
    out = redact("Authorization: Bearer abc.DEF-123_xyz== and more")
    assert "abc.DEF" not in out and REDACTED in out
    assert redact("nothing secret here", [KEY]) == "nothing secret here"
    assert redact("lower case bearer tok123") == f"lower case {REDACTED}"


def test_the_key_is_hidden_in_the_message_and_its_arguments(logger, tmp_path):
    logger.info("key is %s", KEY)
    logger.info(f"header Bearer {KEY}")
    written = (tmp_path / "logs" / "world.jsonl").read_text()
    assert KEY not in written and REDACTED in written


def test_the_key_is_hidden_in_extra_fields_and_tracebacks(logger, tmp_path):
    try:
        raise RuntimeError(f"upstream refused {KEY}")
    except RuntimeError:
        logger.exception("call failed", extra={"request": {"headers": [f"Bearer {KEY}"], "note": KEY}})
    written = (tmp_path / "logs" / "world.jsonl").read_text()
    assert KEY not in written
    entry = lines(tmp_path)[0]
    assert REDACTED in entry["exception"] and entry["request"]["note"] == REDACTED


def test_a_key_that_is_set_later_is_still_caught(logger, tmp_path):
    logger.secrets["value"] = "late-key-999"
    logger.info("the late key late-key-999 leaked")
    assert "late-key-999" not in (tmp_path / "logs" / "world.jsonl").read_text()


def test_each_line_is_json_with_the_program_and_level(logger, tmp_path):
    logger.warning("something odd")
    entry = lines(tmp_path)[0]
    assert (entry["program"], entry["level"], entry["message"]) == ("world", "WARNING", "something odd")
    assert entry["ts"].endswith("+00:00")  # UTC


def test_setting_up_twice_does_not_write_every_line_twice(tmp_path):
    log = None
    try:
        for _ in range(2):
            log = setup_logging(tmp_path / "logs", "world", to_console=False)
        log.info("once")
        assert len(lines(tmp_path)) == 1
    finally:
        for handler in list(logging.getLogger("rca").handlers):
            logging.getLogger("rca").removeHandler(handler)
            handler.close()
