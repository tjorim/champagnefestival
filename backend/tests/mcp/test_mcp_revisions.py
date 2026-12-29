"""Conflict-safe MCP writes (#1889): a stale update or delete changes nothing and returns the current record."""

from __future__ import annotations

import asyncio
from datetime import date
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.mcp.capabilities import TOOL_EFFECT_WRITE, tool_effect
from app.mcp.server import ChampagneFestivalMcpBackend, create_mcp_server
from app.mcp.tools import base as mcp_base_module
from app.models import (
    AlbumPhoto,
    AuditEntry,
    PaymentTransaction,
    Person,
    PhotoRendition,
    Policy,
    Product,
    WaitlistEntry,
)
from app.schemas import PollSelectionItem
from app.services import record_revision
from tests.helpers import (
    TABLE_TYPE_PAYLOAD,
    _create_event,
    _create_layout_prerequisites,
    _create_venue,
    mcp_session_factory,
    requires_postgres,
)
from tests.mcp_fakes import make_access_token

pytestmark = pytest.mark.anyio

EDITION = "edition-revisions"
STALE = "0" * 32


async def _ok(response):
    assert response.status_code < 300, response.text
    return response.json()


@pytest.fixture
def mcp(db_session):
    """Call a tool as an admin on rows read afresh, as every request does with its own session."""
    backend = ChampagneFestivalMcpBackend(mcp_session_factory(db_session))
    token = make_access_token(["admin"])
    token.claims["sub"] = "mcp-admin"

    async def call(tool: str, *args, **kwargs):
        db_session.expunge_all()
        with patch.object(mcp_base_module, "get_access_token", return_value=token):
            return await getattr(backend, tool)(*args, **kwargs)

    return call


@pytest.fixture
async def ids(client, db_session) -> dict[str, str]:
    event = await _create_event(client, edition_id=EDITION)
    db_session.add(Product(id="champ", event_id=event["id"], name_nl="Brut", price=30, category="champagne"))
    await db_session.commit()
    layout = await _create_layout_prerequisites(client, event_id=event["id"])
    table_type = {**TABLE_TYPE_PAYLOAD, "venue_id": await _create_venue(client)}
    table_type_id = (await _ok(await client.post("/api/table-types", json=table_type)))["id"]
    table = {"name": "T1", "x": 10, "y": 10, "table_type_id": table_type_id, "layout_id": layout}
    table_id = (await _ok(await client.post("/api/tables", json=table)))["id"]
    area = {"layout_id": layout, "label": "Bar", "x": 10, "y": 10}
    area_id = (await _ok(await client.post("/api/areas", json=area)))["id"]
    person = await _ok(await client.post("/api/people", json={"name": "Guest"}))
    booking = {
        "person_id": person["id"],
        "event_id": event["id"],
        "guest_count": 2,
        "order_items": [{"product_id": "champ", "quantity": 1}],
    }
    registration = await _ok(await client.post("/api/registrations/admin", json=booking))
    return {
        "edition": EDITION,
        "event": event["id"],
        "layout": layout,
        "table": table_id,
        "area": area_id,
        "registration": registration["id"],
    }


async def _read(mcp, family: str, record_id: str) -> dict:
    if family == "registration":
        return (await mcp("get_guest_registration", record_id))["registration"]
    return await mcp(f"get_{family}", record_id)


async def _audit_count(db_session) -> int:
    return await db_session.scalar(select(func.count()).select_from(AuditEntry))


UPDATES = [
    ("edition", {"month": "april"}, {"month": "october"}),
    ("event", {"title_nl": "Nieuw"}, {"title_nl": "Ouder"}),
    ("table", {"x": 25}, {"x": 30.5}),
    ("area", {"label": "Toog"}, {"label": "Podium"}),
    ("registration", {"notes": "First"}, {"notes": "Second"}),
]


@pytest.mark.parametrize(("family", "first", "second"), UPDATES)
async def test_a_stale_update_changes_nothing_and_returns_the_current_record(
    db_session, mcp, ids, family, first, second
):
    record_id = ids[family]
    read = await _read(mcp, family, record_id)
    updated = await mcp(f"update_{family}", record_id, read["revision"], **first)
    audited = await _audit_count(db_session)

    conflict = await mcp(f"update_{family}", record_id, read["revision"], **second)

    assert conflict["outcome"] == "revision_conflict"
    [(field, value)] = first.items()
    assert conflict["current"][field] == value
    # The write answer, the conflict and a later read all name the same revision.
    current = conflict["current"]["revision"]
    assert current != read["revision"]
    assert updated["revision"] == current == (await _read(mcp, family, record_id))["revision"]
    assert await _audit_count(db_session) == audited

    # The current revision lets the same change through.
    retried = await mcp(f"update_{family}", record_id, current, **second)
    assert "outcome" not in retried
    [(field, value)] = second.items()
    assert retried[field] == value


@pytest.mark.parametrize("family", ["edition", "event", "layout", "table", "area", "registration"])
async def test_a_stale_delete_deletes_nothing(db_session, mcp, ids, family):
    audited = await _audit_count(db_session)

    conflict = await mcp(f"delete_{family}", ids[family], STALE)

    assert conflict["outcome"] == "revision_conflict"
    assert conflict["current"]["id"] == ids[family]
    assert conflict["current"]["revision"] == (await _read(mcp, family, ids[family]))["revision"]
    assert await _audit_count(db_session) == audited


async def test_a_current_revision_deletes(mcp, ids):
    for family in ("area", "table", "layout", "registration", "event", "edition"):
        read = await _read(mcp, family, ids[family])
        assert await mcp(f"delete_{family}", ids[family], read["revision"]) == {"deleted": True, "id": ids[family]}


@pytest.mark.parametrize(("family", "listing"), [("table", "tables"), ("area", "areas"), ("layout", "layouts")])
async def test_lists_carry_the_same_revision(mcp, ids, family, listing):
    [row] = (await mcp(f"list_{listing}"))[listing]
    assert row["revision"] == (await _read(mcp, family, ids[family]))["revision"]


async def test_registration_reads_agree_and_only_admins_get_the_revision(db_session, mcp, ids):
    [listed] = (await mcp("list_registrations"))["registrations"]
    ledger = await mcp("list_payment_transactions", ids["registration"])
    read = await _read(mcp, "registration", ids["registration"])
    assert listed["revision"] == ledger["revision"] == read["revision"]

    backend = ChampagneFestivalMcpBackend(mcp_session_factory(db_session))
    with patch.object(mcp_base_module, "get_access_token", return_value=make_access_token(["volunteer"])):
        assert "revision" not in (await backend.get_guest_registration(ids["registration"]))["registration"]


async def test_changes_to_child_rows_make_the_parent_stale(client, mcp, ids):
    """None of these touches the parent's ``updated_at``."""
    registration, layout, edition = [
        await _read(mcp, family, ids[family]) for family in ("registration", "layout", "edition")
    ]
    allocation = {"table_id": ids["table"], "guest_count": 2, "exclusive": False}
    await _ok(await client.put(f"/api/registrations/{ids['registration']}", json={"allocations": [allocation]}))
    seated = await _read(mcp, "layout", ids["layout"])
    await _ok(await client.put(f"/api/tables/{ids['table']}", json={"x": 60}))
    await _ok(await client.put(f"/api/events/{ids['event']}", json={"title_nl": "Anders"}))

    assert (await _read(mcp, "registration", ids["registration"]))["revision"] != registration["revision"]
    assert layout["revision"] != seated["revision"] != (await _read(mcp, "layout", ids["layout"]))["revision"]
    assert (await _read(mcp, "edition", EDITION))["revision"] != edition["revision"]


async def test_the_private_scratchpad_does_not_make_an_edition_stale(client, mcp, ids):
    before = await _read(mcp, "edition", EDITION)
    await _ok(await client.put(f"/api/editions/{EDITION}/scratchpad", json={"content": "Buy ice"}))
    after = await _read(mcp, "edition", EDITION)

    assert after["updated_at"] != before["updated_at"]
    assert after["revision"] == before["revision"]


async def test_a_stale_restore_keeps_the_floor_plan(mcp, ids):
    await mcp("save_layout_revision", ids["layout"], "Before")
    read = await _read(mcp, "layout", ids["layout"])
    table = await _read(mcp, "table", ids["table"])
    await mcp("update_table", ids["table"], table["revision"], x=70)

    conflict = await mcp("restore_layout_revision", ids["layout"], 1, read["revision"])
    assert conflict["outcome"] == "revision_conflict"
    assert [table["x"] for table in conflict["current"]["tables"]] == [70]

    restored = await mcp("restore_layout_revision", ids["layout"], 1, conflict["current"]["revision"])
    assert [table["x"] for table in restored["tables"]] == [10]
    assert restored["revision"] == (await _read(mcp, "layout", ids["layout"]))["revision"]


async def test_a_payment_on_a_changed_booking_is_not_recorded_but_a_retry_replays(db_session, mcp, ids):
    async def pay(amount, revision, key):
        return await mcp(
            "create_payment_transaction", ids["registration"], amount, "2026-12-01", revision, idempotency_key=key
        )

    read = await mcp("list_payment_transactions", ids["registration"])
    paid = await pay(10, read["revision"], "key-1")
    assert float(paid["amount"]) == 10

    conflict = await pay(20, read["revision"], "key-2")
    assert conflict["outcome"] == "revision_conflict"
    assert conflict["current"]["amount_paid"] == 10
    # The first payment made its own revision stale; repeating it still answers with the original.
    assert (await pay(10, read["revision"], "key-1"))["id"] == paid["id"]
    assert await db_session.scalar(select(func.count()).select_from(PaymentTransaction)) == 1

    ledger = await mcp("list_payment_transactions", ids["registration"])
    assert ledger["revision"] == conflict["current"]["revision"]
    assert float((await pay(20, ledger["revision"], "key-2"))["amount"]) == 20


NOT_COVERED = {
    # Moves an open booking forward only; repeating it changes nothing.
    "check_in",
    # One flag or pointer that the caller names in full; repeating it changes nothing.
    "archive_organization",
    "archive_room",
    "archive_stamp_card_type",
    "archive_table_type",
    "archive_venue",
    "restore_organization",
    "restore_room",
    "restore_stamp_card_type",
    "restore_table_type",
    "restore_venue",
    "deactivate_member",
    "deactivate_volunteer",
    "reactivate_member",
    "reactivate_volunteer",
    "mark_waitlist_entry_handled",
    "select_stamp_card_type",
    "set_maintenance_mode",
    "set_stamp_reward_handed_out",
    "cancel_signage_video_export",
    "revoke_integration_client",
    # Refused once the proposal was decided or replaced.
    "decide_organization_change",
    # Replaces the key, whatever it was.
    "rotate_integration_client",
    # Must name exactly the records that exist, and changes only their order.
    "reorder_album_photos",
    "reorder_announcements",
    "reorder_faq_items",
    "reorder_poll_options",
    "reorder_poll_questions",
    "reorder_press_kit_items",
    "reorder_signage_slides",
    # Adds a snapshot of the layout as it is.
    "save_layout_revision",
}


async def test_every_write_tool_requires_the_revision_or_is_listed():
    tools = {
        tool.name: tool for tool in await create_mcp_server(session_factory=MagicMock()).local_provider.list_tools()
    }
    creates = ("create_", "bulk_create_", "copy_")
    writes = {name for name in tools if tool_effect(name) == TOOL_EFFECT_WRITE and not name.startswith(creates)}
    writes |= {"create_payment_transaction"}
    covered = {name for name, tool in tools.items() if "expected_revision" in tool.parameters["properties"]}

    assert covered == writes - NOT_COVERED
    assert writes >= NOT_COVERED
    # It creates as well as replaces, and refuses to replace without one.
    for name in covered - {"save_stamp_card_type"}:
        assert "expected_revision" in tools[name].parameters["required"], name
    assert "expected_duplicate_revision" in tools["merge_people"].parameters["required"]


@pytest.fixture
async def records(mcp, ids) -> dict[str, tuple]:
    """One record of every other type, as the arguments that name it."""
    event = ids["event"]
    venue = (await mcp("create_venue", "Hal"))["id"]
    empty_venue = (await mcp("create_venue", "Leeg"))["id"]
    question = await mcp("create_poll_question", EDITION, "meals", title_nl="Eten")
    channel = (await mcp("create_signage_channel", "hall", "Hall", EDITION))["id"]
    layers = [{"id": key, "kind": "binding", "binding": key} for key in ("logo", "name", "sponsor", "title", "text")]
    template = (await mcp("create_signage_template", "Default", layers=layers))["id"]
    unused = (await mcp("create_signage_template", "Unused"))["id"]
    slide = (await mcp("create_signage_slide", channel, template, "notice", content={"text": "Welkom"}))["id"]
    await mcp("create_event_category", "cellar_visit", label_nl="Proeverij")
    await mcp("create_product_category", "glassware", label_nl="Glas")
    news = {"title_nl": "Pers", "outlet": "Krant", "published_on": date(2026, 1, 2), "url": "https://example.com/a"}
    return {
        "venue": (empty_venue,),
        "room": ((await mcp("create_room", "Zaal", venue, 10, 10))["id"],),
        "table_type": ((await mcp("create_table_type", "Rond", venue, 4, 1, 1))["id"],),
        "product": ((await mcp("create_product", event, 5, "champagne", name_nl="Glas"))["id"],),
        "event_category": ("cellar_visit",),
        "product_category": ("glassware",),
        "faq_item": ((await mcp("create_faq_item", question_nl="Wat?", answer_nl="Dit."))["id"],),
        "news_item": ((await mcp("create_news_item", **news))["id"],),
        "press_kit_item": ((await mcp("create_press_kit_item", title_nl="Logo"))["id"],),
        "photo_album": ((await mcp("create_photo_album", EDITION, title_nl="Foto's"))["id"],),
        "announcement": ((await mcp("create_announcement", text_nl="Let op"))["id"],),
        "organization": ((await mcp("create_organization", "Huis"))["id"],),
        "person": ((await mcp("create_person", "Iemand"))["id"],),
        "member": ((await mcp("create_member", "Lid"))["id"],),
        "volunteer": ((await mcp("create_volunteer", "Hulp"))["id"],),
        "poll_question": (question["id"],),
        "poll_option": ((await mcp("create_poll_option", question["id"], label_nl="Soep"))["id"],),
        "signage_slide": (slide,),
        "signage_channel": (channel,),
        "signage_template": (unused,),
        "composed_message": (
            (await mcp("create_composed_message", ["announcement"], title_nl="Titel", body_nl="Tekst"))["id"],
        ),
    }


LISTS = {
    "event_category": "event_categories",
    "product_category": "product_categories",
    "faq_item": "faq_items",
    "news_item": "news_items",
    "press_kit_item": "press_kit_items",
    "announcement": "announcements",
}
CHANGES = {
    "venue": ({"city": "Gent"}, {"city": "Brugge"}),
    "room": ({"name": "Foyer"}, {"name": "Kelder"}),
    "table_type": ({"capacity": 6}, {"capacity": 8}),
    "product": ({"stock": 5}, {"stock": 9}),
    "event_category": ({"label_nl": "Een"}, {"label_nl": "Twee"}),
    "product_category": ({"label_nl": "Een"}, {"label_nl": "Twee"}),
    "faq_item": ({"answer_nl": "Een"}, {"answer_nl": "Twee"}),
    "news_item": ({"outlet": "Een"}, {"outlet": "Twee"}),
    "press_kit_item": ({"title_nl": "Een"}, {"title_nl": "Twee"}),
    "photo_album": ({"title_nl": "Een"}, {"title_nl": "Twee"}),
    "announcement": ({"text_nl": "Een"}, {"text_nl": "Twee"}),
    "organization": ({"name": "Een"}, {"name": "Twee"}),
    "person": ({"notes": "Een"}, {"notes": "Twee"}),
    "member": ({"notes": "Een"}, {"notes": "Twee"}),
    "volunteer": ({"address": "Een"}, {"address": "Twee"}),
    "poll_question": ({"title_nl": "Een"}, {"title_nl": "Twee"}),
    "poll_option": ({"label_nl": "Een"}, {"label_nl": "Twee"}),
    "signage_slide": ({"duration": 20}, {"duration": 30}),
    "signage_channel": ({"name": "Een"}, {"name": "Twee"}),
    "signage_template": ({"name": "Een"}, {"name": "Twee"}),
    "composed_message": ({"title_nl": "Een"}, {"title_nl": "Twee"}),
}


async def _record(mcp, family: str, key) -> dict:
    if family in LISTS:
        rows = (await mcp(f"list_{LISTS[family]}"))[LISTS[family]]
    elif family == "poll_question":
        rows = await mcp("list_poll_questions", EDITION)
    elif family == "poll_option":
        rows = await mcp("list_poll_options", edition_id=EDITION)
    else:
        return await mcp(f"get_{family}", key)
    return next(row for row in rows if row.get("id", row.get("key")) == key)


@pytest.mark.parametrize("family", CHANGES)
async def test_stale_writes_of_every_other_record_change_nothing(db_session, mcp, records, family):
    first, second = CHANGES[family]
    [key] = records[family]
    read = await _record(mcp, family, key)
    updated = await mcp(f"update_{family}", key, read["revision"], **first)
    assert "outcome" not in updated
    audited = await _audit_count(db_session)

    writes = [(f"update_{family}", second)]
    if family not in ("member", "volunteer", "composed_message"):  # these have no delete tool
        writes.append((f"delete_{family}", {}))
    for tool, arguments in writes:
        conflict = await mcp(tool, key, read["revision"], **arguments)
        assert conflict["outcome"] == "revision_conflict", tool
        assert conflict["current"] == await _record(mcp, family, key), tool
    [(field, value)] = first.items()
    assert conflict["current"][field] == value
    current = conflict["current"]["revision"]
    assert read["revision"] != current == updated["revision"]
    assert await _audit_count(db_session) == audited

    for tool, arguments in writes:
        done = await mcp(tool, key, current, **arguments)
        assert "outcome" not in done, tool
        current = done.get("revision")


async def test_lists_and_reads_of_the_other_records_agree(mcp, ids, records):
    listed = {
        "venue": (await mcp("list_venues"))["venues"],
        "room": (await mcp("list_rooms"))["rooms"],
        "table_type": (await mcp("list_table_types"))["table_types"],
        "product": await mcp("list_products", ids["event"]),
        "photo_album": (await mcp("list_photo_albums"))["photo_albums"],
        "organization": (await mcp("list_organizations"))["organizations"],
        "member": (await mcp("list_members"))["members"],
        "volunteer": (await mcp("list_volunteers"))["volunteers"],
        "signage_channel": (await mcp("list_signage_channels"))["channels"],
        "signage_template": (await mcp("list_signage_templates"))["templates"],
        "signage_slide": (await mcp("list_signage_slides"))["slides"],
        "composed_message": (await mcp("list_composed_messages"))["messages"],
    }
    for family, rows in listed.items():
        [key] = records[family]
        row = next(row for row in rows if row["id"] == key)
        assert row["revision"] == (await _record(mcp, family, key))["revision"], family
    # A member is the same record through both tools.
    member = await mcp("get_person", records["member"][0])
    assert member["revision"] == (await _record(mcp, "member", records["member"][0]))["revision"]


async def test_an_answer_or_booking_makes_what_would_be_deleted_with_it_stale(client, mcp, ids, records):
    [volunteer], [option], [person] = records["volunteer"], records["poll_option"], records["person"]
    families = ("poll_question", "poll_option", "person")
    before = [(await _record(mcp, family, *records[family]))["revision"] for family in families]
    product = await _record(mcp, "product", "champ")

    [order] = [
        row for row in (await mcp("list_poll_orders", EDITION))["volunteers"] if row["volunteer_id"] == volunteer
    ]
    picks = [PollSelectionItem(option_id=option, quantity=2)]
    saved = await mcp("set_volunteer_poll_order", EDITION, volunteer, order["revision"], selections=picks)
    booking = {"person_id": person, "event_id": ids["event"], "guest_count": 1}
    booking["order_items"] = [{"product_id": "champ", "quantity": 1}]
    await _ok(await client.post("/api/registrations/admin", json=booking))

    after = [(await _record(mcp, family, *records[family]))["revision"] for family in families]
    assert all(old != new for old, new in zip(before, after, strict=True))
    # A booking only changes how many are reserved, which is not a change to the product.
    booked = await _record(mcp, "product", "champ")
    assert booked["reserved_quantity"] != product["reserved_quantity"]
    assert booked["revision"] == product["revision"]

    # Answers replace each other as a whole, so they have a revision of their own.
    conflict = await mcp("set_volunteer_poll_order", EDITION, volunteer, order["revision"])
    assert conflict["outcome"] == "revision_conflict"
    assert conflict["current"]["revision"] == saved["revision"]
    assert conflict["current"]["selections"] == [{"option_id": option, "quantity": 2}]


async def test_an_identity_number_changes_the_revision_but_cannot_be_derived_from_it(db_session, mcp, records):
    [volunteer] = records["volunteer"]
    read = await mcp("get_volunteer", volunteer)
    updated = await mcp("update_volunteer", volunteer, read["revision"], eid_document_number="592-1234567-89")
    assert updated["revision"] != read["revision"]
    person = await db_session.get(Person, volunteer)
    content = record_revision._content(person)
    assert not {"national_register_number", "eid_document_number"} & set(content)


async def test_merging_checks_both_people(mcp, records):
    [person], [duplicate] = records["person"], records["member"]
    first, second = [(await mcp("get_person", key))["revision"] for key in (person, duplicate)]

    for revisions in ((STALE, second), (first, STALE)):
        conflict = await mcp("merge_people", person, duplicate, *revisions)
        assert conflict["outcome"] == "revision_conflict"
        assert conflict["current"]["person"]["revision"] == first
        assert conflict["current"]["duplicate"]["revision"] == second

    merged = await mcp("merge_people", person, duplicate, first, second)
    assert merged["roles"] == ["member"]
    assert merged["revision"] == (await mcp("get_person", person))["revision"]


async def test_a_policy_draft_is_only_published_as_it_was_read(db_session, mcp):
    db_session.add(Policy(key="privacy", title_nl="Privacy"))
    await db_session.commit()
    await mcp("create_policy_draft", "privacy")
    [draft] = (await mcp("get_policy", "privacy"))["versions"]
    edited = await mcp("update_policy_draft", "privacy", draft["revision"], content_nl="# Beleid")

    for tool in ("update_policy_draft", "discard_policy_draft", "publish_policy_draft"):
        conflict = await mcp(tool, "privacy", draft["revision"])
        assert conflict["outcome"] == "revision_conflict", tool
        assert conflict["current"]["versions"] == [edited], tool

    published = await mcp("publish_policy_draft", "privacy", edited["revision"])
    assert published["status"] == "published"
    [listed] = (await mcp("list_policies"))["policies"][0]["versions"]
    assert listed["revision"] == published["revision"] != edited["revision"]


async def test_a_message_is_only_sent_as_it_was_read(mcp, records):
    [message] = records["composed_message"]
    read = await mcp("get_composed_message", message)
    edited = await mcp("update_composed_message", message, read["revision"], title_nl="Anders")

    conflict = await mcp("schedule_composed_message", message, read["revision"])
    assert conflict["outcome"] == "revision_conflict"
    assert conflict["current"]["state"] == "draft"
    assert (await mcp("schedule_composed_message", message, edited["revision"]))["state"] == "scheduled"


async def test_photos_have_their_own_revision(db_session, mcp, records):
    [album] = records["photo_album"]
    renditions = [PhotoRendition(width=480, height=320, file="a.webp", size_bytes=1)]
    photo = {"position": 0, "width": 480, "height": 320, "size_bytes": 1, "source_sha256": "x"}
    db_session.add(AlbumPhoto(id="photo-1", album_id=album, renditions=renditions, **photo))
    await db_session.commit()
    before = await mcp("get_photo_album", album)
    [read] = before["photos"]
    updated = await mcp("update_album_photo", album, "photo-1", read["revision"], alt_nl="Glazen")

    for tool in ("update_album_photo", "delete_album_photo"):
        conflict = await mcp(tool, album, "photo-1", read["revision"])
        assert conflict["outcome"] == "revision_conflict", tool
        assert conflict["current"] == updated, tool
    # Deleting the album deletes the photo, so its new text makes the album stale too.
    assert (await mcp("delete_photo_album", album, before["revision"]))["outcome"] == "revision_conflict"
    assert (await mcp("delete_album_photo", album, "photo-1", updated["revision"]))["deleted"] is True


async def test_waitlist_stamp_card_types_and_settings(db_session, mcp, ids):
    entry = WaitlistEntry(id="wait-1", product_id="champ", name="Gast", email="g@example.com", client_ip="192.0.2.1")
    db_session.add(entry)
    await db_session.commit()
    [read] = (await mcp("list_waitlist_entries"))["entries"]
    await mcp("mark_waitlist_entry_handled", "wait-1")
    conflict = await mcp("delete_waitlist_entry", "wait-1", read["revision"])
    assert conflict["current"]["handled_at"] is not None
    assert (await mcp("delete_waitlist_entry", "wait-1", conflict["current"]["revision"]))["deleted"] is True

    card = await mcp("save_stamp_card_type", "Kaart", 5, "Fles")
    with pytest.raises(ValueError, match="expected_revision"):
        await mcp("save_stamp_card_type", "Kaart", 6, "Fles", type_id=card["id"])
    replace = {"type_id": card["id"], "expected_revision": card["revision"]}
    assert (await mcp("save_stamp_card_type", "Kaart", 6, "Fles", **replace))["box_count"] == 6
    conflict = await mcp("save_stamp_card_type", "Kaart", 7, "Fles", **replace)
    assert conflict["outcome"] == "revision_conflict"
    assert [conflict["current"]] == await mcp("list_stamp_card_types")

    settings = await mcp("get_settings")
    changed = await mcp("set_member_indicators", settings["revision"], member_limit=100)
    conflict = await mcp("set_member_indicators", settings["revision"], member_limit=50)
    assert conflict["outcome"] == "revision_conflict"
    assert conflict["current"] == changed == await mcp("get_settings")


async def _race(engine, writes) -> list[str]:
    backend = ChampagneFestivalMcpBackend(async_sessionmaker(engine, expire_on_commit=False))
    with patch.object(mcp_base_module, "get_access_token", return_value=make_access_token(["admin"])):
        results = await asyncio.wait_for(
            asyncio.gather(*(getattr(backend, tool)(*args, **change) for tool, args, change in writes)), timeout=10
        )
    return sorted(result.get("outcome", "saved") for result in results)


@requires_postgres("row locks decide which concurrent write sees the other")
@pytest.mark.parametrize("family", CHANGES)
async def test_concurrent_writes_of_every_other_record_let_one_through(engine, db_session, mcp, records, family):
    [key] = records[family]
    revision = (await _record(mcp, family, key))["revision"]
    await db_session.rollback()

    writes = [(f"update_{family}", (key, revision), change) for change in CHANGES[family]]
    assert await _race(engine, writes) == ["revision_conflict", "saved"]


@requires_postgres("row locks decide which concurrent write sees the other")
@pytest.mark.parametrize(("family", "first", "second"), UPDATES)
async def test_concurrent_writes_with_one_revision_let_one_through(engine, db_session, mcp, ids, family, first, second):
    read = await _read(mcp, family, ids[family])
    await db_session.rollback()  # `get_table` locks its row until the request ends
    writes = [(f"update_{family}", (ids[family], read["revision"]), change) for change in (first, second)]
    assert await _race(engine, writes) == ["revision_conflict", "saved"]
