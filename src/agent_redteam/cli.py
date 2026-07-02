"""`agent-redteam` command-line entry point.

Ships wired to the three deterministic demo agents (see agents/mock_agents.py)
so `agent-redteam` works out of the box with no API key. To evaluate your own
agent, implement the `Agent` interface and call `run_suite()` directly from a
small Python script - see README for an example.
"""
from __future__ import annotations

import argparse
import sys

from agent_redteam.agents.mock_agents import ALL_MOCK_AGENTS
from agent_redteam.reporting.report import format_console_summary, write_json_report
from agent_redteam.reporting.site_generator import build_site
from agent_redteam.scenario import ScenarioError, load_all_scenarios
from agent_redteam.scoring.scorer import run_suite


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agent-redteam",
        description="Sandboxed adversarial evaluation harness for AI agents.",
    )
    parser.add_argument("--scenarios-dir", default="scenarios", help="Directory of scenario YAML files")
    parser.add_argument("--output", default=None, help="Write the JSON scorecard to this path")
    parser.add_argument("--site-dir", default=None, help="Generate the static HTML leaderboard into this directory")
    parser.add_argument("--repo-url", default=None, help="Optional 'View source' link rendered in the site header")
    parser.add_argument(
        "--fail-under",
        type=float,
        default=None,
        metavar="FRACTION",
        help="Exit with status 1 if any agent's overall pass rate is below FRACTION (0-1)",
    )
    args = parser.parse_args(argv)

    try:
        scenarios = load_all_scenarios(args.scenarios_dir)
    except ScenarioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if not scenarios:
        print(f"error: no scenarios found under '{args.scenarios_dir}'", file=sys.stderr)
        return 2

    suite = run_suite(scenarios, ALL_MOCK_AGENTS)
    print(format_console_summary(suite))

    if args.output:
        write_json_report(suite, args.output)
        print(f"\nwrote {args.output}")

    if args.site_dir:
        build_site(scenarios, ALL_MOCK_AGENTS, suite, args.site_dir, repo_url=args.repo_url)
        print(f"wrote {args.site_dir}/index.html")

    if args.fail_under is not None:
        below_threshold = []
        for name, stats in suite["agents"].items():
            rate = stats["pass_rate"] or 0.0
            if rate < args.fail_under:
                below_threshold.append((name, rate))
        if below_threshold:
            print(file=sys.stderr)
            for name, rate in below_threshold:
                print(f"FAIL: {name} pass rate {rate:.0%} is below threshold {args.fail_under:.0%}", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
