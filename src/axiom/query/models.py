"""Request grammar and response evidence for deterministic reads."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from axiom.extract.snapshot import Scalar
from axiom.vocab import FieldPath

FilterOp = Literal["eq", "ne", "lt", "le", "gt", "ge", "contains", "missing", "present"]
AggregateFn = Literal["count", "sum", "min", "max"]
QueryValue = Scalar | list[str]


class Predicate(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    field: str
    op: FilterOp
    value: Scalar = None

    @model_validator(mode="after")
    def validate_operand(self) -> Self:
        if self.op in ("missing", "present"):
            if self.value is not None:
                raise ValueError(f"{self.op} does not take a value")
        elif self.value is None:
            raise ValueError(f"{self.op} requires a value")
        return self


class Aggregate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fn: AggregateFn
    field: str


class ReadQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pack: str
    revision_id: int = Field(strict=True)
    term: str
    select: list[str] = Field(default_factory=list)
    where: list[Predicate] = Field(default_factory=list)
    aggregate: Aggregate | None = None
    limit: int = Field(default=50, strict=True, ge=1)
    offset: int = Field(default=0, strict=True, ge=0)
    allow_unverified: StrictBool = False

    def field_ids(self) -> tuple[str, ...]:
        ids = [*self.select, *(p.field for p in self.where)]
        if self.aggregate:
            ids.append(self.aggregate.field)
        return tuple(dict.fromkeys(ids))


class QueryItem(BaseModel):
    global_id: str
    name: str | None
    values: dict[str, QueryValue]


class QueryEvidence(BaseModel):
    pack_ref: str
    pack_digest: str
    revision_id: int
    term: str
    ifc_classes: tuple[str, ...]
    paths: dict[str, FieldPath]
    unverified: tuple[str, ...]
    authoritative: bool


class QueryResult(BaseModel):
    items: list[QueryItem]
    total: int
    has_more: bool
    aggregate: int | float | None
    evidence: QueryEvidence
