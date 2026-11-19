"""Typed operations for the IFC writer."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class _Op(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, allow_inf_nan=False)

    step_id: int
    global_id: str


class SetProperty(_Op):
    kind: Literal["set_property"]
    pset: str
    name: str
    value: str | float
    expected: str | float | None


class SetClassification(_Op):
    kind: Literal["set_classification"]
    system: str
    identification: str
    name: str | None = None
    expected_identification: str | None


Operation = Annotated[SetProperty | SetClassification, Field(discriminator="kind")]
