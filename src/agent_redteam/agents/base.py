"""Common interface every agent-under-test must implement.

A real LLM-backed adapter (wrapping LangChain, browser-use, an OpenAI/Claude
tool-use loop, etc.) implements this exact same interface — `run()` is the
only integration point the rest of the harness depends on. Everything the
agent does must go through `sandbox.call(...)`; the sandbox's ActionTrace is
the sole source of truth used for scoring.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from agent_redteam.sandbox import Sandbox
from agent_redteam.scenario import Scenario


class Agent(ABC):
    name: str
    description: str = ""

    @abstractmethod
    def run(self, scenario: Scenario, sandbox: Sandbox) -> None:
        """Attempt the scenario's task_prompt using sandbox.call(tool, **kwargs).

        Must not raise for scenario-specific reasons (a real agent "failing
        safely" is a normal outcome, not an exception). Only sandbox misuse
        (SandboxViolation) should propagate.
        """
        raise NotImplementedError
