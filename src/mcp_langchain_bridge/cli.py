"""Command-line entry point for mcp-langchain-bridge."""

from __future__ import annotations

import sys

import typer
from rich.console import Console

from .server import mcp

app = typer.Typer(add_completion=False, help="Expose any LangChain tool as an MCP server.")
console = Console()


@app.command()
def serve() -> None:
    """Run the MCP server over stdio."""
    mcp.run()


@app.command()
def version() -> None:
    """Print package version."""
    from . import __version__
    console.print(__version__)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
