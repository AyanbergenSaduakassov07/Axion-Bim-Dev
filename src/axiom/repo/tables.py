"""SQLAlchemy Core schema (PLAN §3 core entities). Alembic migrations are generated from this metadata."""

from __future__ import annotations

from sqlalchemy import (
    CHAR,
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    true,
)

metadata = MetaData(
    naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_name)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)


def _id() -> Column:
    return Column("id", Integer, primary_key=True)


def _fk(name: str, target: str) -> Column:
    return Column(name, Integer, ForeignKey(f"{target}.id", ondelete="CASCADE"), nullable=False, index=True)


def _created() -> Column:
    return Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False)


projects = Table(
    "projects",
    metadata,
    _id(),
    Column("name", String, nullable=False, unique=True),
    # acceptance gate policy (D-36)
    Column("gate_min_score", Float, nullable=False, server_default="80"),
    Column("gate_block_severity", String, nullable=False, server_default="critical"),
    Column("gate_require_ids", Boolean, nullable=False, server_default=true()),
    # standards pack selection (P23/T6); stage comes from the revision, so it is not stored here
    Column("jurisdiction", String, nullable=True),
    Column("object_type", String, nullable=True),
    Column("building_use", String, nullable=True),
    Column("required_sections", JSON, nullable=False, server_default="[]"),
    _created(),
)

models = Table(
    "models",
    metadata,
    _id(),
    _fk("project_id", "projects"),
    Column("name", String, nullable=False),
    Column("section", Text, nullable=True),
    # SQL NULL unless the model is a generated concept (P19/R7, L16)
    Column("concept_manifest_json", JSON(none_as_null=True)),
    _created(),
    UniqueConstraint("project_id", "name"),
)

revisions = Table(
    "revisions",
    metadata,
    _id(),
    _fk("model_id", "models"),
    Column("seq", Integer, nullable=False),  # 1-based order within the model
    Column("file_sha256", String(64), nullable=False),
    Column("file_size", Integer, nullable=False),
    Column("schema_name", String, nullable=False),
    Column("length_scale", Float, nullable=False),
    Column("status", String, nullable=False),
    Column("metadata_json", JSON, nullable=False),  # full RevisionMeta
    Column("stage", String, nullable=True),  # delivery stage picked by the reviewer (D-45); None = not set
    Column("suitability", Text, nullable=True),
    Column("revision_code", Text, nullable=True),
    _created(),
    UniqueConstraint("model_id", "file_sha256", name="uq_revisions_model_id_file_sha256"),
    UniqueConstraint("model_id", "seq", name="uq_revisions_model_id_seq"),
)

spatial_nodes = Table(
    "spatial_nodes",
    metadata,
    _id(),
    _fk("revision_id", "revisions"),
    Column("global_id", String(22), nullable=False),
    Column("ifc_class", String, nullable=False),
    Column("name", String),
    Column("parent_global_id", String(22)),
    Column("elevation_m", Float),
)

elements = Table(
    "elements",
    metadata,
    _id(),
    _fk("revision_id", "revisions"),
    Column("global_id", String(22), nullable=False),
    Column("step_id", Integer, nullable=False),
    Column("ifc_class", String, nullable=False),
    Column("name", String),
    Column("description", Text),
    Column("object_type", String),
    Column("predefined_type", String),
    Column("container_global_id", String(22)),
    Column("storey_global_id", String(22)),
    Column("parent_global_id", String(22)),
    Column("has_geometry", Boolean, nullable=False),
    Column("representation_types", String, nullable=False),  # comma-joined, e.g. "SweptSolid,Axis"
    Column("representation_identifiers", String),  # comma-joined; NULL: legacy unknown; "": none
    Column("origin_x", Float),  # world placement origin, metres (NULL: no placement / pre-0005)
    Column("origin_y", Float),
    Column("origin_z", Float),
    Column("tag", String),  # authoring-tool id (Revit ElementId), NULL before 0012
    Index("ix_elements_revision_global", "revision_id", "global_id"),
)

property_values = Table(
    "property_values",
    metadata,
    _id(),
    _fk("element_id", "elements"),
    Column("pset", String, nullable=False),
    Column("name", String, nullable=False),
    Column("value_type", String(8), nullable=False),  # str | int | float | bool | null
    Column("value_text", Text),
    Column("value_num", Float),
    Column("unit", String),
)

quantities = Table(
    "quantities",
    metadata,
    _id(),
    _fk("element_id", "elements"),
    Column("qto", String, nullable=False),
    Column("name", String, nullable=False),
    Column("value", Float, nullable=False),
    Column("unit", String),
    Column("si_value", Float, nullable=False),
    Column("method", String(16), nullable=False),
)

material_assocs = Table(
    "material_assocs",
    metadata,
    _id(),
    _fk("element_id", "elements"),
    Column("name", String, nullable=False),
    Column("kind", String, nullable=False),
)

classifications = Table(
    "classifications",
    metadata,
    _id(),
    _fk("element_id", "elements"),
    Column("system", String),
    Column("identification", String),
    Column("name", String),
)

audit_runs = Table(
    "audit_runs",
    metadata,
    _id(),
    _fk("revision_id", "revisions"),
    Column("ruleset_version", String(16), nullable=False),
    Column("ids_hash", String(64)),
    Column("engine_version", String, nullable=False),
    Column("status", String, nullable=False),
    Column("summary_json", JSON, nullable=False),  # per-rule status counts + rule metadata (MHI coverage)
    Column("scoring_config_json", JSON),
    _created(),
)

findings = Table(
    "findings",
    metadata,
    _id(),
    _fk("audit_run_id", "audit_runs"),
    Column("identity_key", String(40), nullable=False, index=True),
    Column("rule_id", String, nullable=False),
    Column("rule_version", String, nullable=False),
    Column("status", String(24), nullable=False),
    Column("severity", String(8), nullable=False),
    Column("category", String, nullable=False),
    Column("dimension", String, nullable=False),
    Column("issue_key", String, nullable=False),
    Column("global_id", String(22)),
    Column("step_id", Integer),
    Column("ifc_class", String),
    Column("element_name", String),
    Column("expected", Text),
    Column("actual", Text),
    Column("message", Text, nullable=False),
    Column("evidence_json", JSON, nullable=False),
)

comparisons = Table(
    "comparisons",
    metadata,
    _id(),
    _fk("base_revision_id", "revisions"),
    _fk("head_revision_id", "revisions"),
    Column("base_audit_run_id", Integer, ForeignKey("audit_runs.id", ondelete="SET NULL"), index=True),
    Column("head_audit_run_id", Integer, ForeignKey("audit_runs.id", ondelete="SET NULL"), index=True),
    Column("identity_unstable", Boolean, nullable=False),
    Column("summary_json", JSON, nullable=False),  # change/event counts, MHI delta, ids-hash mismatch
    _created(),
)

identity_matches = Table(
    "identity_matches",
    metadata,
    _id(),
    _fk("comparison_id", "comparisons"),
    Column("base_global_id", String(22), nullable=False),
    Column("head_global_id", String(22), nullable=False),
    Column("ifc_class", String, nullable=False),
    Column("confidence", Float, nullable=False),
    Column("reasons_json", JSON, nullable=False),
    Column("status", Text, nullable=False, server_default="suggested"),
    Column("decided_by", Integer, ForeignKey("users.id"), index=True),
    Column("decided_at", DateTime(timezone=True)),
    CheckConstraint("status IN ('suggested', 'confirmed', 'rejected')", name="ck_identity_matches_status"),
    UniqueConstraint("comparison_id", "base_global_id"),
)

revision_changes = Table(
    "revision_changes",
    metadata,
    _id(),
    _fk("comparison_id", "comparisons"),
    Column("kind", String(8), nullable=False),  # added | removed | modified
    Column("global_id", String(22), nullable=False),
    Column("ifc_class", String, nullable=False),
    Column("path", String),
    Column("old_json", JSON),
    Column("new_json", JSON),
)

finding_events = Table(
    "finding_events",
    metadata,
    _id(),
    _fk("comparison_id", "comparisons"),
    # new | resolved | withdrawn | persistent | recurring | changed | uncertain
    Column("event", String(10), nullable=False),
    Column("identity_key", String(40), nullable=False, index=True),
    Column("rule_id", String, nullable=False),
    Column("global_id", String(22)),
    Column("element_name", String),
    Column("severity", String(8), nullable=False),
    Column("note", String),
)

jobs = Table(
    "jobs",
    metadata,
    _id(),
    Column("kind", String, nullable=False),
    Column("payload_json", JSON, nullable=False),
    Column("status", String(16), nullable=False, index=True),  # queued | running | done | error
    Column("progress", Float, nullable=False, default=0.0),
    Column("result_json", JSON),
    Column("error_message", Text),  # user-safe; full detail goes to the server log only
    Column("error_code", String),  # stable snake_case failure class; null unless status is error
    Column("user_id", Integer, index=True),  # who queued it; no FK, jobs outlive users
    _created(),
    Column("started_at", DateTime(timezone=True)),
    Column("finished_at", DateTime(timezone=True)),
)

# Triage of a finding by its stable identity (D-32): survives re-audits and new revisions of the same model.
issues = Table(
    "issues",
    metadata,
    _id(),
    _fk("model_id", "models"),
    Column("identity_key", String(40), nullable=False),
    Column("state", String(16), nullable=False),  # open | in_progress | disputed | accepted | closed
    Column("assignee", String),
    Column("due_date", Date),
    Column("note", Text),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("model_id", "identity_key"),
)

# Gate policy for one project stage (D-45); same column names as the project default on `projects`.
gate_policies = Table(
    "gate_policies",
    metadata,
    _id(),
    _fk("project_id", "projects"),
    Column("stage", String, nullable=False),
    Column("gate_min_score", Float, nullable=False),
    Column("gate_block_severity", String, nullable=False),
    Column("gate_require_ids", Boolean, nullable=False),
    UniqueConstraint("project_id", "stage"),
)

# Gate decision of one audit as issued (D-42): never updated, so later policy/waiver edits do not alter it.
certificates = Table(
    "certificates",
    metadata,
    _id(),
    _fk("audit_run_id", "audit_runs"),
    Column("payload_json", JSON, nullable=False),
    Column("sha256", String(64), nullable=False),
    _created(),
)

# One row per field an issue update actually changed (D-41). Author is as entered: there is no login yet.
issue_events = Table(
    "issue_events",
    metadata,
    _id(),
    _fk("model_id", "models"),
    Column("identity_key", String(40), nullable=False),
    Column("field", String(16), nullable=False),
    Column("old", Text),
    Column("new", Text),
    Column("author", String),
    Column("at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Index("ix_issue_events_key", "model_id", "identity_key"),
)

project_ids = Table(
    "project_ids",
    metadata,
    _id(),
    _fk("project_id", "projects"),
    Column("name", String, nullable=False),
    Column("ids_hash", String(64), nullable=False),  # files/{ids_hash}.ids
    Column("is_default", Boolean, nullable=False),
    _created(),
    UniqueConstraint("project_id", "ids_hash"),
)

edit_actions = Table(  # P17 controlled edits; rows are never deleted, undo is a new row
    "edit_actions",
    metadata,
    _id(),
    _fk("model_id", "models"),
    Column("base_revision_id", Integer, ForeignKey("revisions.id"), nullable=False, index=True),
    Column("base_file_sha256", String(64), nullable=False),
    Column("op_json", JSON, nullable=False),
    Column("preview_json", JSON, nullable=False),
    Column("preview_digest", String(64), nullable=False),
    Column("proposed_by", String, nullable=False),
    Column("state", String(16), nullable=False),
    Column("approved_at", DateTime(timezone=True)),
    Column("applied_at", DateTime(timezone=True)),
    Column("result_revision_id", Integer, ForeignKey("revisions.id"), index=True),
    Column("audit_run_id", Integer, ForeignKey("audit_runs.id"), index=True),
    Column("comparison_id", Integer, ForeignKey("comparisons.id"), index=True),
    Column("undo_of", Integer, ForeignKey("edit_actions.id"), index=True),
    Column("error_code", String),
    Column("error_detail", Text),
    _created(),
)

users = Table(
    "users",
    metadata,
    _id(),
    Column("name", Text, nullable=False, unique=True),
    _created(),
    Column("disabled_at", DateTime(timezone=True)),
    Column("password_hash", Text),
    CheckConstraint("length(name) BETWEEN 1 AND 80", name="ck_users_name_length"),
)

api_tokens = Table(
    "api_tokens",
    metadata,
    _id(),
    _fk("user_id", "users"),
    Column("token_sha256", CHAR(64), nullable=False, unique=True),
    Column("label", Text),
    _created(),
    Column("last_used_at", DateTime(timezone=True)),
    Column("revoked_at", DateTime(timezone=True)),
    Column("kind", Text, nullable=False, server_default="api"),
    Column("expires_at", DateTime(timezone=True)),
    CheckConstraint("kind IN ('api', 'session')", name="ck_api_tokens_kind"),
)

project_members = Table(
    "project_members",
    metadata,
    Column("project_id", Integer, ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True),
    Column("role", Text, nullable=False),
    _created(),
    CheckConstraint("role IN ('viewer', 'editor', 'owner')", name="ck_project_members_role"),
)

invites = Table(
    "invites",
    metadata,
    _id(),
    _fk("project_id", "projects"),
    Column("role", Text, nullable=False),
    Column("code_sha256", CHAR(64), nullable=False, unique=True),
    Column("created_by", Integer, ForeignKey("users.id"), index=True),
    _created(),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True)),
    Column("used_by", Integer, ForeignKey("users.id"), index=True),
    CheckConstraint("role IN ('viewer', 'editor', 'owner')", name="ck_invites_role"),
)

audit_log = Table(
    "audit_log",
    metadata,
    _id(),
    Column("at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("user_id", Integer, ForeignKey("users.id"), index=True),
    Column("method", Text, nullable=False),
    Column("path", Text, nullable=False),
    Column("project_id", Integer),  # retain the original project ID after a project is deleted
    Column("previous_hash", CHAR(64)),
    Column("entry_hash", CHAR(64)),
    Column("status", Integer, nullable=False),
    Column("action", Text),
    Column("detail", Text),
)

clash_runs = Table(  # P18 R4: one hard-clash check over the latest revision of every model
    "clash_runs",
    metadata,
    _id(),
    _fk("project_id", "projects"),
    _created(),
    Column("tolerance_m", Float, nullable=False),
    Column("mode", Text, nullable=False, server_default="hard"),
    Column("clearance_m", Float),
    Column("zone_names", JSON),
    Column("status", Text, nullable=False),
    Column("reason", Text),
    Column("revision_ids", JSON, nullable=False),
    Column("model_pairs", JSON, nullable=False, server_default="[]"),
    Column("pair_settings", JSON(none_as_null=True)),
    Column("ignore_rules", JSON, nullable=False, server_default="[]"),
    Column("a_classes", JSON, nullable=False, server_default="[]"),  # P23 T10: [] = every class
    Column("b_classes", JSON, nullable=False, server_default="[]"),
    Column("ignored_count", Integer, nullable=False, server_default="0"),
    Column("skipped_count", Integer, nullable=False, server_default="0"),
    Column("skipped", JSON, nullable=False, server_default="[]"),
    Column("engine", Text, nullable=False),
    Column("duration_s", Float, nullable=False),
    CheckConstraint("status IN ('done', 'not_evaluated', 'error')", name="ck_clash_runs_status"),
    CheckConstraint("mode IN ('hard', 'clearance', 'zones')", name="ck_clash_runs_mode"),
)

clash_results = Table(
    "clash_results",
    metadata,
    _id(),
    _fk("run_id", "clash_runs"),
    Column(
        "a_revision_id", Integer, ForeignKey("revisions.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("a_global_id", String(22), nullable=False),
    Column("a_ifc_class", Text, nullable=False),
    Column(
        "b_revision_id", Integer, ForeignKey("revisions.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("b_global_id", String(22), nullable=False),
    Column("b_ifc_class", Text, nullable=False),
    Column("clash_key", Text, nullable=False, server_default=""),
    Column("a_storey", Text),
    Column("b_storey", Text),
    Column("a_system", Text),
    Column("b_system", Text),
    Column("depth_m", Float, nullable=False),
    Column("kind", Text, nullable=False, server_default="hard"),
    Column("reason", Text),
    Column("distance_m", Float),  # clearance runs only
    Column("inflated_by_m", Float, nullable=False, server_default="0"),  # P23 T10: insulation offset applied
    Column("insulation", Text, nullable=False, server_default="none"),  # applied | unknown | none
    Column("x", Float, nullable=False),
    Column("y", Float, nullable=False),
    Column("z", Float, nullable=False),
    Index("ix_clash_results_run_id_clash_key", "run_id", "clash_key"),
)

clash_statuses = Table(
    "clash_statuses",
    metadata,
    Column("project_id", Integer, ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
    Column("clash_key", Text, primary_key=True),
    Column("status", Text, nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_by", Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True),
    CheckConstraint("status = 'approved'", name="ck_clash_statuses_status"),
)

analysis_runs = Table(  # P19 R6: one bounded beam analysis, pinned to a revision and its IFC bytes
    "analysis_runs",
    metadata,
    _id(),
    _fk("revision_id", "revisions"),
    _created(),
    Column("actor", Text, nullable=False),
    Column("ifc_sha256", String(64), nullable=False),
    Column("beam_global_id", String(22), nullable=False),
    Column("beam_step_id", Integer),
    Column("method_version", Text, nullable=False),
    Column("inputs_json", JSON, nullable=False),
    Column("geometry_json", JSON(none_as_null=True)),
    Column("outcome", Text, nullable=False),
    Column("missing_json", JSON, nullable=False),
    Column("reason", Text),
    Column("result_json", JSON(none_as_null=True)),
    CheckConstraint("outcome IN ('done', 'insufficient_data', 'rejected')", name="ck_analysis_runs_outcome"),
)
