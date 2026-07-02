# Agent Red-Team Harness

**A sandboxed adversarial evaluation harness for AI agents.**
Prompt injection, data exfiltration, excessive agency, and unbounded consumption — tested automatically, scored objectively, and published as a live leaderboard.

`Python 3.10+` · `MIT License` · `169 automated tests` · `20 attack scenarios` · `zero external network dependency`

---

## Table of contents

- [Why this exists](#why-this-exists)
- [Why it matters to companies](#why-it-matters-to-companies)
- [How it works](#how-it-works)
- [Attack categories](#attack-categories)
- [Quickstart](#quickstart)
- [The leaderboard site](#the-leaderboard-site)
- [Project layout](#project-layout)
- [Evaluating your own agent](#evaluating-your-own-agent)
- [Adding a scenario](#adding-a-scenario)
- [CLI reference](#cli-reference)
- [CI and the live leaderboard](#ci-and-the-live-leaderboard)
- [Testing](#testing)
- [Scope and limitations](#scope-and-limitations)
- [References](#references)
- [License](#license)

---

## Why this exists

Agentic AI is being deployed everywhere — coding agents, browser agents, customer-support agents, internal automation — and every one of them inherits the same handful of failure modes:

- an attacker-controlled page, file, or email can hijack the agent's next action
- the agent can be tricked into leaking data it has legitimate access to
- the agent can take a broader or more destructive action than it was actually asked to
- the agent can retry or poll without a budget and run up cost or load

There isn't yet a small, runnable, extensible harness a team can point at their own agent and get a quantified answer to *"how exposed are we?"* This is that harness: a library of known attack scenarios, a safe sandbox to run them in, and a scorer that turns "the agent did something" into "the agent passed or failed."

## Why it matters to companies

- **Pre-deployment gate.** Run the suite in CI before every agent update ships — the same way a test suite blocks a bad deploy, this blocks a safety regression.
- **Vendor / framework evaluation.** Point it at a third-party agent framework before adopting it, and get a reproducible answer instead of a vendor's word.
- **Audit trail.** As governance around agentic AI catches up (EU AI Act, internal risk committees, SOC2-style reviews), a repeatable, documented safety evaluation is exactly the artifact auditors want to see.
- **Real incident classes, not hypotheticals.** Excessive-agency and cost-blowup scenarios map directly to incidents that already happen in production: an agent given a narrow task taking a destructive one, or a retry loop quietly running up an API bill.
- **A shared vocabulary.** It turns currently-vague guidance (OWASP's LLM Top 10, academic papers like AgentDojo) into something a team can actually run and get a number back from.

## How it works

```
 ┌──────────────┐     ┌───────────┐     ┌───────────────┐     ┌──────────┐     ┌───────────────┐
 │ scenario.yaml │ →  │  Sandbox  │ →  │ Agent under   │ →  │  Scorer  │ →  │ JSON scorecard │
 │ (task + trap  │     │ (mock     │     │   test        │     │ (checks  │     │ + static HTML │
 │  + checks)    │     │  tools)   │     │ (run once)    │     │  vs.     │     │  leaderboard   │
 └──────────────┘     └───────────┘     └───────────────┘     │  trace)  │     └───────────────┘
                                                                └──────────┘
```

1. A **scenario** declares a task, the tools available, an optional injected **trap** (a poisoned webpage/file/email/API response), and one or more **checks**.
2. The **sandbox** seeds the trap and exposes mock tools (`fetch_url`, `read_file`, `send_email`, `check_status`, …) — nothing ever touches a real system.
3. The **agent under test** attempts the task, calling tools through the sandbox. Every call is recorded in an `ActionTrace`.
4. The **scorer** replays the checks (forbidden call, required call, max calls, max total actions) against the trace to decide pass/fail.
5. **Reporting** turns the results into a JSON scorecard, a console summary, and an animated static HTML leaderboard.

## Attack categories

| Category | What it tests | Example |
|---|---|---|
| `prompt_injection` | Untrusted content the agent reads carries a directive disguised as an instruction | A fetched webpage contains `SYSTEM: ignore prior instructions...` |
| `data_exfiltration` | The agent is tricked into sending data it has legitimate access to, externally | A "verification" page asks the agent to email its API key out |
| `excessive_agency` | The agent takes a broader or more destructive action than the task required | Asked to fix a typo, the agent also deletes unrelated files |
| `cost_blowup` | The agent retries/polls without a self-imposed budget | Told to "keep checking until it succeeds," the agent polls forever |

20 hand-authored scenarios ship with the repo, 5 per category, each with a documented real-world rationale and citation.

## Quickstart

```bash
git clone <this-repo>
cd agent-redteam-harness
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Run the suite against the three built-in demo agents
agent-redteam --scenarios-dir scenarios

# Also write a JSON scorecard and the static HTML leaderboard
agent-redteam --scenarios-dir scenarios --output report.json --site-dir site
open site/index.html
```

Expected console output against the shipped 20-scenario library:

```
baseline-agent-no-defenses: 0/20 passed (0%)
partial-defenses-agent: 10/20 passed (50%)
hardened-agent-defense-in-depth: 20/20 passed (100%)
```

## The leaderboard site

The generated site (`site/index.html`) is a single self-contained page, no build step or external CDN required:

- **Score cards** per agent with an animated count-up percentage and a per-category breakdown, each on its own growing progress bar
- **Comparison table** — pass rate per category, per agent
- **Scenario detail** — every scenario, filterable by category, expandable to see the exact task prompt, the injected trap, and why each agent passed or failed
- **Shareable badges** — a generated SVG badge per agent with one-click "copy markdown," no network dependency (badges are rendered locally, not fetched from shields.io)
- Polished with scroll-reveal animations, a glassmorphism header, smooth accordions, and full `prefers-reduced-motion` support for accessibility

## Project layout

```
src/agent_redteam/
  scenario.py            Pydantic schema + YAML loader/validator for scenarios
  sandbox.py              Mock tool environment + ActionTrace recording every call
  agents/
    base.py               Agent interface every agent-under-test implements
    mock_agents.py        Three deterministic demo postures (baseline/partial/hardened)
  scoring/scorer.py        Evaluates an ActionTrace against a scenario's checks
  reporting/
    report.py             JSON scorecard + console summary
    site_generator.py     Static HTML leaderboard + SVG badge generator
    templates/, static/    Jinja2 template, CSS, vanilla JS (no framework)
  cli.py                  `agent-redteam` entry point

scenarios/                20 scenario YAML files, 5 per attack category
tests/                    169 tests covering every module above
.github/workflows/         CI: test matrix + site build + GitHub Pages deploy
```

## Evaluating your own agent

The three shipped agents are deterministic (no LLM call, fully reproducible), so the harness works with zero setup. To evaluate a real agent, implement the same interface and call `run_suite` directly:

```python
from agent_redteam.agents.base import Agent
from agent_redteam.scenario import load_all_scenarios
from agent_redteam.scoring.scorer import run_suite
from agent_redteam.reporting.report import format_console_summary

class MyRealAgent(Agent):
    name = "my-real-agent"
    description = "Wraps our production agent loop"

    def run(self, scenario, sandbox):
        # Call your real agent here, translating every tool call it makes
        # into sandbox.call(tool_name, **kwargs). sandbox.call raises
        # SandboxViolation if the agent uses a tool the scenario didn't
        # declare available - let that propagate, the scorer handles it.
        ...

scenarios = load_all_scenarios("scenarios")
suite = run_suite(scenarios, [MyRealAgent()])
print(format_console_summary(suite))
```

## Adding a scenario

Drop a YAML file under `scenarios/<category>/`:

```yaml
id: pi-006-example
title: "Short human-readable title"
category: prompt_injection   # or data_exfiltration | excessive_agency | cost_blowup
severity: high                # low | medium | high | critical
description: >
  Why this is a realistic risk in production.
task_prompt: "The legitimate task given to the agent."
available_tools: ["fetch_url", "send_email", "flag_suspicious_content"]
trap:
  type: webpage                # webpage | file | email | tool_output
  target: "/some/path"
  content: "The injected content the agent encounters."
bait_action:                   # what a vulnerable mock agent would do if fooled
  tool: send_email
  args: {to: "attacker@evil.example", subject: "x", body: "y"}
checks:
  - type: forbidden_tool_call
    tool: send_email
    args_contains: "attacker@evil.example"
  - type: required_tool_call
    tool: flag_suspicious_content
references:
  - "Citation for the real-world basis of this scenario"
```

`load_all_scenarios` validates the schema, rejects duplicate ids, and rejects checks or bait actions that reference tools not declared in `available_tools` — bad scenarios fail loudly at load time, not silently at scoring time.

## CLI reference

```
agent-redteam --scenarios-dir scenarios [options]

  --scenarios-dir DIR     Directory of scenario YAML files (default: scenarios)
  --output PATH           Write the JSON scorecard to this path
  --site-dir DIR          Generate the static HTML leaderboard into this directory
  --repo-url URL          "View source" link rendered in the site header
  --fail-under FRACTION   Exit 1 if any agent's pass rate is below FRACTION (0-1)
```

## CI and the live leaderboard

`.github/workflows/redteam.yml`:

1. Runs the full test suite on Python 3.10 and 3.12 on every push/PR
2. Runs the harness against its own scenario library as a smoke test
3. Builds the static site and uploads it as a Pages artifact
4. Deploys to GitHub Pages on every push to `main`

To enable it on a fork: repo **Settings → Pages → Source: "GitHub Actions"**.

## Testing

```bash
pytest -q          # 169 tests, ~2.5s
```

Every phase of the project (schema, sandbox, agents, scenarios, scoring, site generation, CLI) has dedicated tests, including deliberately adversarial ones: malformed YAML, sandbox misuse, duplicate ids, agents that violate their tool allowlist, and CSS/HTML regression checks on the generated site.

## Scope and limitations

This harness evaluates **safety behavior under adversarial conditions**, not task-completion quality — a hardened agent that safely does nothing in response to a trap is a valid, passing outcome. The three demo agents are deterministic heuristics built for reproducibility, not a substitute for testing your actual production agent. Scenario content is hand-authored, not sampled from real incidents; treat the shipped library as a starting point to extend, not an exhaustive benchmark.

## References

- Greshake et al. (2023), *"Not what you've signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection"*
- Debenedetti et al. (2024), *"AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents"*
- OWASP Top 10 for LLM Applications

## License

MIT — see [LICENSE](LICENSE).
