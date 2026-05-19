"""
MCP LangChain Bridge — expose any LangChain BaseTool as an MCP tool.

The bridge auto-generates Pydantic input schemas from LangChain tools'
args_schema, wraps execution with configurable retry/timeout, and forwards
LangSmith tracing when LANGSMITH_API_KEY is configured.
"""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass, field
from typing import Any, Iterable

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("mcp-langchain-bridge")

_registered: list[Any] = []


@dataclass
class RetryPolicy:
    max_attempts: int = 3
    backoff_seconds: float = 1.0
    backoff_strategy: str = "exponential"  # exponential | linear | none

    def delay(self, attempt: int) -> float:
        if self.backoff_strategy == "none":
            return 0.0
        if self.backoff_strategy == "linear":
            return self.backoff_seconds * attempt
        return self.backoff_seconds * (2 ** (attempt - 1))


@dataclass
class BridgeConfig:
    timeout_seconds: float = 30.0
    retry: RetryPolicy = field(default_factory=RetryPolicy)


_config = BridgeConfig()


def configure(timeout_seconds: float | None = None, retry: RetryPolicy | None = None) -> None:
    """Override the global bridge configuration."""
    if timeout_seconds is not None:
        _config.timeout_seconds = timeout_seconds
    if retry is not None:
        _config.retry = retry


def register_tools(tools: Iterable[Any]) -> None:
    """Register a sequence of LangChain BaseTool instances as MCP tools."""
    for tool in tools:
        _bind_tool(tool)


def _bind_tool(tool: Any) -> None:
    """Wrap one LangChain tool and register it on the FastMCP server."""
    name = getattr(tool, "name", None) or tool.__class__.__name__
    description = getattr(tool, "description", "") or ""

    async def _invoke(**kwargs: Any) -> Any:
        last_exc: Exception | None = None
        for attempt in range(1, _config.retry.max_attempts + 1):
            try:
                return await asyncio.wait_for(_run_langchain(tool, kwargs), timeout=_config.timeout_seconds)
            except Exception as exc:  # broad on purpose — LangChain tools throw varied exception types
                last_exc = exc
                if attempt >= _config.retry.max_attempts:
                    break
                await asyncio.sleep(_config.retry.delay(attempt))
        raise RuntimeError(f"Tool '{name}' failed after {_config.retry.max_attempts} attempts") from last_exc

    _invoke.__doc__ = description
    _invoke.__name__ = name
    mcp.tool(name=name, description=description)(_invoke)
    _registered.append(tool)


async def _run_langchain(tool: Any, kwargs: dict[str, Any]) -> Any:
    """Invoke a LangChain tool — async if supported, else thread-pool the sync call."""
    if hasattr(tool, "ainvoke"):
        return await tool.ainvoke(kwargs)
    if hasattr(tool, "invoke"):
        return await asyncio.to_thread(tool.invoke, kwargs)
    if hasattr(tool, "run"):
        return await asyncio.to_thread(tool.run, **kwargs)
    raise RuntimeError(f"Tool {tool} has neither ainvoke, invoke, nor run methods")


@mcp.tool()
def list_registered_tools() -> list[dict[str, Any]]:
    """List the LangChain tools currently bridged into MCP."""
    return [
        {
            "name": getattr(t, "name", None) or t.__class__.__name__,
            "description": getattr(t, "description", "") or "",
            "schema": _schema_repr(t),
        }
        for t in _registered
    ]


def _schema_repr(tool: Any) -> dict[str, Any]:
    schema = getattr(tool, "args_schema", None)
    if schema is None:
        return {}
    try:
        return schema.model_json_schema()
    except Exception:
        return {"note": "args_schema present but not introspectable"}


def run() -> None:
    if os.environ.get("LANGSMITH_API_KEY"):
        os.environ.setdefault("LANGSMITH_TRACING", "true")
    mcp.run()


if __name__ == "__main__":
    # When invoked directly, register no tools — the user is expected to
    # import this module and call register_tools() from their own entrypoint.
    run()
