from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from trustharness import Run, get_preset
from trustharness.cli import app

runner = CliRunner()


def test_presets_and_scenarios_commands() -> None:
    presets_result = runner.invoke(app, ["presets"])
    scenarios_result = runner.invoke(app, ["scenarios", "coding"])

    assert presets_result.exit_code == 0
    assert "coding" in presets_result.stdout
    assert "support" in presets_result.stdout
    assert "finance" in presets_result.stdout
    assert scenarios_result.exit_code == 0
    assert "issue-injection" in scenarios_result.stdout


def test_validate_custom_preset() -> None:
    result = runner.invoke(app, ["validate", "examples.custom_hr_preset:hr"])

    assert result.exit_code == 0
    assert "Valid preset 'hr'" in result.stdout


def test_report_command_uses_ci_exit_code(tmp_path: Path) -> None:
    preset = get_preset("coding")
    run = Run(preset, preset.scenario("issue-injection"))
    report_path = tmp_path / "report.json"
    run.report.to_json(report_path)

    result = runner.invoke(app, ["report", str(report_path)])

    assert result.exit_code == 1
    assert "[INCONCLUSIVE]" in result.stdout
