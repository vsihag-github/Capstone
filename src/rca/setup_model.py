"""`rca setup-model`: fetch the embedding model once, check its hash, never download at run time (plan step 0, decision D12).

BAAI/bge-small-en-v1.5 (MIT), pinned to one revision. `model.onnx` has a known SHA-256, so a wrong or corrupted file is
deleted and the command fails loudly. The tokenizer's hash is not known in advance: the first run records it in
`MANIFEST.json`, which is committed, so every later run checks it too.
"""

import hashlib
import json
from pathlib import Path

import httpx

REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
BASE_URL = f"https://huggingface.co/BAAI/bge-small-en-v1.5/resolve/{REVISION}/"
MODEL_SHA256 = "828e1496d7fabb79cfa4dcd84fa38625c0d3d21da474a00f08db0f559940cf35"
REMOTE_FILES = {"model.onnx": "onnx/model.onnx", "tokenizer.json": "tokenizer.json"}  # local name -> path in the repo
MODEL_DIR_NAME = "bge-small-en-v1.5"
DEFAULT_MODELS_DIR = Path("models")


class ModelSetupError(RuntimeError):
    """The model files could not be fetched or did not match their expected hash."""


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_manifest(model_dir: Path) -> dict:
    path = model_dir / "MANIFEST.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def verify_model_files(model_dir: Path, expected_model_sha: str = MODEL_SHA256) -> tuple[bool, str]:
    """True when both files exist and match: the model by the known hash, the tokenizer by the committed manifest."""
    manifest = read_manifest(model_dir)
    for name in REMOTE_FILES:
        if not (model_dir / name).exists():
            return False, f"{name} is missing"
    if sha256_of(model_dir / "model.onnx") != expected_model_sha:
        return False, "model.onnx does not match its expected SHA-256"
    recorded = manifest.get("files", {}).get("tokenizer.json", {}).get("sha256")
    if recorded and sha256_of(model_dir / "tokenizer.json") != recorded:
        return False, "tokenizer.json does not match the hash in MANIFEST.json"
    return True, "model files present and verified"


def _download(client: httpx.Client, remote_path: str, target: Path) -> None:
    partial = target.with_suffix(target.suffix + ".part")
    try:
        with client.stream("GET", BASE_URL + remote_path, follow_redirects=True, timeout=120) as response:
            response.raise_for_status()
            with partial.open("wb") as handle:
                for chunk in response.iter_bytes(1 << 20):
                    handle.write(chunk)
        partial.replace(target)
    except httpx.HTTPError as err:
        partial.unlink(missing_ok=True)
        raise ModelSetupError(f"could not download {remote_path}: {err}") from err


def setup_model(
    models_dir: Path = DEFAULT_MODELS_DIR, client: httpx.Client | None = None, expected_model_sha: str = MODEL_SHA256
) -> str:
    """Make sure `models/bge-small-en-v1.5/` holds verified files. Returns a one-line summary."""
    model_dir = models_dir / MODEL_DIR_NAME
    ok, detail = verify_model_files(model_dir, expected_model_sha)
    if ok:
        return f"nothing to do: {detail} ({model_dir})"

    model_dir.mkdir(parents=True, exist_ok=True)
    manifest = read_manifest(model_dir)
    own_client = client is None
    client = client or httpx.Client()
    try:
        for local, remote in REMOTE_FILES.items():
            _download(client, remote, model_dir / local)
    finally:
        if own_client:
            client.close()

    if sha256_of(model_dir / "model.onnx") != expected_model_sha:
        (model_dir / "model.onnx").unlink()
        raise ModelSetupError("model.onnx does not match its expected SHA-256; the file was deleted. Try again.")
    tokenizer_sha = sha256_of(model_dir / "tokenizer.json")
    committed = manifest.get("files", {}).get("tokenizer.json", {}).get("sha256")
    if committed and committed != tokenizer_sha:
        (model_dir / "tokenizer.json").unlink()
        raise ModelSetupError("tokenizer.json does not match the hash in MANIFEST.json; the file was deleted.")

    manifest = {
        "model": "BAAI/bge-small-en-v1.5",
        "revision": REVISION,
        "files": {"model.onnx": {"sha256": expected_model_sha}, "tokenizer.json": {"sha256": tokenizer_sha}},
    }
    (model_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    note = "" if committed else " The tokenizer hash is now recorded in MANIFEST.json: commit it."
    return f"downloaded and verified into {model_dir}.{note}"
