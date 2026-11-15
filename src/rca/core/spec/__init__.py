"""The shop specification (plan step 1): the one place where each fact about the world is written.

`load_spec()` reads every file in `spec/` into read-only typed models. It checks structure and types only; whether the numbers
make sense together (sums, ranges, cross-references) is `rca spec-check`'s job (`rca.core.spec.checks`), so one run can list every
problem instead of stopping at the first. After step 1, no other code may hold a probability, a threshold or a catalog size.
"""

import os
import tomllib
from functools import cache
from pathlib import Path

from pydantic import ValidationError

from rca.core.spec.base import Frozen
from rca.core.spec.causes import ActionsSpec, CausesSpec, ToolsSpec
from rca.core.spec.documents import ArtifactsSpec, DocumentsSpec
from rca.core.spec.incidents import ChangesSpec, ChecklistSpec, GeneratorSpec
from rca.core.spec.ranker import RankerSpec
from rca.core.spec.shop import ShopSpec
from rca.core.spec.thresholds import Thresholds

REPO_ROOT = Path(__file__).resolve().parents[4]

# attribute on Spec -> (file under spec/, model)
FILES: dict[str, tuple[str, type[Frozen]]] = {
    "shop": ("shop.toml", ShopSpec),
    "ranker": ("ranker.toml", RankerSpec),
    "causes": ("causes.toml", CausesSpec),
    "tools": ("tools.toml", ToolsSpec),
    "actions": ("actions.toml", ActionsSpec),
    "thresholds": ("thresholds.toml", Thresholds),
    "changes": ("changes.toml", ChangesSpec),
    "checklist": ("incidents/checklist.toml", ChecklistSpec),
    "generator": ("incidents/generator.toml", GeneratorSpec),
    "documents": ("documents.toml", DocumentsSpec),
    "artifacts": ("artifacts.toml", ArtifactsSpec),
}


class SpecError(ValueError):
    """A specification file is missing, is not valid TOML, or does not match its model. The message names the file."""


class Spec(Frozen):
    shop: ShopSpec
    ranker: RankerSpec
    causes: CausesSpec
    tools: ToolsSpec
    actions: ActionsSpec
    thresholds: Thresholds
    changes: ChangesSpec
    checklist: ChecklistSpec
    generator: GeneratorSpec
    documents: DocumentsSpec
    artifacts: ArtifactsSpec


def default_spec_dir() -> Path:
    return Path(os.environ.get("RCA_SPEC_DIR", "").strip() or REPO_ROOT / "spec")


def load_file(spec_dir: Path, name: str):
    """One spec file into its model; raises SpecError naming the file."""
    filename, model = FILES[name]
    path = spec_dir / filename
    try:
        return model.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        raise SpecError(f"{filename}: the file is missing (looked in {spec_dir})") from None
    except tomllib.TOMLDecodeError as err:
        raise SpecError(f"{filename}: not valid TOML: {err}") from None
    except ValidationError as err:
        problems = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in err.errors()[:5])
        raise SpecError(f"{filename}: {problems}") from None


def load_spec(spec_dir: Path | str | None = None) -> Spec:
    """Every spec file, loaded and typed. Raises SpecError at the first file that cannot be read."""
    directory = Path(spec_dir) if spec_dir else default_spec_dir()
    return Spec(**{name: load_file(directory, name) for name in FILES})


@cache
def get_spec() -> Spec:
    """The shared, cached spec for the default folder. Code that reads numbers uses this."""
    return load_spec()
