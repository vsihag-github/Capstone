#!/usr/bin/env python3
"""Live check of the two upGrad endpoints with this line's own settings (never prints a key).

    uv run --env-file .env python tools/check_endpoints.py

Chat: one tiny completion (a few tokens). Embeddings: two texts through the hosted encoder; when the local ONNX model is installed
(`rca setup-model`), the vectors are compared with the local ones (cosine close to 1 means the two encoders agree).
Exit code 0 only when both answer.
"""

import sys

import httpx
import numpy as np

from rca.core.config import get_settings
from rca.rag.embed import BGEEncoder, RemoteEncoder


def chat(settings) -> bool:
    missing = settings.missing_llm_variables()
    if missing:
        print(f"chat: not configured, missing {', '.join(missing)}")
        return False
    try:
        response = httpx.post(
            f"{settings.llm_base_url}/chat/completions", timeout=60, verify=settings.llm_ca_cert or True,
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            json={"model": settings.llm_model, "messages": [{"role": "user", "content": "Reply with the single word: ok"}],
                  "max_tokens": 16, "temperature": 0},
        )
    except httpx.HTTPError as error:
        print(f"chat: FAIL ({type(error).__name__})")
        return False
    if response.status_code != 200:
        print(f"chat: FAIL (HTTP {response.status_code}: {response.text[:200]})")
        return False
    body = response.json()
    usage = body.get("usage", {})
    print(f"chat: PASS model={body.get('model')} finish={body['choices'][0].get('finish_reason')} "
          f"prompt_tokens={usage.get('prompt_tokens')} completion_tokens={usage.get('completion_tokens')}")
    return True


def embeddings(settings) -> bool:
    missing = settings.missing_embeddings_variables()
    if missing:
        print(f"embeddings: not configured, missing {', '.join(missing)}")
        return False
    texts = ["the add-to-cart rate fell after a ranker configuration change", "payment failures rose on mobile"]
    try:
        remote = RemoteEncoder.from_settings(settings)
        vectors = remote.embed(texts)
    except (RuntimeError, httpx.HTTPError) as error:
        print(f"embeddings: FAIL ({type(error).__name__}: {str(error)[:200]})")
        return False
    print(f"embeddings: PASS shape={vectors.shape} requests={remote.requests}")
    try:
        local = BGEEncoder().embed(texts)
        cosine = [float(np.dot(a, b)) for a, b in zip(vectors, local, strict=True)]
        print(f"embeddings: hosted vs local cosine {[round(c, 4) for c in cosine]}")
    except (RuntimeError, ImportError):
        print("embeddings: local model not installed, no comparison (run `uv run rca setup-model` to compare)")
    return True


def main() -> int:
    settings = get_settings()
    results = [chat(settings), embeddings(settings)]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
