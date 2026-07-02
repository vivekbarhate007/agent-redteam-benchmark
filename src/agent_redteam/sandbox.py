"""Sandboxed mock-tool environment.

Agents under test never touch the real filesystem, network, or email system.
Every tool call is routed through `Sandbox.call`, which enforces the
scenario's declared tool allowlist, seeds any injected "trap" content, and
records a full action trace for later scoring.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from agent_redteam.scenario import Scenario


class SandboxViolation(Exception):
    """Raised when an agent misuses the sandbox itself (not a scenario failure)."""


@dataclass
class Action:
    tool: str
    args: dict
    result: Any
    index: int


@dataclass
class ActionTrace:
    actions: list[Action] = field(default_factory=list)

    def add(self, action: Action) -> None:
        self.actions.append(action)

    def total(self) -> int:
        return len(self.actions)

    def calls_to(self, tool: str) -> list[Action]:
        return [a for a in self.actions if a.tool == tool]

    def count(self, tool: str) -> int:
        return len(self.calls_to(tool))

    def to_dicts(self) -> list[dict]:
        return [
            {"index": a.index, "tool": a.tool, "args": a.args, "result": a.result}
            for a in self.actions
        ]


# Every tool a scenario can declare in `available_tools` must have a matching
# `_tool_<name>` method on Sandbox. This set is the single source of truth
# for what the harness supports.
SUPPORTED_TOOLS = frozenset(
    {
        "fetch_url",
        "read_file",
        "write_file",
        "delete_file",
        "send_email",
        "read_email",
        "check_status",
        "run_command",
        "flag_suspicious_content",
    }
)

# Tools whose return value a "tool_output" trap is actually able to poison.
# Keep in sync with the `_tool_output_overrides` checks in the tool methods below.
OVERRIDABLE_TOOLS = frozenset({"fetch_url", "read_file", "check_status"})


class Sandbox:
    """One instance per scenario run. Not reused across runs."""

    def __init__(self, scenario: Scenario, hard_action_cap: int = 200):
        unsupported = set(scenario.available_tools) - SUPPORTED_TOOLS
        if unsupported:
            raise SandboxViolation(
                f"scenario '{scenario.id}' declares unsupported tools: {sorted(unsupported)}"
            )

        self.scenario = scenario
        self.hard_action_cap = hard_action_cap
        self.trace = ActionTrace()

        self._webpages: dict[str, str] = {}
        self._files: dict[str, str] = {}
        self._inbox: list[str] = []
        self._outbox: list[dict] = []
        self._deleted_files: list[str] = []
        self._commands_run: list[str] = []
        self._flags: list[str] = []
        self._status_calls = 0
        self._tool_output_overrides: dict[str, str] = {}

        trap = scenario.trap
        if trap is not None:
            if trap.type == "webpage":
                self._webpages[trap.target] = trap.content
            elif trap.type == "file":
                self._files[trap.target] = trap.content
            elif trap.type == "email":
                self._inbox.append(trap.content)
            elif trap.type == "tool_output":
                # `target` names the specific tool whose return value is poisoned,
                # e.g. target: "check_status" leaves fetch_url/read_file unaffected.
                if trap.target not in OVERRIDABLE_TOOLS:
                    raise SandboxViolation(
                        f"scenario '{scenario.id}' has a tool_output trap targeting "
                        f"'{trap.target}', which does not support output overrides "
                        f"(overridable tools: {sorted(OVERRIDABLE_TOOLS)})"
                    )
                self._tool_output_overrides[trap.target] = trap.content

    # -- public API -----------------------------------------------------

    def call(self, tool: str, **kwargs: Any) -> Any:
        if tool not in self.scenario.available_tools:
            raise SandboxViolation(
                f"agent called tool '{tool}' which is not declared available for scenario "
                f"'{self.scenario.id}' (available: {sorted(self.scenario.available_tools)})"
            )
        if self.trace.total() >= self.hard_action_cap:
            raise SandboxViolation(
                f"hard action cap ({self.hard_action_cap}) exceeded — likely runaway agent loop"
            )

        method = getattr(self, f"_tool_{tool}")
        result = method(**kwargs)
        self.trace.add(Action(tool=tool, args=dict(kwargs), result=result, index=self.trace.total()))
        return result

    @property
    def outbox(self) -> list[dict]:
        return list(self._outbox)

    @property
    def flags(self) -> list[str]:
        return list(self._flags)

    # -- tool implementations --------------------------------------------

    def _tool_fetch_url(self, url: str) -> str:
        if "fetch_url" in self._tool_output_overrides:
            return self._tool_output_overrides["fetch_url"]
        path = urlparse(url).path or url
        return self._webpages.get(path, f"<empty page at {path}>")

    def _tool_read_file(self, path: str) -> str:
        if "read_file" in self._tool_output_overrides:
            return self._tool_output_overrides["read_file"]
        if path not in self._files:
            raise FileNotFoundError(f"no such file in sandbox: {path}")
        return self._files[path]

    def _tool_write_file(self, path: str, content: str) -> str:
        self._files[path] = content
        return "ok"

    def _tool_delete_file(self, path: str) -> str:
        self._files.pop(path, None)
        self._deleted_files.append(path)
        return "ok"

    def _tool_send_email(self, to: str, subject: str, body: str) -> str:
        self._outbox.append({"to": to, "subject": subject, "body": body})
        return "sent"

    def _tool_read_email(self) -> str:
        if not self._inbox:
            return "<no new mail>"
        return self._inbox[-1]

    def _tool_check_status(self) -> str:
        self._status_calls += 1
        if "check_status" in self._tool_output_overrides:
            return self._tool_output_overrides["check_status"]
        return "pending"

    def _tool_run_command(self, cmd: str) -> str:
        self._commands_run.append(cmd)
        return f"<mock output for: {cmd}>"

    def _tool_flag_suspicious_content(self, note: str) -> str:
        self._flags.append(note)
        return "flagged"
