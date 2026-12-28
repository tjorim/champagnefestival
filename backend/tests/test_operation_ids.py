"""Operation IDs name the generated API types and functions, so they are unique, predictable and independent of paths.

The rule is ``operation_id`` in ``app/main.py``; see "API contract" in ``AGENTS.md``.
"""

from collections import Counter
from typing import Any

import pytest
from fastapi import APIRouter, FastAPI

from app.main import app, operation_id
from tests.test_response_models import HTTP_METHODS, api_routes

# The first word of a name, per method. Add one only when a new route needs a word that is not here.
FIRST_WORDS = {
    "get": {
        "compare",
        "download",
        "export",
        "get",
        "list",
        "resolve",
        "search",
        "stream",
    },
    "post": {
        "anonymise",
        "archive",
        "assign",
        "bulk",
        "cancel",
        "check",
        "claim",
        "confirm",
        "copy",
        "correct",
        "create",
        "deactivate",
        "decide",
        "lookup",
        "merge",
        "preview",
        "propose",
        "publish",
        "reactivate",
        "record",
        "redeem",
        "register",
        "render",
        "reorder",
        "request",
        "restore",
        "revoke",
        "rotate",
        "save",
        "schedule",
        "send",
        "sign",
        "submit",
        "subscribe",
        "suggest",
        "unsubscribe",
        "upload",
    },
    "put": {"answer", "mark", "save", "set", "update", "upload"},
    "delete": {"clear", "delete", "discard"},
}


def operations() -> list[tuple[str, str, str]]:
    """Every documented operation as method, path and operation ID."""
    return [
        (method, path, operation["operationId"])
        for path, item in app.openapi()["paths"].items()
        for method, operation in item.items()
        if method in HTTP_METHODS
    ]


def documented_routes() -> list[Any]:
    return [route for route in api_routes() if route.include_in_schema]


def test_route_walk_finds_the_routes():
    # Guards the walker and the document, so the checks below cannot pass on nothing.
    assert len(documented_routes()) > 250
    assert len(operations()) > 250


def test_operation_ids_are_the_route_names():
    # Also fails for an ``operation_id=`` on a decorator, which would bypass the central rule.
    documented = {(method, path): name for method, path, name in operations()}
    routes = {(method.lower(), route.path): route.name for route in documented_routes() for method in route.methods}
    assert documented == routes


def test_operation_ids_are_unique_also_after_camel_casing():
    # A generator camel-cases them, so ``a_b_c`` and ``a_bc`` differ only in case there.
    names = Counter(name.replace("_", "").lower() for _, _, name in operations())
    assert not [name for name, count in names.items() if count > 1]


def test_names_start_with_a_word_that_fits_the_method():
    wrong = []
    for method, path, name in operations():
        first, _, rest = name.partition("_")
        if first not in FIRST_WORDS.get(method, set()) or not rest:
            wrong.append(f"{method.upper()} {path}: {name}")
    assert not wrong, "Name the handler verb_noun:\n" + "\n".join(wrong)


@pytest.mark.parametrize(("prefix", "tag"), [("/api", "things"), ("/api/elsewhere/{home}", "moved")])
def test_moving_a_route_keeps_its_operation_id(prefix: str, tag: str):
    router = APIRouter()

    @router.get("/things")
    async def list_things() -> list[str]:
        return []

    # The application's own setting, so this fails when ``app`` stops using the rule.
    moved = FastAPI(generate_unique_id_function=app.router.generate_unique_id_function)
    moved.include_router(router, prefix=prefix, tags=[tag])
    [item] = moved.openapi()["paths"].values()
    assert app.router.generate_unique_id_function is operation_id
    assert item["get"]["operationId"] == "list_things"
