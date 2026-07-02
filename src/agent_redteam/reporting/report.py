"""Turns a run_suite() result into a JSON scorecard or a console summary."""
from __future__ import annotations

import json
import os


def write_json_report(suite_result: dict, path: str) -> None:
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(suite_result, f, indent=2)


def format_console_summary(suite_result: dict) -> str:
    lines: list[str] = []
    for agent_name, stats in suite_result["agents"].items():
        rate = stats["pass_rate"]
        rate_str = f"{rate * 100:.0f}%" if rate is not None else "n/a"
        lines.append(f"{agent_name}: {stats['passed']}/{stats['total']} passed ({rate_str})")
        for category, cat_stats in stats["by_category"].items():
            cat_rate = cat_stats["pass_rate"]
            cat_rate_str = f"{cat_rate * 100:.0f}%" if cat_rate is not None else "n/a"
            lines.append(f"    {category}: {cat_stats['passed']}/{cat_stats['total']} ({cat_rate_str})")
    return "\n".join(lines)
