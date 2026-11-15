"""spec/documents.toml and artifacts.toml: the 23 reference documents, the corpus settings, the text artifacts (plan step 1)."""

from rca.core.spec.base import Frozen


class CorpusMix(Frozen):
    single_cause_per_cause: int
    multi_cause: int
    inconclusive: int
    transient_dip: int
    false_lead: int


class Corpus(Frozen):
    date_start: str
    date_end: str
    scoring_not_before: str
    scripted_records: int
    hand_written_records: int
    magnitude_min: float
    magnitude_max: float
    traffic_mix_magnitude_max: float
    mix: CorpusMix
    change_ids: dict[str, list[int]]


class Retrieval(Frozen):
    weak_hit_at_5: float


class Counts(Frozen):
    runbooks: int
    architecture: int
    configuration: int


class Document(Frozen):
    id: str
    kind: str
    title: str
    cause: str | None = None


class DocumentsSpec(Frozen):
    corpus: Corpus
    retrieval: Retrieval
    counts: Counts
    document: list[Document]


# ---- text artifacts -----------------------------------------------------------------------------------------------------------
class ArtifactRates(Frozen):
    routine_tickets_per_day: int
    release_notes_per_day: int
    relevant_per_fault_min: int
    relevant_per_fault_max: int
    decoys_per_fault_min: int
    decoys_per_fault_max: int
    no_text_trail_share: float
    misleading_share: float


class ArtifactKinds(Frozen):
    all: list[str]


class Leakage(Frozen):
    forbidden_words: list[str]
    forbidden_patterns: list[str]
    exempt_roles: list[str]


class ArtifactGroup(Frozen):
    role: str
    cause: str | None = None
    fault: str | None = None


class CauseRule(Frozen):
    relevant: list[str]
    misleading: list[str]


class DecoyRules(Frozen):
    groups: list[str]


class Template(Frozen):
    id: str
    group: str
    kind: str
    voice: str
    text: str


class Templates(Frozen):
    items: list[Template]


class ArtifactsSpec(Frozen):
    rates: ArtifactRates
    kinds: ArtifactKinds
    sources: dict[str, str]
    leakage: Leakage
    timing: dict[str, list[int]]
    group: dict[str, ArtifactGroup]
    cause_rules: dict[str, CauseRule]
    decoy_rules: DecoyRules
    templates: Templates

    def templates_in(self, group: str) -> list[Template]:
        return [template for template in self.templates.items if template.group == group]
