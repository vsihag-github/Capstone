"""Count prompt tokens for the hosted Qwen3-8B: exactly when its tokenizer is installed, pessimistically when it is not.

    count_tokens(text)            # the number of tokens in the text
    request_tokens(system, user)  # what the chat service will report as `prompt_tokens` for that request

The old character-based estimate (`rca.rag.index.estimate_tokens`, 3.2 characters per token) undercounts text full of numbers
and symbols by almost half: on 22 Nov 2026 a JSON tool-result digest was 6,373 real tokens against an estimate of 3,352. With the
pinned tokenizer (`rca setup-model`) the count equals the server's `prompt_tokens` on every sample tried. Without it the fallback
below is used; it was checked to be at or above the real count on JSON, prose and mixed prompts, and is meant to over-count.
"""

import math
import re
from functools import lru_cache
from pathlib import Path

from rca.setup_model import DEFAULT_MODELS_DIR, QWEN_DIR_NAME, QWEN_TOKENIZER_SHA256, sha256_of

# Tokens the chat template adds to one system + user request with thinking off (the role markers and the empty think block).
# Measured against the service: its prompt_tokens minus the tokenizer's count of the same two texts.
CHAT_OVERHEAD = 17
_RUN = re.compile(r"[A-Za-z0-9]+")


@lru_cache(maxsize=4)
def _tokenizer(path: str):
    """The pinned Qwen3 tokenizer, or None when the file is missing or is not the pinned one."""
    from tokenizers import Tokenizer

    try:
        file = Path(path)
        if sha256_of(file) != QWEN_TOKENIZER_SHA256:
            return None
        return Tokenizer.from_file(str(file))
    except Exception:  # noqa: BLE001 - counting must never block startup; the fallback is safe
        return None


def tokenizer_path(models_dir: Path = DEFAULT_MODELS_DIR) -> Path:
    return models_dir / QWEN_DIR_NAME / "tokenizer.json"


def exact_available(models_dir: Path = DEFAULT_MODELS_DIR) -> bool:
    return _tokenizer(str(tokenizer_path(models_dir))) is not None


def fallback_count(text: str) -> int:
    """A deliberate over-count for when the tokenizer is not installed. Digits and symbols are one token each, non-ASCII
    characters one per UTF-8 byte; letters run about 3.2 per token, and a long unbroken letter run (an id, not a word) 2."""
    total = 0
    for run in _RUN.findall(text):
        if any(char.isdigit() for char in run):
            total += len(run)
        else:
            total += math.ceil(len(run) / (3.2 if len(run) <= 15 else 2.0))
    total += sum(1 for char in text if ord(char) < 128 and not char.isalnum() and char != " ")
    total += sum(len(char.encode()) for char in text if ord(char) > 127)
    return total


def count_tokens(text: str, models_dir: Path = DEFAULT_MODELS_DIR) -> int:
    tokenizer = _tokenizer(str(tokenizer_path(models_dir)))
    return len(tokenizer.encode(text).ids) if tokenizer else fallback_count(text)


def request_tokens(system: str, user: str, models_dir: Path = DEFAULT_MODELS_DIR) -> int:
    return count_tokens(system, models_dir) + count_tokens(user, models_dir) + CHAT_OVERHEAD
