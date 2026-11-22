"""Held-out guards (EVAL_PLAN section 3): the held-out split runs once, and only when the frozen inputs are the frozen inputs.

A held-out run is refused unless (1) the manifest verifies against the files and its root hash equals the one in the annotated tag
``eval-frozen-v1``, (2) the config hash equals the one in the tag ``dev-final-v1``, (3) no run lock exists for this system, and
(4) a human confirmation is given and written to the run log. The lock is created at the start. A second run needs ``--rerun``,
writes ``heldout-run-2`` and the report shows both.
"""

import hashlib
import json
import os
import re
import subprocess
from collections.abc import Callable
from pathlib import Path

from rca.core.clock import Clock, RealClock
from rca.harness.schema import MANIFEST_FILE, root_hash, sha256_file

FREEZE_TAG, CONFIG_TAG = "eval-frozen-v1", "dev-final-v1"
HASH = re.compile(r"(root_hash|config_hash)\s*[:=]\s*([0-9a-f]{64})")
TagReader = Callable[[str], str | None]


class HeldOutRefused(Exception):
    """The held-out split may not run now; the message says which rule stopped it."""


def git_tag_reader(repo: Path | None = None) -> TagReader:
    """Read the message of an annotated tag with git; None when the tag does not exist."""

    def read(tag: str) -> str | None:
        done = subprocess.run(
            ["git", "for-each-ref", f"refs/tags/{tag}", "--format=%(contents)"],
            capture_output=True, text=True, cwd=repo, check=False,
        )
        return done.stdout.strip() or None if done.returncode == 0 else None

    return read


def tag_value(message: str | None, key: str) -> str | None:
    for found_key, value in HASH.findall(message or ""):
        if found_key == key:
            return value
    return None


def config_hash(path: Path) -> str:
    """SHA-256 of the canonical JSON of the frozen configuration (prompts, thresholds, model parameters, judge prompt)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def verify_manifest(eval_dir: Path) -> str:
    """Recompute every file hash and the root; return the root hash or raise HeldOutRefused."""
    path = Path(eval_dir) / MANIFEST_FILE
    if not path.is_file():
        raise HeldOutRefused(f"no {MANIFEST_FILE} in {eval_dir}: the gold set is not frozen")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    files = manifest.get("files", {})
    for name, digest in files.items():
        target = Path(eval_dir) / name
        if not target.is_file() or sha256_file(target) != digest:
            raise HeldOutRefused(f"{name} does not match the manifest: the frozen set was changed")
    if root_hash(files) != manifest.get("root_hash"):
        raise HeldOutRefused("the manifest root hash does not match its own file list")
    return manifest["root_hash"]


def lock_path(run_root: Path, system: str, index: int = 1) -> Path:
    return Path(run_root) / "heldout" / system / (f"heldout-run{'' if index == 1 else f'-{index}'}.lock")


def result_dir(run_root: Path, system: str, index: int) -> Path:
    return Path(run_root) / "heldout" / system / f"heldout-run-{index}"


def acquire_heldout(
    eval_dir: Path,
    run_root: Path,
    system: str,
    *,
    config_file: Path | None,
    confirmed_by: str | None,
    rerun: bool = False,
    tag_reader: TagReader | None = None,
    clock: Clock | None = None,
) -> int:
    """Check every rule and create the lock. Returns the run number (1, or 2 and up with ``rerun``)."""
    read = tag_reader or git_tag_reader()
    clock = clock or RealClock()
    if not confirmed_by or not confirmed_by.strip():
        raise HeldOutRefused("a held-out run needs a named human confirmation (--confirmed-by NAME)")
    frozen = tag_value(read(FREEZE_TAG), "root_hash")
    if frozen is None:
        raise HeldOutRefused(f"the tag {FREEZE_TAG} does not exist or carries no root_hash")
    if verify_manifest(eval_dir) != frozen:
        raise HeldOutRefused(f"the manifest hash is not the one in the tag {FREEZE_TAG}")
    wanted = tag_value(read(CONFIG_TAG), "config_hash")
    if wanted is None:
        raise HeldOutRefused(f"the tag {CONFIG_TAG} does not exist or carries no config_hash")
    if config_file is None or not Path(config_file).is_file():
        raise HeldOutRefused("a held-out run needs --config, the frozen configuration file")
    if config_hash(config_file) != wanted:
        raise HeldOutRefused(f"the configuration hash is not the one in the tag {CONFIG_TAG}")
    first = lock_path(run_root, system)
    if first.exists() and not rerun:
        raise HeldOutRefused(f"{first} exists: the held-out run for {system} already happened (a second run needs --rerun)")
    if rerun and not first.exists():
        raise HeldOutRefused("--rerun is only for a second run; no first run exists for this system")
    index = 1
    while lock_path(run_root, system, index).exists():
        index += 1
    entry = {"system": system, "run": index, "confirmed_by": confirmed_by.strip(), "root_hash": frozen,
             "config_hash": wanted, "started": clock.now().isoformat()}
    target = lock_path(run_root, system, index)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY)  # atomic: two starters cannot both win
    except FileExistsError:
        raise HeldOutRefused(f"{target} was created by another run") from None
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")
    with (target.parent / "run.log").open("a", encoding="utf-8") as log:
        log.write(json.dumps({"event": "heldout_start", **entry}, sort_keys=True) + "\n")
    return index
