"""The upGrad embeddings client against a mocked server: batching, retries, prefix, secret hygiene and settings.

No test here touches the network. The live check is `tools/smoke_endpoints.py`, run from a machine that can reach the service.
"""

import json
import re
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import httpx
import numpy as np
import pytest

from rca.core.config import ConfigError, Settings
from rca.rag.embed import DIMENSIONS, QUERY_PREFIX, REMOTE_BATCH_SIZE, RemoteEncoder, default_encoder
from rca.rag.index import build_index

KEY = "emb-key-must-not-leak"
URL = "https://embeddings.example.invalid:1035/v1"


class Server:
    """A fake embeddings service. `script` is a list of status codes (or exceptions) used before it answers 200."""

    def __init__(self, script=(), *, dims=DIMENSIONS, shuffle=False, scale=1.0):
        self.script = list(script)
        self.dims, self.shuffle, self.scale = dims, shuffle, scale
        self.requests: list[httpx.Request] = []
        self.bodies: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        self.bodies.append(json.loads(request.content))
        if self.script:
            step = self.script.pop(0)
            if isinstance(step, Exception):
                raise step
            if step != 200:
                return httpx.Response(step, text="upstream said: " + request.headers["authorization"])  # must never be echoed
        texts = self.bodies[-1]["input"]
        data = []
        for index, text in enumerate(texts):
            vector = np.full(self.dims, 0.01, dtype=np.float64)
            vector[len(text) % self.dims] = 1.0  # depends on the text, so order mix-ups show
            data.append({"index": index, "embedding": (vector * self.scale).tolist()})
        if self.shuffle:
            data.reverse()
        return httpx.Response(200, json={"data": data, "model": "bge-small-en-v1.5"})


def encoder(server: Server, pauses: list[float] | None = None, **kwargs) -> RemoteEncoder:
    pause = pauses.append if pauses is not None else (lambda _: None)
    return RemoteEncoder(URL, KEY, transport=httpx.MockTransport(server), pause=pause, **kwargs)


def test_batches_of_sixteen_in_input_order_and_unit_length():
    server = Server(shuffle=True, scale=3.0)
    texts = ["x" * n for n in range(1, 41)]
    vectors = encoder(server).embed(texts)
    assert [len(body["input"]) for body in server.bodies] == [REMOTE_BATCH_SIZE, REMOTE_BATCH_SIZE, 8]
    assert vectors.shape == (40, DIMENSIONS) and vectors.dtype == np.float32
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-5)  # normalised even though the server scaled by 3
    peaks = [int(np.argmax(row)) for row in vectors]
    assert peaks == [n % DIMENSIONS for n in range(1, 41)]  # shuffled replies are put back in order


def test_empty_input_sends_nothing():
    server = Server()
    assert encoder(server).embed([]).shape == (0, DIMENSIONS)
    assert server.requests == []


def test_queries_get_the_bge_prefix_and_documents_do_not():
    server = Server()
    client = encoder(server)
    client.embed(["a question"], query=True)
    client.embed(["a passage"])
    assert server.bodies[0]["input"] == [QUERY_PREFIX + "a question"]
    assert server.bodies[1]["input"] == ["a passage"]
    assert server.bodies[0]["model"] == "bge-small-en-v1.5"


def test_key_goes_in_the_header_only():
    server = Server()
    encoder(server).embed(["hello"])
    assert server.requests[0].headers["authorization"] == f"Bearer {KEY}"
    assert KEY not in server.requests[0].url.path + server.requests[0].content.decode()
    assert str(server.requests[0].url) == URL + "/embeddings"


def test_busy_then_ok_waits_two_seconds_and_succeeds():
    server, pauses = Server([429, 503]), []
    assert encoder(server, pauses).embed(["hello"]).shape == (1, DIMENSIONS)
    assert pauses == [2.0, 4.0] and len(server.requests) == 3


def test_gives_up_after_the_retry_ladder_with_a_safe_message():
    server, pauses = Server([429] * 9), []
    with pytest.raises(RuntimeError) as error:
        encoder(server, pauses).embed(["hello"])
    assert pauses == [2.0, 4.0, 8.0] and len(server.requests) == 4
    assert "busy" in str(error.value) and KEY not in str(error.value) and "upstream said" not in str(error.value)


def test_timeout_and_network_errors_are_retried():
    server, pauses = Server([httpx.ReadTimeout("slow"), httpx.ConnectError("down")]), []
    assert encoder(server, pauses).embed(["hello"]).shape == (1, DIMENSIONS)
    assert pauses == [2.0, 4.0]


@pytest.mark.parametrize(("code", "words"), [(401, "key rejected"), (403, "key rejected"), (400, "rejected"), (404, "HTTP 404")])
def test_client_errors_are_not_retried_and_never_echo_the_reply(code, words):
    server = Server([code])
    with pytest.raises(RuntimeError) as error:
        encoder(server).embed(["hello"])
    assert len(server.requests) == 1 and words in str(error.value)
    assert KEY not in str(error.value) and "upstream said" not in str(error.value)


def test_wrong_dimension_count_or_shape_is_refused():
    with pytest.raises(RuntimeError, match="384"):
        encoder(Server(dims=768)).embed(["hello"])

    def short(request):
        return httpx.Response(200, json={"data": []})

    with pytest.raises(RuntimeError, match="1 vectors"):
        RemoteEncoder(URL, KEY, transport=httpx.MockTransport(short)).embed(["hello"])

    def junk(request):
        return httpx.Response(200, text="<html>not json</html>")

    with pytest.raises(RuntimeError, match="expected format"):
        RemoteEncoder(URL, KEY, transport=httpx.MockTransport(junk)).embed(["hello"])


def test_not_a_number_in_a_vector_is_refused():
    def nan(request):
        data = [{"index": 0, "embedding": [float("nan")] + [0.0] * (DIMENSIONS - 1)}]
        return httpx.Response(200, content=json.dumps({"data": data}).encode())

    with pytest.raises(RuntimeError, match="not a number"):
        RemoteEncoder(URL, KEY, transport=httpx.MockTransport(nan)).embed(["hello"])


def test_refuses_to_start_unconfigured_or_with_a_missing_certificate(tmp_path):
    with pytest.raises(RuntimeError, match="not configured"):
        RemoteEncoder("", KEY)
    with pytest.raises(RuntimeError, match="not configured"):
        RemoteEncoder(URL, "")
    with pytest.raises(RuntimeError, match="CA_CERT"):
        RemoteEncoder(URL, KEY, ca_cert=str(tmp_path / "missing.crt"))


def test_settings_read_the_embeddings_variables_and_hide_the_key():
    env = {
        "EMBEDDINGS_BASE_URL": URL + "/",
        "EMBEDDINGS_API_KEY": KEY,
        "EMBEDDINGS_CA_CERT": "/certs/vm02-ca.crt",
        "LLM_API_KEY": "chat-key",
        "RCA_EMBEDDER": "Remote",
    }
    settings = Settings.from_env(env)
    assert settings.embeddings_base_url == URL and settings.embeddings_model == "bge-small-en-v1.5"
    assert settings.embeddings_configured and settings.embedder == "remote"
    assert KEY not in repr(settings) and "chat-key" not in repr(settings)
    assert set(settings.secret_values) == {KEY, "chat-key"}


def test_settings_default_to_auto_and_report_what_is_missing():
    settings = Settings.from_env({})
    assert settings.embedder == "auto" and not settings.embeddings_configured
    assert settings.missing_embeddings_variables() == ["EMBEDDINGS_API_KEY", "EMBEDDINGS_BASE_URL"]
    with pytest.raises(ConfigError, match="RCA_EMBEDDER"):
        Settings.from_env({"RCA_EMBEDDER": "cloud"})


def test_default_encoder_follows_the_setting_and_remote_needs_its_variables():
    configured = Settings.from_env({"RCA_EMBEDDER": "remote", "EMBEDDINGS_BASE_URL": URL, "EMBEDDINGS_API_KEY": KEY})
    assert isinstance(default_encoder(configured), RemoteEncoder)
    with pytest.raises(RuntimeError, match="not configured"):
        default_encoder(Settings.from_env({"RCA_EMBEDDER": "remote"}))


def test_an_index_built_with_the_remote_encoder_records_that(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "rb.md").write_text(
        '+++\nid="rb"\ntype="runbook"\ntitle="Stock"\ndate=2025-01-01\nsource="generated"\n+++\n'
        "# First\nCheck stock.\n# Second\nFix stock.",
        encoding="utf-8",
    )
    server = Server()
    build_index(corpus, tmp_path / "index.db", encoder(server))
    with sqlite3.connect(tmp_path / "index.db") as db:
        assert db.execute("SELECT value FROM meta WHERE key='embedder'").fetchone()[0] == "remote"
        assert db.execute("SELECT count(*) FROM vectors").fetchone()[0] == len(server.bodies[0]["input"])


def test_auto_uses_the_hosted_service_only_when_it_is_configured(monkeypatch):
    class LocalStub:  # the real local encoder needs the ONNX model files, which a clean machine does not have
        name = "local"

    monkeypatch.setattr("rca.rag.embed.BGEEncoder", LocalStub)
    configured = {"EMBEDDINGS_BASE_URL": URL, "EMBEDDINGS_API_KEY": KEY}
    assert isinstance(default_encoder(Settings.from_env(configured)), RemoteEncoder)  # auto + configured -> hosted
    assert isinstance(default_encoder(Settings.from_env({**configured, "RCA_EMBEDDER": "auto"})), RemoteEncoder)
    local = default_encoder(Settings.from_env({**configured, "RCA_EMBEDDER": "local"}))
    assert isinstance(local, LocalStub)  # local never touches the network even when the service is configured


# ---- the 512-token limit: a clear 422 message and a client-side length guard ----

REAL_TOKENIZER = Path("models") / "bge-small-en-v1.5" / "tokenizer.json"


class WordTokenizer:
    """A stand-in for the BGE tokenizer: one token per word, plus the two markers, with character offsets like the real one."""

    def encode(self, text: str):
        spans = [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]
        return SimpleNamespace(ids=[0] * (len(spans) + 2), offsets=[(0, 0), *spans, (0, 0)])


def words(count: int) -> str:
    return " ".join(f"w{n}" for n in range(count))


def test_http_422_names_the_512_token_limit_and_the_texts_to_check():
    server = Server([422])
    with pytest.raises(RuntimeError) as error:
        encoder(server).embed(["short"] * 20)  # the first batch (texts 0 to 15) is the one refused
    message = str(error.value)
    assert "422" in message and "512" in message and "0 to 15" in message
    assert len(server.requests) == 1  # a length error is not retried
    assert KEY not in message and "upstream said" not in message


def test_a_text_over_the_limit_is_cut_at_512_tokens_and_the_position_is_recorded():
    server = Server()
    client = encoder(server, tokenizer=WordTokenizer())
    texts = ["short"] * 17 + [words(600)] + ["short"]
    client.embed(texts)
    sent = [text for body in server.bodies for text in body["input"]]
    assert sent[17] == words(510)  # 510 words + 2 markers = 512 tokens
    assert sent[:17] == ["short"] * 17 and sent[18] == "short"
    assert client.truncated == [17]


def test_a_text_of_exactly_512_tokens_is_sent_untouched():
    server, text = Server(), words(510)
    client = encoder(server, tokenizer=WordTokenizer())
    client.embed([text])
    assert server.bodies[0]["input"] == [text] and client.truncated == []


def test_the_query_prefix_counts_toward_the_limit():
    server = Server()
    client = encoder(server, tokenizer=WordTokenizer())
    client.embed([words(505)], query=True)  # prefix is 8 words, so 513 words: three too many
    sent = server.bodies[0]["input"][0]
    assert sent.startswith(QUERY_PREFIX) and len(sent.split()) == 510 and client.truncated == [0]


def test_truncated_resets_on_every_call():
    client = encoder(Server(), tokenizer=WordTokenizer())
    client.embed([words(600)])
    client.embed(["short"])
    assert client.truncated == []


def test_without_the_tokenizer_file_the_guard_is_off_and_the_text_goes_through(tmp_path):
    server, text = Server(), words(600)
    client = encoder(server, tokenizer_path=tmp_path / "missing.json")
    client.embed([text])
    assert server.bodies[0]["input"] == [text] and client.truncated == []


def test_a_tokenizer_file_that_does_not_match_the_pinned_hash_is_not_used(tmp_path):
    other = tmp_path / "tokenizer.json"
    other.write_text("{}")
    server, text = Server(), words(600)
    encoder(server, tokenizer_path=other).embed([text])
    assert server.bodies[0]["input"] == [text]


@pytest.mark.skipif(not REAL_TOKENIZER.is_file(), reason="run `rca setup-model` to install the pinned tokenizer")
def test_the_cut_matches_what_the_local_encoder_keeps():
    from tokenizers import Tokenizer

    server = Server()
    client = encoder(server)  # loads the real, hash-checked tokenizer
    text = " ".join(["latency checkout payment gateway retry unaffable"] * 200)
    client.embed([text])
    sent = server.bodies[0]["input"][0]
    local = Tokenizer.from_file(str(REAL_TOKENIZER))
    local.enable_truncation(max_length=512)
    assert client.truncated == [0] and len(sent) < len(text)
    assert local.encode(sent).ids == local.encode(text).ids  # same 512 tokens, so the same vector
    assert len(Tokenizer.from_file(str(REAL_TOKENIZER)).encode(sent).ids) == 512


def test_build_index_warns_with_the_document_ids_of_cut_chunks(tmp_path, caplog):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for name in ("a", "b"):
        (corpus / f"{name}.md").write_text(
            f'+++\nid = "doc-{name}"\ntype = "runbook"\ntitle = "T {name}"\ndate = "2026-01-01"\nsource = "test"\n+++\n\n'
            f"## Section\n\nbody {name}\n"
        )

    class Cutting:
        name = "custom"
        truncated: list[int] = []

        def embed(self, texts):
            self.truncated = [1]  # the second chunk was cut
            return np.tile(np.eye(DIMENSIONS, dtype=np.float32)[0], (len(texts), 1))

    with caplog.at_level("WARNING"):
        build_index(corpus, tmp_path / "c.db", Cutting())
    assert any("doc-b" in record.getMessage() and "doc-a" not in record.getMessage() for record in caplog.records)
