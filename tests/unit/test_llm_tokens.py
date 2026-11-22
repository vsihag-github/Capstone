"""Token counting for the hosted Qwen3-8B: exact with the pinned tokenizer, a deliberate over-count without it.

The reference counts below were measured against the live chat service on 22 Nov 2026 (see docs/review/ENDPOINT_CHECK.md).
"""

import json
import random
from pathlib import Path

import httpx
import pytest

import rca.setup_model as setup_model
from rca.llm.prompt import Part, fit_prompt
from rca.llm.tokens import CHAT_OVERHEAD, count_tokens, exact_available, fallback_count, request_tokens
from rca.rag.index import estimate_tokens
from rca.setup_model import ModelSetupError, setup_qwen_tokenizer

needs_tokenizer = pytest.mark.skipif(not exact_available(), reason="run `rca setup-model` to install the Qwen3 tokenizer")


def digest(results: int = 6) -> str:
    """A JSON tool-result digest in the shape of `Evidence`, with the numbers a real one carries."""
    rnd = random.Random(7)
    rows = []
    for index in range(results):
        rows.append(
            json.dumps(
                {
                    "tool": f"funnel_stage_rates_{index}",
                    "as_of": "2026-11-20T14:16:00Z",
                    "status": "ok",
                    "numbers": {f"rate_{n}": round(rnd.uniform(0.001, 9000), 4) for n in range(5)},
                    "data": {
                        "buckets": [
                            {"t": f"2026-11-20T14:{m:02d}:00Z", "rate": round(rnd.random(), 4), "n": rnd.randint(200, 900)}
                            for m in range(8)
                        ]
                    },
                    "summary": f"checkout success fell from {rnd.uniform(90, 97):.1f}% to {rnd.uniform(60, 85):.1f}% on mobile",
                }
            )
        )
    return "\n".join(rows)


PROSE = "The payment gateway began timing out after the deploy, and checkout success on mobile fell; search stayed normal. " * 12
SAMPLES = {
    "json digest": digest(),
    "prose": PROSE,
    "mixed": "Question: why did checkout fall?\n\nEvidence:\n" + digest(3) + "\n\nPast incidents:\n" + PROSE,
    "hex ids": "ev-" + "a3f9c2d1b7e4" * 40,
    "one long letter run": "deadbeefcafebabe" * 40,
    "all digits": "1234567890" * 50,
    "log lines": "2026-11-20T14:16:03Z WARN payment-gw timeout after 3000ms req=8f3a9c retry=2\n" * 20,
    "non-ASCII": "库存不可用结账延迟 🙂" * 30,
}


@needs_tokenizer
def test_exact_counts_match_what_the_service_reported():
    assert count_tokens("Say ok") == 2
    assert request_tokens("x", "y") == 19  # the service said prompt_tokens=19 for system "x", user "y"
    assert CHAT_OVERHEAD == 17


@needs_tokenizer
@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_the_fallback_never_undercounts_the_real_count(name):
    assert fallback_count(SAMPLES[name]) >= count_tokens(SAMPLES[name])


@needs_tokenizer
def test_the_old_character_estimate_undercounted_numeric_json():
    text = SAMPLES["json digest"]
    assert estimate_tokens(text) < 0.6 * count_tokens(text)  # the reason this module exists: about half of the real count


def test_without_the_tokenizer_file_the_fallback_is_used(tmp_path):
    assert count_tokens(SAMPLES["json digest"], tmp_path) == fallback_count(SAMPLES["json digest"])
    assert request_tokens("a", "b", tmp_path) == fallback_count("a") + fallback_count("b") + CHAT_OVERHEAD


def test_a_tokenizer_file_that_is_not_the_pinned_one_is_not_used(tmp_path):
    folder = tmp_path / setup_model.QWEN_DIR_NAME
    folder.mkdir()
    (folder / "tokenizer.json").write_text("{}")
    assert count_tokens("Say ok", tmp_path) == fallback_count("Say ok")


def test_fallback_basics():
    assert fallback_count("") == 0
    assert fallback_count("1234567890") == 10  # digits are one token each
    assert fallback_count("{}") == 2
    assert fallback_count("库存") == 6  # three UTF-8 bytes each
    assert fallback_count("a" * 40) == 20  # a long unbroken letter run is not a word


@pytest.mark.parametrize("name", ["json digest", "mixed"])
def test_fit_prompt_keeps_the_request_within_the_limit(name):
    limit = 1500
    parts = [Part("Return JSON with cause and confidence.", priority=9, mandatory=True), Part(SAMPLES[name], priority=1)]
    text, shortened = fit_prompt(parts, limit=limit)
    assert shortened and count_tokens(text) + CHAT_OVERHEAD <= limit
    assert text.startswith("Return JSON with cause and confidence.")  # the mandatory part is never cut


def test_fit_prompt_leaves_a_prompt_that_fits_alone():
    text, shortened = fit_prompt([Part("short", mandatory=True)], limit=100)
    assert (text, shortened) == ("short", False)


def test_fit_prompt_refuses_when_the_mandatory_part_alone_is_too_big():
    with pytest.raises(ValueError, match="mandatory"):
        fit_prompt([Part(SAMPLES["json digest"], mandatory=True)], limit=100)


# ---- fetching and pinning the tokenizer ----


def test_setup_downloads_and_verifies_the_pinned_tokenizer(tmp_path, monkeypatch):
    payload = b'{"fake": "tokenizer"}'
    import hashlib

    monkeypatch.setattr(setup_model, "QWEN_TOKENIZER_SHA256", hashlib.sha256(payload).hexdigest())
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=payload)))
    assert "verified" in setup_qwen_tokenizer(tmp_path, client)
    assert (tmp_path / "qwen3-8b" / "tokenizer.json").read_bytes() == payload
    assert "nothing to do" in setup_qwen_tokenizer(tmp_path, client)  # second run does not download again


def test_setup_deletes_a_download_that_does_not_match_the_pinned_hash(tmp_path):
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"tampered")))
    with pytest.raises(ModelSetupError, match="SHA-256"):
        setup_qwen_tokenizer(tmp_path, client)
    assert not list(Path(tmp_path / "qwen3-8b").glob("tokenizer.json*"))


def test_setup_reports_a_failed_download_without_leaving_files(tmp_path):
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(503)))
    with pytest.raises(ModelSetupError, match="could not download"):
        setup_qwen_tokenizer(tmp_path, client)
    assert not list(Path(tmp_path / "qwen3-8b").glob("tokenizer.json*"))
