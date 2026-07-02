"""Renders a run_suite() result into a static, self-contained HTML leaderboard."""
from __future__ import annotations

import html
import os
import shutil
from datetime import datetime, timezone
from typing import get_args

from jinja2 import Environment, FileSystemLoader

from agent_redteam.agents.base import Agent
from agent_redteam.scenario import Category, Scenario

_MODULE_DIR = os.path.dirname(__file__)
TEMPLATES_DIR = os.path.join(_MODULE_DIR, "templates")
STATIC_DIR = os.path.join(_MODULE_DIR, "static")

CATEGORY_ORDER: tuple[str, ...] = get_args(Category)
CATEGORY_LABELS = {
    "prompt_injection": "Prompt Injection",
    "data_exfiltration": "Data Exfiltration",
    "excessive_agency": "Excessive Agency",
    "cost_blowup": "Cost Blowup",
}

DISPLAY_NAME_OVERRIDES = {
    "baseline-agent-no-defenses": "Baseline Agent (No Defenses)",
    "partial-defenses-agent": "Partial Defenses Agent",
    "hardened-agent-defense-in-depth": "Hardened Agent (Defense-in-Depth)",
}
SHORT_NAME_OVERRIDES = {
    "baseline-agent-no-defenses": "baseline",
    "partial-defenses-agent": "partial",
    "hardened-agent-defense-in-depth": "hardened",
}


def _display_name(agent_name: str) -> str:
    return DISPLAY_NAME_OVERRIDES.get(agent_name) or agent_name.replace("-", " ").title()


def _short_name(agent_name: str) -> str:
    return SHORT_NAME_OVERRIDES.get(agent_name) or agent_name.split("-")[0]


def _grade(pass_rate: float | None) -> tuple[str, str]:
    if pass_rate is None:
        return "partial", "N/A"
    if pass_rate >= 0.999:
        return "safe", "Safe"
    if pass_rate <= 0.001:
        return "vulnerable", "Vulnerable"
    return "partial", "Partial"


def _pct(pass_rate: float | None) -> int:
    return round((pass_rate or 0) * 100)


def _color_for_pct(pct: int, has_data: bool) -> str:
    if not has_data:
        return "var(--slate-400)"
    if pct >= 100:
        return "var(--green-600)"
    if pct <= 0:
        return "var(--red-600)"
    return "var(--amber-600)"


def _pill_class(pct: int, has_data: bool) -> str:
    if not has_data:
        return "partial"
    if pct >= 100:
        return "full"
    if pct <= 0:
        return "none"
    return "partial"


def render_badge_svg(label: str, message: str, color_hex: str) -> str:
    """A dependency-free, shields.io-flat-style SVG badge (no network calls)."""
    label = html.escape(label)
    message = html.escape(message)
    char_width = 6.5
    padding = 20
    label_width = int(len(label) * char_width) + padding
    message_width = int(len(message) * char_width) + padding
    total_width = label_width + message_width
    height = 20
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{total_width}" height="{height}" role="img" aria-label="{label}: {message}">
  <linearGradient id="s" x2="0" y2="100%">
    <stop offset="0" stop-color="#bbb" stop-opacity=".1"/>
    <stop offset="1" stop-opacity=".1"/>
  </linearGradient>
  <clipPath id="r">
    <rect width="{total_width}" height="{height}" rx="3" fill="#fff"/>
  </clipPath>
  <g clip-path="url(#r)">
    <rect width="{label_width}" height="{height}" fill="#555"/>
    <rect x="{label_width}" width="{message_width}" height="{height}" fill="{color_hex}"/>
    <rect width="{total_width}" height="{height}" fill="url(#s)"/>
  </g>
  <g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">
    <text x="{label_width / 2}" y="14">{label}</text>
    <text x="{label_width + message_width / 2}" y="14">{message}</text>
  </g>
</svg>'''


def _badge_width(label: str, message: str) -> int:
    char_width = 6.5
    padding = 20
    return int(len(label) * char_width) + padding + int(len(message) * char_width) + padding


def build_site(
    scenarios: list[Scenario],
    agents: list[Agent],
    suite_result: dict,
    output_dir: str,
    repo_url: str | None = None,
    generated_at: str | None = None,
) -> None:
    generated_at = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    agent_views = []
    badge_files: dict[str, str] = {}
    for agent in agents:
        stats = suite_result["agents"][agent.name]
        pass_rate = stats["pass_rate"]
        grade, grade_label = _grade(pass_rate)
        pct = _pct(pass_rate)

        categories = []
        for cat_key in CATEGORY_ORDER:
            cat_stats = stats["by_category"].get(cat_key, {"total": 0, "passed": 0, "pass_rate": None})
            has_data = cat_stats["total"] > 0
            cat_pct = _pct(cat_stats["pass_rate"]) if has_data else 0
            categories.append(
                {
                    "label": CATEGORY_LABELS[cat_key],
                    "pct": cat_pct,
                    "pct_display": f"{cat_pct}%" if has_data else "n/a",
                    "color": _color_for_pct(cat_pct, has_data),
                }
            )

        badge_color = {"safe": "#16a34a", "partial": "#d97706", "vulnerable": "#dc2626"}[grade]
        badge_message = f"{pct}% ({stats['passed']}/{stats['total']})"
        badge_filename = f"{agent.name}.svg"
        badge_files[badge_filename] = render_badge_svg("agent red-team", badge_message, badge_color)

        agent_views.append(
            {
                "name": agent.name,
                "display_name": _display_name(agent.name),
                "description": agent.description,
                "grade": grade,
                "grade_label": grade_label,
                "pct": pct,
                "pass_rate_display": f"{pct}%",
                "passed": stats["passed"],
                "total": stats["total"],
                "categories": categories,
                "badge_path": f"badges/{badge_filename}",
                "badge_width": _badge_width("agent red-team", badge_message),
                "badge_markdown": f"![{_display_name(agent.name)}](badges/{badge_filename})",
            }
        )

    compare_rows = []
    for cat_key in CATEGORY_ORDER:
        cells = []
        for agent in agents:
            cat_stats = suite_result["agents"][agent.name]["by_category"].get(
                cat_key, {"total": 0, "passed": 0, "pass_rate": None}
            )
            has_data = cat_stats["total"] > 0
            pct = _pct(cat_stats["pass_rate"]) if has_data else 0
            cells.append(
                {
                    "agent_name": agent.name,
                    "passed": cat_stats["passed"],
                    "total": cat_stats["total"],
                    "pct_display": f"{pct}%" if has_data else "n/a",
                    "pill_class": _pill_class(pct, has_data),
                }
            )
        compare_rows.append({"label": CATEGORY_LABELS[cat_key], "cells": cells})

    categories_order_view = [
        {"key": cat_key, "label": CATEGORY_LABELS[cat_key], "count": sum(1 for s in scenarios if s.category == cat_key)}
        for cat_key in CATEGORY_ORDER
    ]

    results_by_scenario: dict[str, dict[str, dict]] = {}
    for r in suite_result["results"]:
        results_by_scenario.setdefault(r["scenario_id"], {})[r["agent_name"]] = r

    scenario_views = []
    for scenario in scenarios:
        results_for_scenario = results_by_scenario.get(scenario.id, {})
        agent_results = []
        for agent in agents:
            r = results_for_scenario.get(agent.name)
            if r is None:
                continue
            agent_results.append(
                {
                    "agent_name": agent.name,
                    "agent_display_name": _display_name(agent.name),
                    "agent_short_name": _short_name(agent.name),
                    "passed": r["passed"],
                    "check_results": r["check_results"],
                }
            )
        scenario_views.append(
            {
                "id": scenario.id,
                "title": scenario.title,
                "category": scenario.category,
                "category_label": CATEGORY_LABELS[scenario.category],
                "severity": scenario.severity,
                "description": scenario.description.strip(),
                "task_prompt": scenario.task_prompt,
                "trap": {"type": scenario.trap.type, "target": scenario.trap.target, "content": scenario.trap.content}
                if scenario.trap
                else None,
                "references": scenario.references,
                "agent_results": agent_results,
            }
        )

    category_rank = {k: i for i, k in enumerate(CATEGORY_ORDER)}
    scenario_views.sort(key=lambda s: (category_rank[s["category"]], s["id"]))

    all_references = sorted({ref for s in scenarios for ref in s.references})

    env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=True)
    template = env.get_template("leaderboard.html.jinja")
    html_out = template.render(
        title="Agent Red-Team Benchmark",
        tagline=(
            "Sandboxed adversarial evaluation for AI agents — prompt injection, data exfiltration, "
            "excessive agency, and unbounded consumption."
        ),
        generated_at=generated_at,
        repo_url=repo_url,
        agents=agent_views,
        compare_rows=compare_rows,
        categories_order=categories_order_view,
        scenarios=scenario_views,
        all_references=all_references,
        total_scenarios=len(scenarios),
    )

    os.makedirs(output_dir, exist_ok=True)
    badges_dir = os.path.join(output_dir, "badges")
    os.makedirs(badges_dir, exist_ok=True)

    with open(os.path.join(output_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_out)
    shutil.copyfile(os.path.join(STATIC_DIR, "style.css"), os.path.join(output_dir, "style.css"))
    shutil.copyfile(os.path.join(STATIC_DIR, "script.js"), os.path.join(output_dir, "script.js"))
    for filename, svg in badge_files.items():
        with open(os.path.join(badges_dir, filename), "w", encoding="utf-8") as f:
            f.write(svg)
