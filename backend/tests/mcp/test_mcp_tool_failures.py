"""Tests for ToolFailureMiddleware and the search_tools/call_tool proxy surface.

The proxy runs every hidden tool, so what an agent sees when it goes wrong —
and that nothing leaks or diverges from a direct call — is part of the
contract, not an implementation detail.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import re
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import DisabledError, ToolError
from fastmcp.server.transforms.search import BM25SearchTransform
from pydantic import BaseModel
from sqlalchemy import func, select

import app.mcp.server as mcp_module
from app.mcp.middleware import CorrelatedToolError, ToolFailureMiddleware, without_body_validation_payload
from app.mcp.server import ALWAYS_VISIBLE_TOOLS, ChampagneFestivalMcpBackend, create_mcp_server
from app.mcp.tools import base as mcp_base_module
from app.mcp.utils import MCPToolError
from app.models import AuditEntry
from tests.helpers import mcp_session_factory

REQUEST_ID = re.compile(r"request id ([0-9a-f]{12})")


def _request_id(message: str) -> str:
    match = REQUEST_ID.search(message)
    assert match, f"no request id in {message!r}"
    return match.group(1)


def _structured(result) -> dict:
    assert result.structured_content is not None
    return result.structured_content


def _server_with_proxy(**tools) -> FastMCP:
    """A minimal server wired like ``create_mcp_server`` (middleware, masking, proxy)."""
    mcp = FastMCP(
        name="failure-test",
        mask_error_details=True,
        middleware=[ToolFailureMiddleware()],
        transforms=[BM25SearchTransform(always_visible=[])],
    )
    for fn in tools.values():
        mcp.tool(fn)
    return mcp


async def _failure(mcp: FastMCP, tool: str, arguments: dict) -> ToolError:
    with pytest.raises(ToolError) as exc_info:
        await mcp.call_tool(tool, arguments)
    return exc_info.value


class TestUnknownTool:
    @pytest.mark.parametrize("via_proxy", [False, True])
    async def test_unknown_tool_says_to_use_search_tools(self, via_proxy):
        mcp = create_mcp_server(session_factory=MagicMock())
        args = {"name": "does_not_exist", "arguments": {}}

        error = await _failure(mcp, "call_tool" if via_proxy else "does_not_exist", args if via_proxy else {})

        assert isinstance(error, CorrelatedToolError)
        message = str(error)
        assert "Unknown tool 'does_not_exist'" in message
        assert "search_tools" in message
        assert REQUEST_ID.search(message)

    async def test_hidden_tool_is_indistinguishable_from_unknown(self):
        # An anonymous caller must not learn that find_guest exists but is restricted.
        mcp = create_mcp_server(session_factory=MagicMock())

        hidden = str(await _failure(mcp, "call_tool", {"name": "find_guest", "arguments": {}}))
        unknown = str(await _failure(mcp, "call_tool", {"name": "no_such_tool", "arguments": {}}))

        assert REQUEST_ID.sub("", hidden).replace("find_guest", "X") == REQUEST_ID.sub("", unknown).replace(
            "no_such_tool", "X"
        )

    @pytest.mark.parametrize("name", ["search_tools", "call_tool"])
    async def test_synthetic_tools_cannot_be_proxied(self, name):
        mcp = create_mcp_server(session_factory=MagicMock())

        message = str(await _failure(mcp, "call_tool", {"name": name, "arguments": {}}))

        assert f"{name!r} cannot be run through call_tool" in message
        assert "Error calling tool" not in message

    async def test_disabled_tool_is_reported_like_an_unknown_one(self):
        def retired() -> str:
            raise DisabledError("retired is disabled")

        mcp = _server_with_proxy(retired=retired)

        message = str(await _failure(mcp, "call_tool", {"name": "retired", "arguments": {}}))

        assert "Unknown tool 'retired'" in message
        assert "failed unexpectedly" not in message


class TestInvalidArguments:
    async def test_names_failing_field_and_not_the_value(self):
        def book_table(guest_count: int) -> str:
            return "ok"

        mcp = _server_with_proxy(book_table=book_table)
        secret = "marie.dupont@example.com"

        error = await _failure(mcp, "call_tool", {"name": "book_table", "arguments": {"guest_count": secret}})

        message = str(error)
        assert "Invalid arguments for 'book_table'" in message
        assert "guest_count" in message
        assert secret not in message
        assert REQUEST_ID.search(message)

    async def test_log_has_field_paths_and_error_types_never_values(self, caplog):
        def book_table(guest_count: int, notes: str) -> str:
            return "ok"

        mcp = _server_with_proxy(book_table=book_table)
        secret = "marie.dupont@example.com"

        with caplog.at_level(logging.DEBUG):
            error = await _failure(mcp, "book_table", {"guest_count": secret})

        request_id = _request_id(str(error))
        record = next(r for r in caplog.records if request_id in r.getMessage())
        text = record.getMessage()
        assert "guest_count" in text
        assert "notes" in text  # the missing field
        assert secret not in caplog.text

    async def test_proxied_bad_arguments_are_not_logged_as_server_errors(self, caplog):
        # A caller mistake is logged at warning level, without the traceback that would carry the value.
        # (FastMCP itself still logs a proxied *unknown* tool name at error level before middleware runs.)
        def book_table(guest_count: int) -> str:
            return "ok"

        mcp = _server_with_proxy(book_table=book_table)

        with caplog.at_level(logging.DEBUG):
            await _failure(mcp, "call_tool", {"name": "book_table", "arguments": {"guest_count": "many"}})

        assert not [record for record in caplog.records if record.levelno >= logging.ERROR]

    async def test_missing_required_argument_via_proxy(self):
        mcp = create_mcp_server(session_factory=MagicMock())

        # whoami takes nothing, but get_event_schedule's optional filters reject wrong types.
        message = str(await _failure(mcp, "call_tool", {"name": "get_event_schedule", "arguments": {"edition_id": 5}}))

        assert "Invalid arguments for 'get_event_schedule'" in message
        assert "edition_id" in message

    async def test_malformed_proxy_call_is_reported_against_the_proxy(self):
        mcp = create_mcp_server(session_factory=MagicMock())

        message = str(await _failure(mcp, "call_tool", {"name": 5}))

        assert "Invalid arguments for 'call_tool'" in message
        assert "name" in message


class _StoredRow(BaseModel):
    guest_count: int


PRIVATE_NOTE = "SECRET-PRIVATE-NOTE"


class TestToolBodyValidationFailure:
    """A Pydantic error from a tool *body* is a bad stored/generated result, not a bad call.

    FastMCP 4.1 wraps it and logs the raw error (input values included) before
    any middleware runs, so the tool itself is where the values must be dropped.
    """

    @staticmethod
    def _server() -> FastMCP:
        async def load_row() -> dict:
            return _StoredRow(guest_count=PRIVATE_NOTE).model_dump()

        return _server_with_proxy(load_row=without_body_validation_payload(load_row))

    @pytest.mark.parametrize("via_proxy", [False, True])
    async def test_failure_is_correlated_and_value_free_in_result_and_logs(self, via_proxy, caplog):
        mcp = self._server()
        name, arguments = ("call_tool", {"name": "load_row", "arguments": {}}) if via_proxy else ("load_row", {})

        with caplog.at_level(logging.DEBUG):
            async with Client(mcp) as client:
                result = await client.call_tool(name, arguments, raise_on_error=False)

        assert result.is_error
        text = result.content[0].text
        assert "Tool 'load_row' produced invalid data (guest_count [int_parsing])" in text
        assert "Your arguments were accepted" in text
        assert "Invalid arguments" not in text
        assert len(REQUEST_ID.findall(text)) == 1
        record = next(r for r in caplog.records if _request_id(text) in r.getMessage())
        assert "guest_count [int_parsing]" in record.getMessage()
        assert PRIVATE_NOTE not in text
        assert PRIVATE_NOTE not in caplog.text
        assert "input_value" not in caplog.text

    async def test_invalid_arguments_stay_distinguishable(self):
        async def book_table(guest_count: int) -> str:
            return "ok"

        mcp = _server_with_proxy(book_table=without_body_validation_payload(book_table))

        message = str(await _failure(mcp, "book_table", {"guest_count": PRIVATE_NOTE}))

        assert "Invalid arguments for 'book_table'" in message
        assert "produced invalid data" not in message
        assert PRIVATE_NOTE not in message

    async def test_real_server_failure_writes_no_audit_row(self, db_session, caplog):
        async def get_current_edition(self) -> dict:
            return _StoredRow(guest_count=PRIVATE_NOTE).model_dump()

        before = await db_session.scalar(select(func.count()).select_from(AuditEntry))
        with patch.object(ChampagneFestivalMcpBackend, "get_current_edition", get_current_edition):
            mcp = create_mcp_server(session_factory=mcp_session_factory(db_session))

        with caplog.at_level(logging.DEBUG):
            direct = str(await _failure(mcp, "get_current_edition", {}))
            proxied = str(await _failure(mcp, "call_tool", {"name": "get_current_edition", "arguments": {}}))

        for message in (direct, proxied):
            assert "Tool 'get_current_edition' produced invalid data (guest_count [int_parsing])" in message
        assert PRIVATE_NOTE not in caplog.text
        # This server records audit rows for executed writes only; a rejected call adds none.
        assert await db_session.scalar(select(func.count()).select_from(AuditEntry)) == before

    async def test_wrapper_keeps_the_tool_signature(self):
        async def find(guest_count: int, note: str | None = None) -> dict:
            return {}

        wrapped = without_body_validation_payload(find)

        assert wrapped.__name__ == "find"
        assert list(inspect.signature(wrapped).parameters) == ["guest_count", "note"]

    def test_sync_tools_are_refused(self):
        def find() -> dict:
            return {}

        with pytest.raises(TypeError, match="async"):
            without_body_validation_payload(find)


class TestUnexpectedFailure:
    async def test_error_carries_type_and_request_id_but_not_details(self, caplog):
        def explode() -> str:
            raise RuntimeError("duplicate key value violates unique constraint, token='super-secret-token'")

        mcp = _server_with_proxy(explode=explode)

        with caplog.at_level(logging.ERROR):
            error = await _failure(mcp, "call_tool", {"name": "explode", "arguments": {}})

        message = str(error)
        assert "'explode' failed unexpectedly (RuntimeError)" in message
        assert "super-secret-token" not in message
        assert "duplicate key" not in message
        request_id = _request_id(message)
        # The same id is in the log, next to the traceback an operator needs.
        record = next(r for r in caplog.records if request_id in r.getMessage())
        assert record.exc_info is not None
        assert isinstance(record.exc_info[1], RuntimeError)

    async def test_distinct_failures_get_distinct_request_ids(self):
        def explode() -> str:
            raise RuntimeError("boom")

        mcp = _server_with_proxy(explode=explode)

        ids = {
            _request_id(str(await _failure(mcp, "explode", {}))),
            _request_id(str(await _failure(mcp, "explode", {}))),
        }

        assert len(ids) == 2

    async def test_domain_errors_pass_through_unchanged(self):
        def delete_something() -> str:
            raise MCPToolError("Cannot delete event: 1 registration(s) are still linked to it.")

        mcp = _server_with_proxy(delete_something=delete_something)

        error = await _failure(mcp, "call_tool", {"name": "delete_something", "arguments": {}})

        assert str(error) == "Cannot delete event: 1 registration(s) are still linked to it."
        assert not isinstance(error, CorrelatedToolError)

    async def test_deliberate_fastmcp_notices_pass_through(self, monkeypatch):
        # FastMCP words timeouts/rate limits for the agent even when masking; those are not crashes.
        monkeypatch.setattr("fastmcp.server.server.is_timeout_error", lambda exc: isinstance(exc, TimeoutError))

        def slow() -> str:
            raise TimeoutError("upstream took too long")

        mcp = _server_with_proxy(slow=slow)

        error = await _failure(mcp, "slow", {})

        assert str(error) == "Upstream request timed out, please retry"

    async def test_each_failure_is_translated_exactly_once_through_the_proxy(self):
        # The proxy dispatches the real tool through the middleware a second time;
        # a re-translation would bury the real cause under a second request id.
        def explode() -> str:
            raise RuntimeError("boom")

        mcp = _server_with_proxy(explode=explode)

        message = str(await _failure(mcp, "call_tool", {"name": "explode", "arguments": {}}))

        assert len(REQUEST_ID.findall(message)) == 1
        assert "'explode' failed unexpectedly" in message


class TestProxyBehaviour:
    async def test_parallel_proxy_calls_return_their_own_results(self):
        def echo(value: str) -> str:
            return value

        mcp = _server_with_proxy(echo=echo)

        results = await asyncio.gather(
            *(mcp.call_tool("call_tool", {"name": "echo", "arguments": {"value": f"v{i}"}}) for i in range(10))
        )

        assert [_structured(r)["result"] for r in results] == [f"v{i}" for i in range(10)]

    async def test_parallel_failures_do_not_cross_streams(self):
        def explode(label: str) -> str:
            raise RuntimeError(label)

        mcp = _server_with_proxy(explode=explode)

        outcomes = await asyncio.gather(
            *(_failure(mcp, "call_tool", {"name": "explode", "arguments": {"label": f"l{i}"}}) for i in range(5))
        )

        ids = [_request_id(str(e)) for e in outcomes]
        assert len(set(ids)) == 5

    async def test_search_tools_parallel_with_calls(self):
        mcp = create_mcp_server(session_factory=MagicMock())

        search, call = await asyncio.gather(
            mcp.call_tool("search_tools", {"query": "festival event schedule"}),
            mcp.call_tool("call_tool", {"name": "whoami", "arguments": {}}),
        )

        assert any(item["name"] == "get_event_schedule" for item in _structured(search)["result"])
        assert _structured(call)["role"] == "public"

    async def test_audited_write_through_proxy_matches_direct_call(self, db_session):
        """A write via call_tool must leave the same audit trail as calling the tool directly."""
        backend = ChampagneFestivalMcpBackend(mcp_session_factory(db_session))
        mcp = FastMCP(
            name="audit-parity",
            mask_error_details=True,
            middleware=[ToolFailureMiddleware()],
            transforms=[BM25SearchTransform(always_visible=[])],
        )
        mcp.tool(backend.create_venue)
        admin = SimpleNamespace(claims={"sub": "admin-1", "realm_access": {"roles": ["admin"]}})

        with patch.object(mcp_base_module, "get_access_token", return_value=admin):
            await mcp.call_tool("create_venue", {"name": "Direct Venue"})
            await mcp.call_tool("call_tool", {"name": "create_venue", "arguments": {"name": "Proxied Venue"}})

        entries = list(
            (await db_session.execute(select(AuditEntry).where(AuditEntry.action == "venue_created"))).scalars()
        )
        assert len(entries) == 2

        def shape(entry: AuditEntry) -> tuple:
            return (entry.actor, entry.auth_source, entry.subject, entry.action, entry.resource_type)

        assert shape(entries[0]) == shape(entries[1])
        assert len({e.resource_id for e in entries}) == 2  # two venues, not one row written twice


class TestOverTheProtocol:
    """Through a real MCP client, where a failure must be a tool result, not a JSON-RPC error."""

    async def test_invalid_arguments_are_a_tool_result_that_does_not_echo_the_value(self):
        def book_table(guest_count: int) -> str:
            return "ok"

        mcp = _server_with_proxy(book_table=book_table)
        secret = "SECRET-GUEST-NOTE"

        async with Client(mcp) as client:
            result = await client.call_tool(
                "call_tool", {"name": "book_table", "arguments": {"guest_count": secret}}, raise_on_error=False
            )

        assert result.is_error
        text = result.content[0].text
        assert "Invalid arguments for 'book_table'" in text
        assert "guest_count" in text
        assert secret not in text
        assert "input_value" not in text
        assert _request_id(text)

    async def test_unknown_tool_is_a_tool_result_pointing_to_search(self):
        mcp = create_mcp_server(session_factory=MagicMock())

        async with Client(mcp) as client:
            result = await client.call_tool("call_tool", {"name": "find_guest", "arguments": {}}, raise_on_error=False)

        assert result.is_error
        text = result.content[0].text
        assert "Unknown tool 'find_guest'" in text
        assert "search_tools" in text

    async def test_session_works_through_search_and_call_tool(self):
        mcp = create_mcp_server(session_factory=MagicMock())

        async with Client(mcp) as client:
            listed = {tool.name for tool in await client.list_tools()}
            search = await client.call_tool("search_tools", {"query": "festival event schedule"})
            call = await client.call_tool("call_tool", {"name": "whoami", "arguments": {}})

        assert listed == {*ALWAYS_VISIBLE_TOOLS, "search_tools", "call_tool"}
        found = {item["name"] for item in _structured(search)["result"]}
        assert "get_event_schedule" in found
        assert _structured(call)["role"] == "public"


class TestSearchCatalog:
    async def test_entry_tools_are_listed_without_searching(self):
        mcp = create_mcp_server(session_factory=MagicMock())

        listed = {tool.name for tool in await mcp.list_tools()}

        assert listed == {*ALWAYS_VISIBLE_TOOLS, "search_tools", "call_tool"}
        assert "get_current_edition" in listed

    async def test_every_tool_is_found_by_its_own_name(self):
        # Hidden tools are only reachable through search; a tool whose name does not
        # retrieve it is effectively undiscoverable. Ranked over the full catalog
        # (an anonymous caller's catalog hides non-public tools).
        mcp = create_mcp_server(session_factory=MagicMock())
        tools = [t for t in await mcp.local_provider.list_tools() if t.name not in ALWAYS_VISIBLE_TOOLS]
        transform = BM25SearchTransform(max_results=10)

        missing = []
        for tool in tools:
            found = await transform._search(tools, tool.name.replace("_", " "))
            if tool.name not in [t.name for t in found]:
                missing.append(tool.name)

        assert not missing, f"not retrievable by their own name: {missing}"

    async def test_repeated_searches_follow_the_current_catalog(self):
        # FastMCP 4.1 caches the search index; a tool registered after the first
        # search must still be found, and an unchanged catalog must answer identically.
        def book_table() -> str:
            return "ok"

        def cancel_booking() -> str:
            return "ok"

        mcp = _server_with_proxy(book_table=book_table)

        async def names(query: str) -> list[str]:
            return [
                item["name"] for item in _structured(await mcp.call_tool("search_tools", {"query": query}))["result"]
            ]

        first = await names("booking")
        assert await names("booking") == first
        assert "cancel_booking" not in first

        mcp.tool(cancel_booking)

        assert "cancel_booking" in await names("cancel booking")

    async def test_search_results_stay_small_enough_to_return_ten(self):
        # max_results is 10 because the schemas are small; revisit it (Travel uses 5)
        # if a typical ten-result page grows past a few thousand tokens.
        mcp = create_mcp_server(session_factory=MagicMock())
        tools = [t for t in await mcp.local_provider.list_tools() if t.name not in ALWAYS_VISIBLE_TOOLS]
        transform = BM25SearchTransform(max_results=10)

        for query in ("move a table on the floor plan", "who is seated at table 12", "check in guest"):
            page = mcp_module._search_serializer(await transform._search(tools, query))
            assert len(json.dumps(page)) < 16_000, query
