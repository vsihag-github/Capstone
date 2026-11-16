"""Local, verified BGE-small ONNX embeddings. No network access at inference time.

    encoder = BGEEncoder(Path('models/bge-small-en-v1.5'))
    vectors = encoder.embed(['a passage'])  # shape (1, 384), unit-length float32
    query = encoder.embed(['a question'], query=True)  # adds the BGE retrieval prefix
"""

from pathlib import Path

import numpy as np

from rca.setup_model import MODEL_DIR_NAME, MODEL_SHA256, REVISION, read_manifest, verify_model_files

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
DIMENSIONS = 384
BATCH_SIZE = 32
TOKENIZER_SHA256 = "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"


class BGEEncoder:
    """Verify pinned files before constructing the tokenizer and CPU ONNX session."""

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
        self.tokenizer.enable_truncation(max_length=512)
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
