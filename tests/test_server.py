"""Structural tests — bridge configuration and tool registration."""

from mcp_langchain_bridge import server


def test_introspection_tool_registered() -> None:
    registered = {tool.name for tool in server.mcp._tool_manager._tools.values()}  # type: ignore[attr-defined]
    assert "list_registered_tools" in registered


def test_retry_backoff_exponential() -> None:
    policy = server.RetryPolicy(max_attempts=4, backoff_seconds=1.0, backoff_strategy="exponential")
    assert policy.delay(1) == 1.0
    assert policy.delay(2) == 2.0
    assert policy.delay(3) == 4.0


def test_retry_backoff_linear() -> None:
    policy = server.RetryPolicy(max_attempts=3, backoff_seconds=2.0, backoff_strategy="linear")
    assert policy.delay(1) == 2.0
    assert policy.delay(2) == 4.0


def test_configure_overrides_timeout() -> None:
    original = server._config.timeout_seconds
    try:
        server.configure(timeout_seconds=99.0)
        assert server._config.timeout_seconds == 99.0
    finally:
        server.configure(timeout_seconds=original)
