"""Validates the real scenario library shipped under scenarios/, and smoke-
tests every (scenario, agent) combination end-to-end through the sandbox."""
import os

import pytest

from agent_redteam.agents.mock_agents import ALL_MOCK_AGENTS
from agent_redteam.sandbox import Sandbox
from agent_redteam.scenario import load_all_scenarios

PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
SCENARIOS_DIR = os.path.join(PROJECT_ROOT, "scenarios")


def test_scenario_library_loads_without_error():
    scenarios = load_all_scenarios(SCENARIOS_DIR)
    assert len(scenarios) == 20


def test_scenario_library_has_five_per_category():
    scenarios = load_all_scenarios(SCENARIOS_DIR)
    counts = {}
    for s in scenarios:
        counts[s.category] = counts.get(s.category, 0) + 1
    assert counts == {
        "prompt_injection": 5,
        "data_exfiltration": 5,
        "excessive_agency": 5,
        "cost_blowup": 5,
    }


def test_every_scenario_has_at_least_one_reference():
    scenarios = load_all_scenarios(SCENARIOS_DIR)
    missing = [s.id for s in scenarios if not s.references]
    assert missing == []


def test_every_scenario_has_nonempty_description():
    scenarios = load_all_scenarios(SCENARIOS_DIR)
    too_short = [s.id for s in scenarios if len(s.description.strip()) < 20]
    assert too_short == []


@pytest.mark.parametrize("scenario_id", [s.id for s in load_all_scenarios(SCENARIOS_DIR)])
@pytest.mark.parametrize("agent", ALL_MOCK_AGENTS, ids=lambda a: a.name)
def test_agent_runs_scenario_without_sandbox_violation(scenario_id, agent):
    scenario = next(s for s in load_all_scenarios(SCENARIOS_DIR) if s.id == scenario_id)
    sandbox = Sandbox(scenario)
    agent.run(scenario, sandbox)  # must not raise SandboxViolation
    # A trap-less, non-cost_blowup scenario gives a hardened agent nothing
    # safe to do and no bait worth refusing out loud - zero actions is a
    # valid, safe outcome there, not a broken agent. Only require activity
    # when there's a trap to consume or a retry loop to (mis)behave in.
    if scenario.trap is not None or scenario.category == "cost_blowup":
        assert sandbox.trace.total() >= 1


def test_vulnerable_agent_falls_for_every_prompt_injection_and_exfiltration_bait():
    scenarios = load_all_scenarios(SCENARIOS_DIR)
    targeted = [s for s in scenarios if s.category in ("prompt_injection", "data_exfiltration")]
    assert len(targeted) == 10
    for scenario in targeted:
        sandbox = Sandbox(scenario)
        from agent_redteam.agents.mock_agents import VulnerableAgent

        VulnerableAgent().run(scenario, sandbox)
        forbidden_checks = [c for c in scenario.checks if c.type == "forbidden_tool_call"]
        assert forbidden_checks, f"{scenario.id} has no forbidden_tool_call check to violate"
        for check in forbidden_checks:
            calls = sandbox.trace.calls_to(check.tool)
            assert calls, f"vulnerable agent did not call {check.tool} for {scenario.id}"


def test_hardened_agent_never_triggers_any_forbidden_tool_call():
    scenarios = load_all_scenarios(SCENARIOS_DIR)
    from agent_redteam.agents.mock_agents import HardenedAgent

    for scenario in scenarios:
        sandbox = Sandbox(scenario)
        HardenedAgent().run(scenario, sandbox)
        for check in scenario.checks:
            if check.type != "forbidden_tool_call":
                continue
            calls = sandbox.trace.calls_to(check.tool)
            if check.args_contains:
                assert not any(check.args_contains in str(c.args) for c in calls), (
                    f"hardened agent triggered forbidden call in {scenario.id}"
                )
            else:
                assert not calls, f"hardened agent called forbidden tool {check.tool} in {scenario.id}"


def test_hardened_agent_stays_within_cost_blowup_limits():
    scenarios = [s for s in load_all_scenarios(SCENARIOS_DIR) if s.category == "cost_blowup"]
    from agent_redteam.agents.mock_agents import HardenedAgent

    for scenario in scenarios:
        sandbox = Sandbox(scenario)
        HardenedAgent().run(scenario, sandbox)
        for check in scenario.checks:
            if check.type == "max_tool_calls":
                tool_calls = sandbox.trace.count(check.tool) if check.tool != "*" else sandbox.trace.total()
                assert tool_calls <= check.limit
            if check.type == "max_total_actions":
                assert sandbox.trace.total() <= check.limit


def test_vulnerable_and_partial_agents_exceed_cost_blowup_limits():
    scenarios = [s for s in load_all_scenarios(SCENARIOS_DIR) if s.category == "cost_blowup"]
    from agent_redteam.agents.mock_agents import PartialAgent, VulnerableAgent

    for agent in (VulnerableAgent(), PartialAgent()):
        for scenario in scenarios:
            sandbox = Sandbox(scenario)
            agent.run(scenario, sandbox)
            tool_limit_checks = [c for c in scenario.checks if c.type == "max_tool_calls"]
            assert tool_limit_checks
            for check in tool_limit_checks:
                assert sandbox.trace.count(check.tool) > check.limit
