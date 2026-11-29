"""Held-out guards (EVAL_PLAN section 3): the held-out split runs once, and only when the frozen inputs are the frozen inputs.

A held-out run is refused unless (1) the manifest verifies against the files and its root hash equals the one in the annotated
tag ``eval-frozen-v1``, (2) the config hash equals the one in the system's config tag and the scoring policy file
(`spec/scoring_policy.toml`) has the sha256 the config records, (3) no run lock exists for this system, and
(4) a human confirmation is given and written to the run log. The config tag is ``dev-final-v1`` for the agents; the baselines
``rules`` and ``prompt`` have their own (``rules-frozen-v1``, ``prompt-frozen-v1``) so they can be recorded after the freeze,
before any agent code exists. The lock is created at the start. A second run needs ``--rerun``, writes ``heldout-run-2`` and the
report shows both.
"""

import hashlib
import json
import os
import re
import subprocess
from collections.abc import Callable
from pathlib import Path

from rca.core.clock import Clock, RealClock
from rca.harness.schema import MANIFEST_FILE

FREEZE_TAG, CONFIG_TAG = "eval-frozen-v1", "dev-final-v1"
FRESH_TAG = "eval-b-frozen-v1"  # the second held-out set (rca.harness.fresh, eval_b/)
FREEZE_TAGS = (FREEZE_TAG, FRESH_TAG)
BASELINE_SYSTEMS = ("rules", "prompt", "submitted")  # "submitted": own tag submitted-frozen-v1 (added 28 Nov 2026)
V2_SYSTEMS = {"agent-v2": "dev-final-v2"}  # changed after the first held-out run: may run on the fresh set only
SPENT = {FREEZE_TAG: frozenset(V2_SYSTEMS) | {"submitted"}}  # held-out sets that a system may not be scored on


def config_tag(system: str) -> str:
    """The tag with the frozen configuration hash for a system: its own for a baseline, `dev-final-v2` for the v2 agent, else
    `dev-final-v1`."""
    if system in V2_SYSTEMS:
        return V2_SYSTEMS[system]
    return f"{system}-frozen-v1" if system in BASELINE_SYSTEMS else CONFIG_TAG


def freeze_tag(eval_dir: Path) -> str:
    """The freeze tag a held-out set names in its manifest (`eval-frozen-v1` when it names none, or names an unknown one)."""
    try:
        named = json.loads((Path(eval_dir) / MANIFEST_FILE).read_text(encoding="utf-8")).get("tag")
    except (OSError, ValueError):
        return FREEZE_TAG
    return named if named in FREEZE_TAGS else FREEZE_TAG

# "root_hash: <hex>" (our own tags) and "Root hash <hex>" (the text S1's freeze writes into the tag message)
HASH = re.compile(r"\b(root[_ ]hash|config[_ ]hash)(?:\s*[:=]\s*|\s+)([0-9a-f]{64})\b", re.IGNORECASE)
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
        if found_key.lower().replace(" ", "_") == key:
            return value
    return None


def config_hash(path: Path) -> str:
    """SHA-256 of the canonical JSON of the frozen configuration (prompts, thresholds, model parameters, judge prompt)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def verify_manifest(eval_dir: Path) -> str:
    """Recompute every file hash and the root with S1's `freeze.verify` (the one convention); return the root or refuse."""
    from rca.harness import freeze

    if not (Path(eval_dir) / MANIFEST_FILE).is_file():
        raise HeldOutRefused(f"no {MANIFEST_FILE} in {eval_dir}: the gold set is not frozen")
    try:
        return freeze.verify(Path(eval_dir))
    except (freeze.FreezeError, KeyError, ValueError) as error:
        raise HeldOutRefused(f"the frozen set was changed or its manifest is invalid: {error}") from None


def check_policy(config_file: Path, policy_file: Path | None = None) -> str:
    """Rule (2b): the scoring policy on disk is the one whose sha256 the frozen config records (`rca.harness.policy`)."""
    from rca.harness import policy

    try:
        return policy.check_against_config(json.loads(Path(config_file).read_text(encoding="utf-8")), policy_file)
    except policy.PolicyRefused as refusal:
        raise HeldOutRefused(str(refusal)) from None


def check_code(config_file: Path, repo: Path | None = None) -> None:
    """A frozen config naming a source tree (`src_tree`) pins the code: refuse a changed or uncommitted src/, spec/, corpus/.

    Configs without the key (the other systems) are not checked; the held-out lock is the only other guard for them."""
    config = json.loads(Path(config_file).read_text(encoding="utf-8"))
    if "src_tree" not in config:
        return
    repo = repo or Path(__file__).resolve().parents[3]

    def run(*args: str) -> str:
        done = subprocess.run(["git", *args], capture_output=True, text=True, cwd=repo, check=False)
        return done.stdout.strip() if done.returncode == 0 else "<git failed>"

    if run("rev-parse", "HEAD:src") != config["src_tree"]:
        raise HeldOutRefused("src/ is not the tree the configuration was frozen with (git rev-parse HEAD:src)")
    if run("status", "--porcelain", "--", "src", "spec", "corpus"):
        raise HeldOutRefused("src/, spec/ or corpus/ has uncommitted changes: a held-out run needs the frozen code")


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
    policy_file: Path | None = None,
) -> int:
    """Check every rule and create the lock. Returns the run number (1, or 2 and up with ``rerun``)."""
    read = tag_reader or git_tag_reader()
    clock = clock or RealClock()
    if not confirmed_by or not confirmed_by.strip():
        raise HeldOutRefused("a held-out run needs a named human confirmation (--confirmed-by NAME)")
    set_tag = freeze_tag(eval_dir)
    if system in SPENT.get(set_tag, ()):
        raise HeldOutRefused(f"{system} was changed after the {set_tag} run: score it on the fresh set ({FRESH_TAG}) only")
    frozen = tag_value(read(set_tag), "root_hash")
    if frozen is None:
        raise HeldOutRefused(f"the tag {set_tag} does not exist or carries no root_hash")
    if verify_manifest(eval_dir) != frozen:
        raise HeldOutRefused(f"the manifest hash is not the one in the tag {set_tag}")
    config_tag_name = config_tag(system)
    wanted = tag_value(read(config_tag_name), "config_hash")
    if wanted is None:
        raise HeldOutRefused(f"the tag {config_tag_name} does not exist or carries no config_hash")
    if config_file is None or not Path(config_file).is_file():
        raise HeldOutRefused("a held-out run needs --config, the frozen configuration file")
    if config_hash(config_file) != wanted:
        raise HeldOutRefused(f"the configuration hash is not the one in the tag {config_tag_name}")
    check_policy(config_file, policy_file)
    check_code(config_file)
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
