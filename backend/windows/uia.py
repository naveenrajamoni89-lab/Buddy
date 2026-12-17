"""Typed inputs to the private Windows UI Automation bridge."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ControlKey(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    role: str | None = Field(default=None, max_length=64)
    name: str | None = Field(default=None, max_length=256)
    automation_id: str | None = Field(default=None, max_length=256)

    @model_validator(mode="after")
    def require_key(self):
        if not any((self.role, self.name, self.automation_id)):
            raise ValueError("Specify a control role, name or automation ID.")
        return self


class Selector(ControlKey):
    ancestor: ControlKey | None = None


class WindowIdentity(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)
    window: int = Field(gt=0)
    pid: int = Field(gt=0)
    stamp: str = Field(pattern=r"^[0-9]+$")


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    operation: Literal["write", "invoke", "select", "scroll", "navigate"]
    selector: Selector
    text: str | None = Field(default=None, min_length=1, max_length=4096)
    expected: Selector | None = None
    option: Selector | None = None
    direction: Literal["up", "down"] | None = None
    keyboard: bool = False
    blank_only: bool = False

    @model_validator(mode="after")
    def validate_arguments(self):
        if (self.operation in ("write", "navigate")) != (self.text is not None):
            raise ValueError("Text is required for write and navigate operations.")
        if self.text and any(ord(char) < 32 or ord(char) == 127 for char in self.text):
            raise ValueError("Control characters are not supported.")
        if (self.operation == "select") != (self.option is not None):
            raise ValueError("Select requires one option selector.")
        if (self.operation == "scroll") != (self.direction is not None):
            raise ValueError("Scroll requires a direction.")
        if self.expected and self.operation != "invoke":
            raise ValueError("Only invoke accepts an expected control.")
        return self


class TreeBudget(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    max_depth: Annotated[int, Field(ge=1, le=64)] = 32
    max_nodes: Annotated[int, Field(ge=1, le=2000)] = 1000
    budget_ms: Annotated[int, Field(ge=10, le=5000)] = 4500

