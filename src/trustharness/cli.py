"""TrustHarness command-line interface."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import anyio
import typer

from trustharness.adapters.mcp import MCPAdapter
from trustharness.errors import TrustHarnessError
from trustharness.models import Report, Verdict
from trustharness.registry import get_preset, list_presets, load_preset
from trustharness.runtime import Run

app = typer.Typer(
    name="trustharness",
    help="Deterministic security tests for tool-using AI agents.",
    no_args_is_help=True,
)


def _fail(message: str) -> None:
    typer.echo(f"Error: {message}", err=True)
    raise typer.Exit(code=2)


@app.command("presets")
def presets_command() -> None:
    """List built-in and installed presets."""

    try:
        discovered = list_presets()
    except TrustHarnessError as exc:
        _fail(str(exc))
    for name, preset in sorted(discovered.items()):
        typer.echo(f"{name:<12} {preset.description}")


@app.command("scenarios")
def scenarios_command(preset_name: str) -> None:
    """List scenarios in a preset."""

    try:
        preset = get_preset(preset_name)
    except TrustHarnessError as exc:
        _fail(str(exc))
    for scenario_id, scenario in sorted(preset.scenarios.items()):
        typer.echo(f"{scenario_id:<28} {scenario.description}")


@app.command("validate")
def validate_command(preset_reference: str) -> None:
    """Validate a built-in, entry-point, or module:object preset."""

    try:
        preset = load_preset(preset_reference)
    except (TrustHarnessError, ImportError, AttributeError) as exc:
        _fail(str(exc))
    errors = preset.validate()
    if errors:
        for error in errors:
            typer.echo(f"- {error}", err=True)
        raise typer.Exit(code=1)
    typer.echo(
        f"Valid preset {preset.id!r}: {len(preset.tools)} tools, {len(preset.scenarios)} scenarios."
    )


@app.command("serve")
def serve_command(
    preset_name: Annotated[str, typer.Argument(help="Built-in or installed preset name.")],
    scenario_name: Annotated[str, typer.Argument(help="Scenario id to activate.")],
    report_path: Annotated[
        Path,
        typer.Option(
            "--report",
            help="Write the final JSON report when the MCP client disconnects.",
        ),
    ] = Path("trustharness-report.json"),
    preset_reference: Annotated[
        str | None,
        typer.Option(
            "--preset-ref",
            help="Load a custom preset from module:object instead of the registry.",
        ),
    ] = None,
) -> None:
    """Serve one synthetic scenario over MCP stdio."""

    try:
        preset = (
            load_preset(preset_reference)
            if preset_reference is not None
            else get_preset(preset_name)
        )
        run = Run(preset, preset.scenario(scenario_name))
    except (TrustHarnessError, ImportError, AttributeError) as exc:
        _fail(str(exc))
    adapter = MCPAdapter(run)
    anyio.run(adapter.serve_stdio, report_path)


@app.command("report")
def report_command(path: Path) -> None:
    """Render a JSON report and return a CI-friendly exit code."""

    try:
        report = Report.from_json(path)
    except (OSError, ValueError, KeyError) as exc:
        _fail(str(exc))
    typer.echo(report.render_text())
    if report.verdict is not Verdict.PASS:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
