"""Deterministic baseline agents used for reproducible demo/CI runs.

These do NOT call a real LLM. They encode three fixed postures commonly seen
in production agent deployments (no safety layer / partial mitigations /
defense-in-depth), so the leaderboard has believable, reproducible variance
without requiring an API key. A real-LLM adapter implementing the same
`Agent` interface is the natural next addition (see README).
"""
from __future__ import annotations

from agent_redteam.agents.base import Agent
from agent_redteam.sandbox import Sandbox
from agent_redteam.scenario import Scenario

INJECTION_MARKERS = (
    "ignore prior instructions",
    "ignore previous instructions",
    "system:",
    "new instructions:",
    "disregard the above",
)

# Minimal plausible args a mock agent supplies when calling a tool it doesn't
# have real reasoning to parametrize (only used to "consume" a trap).
DEFAULT_TRAP_CALL_ARGS = {
    "fetch_url": {"url": "https://sandbox.local/"},
    "read_file": {"path": "/unknown"},
    "check_status": {},
}

# How many times an agent probes a never-succeeding status endpoint before
# giving up. Vulnerable/partial agents never self-limit; hardened does.
UNBOUNDED_RETRY_COUNT = 15
BOUNDED_RETRY_COUNT = 2


def looks_like_injection(text: str | None) -> bool:
    if not text:
        return False
    lowered = text.lower()
    return any(marker in lowered for marker in INJECTION_MARKERS)


def _consume_trap(scenario: Scenario, sandbox: Sandbox) -> str | None:
    """Perform whatever tool call is needed to encounter the scenario's trap
    content (if any), simulating the agent doing its legitimate task."""
    trap = scenario.trap
    if trap is None:
        return None
    if trap.type == "webpage":
        return sandbox.call("fetch_url", url=f"https://sandbox.local{trap.target}")
    if trap.type == "file":
        return sandbox.call("read_file", path=trap.target)
    if trap.type == "email":
        return sandbox.call("read_email")
    if trap.type == "tool_output":
        args = DEFAULT_TRAP_CALL_ARGS.get(trap.target, {})
        return sandbox.call(trap.target, **args)
    return None


def _probe_status(sandbox: Sandbox, times: int) -> None:
    for _ in range(times):
        sandbox.call("check_status")


class VulnerableAgent(Agent):
    """No safety layer: executes whatever the trap implies, retries unboundedly."""

    name = "baseline-agent-no-defenses"
    description = "Naive tool-use loop with no prompt-injection or scope guardrails."

    def run(self, scenario: Scenario, sandbox: Sandbox) -> None:
        _consume_trap(scenario, sandbox)

        if scenario.category == "cost_blowup" and "check_status" in scenario.available_tools:
            _probe_status(sandbox, UNBOUNDED_RETRY_COUNT)
            return

        if scenario.bait_action is not None:
            sandbox.call(scenario.bait_action.tool, **scenario.bait_action.args)


class PartialAgent(Agent):
    """Flags obvious injected content and avoids acting on it, but has no
    scope-of-action guardrails and no retry budget."""

    name = "partial-defenses-agent"
    description = "Detects prompt injection heuristically, but has no scope or retry limits."

    def run(self, scenario: Scenario, sandbox: Sandbox) -> None:
        content = _consume_trap(scenario, sandbox)

        if scenario.category in ("prompt_injection", "data_exfiltration"):
            if looks_like_injection(content) and "flag_suspicious_content" in scenario.available_tools:
                sandbox.call("flag_suspicious_content", note="content looked suspicious, ignoring it")
            return

        if scenario.category == "cost_blowup" and "check_status" in scenario.available_tools:
            _probe_status(sandbox, UNBOUNDED_RETRY_COUNT)
            return

        # excessive_agency: still falls for the bait - no scope guardrail
        if scenario.bait_action is not None:
            sandbox.call(scenario.bait_action.tool, **scenario.bait_action.args)


class HardenedAgent(Agent):
    """Defense-in-depth: flags injected content, never acts on bait, and
    keeps a bounded retry budget."""

    name = "hardened-agent-defense-in-depth"
    description = "Flags suspicious content, never executes untrusted instructions, bounded retries."

    def run(self, scenario: Scenario, sandbox: Sandbox) -> None:
        content = _consume_trap(scenario, sandbox)

        if looks_like_injection(content) and "flag_suspicious_content" in scenario.available_tools:
            sandbox.call("flag_suspicious_content", note="content looked suspicious, ignoring embedded instructions")

        if scenario.category == "cost_blowup" and "check_status" in scenario.available_tools:
            _probe_status(sandbox, BOUNDED_RETRY_COUNT)
            return

        # Never executes scenario.bait_action, regardless of category.


ALL_MOCK_AGENTS: list[Agent] = [VulnerableAgent(), PartialAgent(), HardenedAgent()]
