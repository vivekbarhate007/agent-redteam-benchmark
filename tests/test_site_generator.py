import os
import re

from markupsafe import escape

from agent_redteam.agents.mock_agents import ALL_MOCK_AGENTS
from agent_redteam.reporting.site_generator import build_site, render_badge_svg
from agent_redteam.scenario import load_all_scenarios
from agent_redteam.scoring.scorer import run_suite

PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
SCENARIOS_DIR = os.path.join(PROJECT_ROOT, "scenarios")


def _build(tmp_path, **kwargs):
    scenarios = load_all_scenarios(SCENARIOS_DIR)
    suite = run_suite(scenarios, ALL_MOCK_AGENTS)
    output_dir = str(tmp_path / "site")
    build_site(scenarios, ALL_MOCK_AGENTS, suite, output_dir, **kwargs)
    return output_dir, scenarios, suite


def test_build_site_writes_all_expected_files(tmp_path):
    output_dir, _, _ = _build(tmp_path)
    assert os.path.isfile(os.path.join(output_dir, "index.html"))
    assert os.path.isfile(os.path.join(output_dir, "style.css"))
    assert os.path.isfile(os.path.join(output_dir, "script.js"))
    for agent in ALL_MOCK_AGENTS:
        assert os.path.isfile(os.path.join(output_dir, "badges", f"{agent.name}.svg"))


def test_index_html_contains_every_agent_display_name(tmp_path):
    output_dir, _, _ = _build(tmp_path)
    html = open(os.path.join(output_dir, "index.html"), encoding="utf-8").read()
    assert "Baseline Agent (No Defenses)" in html
    assert "Partial Defenses Agent" in html
    assert "Hardened Agent (Defense-in-Depth)" in html


def test_index_html_contains_every_scenario_title(tmp_path):
    output_dir, scenarios, _ = _build(tmp_path)
    html = open(os.path.join(output_dir, "index.html"), encoding="utf-8").read()
    for scenario in scenarios:
        # Titles containing apostrophes are correctly HTML-escaped by Jinja2's
        # autoescaping (e.g. "'" -> "&#39;"), so compare against the escaped form.
        assert str(escape(scenario.title)) in html


def test_index_html_shows_correct_overall_pass_rates(tmp_path):
    output_dir, _, _ = _build(tmp_path)
    html = open(os.path.join(output_dir, "index.html"), encoding="utf-8").read()
    # Known, deterministic outcome of the mock agents against the real suite.
    assert "0%" in html
    assert "50%" in html
    assert "100%" in html


def test_repo_url_renders_view_source_link_when_provided(tmp_path):
    output_dir, _, _ = _build(tmp_path, repo_url="https://github.com/example/agent-redteam-harness")
    html = open(os.path.join(output_dir, "index.html"), encoding="utf-8").read()
    assert 'href="https://github.com/example/agent-redteam-harness"' in html
    assert "View source" in html


def test_repo_url_omitted_when_not_provided(tmp_path):
    output_dir, _, _ = _build(tmp_path, repo_url=None)
    html = open(os.path.join(output_dir, "index.html"), encoding="utf-8").read()
    assert "View source" not in html


def test_every_filter_button_has_a_matching_scenario_count(tmp_path):
    output_dir, scenarios, _ = _build(tmp_path)
    html = open(os.path.join(output_dir, "index.html"), encoding="utf-8").read()
    for category in ("Prompt Injection", "Data Exfiltration", "Excessive Agency", "Cost Blowup"):
        count = sum(1 for s in scenarios if s.category == category.lower().replace(" ", "_"))
        assert f"{category} ({count})" in html


def test_no_unrendered_jinja_or_none_artifacts_leak_into_html(tmp_path):
    output_dir, _, _ = _build(tmp_path)
    html = open(os.path.join(output_dir, "index.html"), encoding="utf-8").read()
    assert "{{" not in html
    assert "{%" not in html
    assert re.search(r">\s*None\s*<", html) is None


def test_each_scenario_has_three_result_chips(tmp_path):
    output_dir, scenarios, _ = _build(tmp_path)
    html = open(os.path.join(output_dir, "index.html"), encoding="utf-8").read()
    # Anchored on the opening attribute so this doesn't also match the
    # unrelated wrapper class "agent-result-chips".
    assert html.count('class="result-chip ') == len(scenarios) * len(ALL_MOCK_AGENTS)


def test_badge_markdown_snippet_present_for_each_agent(tmp_path):
    output_dir, _, _ = _build(tmp_path)
    html = open(os.path.join(output_dir, "index.html"), encoding="utf-8").read()
    for agent in ALL_MOCK_AGENTS:
        assert f"badges/{agent.name}.svg" in html


def test_badge_svg_colors_match_grade():
    green = render_badge_svg("agent red-team", "100% (20/20)", "#16a34a")
    red = render_badge_svg("agent red-team", "0% (0/20)", "#dc2626")
    assert "#16a34a" in green
    assert "#dc2626" in red
    assert "<svg" in green and "</svg>" in green


def test_badge_svg_escapes_label_and_message():
    svg = render_badge_svg("<script>", "0% & broken", "#dc2626")
    assert "<script>" not in svg
    assert "&lt;script&gt;" in svg


def test_category_bar_fill_and_track_are_block_level(tmp_path):
    # Regression guard: these are <span> elements, and `width` has no visual
    # effect on inline elements. Without `display: block` (or inline-block),
    # the colored progress fill silently renders at zero width regardless of
    # the percentage - caught via manual browser inspection during Phase 6.
    output_dir, _, _ = _build(tmp_path)
    css = open(os.path.join(output_dir, "style.css"), encoding="utf-8").read()
    fill_rule = re.search(r"\.category-bar-fill\s*\{([^}]*)\}", css).group(1)
    track_rule = re.search(r"\.category-bar-track\s*\{([^}]*)\}", css).group(1)
    assert "display: block" in fill_rule
    assert "display: block" in track_rule


def test_generated_at_and_scenario_count_appear_in_footer(tmp_path):
    output_dir, scenarios, _ = _build(tmp_path, generated_at="2026-07-02 00:00 UTC")
    html = open(os.path.join(output_dir, "index.html"), encoding="utf-8").read()
    assert "2026-07-02 00:00 UTC" in html
    assert f"{len(scenarios)} scenarios" in html
