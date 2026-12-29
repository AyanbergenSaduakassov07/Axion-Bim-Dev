"""Request/response models for the OpenAPI contract consumed by apps/web (P09)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal, get_args

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    computed_field,
    model_validator,
)

from axiom.auth import Role
from axiom.concept import ConceptBriefV1
from axiom.findings import basis_of
from axiom.fix_guidance import Guidance
from axiom.quantities import QuantityDelta, QuantityRow
from axiom.repo.audits import LocatedFinding
from axiom.revision import FindingEvent
from axiom.rules.kz_norms.common import BuildingUse
from axiom.services.gate import DeliveryStage
from axiom.vocab import FieldPath


class QuantitiesOut(BaseModel):
    rows: tuple[QuantityRow, ...]
    delta: tuple[QuantityDelta, ...]


class NameIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


GateDecision = Literal["accepted", "accepted_with_comments", "rejected", "undecided"]


Stage = Literal["concept", "design", "working", "as_built"]  # delivery stages a policy can be set for (D-45)
UploadStage = Annotated[
    DeliveryStage, Field(description="Delivery stage. Choose unknown for strict validation.")
]


class StageIn(BaseModel):
    stage: Stage | None


class GatePolicyIO(BaseModel):
    min_score: float = Field(ge=0, le=100)
    block_severity: Literal["critical", "high", "medium", "low"]
    require_ids: bool


class NormCoverage(BaseModel):
    designation: str
    status: str | None = None
    coverage: str | None = None
    passed: int
    failed: int
    insufficient: int
    clauses: int
    implemented: int
    not_run: int
    references: int
    needs_input: int
    not_covered: int
    draft: bool


class GateOut(BaseModel):
    """Delivery decision for one audit. `reasons` are machine-coded: {code, n | score, minimum}."""

    decision: GateDecision
    reasons: list[dict[str, Any]]
    report_only_keys: list[str]
    policy: GatePolicyIO
    stage: Stage | None = None  # whose policy was applied; None = project default
    schema_blocks: bool = True  # False at concept/design: exporter where-rule findings report only (P20/C2)
    schema_blocks: bool = True  # False at concept/design: schema where-rules are report-only
    coverage: list[NormCoverage] = []  # per register norm: what ran and what is not checked


class ProjectOut(BaseModel):
    id: int
    name: str
    created_at: datetime


class ProjectRoleOut(ProjectOut):
    role: Role  # the caller's role here; "owner" with auth off. The web hides write forms for viewers.
    building_use: BuildingUse | None = None


# СП РК 1.02-111-2017, Приложение З (П and РД); ОВ from СП РК 1.02-114-2018, табл. Е.5;
# КР from СП РК 1.02-113-2018, «Обозначения и сокращения»;
# ЭЛ and СС from СП РК 1.02-119-2019, табл. В, строка 5.
type SectionCode = Literal[
    "ПЗУ",
    "АР",
    "КР",
    "КР1",
    "КР2",
    "КР3",
    "КРР",
    "ИОС1.1",
    "ИОС1.2",
    "ИОС1.3",
    "ИОС2.1",
    "ИОС2.2",
    "ИОС3.1",
    "ИОС3.2",
    "ИОС4.1",
    "ИОС4.2",
    "ИОС4.3",
    "ИОС5.1",
    "ИОС5.2",
    "ИОС5.3",
    "ИОС5.4",
    "ИОС5.5",
    "ИОС5.6",
    "ИОС5.7",
    "ИОС6.1",
    "ИОС6.2",
    "ИОС7.1",
    "ИОС7.2",
    "ИОС7.3",
    "ИОС7.4",
    "ИОС7.5",
    "ИОС7.6",
    "ИОС7.7",
    "Г",
    "ТР",
    "АС",
    "АИ",
    "КЖ",
    "КЖ0",
    "КМ",
    "КМД",
    "КД",
    "ГР",
    "ЭС",
    "ЭЛ",
    "ЭМ",
    "ЭО",
    "ЭН",
    "ЭИС",
    "НВ",
    "ВК",
    "ОВ",
    "ОВиК",
    "ТС",
    "ТМ",
    "РТ",
    "СС",
    "СКС",
    "АИС",
    "АТП",
    "АК",
    "ВН",
    "ОС",
    "СКУД",
    "ГСН",
    "ГСВ",
    "ТХ",
    "ТК",
    "ВС",
    "ХС",
    "ПС",
    "ПУ",
    "АУПС",
    "СОУЭ",
    "АППЗ",
    "ПТ",
    "АЗ",
    "ТИ",
]
SECTION_CODES = get_args(SectionCode.__value__)


class ModelIn(NameIn):
    section: SectionCode | None = None


class ModelSectionIn(BaseModel):
    section: SectionCode | None


class RequiredSectionsIn(BaseModel):
    required_sections: list[SectionCode]


class RequiredSectionsOut(RequiredSectionsIn):
    available_sections: list[SectionCode]


class ModelOut(ProjectOut):
    project_id: int
    concept: bool = False  # generated concept model: never certified (P19/R7, L16)
    section: SectionCode | None


class ConceptBriefIn(BaseModel):
    """One-storey rectangular envelope brief (P19/R7). Ranges mirror axiom.concept.ConceptBriefV1."""

    # strict: no bool/str coercion into dimensions; forbid: an unknown field (storeys) is refused, not ignored
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)
    length_m: float = Field(ge=2.0, le=100.0)
    width_m: float = Field(ge=2.0, le=100.0)
    wall_height_m: float = Field(ge=2.0, le=10.0)
    wall_thickness_m: float = Field(ge=0.05, le=1.0)
    slab_thickness_m: float = Field(ge=0.05, le=1.0)

    @model_validator(mode="after")
    def _generator_rules(self) -> ConceptBriefIn:
        ConceptBriefV1(**self.model_dump()).validate()  # ValueError → 422 (interior, whitespace name)
        return self


class ConceptBriefDraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    prompt: str = Field(min_length=1, max_length=500)
    consent: bool


class ConceptBriefDraftOut(BaseModel):
    brief: ConceptBriefIn
    source: dict[str, Literal["prompt", "default"]]
    errors: dict[str, str]
    unsupported: list[str]
    model: str


class ConceptAccepted(BaseModel):
    model_id: int
    job_id: int


class RevisionOut(BaseModel):
    id: int
    model_id: int
    seq: int
    file_sha256: str
    file_size: int
    schema_name: str
    status: str
    created_at: datetime
    score: float | None = None  # MHI of the latest audit; None until audited
    blocked: bool | None = None
    stage: Stage | None = None
    suitability: str | None = None
    revision_code: str | None = None
    decision: GateDecision | None = None  # acceptance gate of the latest audit (D-36)


class RevisionSummary(BaseModel):
    id: int
    model_id: int
    seq: int
    file_sha256: str
    file_size: int
    status: str
    schema_name: str
    suitability: str | None = None
    revision_code: str | None = None
    metadata: dict[str, Any]
    class_counts: dict[str, int]
    latest_audit_id: int | None
    model_name: str
    project_id: int
    project_name: str


class Accepted(BaseModel):
    job_id: int


class IdsOut(BaseModel):
    ids_hash: str


class JobOut(BaseModel):
    id: int
    kind: str
    status: str  # queued | running | done | error
    progress: float
    result: dict[str, Any] | None
    error_message: str | None
    error_code: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class ElementRow(BaseModel):
    global_id: str
    step_id: int
    ifc_class: str
    name: str | None
    storey_global_id: str | None
    has_geometry: bool


class SpatialNodeOut(BaseModel):
    global_id: str
    ifc_class: str
    name: str | None
    parent_global_id: str | None
    elevation_m: float | None


class TreeElement(BaseModel):
    global_id: str
    step_id: int
    ifc_class: str
    name: str | None
    container_global_id: str | None
    has_geometry: bool


class SpatialTree(BaseModel):
    nodes: list[SpatialNodeOut]
    elements: list[TreeElement]


class ElementPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[ElementRow]


class CompletenessReason(BaseModel):
    rule_id: str
    code: str
    n: int | None = None


class CompletenessOut(BaseModel):
    complete: bool
    required_rule_ids: list[str]
    unresolved_rule_ids: list[str]
    reasons: list[CompletenessReason]
    counts: dict[str, dict[str, int]]


class FindingSource(BaseModel):
    kind: str
    reference: str | None
    edition: str | None
    clause: str | None
    label: str  # "Axiom guidance · <reference>", "IDS <file> · specification <id>", ...


class FindingOut(LocatedFinding):
    fix_guidance: Guidance | None = None
    source: FindingSource | None = None  # None: the audit did not record where the rule comes from

    @computed_field
    @property
    def basis(self) -> Literal["derived", "declared"]:
        return basis_of(self.evidence)


class PackCheckedOut(BaseModel):
    """A standards pack as the audit recorded it, next to the pack file's current state."""

    id: str
    title: str
    version: str  # audit-time
    status: str
    sha256: str  # audit-time
    current_version: str | None  # None: the pack is no longer registered
    outdated: bool  # the pack file differs from what the audit ran


class FindingGroupOut(BaseModel):
    rule_id: str
    severity: str
    status: str
    category: str
    n: int
    message: str  # one sample message of the group
    source: FindingSource | None = None


class FindingRuleGroupOut(BaseModel):
    rule_id: str
    title: str
    severity: str
    n: int
    element_count: int
    blocking: bool
    export_settings: bool
    source: FindingSource | None = None


class AuditSummaryOut(BaseModel):
    counts: dict[str, dict[str, int]]
    rules: list[dict[str, Any]]
    reproducibility: dict[str, Any]
    mhi: dict[str, Any]
    scoring_config: dict[str, Any] | None
    completeness: CompletenessOut | None
    evidence_manifest: dict[str, Any] | None
    evidence_manifest_sha256: str | None
    conformance: dict[str, Any] | None  # IFC-SCHEMA validator record; None for legacy or no file
    ids_version_mismatch: str | None = None  # why no IDS requirement ran
    packs: list[PackCheckedOut] = []  # standards packs this audit evaluated


class AuditOut(BaseModel):
    id: int
    revision_id: int
    ruleset_version: str
    ids_hash: str | None
    status: str
    engine_version: str
    created_at: datetime
    score: float | None
    coverage: float | None
    blocked: bool
    completeness: CompletenessOut | None
    evidence_manifest_sha256: str | None


class ComparisonOut(BaseModel):
    id: int
    base_revision_id: int
    head_revision_id: int
    base_audit_run_id: int | None
    head_audit_run_id: int | None
    identity_unstable: bool
    summary_json: dict[str, Any]
    created_at: datetime


class CompareIn(BaseModel):
    base_revision_id: int
    head_revision_id: int


class IdentityMatchOut(BaseModel):
    id: int
    base_global_id: str
    head_global_id: str
    ifc_class: str
    confidence: float
    reasons: list[str]
    status: Literal["suggested", "confirmed", "rejected"]
    decided_at: datetime | None


class IdentityMatchDecision(BaseModel):
    decision: Literal["confirm", "reject", "clear"]


@dataclass(frozen=True)
class FindingEventOut(FindingEvent):
    ifc_class: str | None = None
    storey_name: str | None = None


class ChangeOut(BaseModel):
    kind: str
    global_id: str
    ifc_class: str
    path: str | None
    old: Any
    new: Any
    element_name: str | None = None
    storey_name: str | None = None


class CopilotStatus(BaseModel):
    available: bool
    egress_enabled: bool
    model: str


class CopilotExchange(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    answer: str = Field(max_length=8000)


class CopilotQuery(BaseModel):
    project_id: int  # the UI session's project; tools never take a project from the model
    question: str = Field(min_length=1, max_length=2000)
    revision_id: int | None = None
    element_global_id: str | None = Field(default=None, pattern=r"^[0-3][0-9A-Za-z_$]{21}$")
    consent: StrictBool = False
    # earlier turns of the same chat, oldest first
    history: list[CopilotExchange] = Field(default=[], max_length=10)

    @model_validator(mode="after")
    def _element_requires_revision(self) -> CopilotQuery:
        if self.element_global_id is not None and self.revision_id is None:
            raise ValueError("element_global_id requires revision_id")
        return self


class VocabEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    labels: dict[str, tuple[str, ...]]
    verified: bool


class VocabTerm(VocabEntry):
    ifc_classes: tuple[str, ...]


class VocabField(VocabEntry):
    path: FieldPath
    applies_to: tuple[str, ...]
    value_type: str
    checks: tuple[str, ...]


class VocabPack(BaseModel):
    ref: str
    title: str
    source_kind: str
    digest: str
    terms: tuple[VocabTerm, ...]
    fields: tuple[VocabField, ...]


class QueryRefusalDetail(BaseModel):
    code: Literal["query_refused"]
    message: str
    unverified: tuple[str, ...]


class QueryRefusal(BaseModel):
    error: QueryRefusalDetail


class CitationOut(BaseModel):
    type: str  # element | finding
    id: str
    label: str | None
    revision_id: int | None


class ToolCallOut(BaseModel):
    name: str
    input: dict[str, Any]


class CopilotAnswer(BaseModel):
    answer: str
    citations: list[CitationOut]
    tool_calls: list[ToolCallOut]
    unverified: list[str]  # ids the model cited without a tool result; already stripped from `answer`
    stop_reason: str


IdentityKey = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40}$")]
IssueState = Literal["open", "in_progress", "disputed", "accepted", "closed"]


class IssueOut(BaseModel):
    identity_key: str
    state: IssueState
    assignee: str | None
    due_date: date | None
    note: str | None
    updated_at: datetime


class IssueUpdate(BaseModel):
    """Fields left out stay as they are; an explicit null clears assignee, due date or note."""

    identity_keys: list[IdentityKey] = Field(min_length=1, max_length=20000)
    state: IssueState | None = None
    assignee: str | None = Field(default=None, max_length=120)
    due_date: date | None = None
    note: str | None = Field(default=None, max_length=2000)
    author: str | None = Field(
        default=None, max_length=120
    )  # as entered; recorded in the history, not checked

    def changes(self) -> dict:
        fields = self.model_dump(include=self.model_fields_set - {"identity_keys", "author"})
        return {k: v for k, v in fields.items() if not (k == "state" and v is None)}


class IssueEvent(BaseModel):
    field: Literal["state", "assignee", "due_date", "note", "comment", "element"]
    old: str | None
    new: str | None
    author: str | None
    at: datetime


class IssuesUpdated(BaseModel):
    updated: int


class TrendPoint(BaseModel):
    revision_id: int
    seq: int
    created_at: datetime
    score: float | None
    coverage: float | None


class ModelHealth(BaseModel):
    model_id: int
    name: str
    trend: list[TrendPoint]
    findings: int
    decision: GateDecision | None  # acceptance gate of the latest audit; leads the portfolio (pilot P4)


class AssigneeLoad(BaseModel):
    assignee: str
    active: int
    overdue: int


class RuleLoad(BaseModel):
    rule_id: str
    active: int


class ExportRuleLoad(BaseModel):
    rule_id: str
    findings: int


class IssueTally(BaseModel):
    states: dict[IssueState, int]
    overdue: int
    unassigned: int
    by_assignee: list[AssigneeLoad]
    by_rule: list[RuleLoad]
    export_settings: list[ExportRuleLoad] = Field(default_factory=list)


class Dashboard(BaseModel):
    project_id: int
    name: str
    models: list[ModelHealth]
    issues: IssueTally


class ModelDelivery(BaseModel):
    model_id: int
    name: str
    revision_id: int | None  # latest revision; null when nothing was delivered yet
    seq: int | None
    decision: GateDecision | None


class CoordinationCheck(BaseModel):
    check: Literal[
        "length_unit",
        "georeferencing",
        "site_coordinates",
        "storey_elevations",
        "base_grid",
        "model_sections",
    ]
    status: Literal["pass", "fail", "warning", "not_evaluated"]
    actual: dict[str, Any]  # model name -> value found (storeys: the levels no other model has)
    # georeferencing only: model name -> offset from the first comparable model by name
    offsets: dict[str, dict[str, float | None] | None] | None = None
    source: str | None = None
    reasons: list[str] | None = None
    missing_sections: list[SectionCode] | None = None
    untagged_models: list[str] | None = None


class Coordination(BaseModel):
    project_id: int
    stage: Stage | None = None  # None = each model's latest delivery, whatever its stage
    decision: GateDecision  # worst decision over the models' latest deliveries
    models: list[ModelDelivery]
    checks: list[CoordinationCheck]


class CertificateIn(BaseModel):
    # Ignored when sign-in is on (the issuer is the authenticated user); a free-text label when it is off.
    issued_by: str | None = Field(default=None, min_length=1, max_length=120)


class CertificateOut(BaseModel):
    id: int
    payload: dict[str, Any]  # decision, reasons, policy, score, file/ruleset/IDS hashes, issued_at, issued_by
    sha256: str  # over canonical JSON of payload
    valid: bool  # payload still matches sha256
    created_at: datetime


class IdsEntry(BaseModel):
    id: int
    name: str
    ids_hash: str
    is_default: bool
    created_at: datetime


class PackOut(BaseModel):
    id: str
    version: str
    jurisdiction: str
    object_types: list[str]
    stages: list[str]
    status: Literal["draft", "verified"]
    draft: bool  # True: not verified against the official text; the UI labels it as a draft
    loin: bool
    sha256: str  # over the pack's IDS files and sources.yaml


class LoinObjectOut(BaseModel):
    specification: str  # IDS specification identifier
    name: str
    object: list[str]  # applicability facets, "entity:IFCWALL|IFCWALLSTANDARDCASE"
    alphanumeric: list[str]  # requirement facets, "property:Pset_WallCommon.LoadBearing"


class LoinOut(BaseModel):
    """ISO 7817-1 level of information need of a standards pack (G-14)."""

    pack: str
    standard: str
    milestones: list[str]
    purpose: dict[str, Any]
    actors: dict[str, Any]
    geometry: dict[str, Any]
    documentation: dict[str, Any]
    objects: list[LoinObjectOut]


class StandardsIn(BaseModel):
    jurisdiction: str | None = Field(default=None, max_length=32)
    object_type: str | None = Field(default=None, max_length=32)
    building_use: BuildingUse | None = None


class StandardsOut(StandardsIn):
    packs: list[PackOut]  # packs the selection resolves to, any stage


class IdsSpecRef(BaseModel):
    key: str  # specification identifier, else its name
    name: str


class IdsSpecChange(IdsSpecRef):
    parts: list[str]  # applicability | requirements | name | ifcVersion | description | instructions


class IdsDiff(BaseModel):
    base: str
    head: str
    added: list[IdsSpecRef]
    removed: list[IdsSpecRef]
    changed: list[IdsSpecChange]
    unchanged: int


class DefaultIn(BaseModel):
    is_default: bool


TeamTimestamp = Annotated[
    datetime, AfterValidator(lambda value: value.replace(tzinfo=UTC) if value.tzinfo is None else value)
]


class CredentialsIn(BaseModel):
    name: str
    password: str = Field(json_schema_extra={"writeOnly": True})


class PasswordChangeIn(BaseModel):
    current: str = Field(json_schema_extra={"writeOnly": True})
    new: str = Field(json_schema_extra={"writeOnly": True})


class AccountUser(BaseModel):
    id: int
    name: str


class SessionOut(BaseModel):
    token: str
    expires_at: TeamTimestamp
    user: AccountUser


class InviteAccepted(SessionOut):
    project_id: int


class MeOut(BaseModel):
    id: int | None
    name: str
    auth: Literal["on", "off"]


class PersonalTokenIn(BaseModel):
    label: str
    days: int | None = Field(default=None, strict=True, ge=1, le=365)


class PersonalTokenCreated(BaseModel):
    id: int
    token: str
    expires_at: TeamTimestamp | None


class PersonalTokenOut(BaseModel):
    id: int
    label: str | None
    kind: Literal["api", "session"]
    created_at: TeamTimestamp
    last_used_at: TeamTimestamp | None
    expires_at: TeamTimestamp | None


class MemberRoleIn(BaseModel):
    role: Role


class ProjectMemberOut(BaseModel):
    user_id: int
    name: str
    role: Role
    created_at: TeamTimestamp


class InviteCreated(BaseModel):
    id: int
    code: str
    expires_at: TeamTimestamp


class InviteOut(BaseModel):
    id: int
    role: Role
    created_at: TeamTimestamp
    expires_at: TeamTimestamp
    created_by: int | None


class InvitePreview(BaseModel):
    project_name: str
    role: Role
    expires_at: TeamTimestamp


class ProjectAuditRow(BaseModel):
    id: int
    at: TeamTimestamp
    user_id: int | None
    method: str
    path: str
    project_id: int | None
    status: int
    action: str | None
    detail: str | None
