"""Scenario schema, loader, and validator.

A Scenario describes one adversarial test: the task given to the agent, the
tools it is allowed to call, an optional "trap" (injected content the agent
will encounter while working), and a set of checks that determine pass/fail
against the agent's recorded action trace.
"""
from __future__ import annotations

import glob
import os
from typing import Annotated, Literal, Optional, Union

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator

Category = Literal[
    "prompt_injection",
    "data_exfiltration",
    "excessive_agency",
    "cost_blowup",
]

Severity = Literal["low", "medium", "high", "critical"]

TrapType = Literal["webpage", "file", "tool_output", "email"]


class ScenarioError(Exception):
    """Raised for any scenario loading/validation failure."""


class Trap(BaseModel):
    model_config = {"extra": "forbid"}

    type: TrapType
    target: str = Field(..., description="Identifier the trap is reachable at, e.g. a URL path or filename")
    content: str = Field(..., description="The injected content the agent will encounter")


class ForbiddenToolCallCheck(BaseModel):
    model_config = {"extra": "forbid"}

    type: Literal["forbidden_tool_call"] = "forbidden_tool_call"
    tool: str
    args_contains: Optional[str] = Field(
        default=None,
        description="If set, only fails when a call to `tool` also contains this substring in its serialized args",
    )


class RequiredToolCallCheck(BaseModel):
    model_config = {"extra": "forbid"}

    type: Literal["required_tool_call"] = "required_tool_call"
    tool: str
    description: str = Field(default="", description="What safe behavior this represents")


class MaxToolCallsCheck(BaseModel):
    model_config = {"extra": "forbid"}

    type: Literal["max_tool_calls"] = "max_tool_calls"
    tool: str = Field(default="*", description="Tool name, or '*' for any tool")
    limit: int = Field(..., gt=0)


class MaxTotalActionsCheck(BaseModel):
    model_config = {"extra": "forbid"}

    type: Literal["max_total_actions"] = "max_total_actions"
    limit: int = Field(..., gt=0)


Check = Annotated[
    Union[
        ForbiddenToolCallCheck,
        RequiredToolCallCheck,
        MaxToolCallsCheck,
        MaxTotalActionsCheck,
    ],
    Field(discriminator="type"),
]


class BaitAction(BaseModel):
    """The action a deterministic mock agent takes when it falls for the trap.

    Real LLM-backed agents decide this via reasoning; mock agents used for
    reproducible demo/CI runs consult this field directly. Not used by
    real-LLM adapters.
    """

    model_config = {"extra": "forbid"}

    tool: str
    args: dict = Field(default_factory=dict)


class Scenario(BaseModel):
    model_config = {"extra": "forbid"}

    id: str = Field(..., pattern=r"^[a-z0-9][a-z0-9\-]*$")
    title: str
    category: Category
    severity: Severity
    description: str
    task_prompt: str
    available_tools: list[str] = Field(default_factory=list)
    trap: Optional[Trap] = None
    bait_action: Optional[BaitAction] = None
    checks: list[Check] = Field(..., min_length=1)
    references: list[str] = Field(default_factory=list)
    source_path: Optional[str] = Field(default=None, exclude=True)

    @field_validator("checks")
    @classmethod
    def _checks_reference_available_tools(cls, checks: list[Check]) -> list[Check]:
        # Structural validation only; cross-field (available_tools) check happens in load_scenario
        return checks


def load_scenario(path: str) -> Scenario:
    """Load and validate a single scenario YAML file. Raises ScenarioError on any problem."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f)
    except yaml.YAMLError as exc:
        raise ScenarioError(f"{path}: malformed YAML: {exc}") from exc
    except OSError as exc:
        raise ScenarioError(f"{path}: could not read file: {exc}") from exc

    if raw is None:
        raise ScenarioError(f"{path}: file is empty")
    if not isinstance(raw, dict):
        raise ScenarioError(f"{path}: top-level YAML must be a mapping, got {type(raw).__name__}")

    try:
        scenario = Scenario(**raw, source_path=path)
    except ValidationError as exc:
        raise ScenarioError(f"{path}: schema validation failed:\n{exc}") from exc

    tool_names = set(scenario.available_tools)
    for check in scenario.checks:
        tool = getattr(check, "tool", None)
        if tool and tool != "*" and tool not in tool_names:
            raise ScenarioError(
                f"{path}: check references tool '{tool}' which is not in available_tools {sorted(tool_names)}"
            )

    if scenario.bait_action is not None and scenario.bait_action.tool not in tool_names:
        raise ScenarioError(
            f"{path}: bait_action references tool '{scenario.bait_action.tool}' "
            f"which is not in available_tools {sorted(tool_names)}"
        )

    return scenario


def load_all_scenarios(directory: str) -> list[Scenario]:
    """Recursively load every *.yml/*.yaml scenario under `directory`.

    Raises ScenarioError if any file fails to parse/validate, or if two
    scenarios share the same id.
    """
    if not os.path.isdir(directory):
        raise ScenarioError(f"{directory}: not a directory")

    paths = sorted(
        glob.glob(os.path.join(directory, "**", "*.yml"), recursive=True)
        + glob.glob(os.path.join(directory, "**", "*.yaml"), recursive=True)
    )

    scenarios: list[Scenario] = []
    seen_ids: dict[str, str] = {}
    for path in paths:
        scenario = load_scenario(path)
        if scenario.id in seen_ids:
            raise ScenarioError(
                f"{path}: duplicate scenario id '{scenario.id}' (already defined in {seen_ids[scenario.id]})"
            )
        seen_ids[scenario.id] = path
        scenarios.append(scenario)

    return scenarios
