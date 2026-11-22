"""Local, verified BGE-small ONNX embeddings. No network access at inference time.

    encoder = BGEEncoder(Path('models/bge-small-en-v1.5'))
    vectors = encoder.embed(['a passage'])  # shape (1, 384), unit-length float32
    query = encoder.embed(['a question'], query=True)  # adds the BGE retrieval prefix
"""

import hashlib
import threading
from collections.abc import Callable
from pathlib import Path

import httpx
import numpy as np

from rca.core.config import Settings, get_settings
from rca.setup_model import MODEL_DIR_NAME, MODEL_SHA256, REVISION, read_manifest, verify_model_files

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
DIMENSIONS = 384
BATCH_SIZE = 32
MAX_TOKENS = 512  # per text, including the [CLS] and [SEP] markers; the hosted service accepts exactly this many and refuses 513
REMOTE_BATCH_SIZE = 16  # the upGrad embeddings service accepts at most 16 texts per request
REMOTE_RETRY_PAUSES = (2.0, 4.0, 8.0)  # the learner guide: wait and retry 429/503 with growing delays, then stop
TOKENIZER_SHA256 = "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"


class BGEEncoder:
    """Verify pinned files before constructing the tokenizer and CPU ONNX session."""

    name = "local"

    def __init__(self, model_dir: Path = Path("models") / MODEL_DIR_NAME):
        from onnxruntime import InferenceSession
        from tokenizers import Tokenizer

        model_dir = Path(model_dir)
        valid, reason = verify_model_files(model_dir)
        if not valid:
            raise RuntimeError(f"BGE model unavailable: {reason}")
        manifest = read_manifest(model_dir)
        expected = {"model.onnx": MODEL_SHA256, "tokenizer.json": TOKENIZER_SHA256}
        if manifest.get("revision") != REVISION or any(
            manifest.get("files", {}).get(name, {}).get("sha256") != digest for name, digest in expected.items()
        ):
            raise RuntimeError("BGE manifest does not match the pinned model and tokenizer")
        self.tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=MAX_TOKENS)
        self.session = InferenceSession(str(model_dir / "model.onnx"), providers=["CPUExecutionProvider"])
        self.input_names = {item.name for item in self.session.get_inputs()}

    def embed(self, texts: list[str], *, query: bool = False) -> np.ndarray:
        """Encode text in batches of 32; CLS pooling followed by L2 normalisation."""
        if not texts:
            return np.empty((0, DIMENSIONS), dtype=np.float32)
        outputs = []
        for offset in range(0, len(texts), BATCH_SIZE):
            batch = [QUERY_PREFIX + text if query else text for text in texts[offset : offset + BATCH_SIZE]]
            encoded = self.tokenizer.encode_batch(batch)
            width = max(len(item.ids) for item in encoded)
            inputs = {
                "input_ids": np.asarray([item.ids + [0] * (width - len(item.ids)) for item in encoded], dtype=np.int64),
                "attention_mask": np.asarray(
                    [item.attention_mask + [0] * (width - len(item.ids)) for item in encoded], dtype=np.int64
                ),
            }
            if "token_type_ids" in self.input_names:
                inputs["token_type_ids"] = np.asarray(
                    [item.type_ids + [0] * (width - len(item.ids)) for item in encoded], dtype=np.int64
                )
            feeds = {key: value for key, value in inputs.items() if key in self.input_names}
            vectors = np.asarray(self.session.run(None, feeds)[0])
            vectors = vectors[:, 0, :].astype(np.float32)
            if vectors.shape[1] != DIMENSIONS:
                raise ValueError(f"expected {DIMENSIONS} embedding dimensions, got {vectors.shape[1]}")
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            outputs.append(vectors / np.maximum(norms, 1e-12))
        return np.concatenate(outputs)


def _load_guard_tokenizer(path: Path):
    """The pinned BGE tokenizer for the length guard, or None when it is missing or does not match the pinned hash."""
    from tokenizers import Tokenizer

    try:
        if hashlib.sha256(path.read_bytes()).hexdigest() != TOKENIZER_SHA256:
            return None
        return Tokenizer.from_file(str(path))
    except Exception:  # noqa: BLE001 - the guard is optional; a bad file must never block startup
        return None


class RemoteEncoder:
    """The upGrad-hosted `bge-small-en-v1.5` over `POST {base}/embeddings` (OpenAI-compatible, 384 dimensions).

    Same interface as `BGEEncoder`, so either can build or query an index. Differences that matter:
    * at most 16 texts per request (larger inputs are split and the results put back in order);
    * the service does not know about queries, so the BGE retrieval prefix is added here, exactly as the local encoder does;
    * the key is sent only in the Authorization header and never appears in an error message;
    * 429, 5xx and timeouts are retried after 2, 4 and 8 seconds, then the call fails with a fixed, safe reason;
    * a text over 512 tokens (counted with the pinned BGE tokenizer, markers included, after the query prefix) is cut at the same
      token as the local encoder before it is sent, so hosted and local vectors stay equal; `truncated` lists the input positions
      cut by the last `embed` call. If the tokenizer file is not installed (`rca setup-model`) the guard is off and the service's
      HTTP 422 becomes a clear error that names the limit.
    """

    name = "remote"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str = "bge-small-en-v1.5",
        ca_cert: str = "",
        *,
        transport: httpx.BaseTransport | None = None,
        pause: Callable[[float], object] | None = None,
        timeout: float = 30.0,
        tokenizer_path: Path | None = None,
        tokenizer: object | None = None,
    ):
        if not base_url or not api_key:
            raise RuntimeError("remote embeddings are not configured (EMBEDDINGS_BASE_URL and EMBEDDINGS_API_KEY)")
        if ca_cert and not Path(ca_cert).is_file():
            raise RuntimeError("EMBEDDINGS_CA_CERT does not point to a file")
        self.url = base_url.rstrip("/") + "/embeddings"
        self.model = model
        self._client = httpx.Client(
            transport=transport,
            timeout=timeout,
            verify=ca_cert or True,
            headers={"Authorization": f"Bearer {api_key}"},
        )
        self._pause = pause or threading.Event().wait
        self.requests = 0  # how many HTTP requests were sent (the shared service has a quota)
        self.truncated: list[int] = []  # positions in the last `embed` input that were cut to 512 tokens
        self._tokenizer = tokenizer or _load_guard_tokenizer(tokenizer_path or Path("models") / MODEL_DIR_NAME / "tokenizer.json")

    @classmethod
    def from_settings(cls, settings: Settings | None = None, **kwargs) -> "RemoteEncoder":
        settings = settings or get_settings()
        return cls(
            settings.embeddings_base_url,
            settings.embeddings_api_key,
            settings.embeddings_model,
            settings.embeddings_ca_cert,
            **kwargs,
        )

    def _post(self, batch: list[str], first: int = 0) -> list[list[float]]:
        for attempt in range(len(REMOTE_RETRY_PAUSES) + 1):
            self.requests += 1
            try:
                response = self._client.post(self.url, json={"model": self.model, "input": batch})
            except httpx.TimeoutException:
                reason = "timeout"
            except httpx.TransportError:
                reason = "unreachable"
            else:
                code = response.status_code
                if code == 200:
                    return self._parse(response, len(batch))
                if code in (401, 403):
                    raise RuntimeError("embeddings key rejected")
                if code == 400:
                    raise RuntimeError("embeddings request rejected (check the batch size and the 512-token chunk limit)")
                if code == 422:
                    raise RuntimeError(
                        f"embeddings request refused (HTTP 422): each text must be within {MAX_TOKENS} tokens; "
                        f"check input texts {first} to {first + len(batch) - 1}"
                    )
                if code != 429 and code < 500:
                    raise RuntimeError(f"embeddings request failed (HTTP {code})")
                reason = "busy" if code == 429 else "unavailable"
            if attempt == len(REMOTE_RETRY_PAUSES):
                raise RuntimeError(f"embeddings service {reason} after {attempt + 1} attempts")
            self._pause(REMOTE_RETRY_PAUSES[attempt])
        raise AssertionError("unreachable")

    def _fit(self, text: str) -> str:
        """The text cut at the token the local encoder would cut at (512 tokens with markers); the same object if it fits."""
        if self._tokenizer is None:
            return text
        encoding = self._tokenizer.encode(text)
        if len(encoding.ids) <= MAX_TOKENS:
            return text
        for keep in range(MAX_TOKENS - 2, 0, -1):  # content tokens kept; re-check because a cut word can split differently
            cut = text[: encoding.offsets[keep][1]]
            if len(self._tokenizer.encode(cut).ids) <= MAX_TOKENS:
                return cut
        raise RuntimeError("could not shorten a text to the embeddings token limit")

    @staticmethod
    def _parse(response: httpx.Response, expected: int) -> list[list[float]]:
        try:
            items = sorted(response.json()["data"], key=lambda item: item["index"])
            vectors = [item["embedding"] for item in items]
        except (ValueError, KeyError, TypeError):
            raise RuntimeError("embeddings reply was not in the expected format") from None
        if len(vectors) != expected or any(len(vector) != DIMENSIONS for vector in vectors):
            raise RuntimeError(f"embeddings reply must hold {expected} vectors of {DIMENSIONS} numbers")
        return vectors

    def embed(self, texts: list[str], *, query: bool = False) -> np.ndarray:
        """Encode in batches of 16; unit-length float32, shape (len(texts), 384)."""
        if not texts:
            return np.empty((0, DIMENSIONS), dtype=np.float32)
        outputs: list[list[float]] = []
        self.truncated = []
        for offset in range(0, len(texts), REMOTE_BATCH_SIZE):
            batch = []
            for position, text in enumerate(texts[offset : offset + REMOTE_BATCH_SIZE], start=offset):
                text = QUERY_PREFIX + text if query else text
                cut = self._fit(text)
                if cut is not text:
                    self.truncated.append(position)
                batch.append(cut)
            outputs.extend(self._post(batch, offset))
        vectors = np.asarray(outputs, dtype=np.float32)
        if not np.isfinite(vectors).all():
            raise RuntimeError("embeddings reply held a value that is not a number")
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.maximum(norms, 1e-12)  # unit length whatever the service returns, like the local encoder


def default_encoder(settings: Settings | None = None) -> "BGEEncoder | RemoteEncoder":
    """The encoder the settings choose. `auto` (default) uses the hosted upGrad service when it is configured, else the pinned
    local model; `remote` requires the service (an error if it is not configured); `local` never touches the network."""
    settings = settings or get_settings()
    if settings.embedder == "remote" or (settings.embedder == "auto" and settings.embeddings_configured):
        return RemoteEncoder.from_settings(settings)
    return BGEEncoder()
