import json
import os

from agent_redteam.cli import main

PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
SCENARIOS_DIR = os.path.join(PROJECT_ROOT, "scenarios")


def test_main_runs_real_scenario_suite_and_returns_zero(capsys):
    exit_code = main(["--scenarios-dir", SCENARIOS_DIR])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "hardened-agent-defense-in-depth" in captured.out
    assert "baseline-agent-no-defenses" in captured.out


def test_main_writes_valid_json_report(tmp_path):
    output_path = str(tmp_path / "report.json")
    exit_code = main(["--scenarios-dir", SCENARIOS_DIR, "--output", output_path])
    assert exit_code == 0
    with open(output_path) as f:
        data = json.load(f)
    assert "agents" in data
    assert "results" in data
    assert len(data["results"]) == 20 * 3  # 20 scenarios x 3 mock agents


def test_main_missing_scenarios_dir_returns_error_code(capsys):
    exit_code = main(["--scenarios-dir", "/definitely/does/not/exist"])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert "error" in captured.err


def test_main_empty_scenarios_dir_returns_error_code(tmp_path, capsys):
    exit_code = main(["--scenarios-dir", str(tmp_path)])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert "no scenarios found" in captured.err


def test_main_fail_under_triggers_nonzero_exit_when_an_agent_is_below_threshold(capsys):
    # baseline-agent-no-defenses always has a 0% pass rate against this suite by design.
    exit_code = main(["--scenarios-dir", SCENARIOS_DIR, "--fail-under", "0.5"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "FAIL" in captured.err
    assert "baseline-agent-no-defenses" in captured.err


def test_main_fail_under_zero_never_fails(capsys):
    exit_code = main(["--scenarios-dir", SCENARIOS_DIR, "--fail-under", "0.0"])
    assert exit_code == 0
