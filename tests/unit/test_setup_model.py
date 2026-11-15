"""Tests for `rca setup-model`: the hash check, the manifest, and rejecting a corrupted file. No real download happens."""

import hashlib
import json

import httpx
import pytest

from rca import setup_model as sm

MODEL_BYTES = b"pretend this is a 133 MB onnx file"
TOKENIZER_BYTES = b'{"pretend": "tokenizer"}'
MODEL_SHA = hashlib.sha256(MODEL_BYTES).hexdigest()


def client_serving(model=MODEL_BYTES, tokenizer=TOKENIZER_BYTES, calls=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(str(request.url))
        assert sm.REVISION in str(request.url), "downloads must be pinned to one revision"
        return httpx.Response(200, content=model if request.url.path.endswith("model.onnx") else tokenizer)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_first_run_downloads_verifies_and_writes_the_manifest(tmp_path):
    message = sm.setup_model(tmp_path, client_serving(), expected_model_sha=MODEL_SHA)
    model_dir = tmp_path / sm.MODEL_DIR_NAME
    assert (model_dir / "model.onnx").read_bytes() == MODEL_BYTES
    manifest = json.loads((model_dir / "MANIFEST.json").read_text())
    assert manifest["revision"] == sm.REVISION
    assert manifest["files"]["model.onnx"]["sha256"] == MODEL_SHA
    assert manifest["files"]["tokenizer.json"]["sha256"] == hashlib.sha256(TOKENIZER_BYTES).hexdigest()
    assert "commit it" in message


def test_second_run_does_nothing_and_makes_no_request(tmp_path):
    sm.setup_model(tmp_path, client_serving(), expected_model_sha=MODEL_SHA)
    calls = []
    message = sm.setup_model(tmp_path, client_serving(calls=calls), expected_model_sha=MODEL_SHA)
    assert calls == [] and message.startswith("nothing to do")


def test_a_corrupted_download_is_rejected_and_deleted(tmp_path):
    with pytest.raises(sm.ModelSetupError, match="SHA-256"):
        sm.setup_model(tmp_path, client_serving(model=b"corrupted bytes"), expected_model_sha=MODEL_SHA)
    assert not (tmp_path / sm.MODEL_DIR_NAME / "model.onnx").exists()
    assert not (tmp_path / sm.MODEL_DIR_NAME / "MANIFEST.json").exists()


def test_a_file_corrupted_after_setup_is_noticed_and_replaced(tmp_path):
    sm.setup_model(tmp_path, client_serving(), expected_model_sha=MODEL_SHA)
    (tmp_path / sm.MODEL_DIR_NAME / "model.onnx").write_bytes(b"bit rot")
    ok, detail = sm.verify_model_files(tmp_path / sm.MODEL_DIR_NAME, MODEL_SHA)
    assert not ok and "SHA-256" in detail
    sm.setup_model(tmp_path, client_serving(), expected_model_sha=MODEL_SHA)
    assert sm.verify_model_files(tmp_path / sm.MODEL_DIR_NAME, MODEL_SHA)[0]


def test_the_committed_tokenizer_hash_is_enforced_on_later_runs(tmp_path):
    sm.setup_model(tmp_path, client_serving(), expected_model_sha=MODEL_SHA)
    (tmp_path / sm.MODEL_DIR_NAME / "tokenizer.json").write_bytes(b"tampered")
    with pytest.raises(sm.ModelSetupError, match="MANIFEST.json"):
        sm.setup_model(tmp_path, client_serving(tokenizer=b"tampered"), expected_model_sha=MODEL_SHA)
    assert not (tmp_path / sm.MODEL_DIR_NAME / "tokenizer.json").exists()


def test_a_failed_download_leaves_no_partial_file(tmp_path):
    def broken(request):
        raise httpx.ConnectError("no network")

    with pytest.raises(sm.ModelSetupError, match="could not download"):
        sm.setup_model(tmp_path, httpx.Client(transport=httpx.MockTransport(broken)), expected_model_sha=MODEL_SHA)
    assert not list((tmp_path / sm.MODEL_DIR_NAME).glob("*.part"))


def test_the_app_never_downloads_anything_at_run_time():
    """Only this module may talk to the model host; the rest of the source must not reference it."""
    from pathlib import Path

    src = Path(sm.__file__).parent
    offenders = [p.name for p in src.rglob("*.py") if p.name != "setup_model.py" and "huggingface.co" in p.read_text()]
    assert offenders == []
