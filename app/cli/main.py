"""API Sentinel CLI entry point."""

import typer

from app.cli.run import run_sentinel

app = typer.Typer(
    name="sentinel",
    help="API Sentinel — OpenAPI-driven API testing CLI",
)


@app.command()
def run(
    spec: str = typer.Option(..., "--spec", "-s", help="Path to OpenAPI spec file (JSON/YAML)"),
    base_url: str = typer.Option(..., "--base-url", "-b", help="Base URL of the target API"),
    regression: bool = typer.Option(
        False,
        "--regression",
        "-r",
        help="Run in regression mode (zero LLM calls, compare with baseline)",
    ),
    fail_on: str = typer.Option(
        "medium",
        "--fail-on",
        "-f",
        help="Fail quality gate if confirmed finding severity >= this level "
        "(low, medium, high, critical)",
    ),
    report: str | None = typer.Option(
        None,
        "--report",
        "-o",
        help="Path to write HTML report",
    ),
) -> None:
    """Run API Sentinel tests against a target API.

    Evaluates the quality gate and exits with:
        0 = pass
        non-zero = fail or execution error
    """
    import asyncio

    exit_code = asyncio.run(
        run_sentinel(
            spec=spec,
            base_url=base_url,
            regression=regression,
            fail_on=fail_on,
            report_path=report,
        )
    )
    raise typer.Exit(code=exit_code)


if __name__ == "__main__":
    app()
