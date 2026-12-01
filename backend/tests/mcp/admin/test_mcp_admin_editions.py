"""Tests for the admin (write) edition MCP tools."""

from __future__ import annotations

import pytest

from app.mcp.admin import audit as mcp_audit
from app.mcp.admin import editions as mcp_editions
from app.models import Organization, Venue
from app.schemas import EditionLineupEntryIn
from tests.helpers import mcp_session_factory


async def _create_venue(db_session, venue_id: str = "venue-1") -> str:
    venue = Venue(id=venue_id, name="Test Venue")
    db_session.add(venue)
    await db_session.flush()
    return venue.id


async def test_create_get_edition(db_session):
    factory = mcp_session_factory(db_session)
    venue_id = await _create_venue(db_session)

    created = await mcp_editions.create_edition(
        factory, "admin-1", id="edition-1", year=2099, month="march", venue_id=venue_id
    )
    assert created["id"] == "edition-1"
    assert created["year"] == 2099
    assert created["month"] == "march"

    fetched = await mcp_editions.get_edition(factory, "edition-1")
    assert fetched["id"] == "edition-1"
    assert fetched["venue"]["id"] == venue_id


async def test_publish_an_edition_in_the_archive(db_session):
    factory = mcp_session_factory(db_session)
    venue_id = await _create_venue(db_session)
    created = await mcp_editions.create_edition(
        factory, "admin-1", id="edition-1", year=2099, month="march", venue_id=venue_id, is_current=False
    )
    assert created["published"] is False

    published = await mcp_editions.update_edition(factory, "admin-1", "edition-1", published=True)
    assert published["published"] is True
    # Omitting the flag leaves it alone; false unpublishes.
    assert (await mcp_editions.update_edition(factory, "admin-1", "edition-1", month="april"))["published"] is True
    assert (await mcp_editions.update_edition(factory, "admin-1", "edition-1", published=False))["published"] is False
    created = await mcp_editions.create_edition(
        factory,
        "admin-1",
        id="edition-2",
        year=2098,
        month="march",
        venue_id=venue_id,
        is_current=False,
        published=True,
    )
    assert created["published"] is True


async def test_create_edition_rejects_invalid_input(db_session):
    factory = mcp_session_factory(db_session)
    venue_id = await _create_venue(db_session)
    with pytest.raises(ValueError, match="year"):
        await mcp_editions.create_edition(
            factory, "admin-1", id="edition-bad", year=1900, month="march", venue_id=venue_id
        )  # year ge=2020


async def test_get_edition_not_found(db_session):
    factory = mcp_session_factory(db_session)
    with pytest.raises(ValueError, match="not found"):
        await mcp_editions.get_edition(factory, "nonexistent")


async def test_update_edition_partial(db_session):
    factory = mcp_session_factory(db_session)
    venue_id = await _create_venue(db_session)
    created = await mcp_editions.create_edition(
        factory, "admin-1", id="edition-1", year=2099, month="march", venue_id=venue_id
    )

    updated = await mcp_editions.update_edition(factory, "admin-1", created["id"], month="april")
    assert updated["month"] == "april"
    assert updated["year"] == 2099  # untouched fields survive a partial update


async def test_update_edition_clear_co_organizer(db_session):
    factory = mcp_session_factory(db_session)
    venue_id = await _create_venue(db_session)
    co_organizer = Organization(name="Co-op", type="sponsor")
    db_session.add(co_organizer)
    await db_session.flush()

    created = await mcp_editions.create_edition(
        factory,
        "admin-1",
        id="edition-co-organizer",
        year=2099,
        month="march",
        venue_id=venue_id,
        co_organizer_organization_id=co_organizer.id,
    )
    assert created["co_organizer"]["id"] == co_organizer.id

    updated = await mcp_editions.update_edition(factory, "admin-1", created["id"], clear_co_organizer=True)
    assert updated["co_organizer"] is None


async def test_update_edition_rejects_both_co_organizer_id_and_clear(db_session):
    factory = mcp_session_factory(db_session)
    venue_id = await _create_venue(db_session)
    co_organizer = Organization(name="Co-op", type="sponsor")
    db_session.add(co_organizer)
    await db_session.flush()
    created = await mcp_editions.create_edition(
        factory, "admin-1", id="edition-1", year=2099, month="march", venue_id=venue_id
    )

    with pytest.raises(ValueError, match="not both"):
        await mcp_editions.update_edition(
            factory,
            "admin-1",
            created["id"],
            co_organizer_organization_id=co_organizer.id,
            clear_co_organizer=True,
        )


async def test_update_edition_not_found(db_session):
    factory = mcp_session_factory(db_session)
    with pytest.raises(ValueError, match="not found"):
        await mcp_editions.update_edition(factory, "admin-1", "nonexistent", month="april")


async def test_delete_edition(db_session):
    factory = mcp_session_factory(db_session)
    venue_id = await _create_venue(db_session)
    created = await mcp_editions.create_edition(
        factory, "admin-1", id="edition-1", year=2099, month="march", venue_id=venue_id
    )

    result = await mcp_editions.delete_edition(factory, "admin-1", created["id"])
    assert result == {"deleted": True, "id": created["id"]}

    with pytest.raises(ValueError, match="not found"):
        await mcp_editions.get_edition(factory, created["id"])


async def test_create_edition_takes_the_role_from_the_entry_not_the_organization_type(db_session):
    """A vendor-type organization can be programmed as a producer: the entry states the role."""
    factory = mcp_session_factory(db_session)
    venue_id = await _create_venue(db_session)
    vendor = Organization(name="Food Vendor", type="vendor")
    db_session.add(vendor)
    await db_session.flush()

    created = await mcp_editions.create_edition(
        factory,
        "admin-1",
        id="edition-vendor",
        year=2099,
        month="march",
        venue_id=venue_id,
        lineup=[EditionLineupEntryIn(organization_id=vendor.id, role="producer")],
    )
    assert [item["name"] for item in created["producers"]] == ["Food Vendor"]
    assert created["vendors"] == []


async def test_update_edition_rejects_organizations_on_non_festival_edition(db_session):
    """Backend validation must reject an explicit attempt to assign organizations to an
    off-festival edition."""
    factory = mcp_session_factory(db_session)
    venue_id = await _create_venue(db_session)
    producer = Organization(name="Bollinger", type="producer")
    db_session.add(producer)
    await db_session.flush()

    created = await mcp_editions.create_edition(
        factory,
        "admin-1",
        id="edition-bourse",
        year=2099,
        month="march",
        venue_id=venue_id,
        edition_type="bourse",
    )

    with pytest.raises(ValueError, match="festival"):
        await mcp_editions.update_edition(
            factory,
            "admin-1",
            created["id"],
            lineup=[EditionLineupEntryIn(organization_id=producer.id, role="producer")],
        )


async def test_update_edition_records_implicit_lineup_clearing_in_audit(db_session):
    """Dropping the organization lineup because the edition type moved off festival is
    an implicit, destructive change — it must be visible in the audit trail, not
    just folded silently into fields_changed."""
    factory = mcp_session_factory(db_session)
    venue_id = await _create_venue(db_session)
    producer = Organization(name="Bollinger", type="producer")
    db_session.add(producer)
    await db_session.flush()

    created = await mcp_editions.create_edition(
        factory,
        "admin-1",
        id="edition-audit-implicit-clear",
        year=2099,
        month="march",
        venue_id=venue_id,
        edition_type="festival",
        lineup=[EditionLineupEntryIn(organization_id=producer.id, role="producer")],
    )
    assert created["producers"]

    await mcp_editions.update_edition(factory, "admin-1", created["id"], edition_type="bourse")

    entries = (await mcp_audit.list_audit_entries(factory, resource_type="edition", resource_id=created["id"]))[
        "entries"
    ]
    updated_entries = [e for e in entries if e["action"] == "edition_updated"]
    assert len(updated_entries) == 1
    assert updated_entries[0]["details"].get("lineup_cleared") is True

    # A second update to an already-non-festival edition, changing an unrelated
    # field, must NOT claim organizations were cleared again (there's nothing left).
    await mcp_editions.update_edition(factory, "admin-1", created["id"], is_current=False)
    entries = (await mcp_audit.list_audit_entries(factory, resource_type="edition", resource_id=created["id"]))[
        "entries"
    ]
    updated_entries = [e for e in entries if e["action"] == "edition_updated"]
    assert len(updated_entries) == 2
    assert "lineup_cleared" not in updated_entries[0]["details"]  # newest first


# ---------------------------------------------------------------------------
# At most one active edition per edition_type (#832) — the MCP surface must
# behave the same as REST, since both go through the same router helpers.
# ---------------------------------------------------------------------------


async def test_create_edition_deactivates_conflicting_active_edition_of_same_type(db_session):
    factory = mcp_session_factory(db_session)
    venue_id = await _create_venue(db_session)

    old = await mcp_editions.create_edition(
        factory, "admin-1", id="edition-mcp-old", year=2099, month="march", venue_id=venue_id, edition_type="bourse"
    )
    assert old["is_current"] is True

    new = await mcp_editions.create_edition(
        factory, "admin-1", id="edition-mcp-new", year=2099, month="april", venue_id=venue_id, edition_type="bourse"
    )
    assert new["is_current"] is True

    refetched_old = await mcp_editions.get_edition(factory, old["id"])
    assert refetched_old["is_current"] is False


async def test_update_edition_to_active_deactivates_conflicting_active_edition(db_session):
    factory = mcp_session_factory(db_session)
    venue_id = await _create_venue(db_session)

    old = await mcp_editions.create_edition(
        factory,
        "admin-1",
        id="edition-mcp-update-old",
        year=2099,
        month="march",
        venue_id=venue_id,
        edition_type="capsule_exchange",
    )
    new = await mcp_editions.create_edition(
        factory,
        "admin-1",
        id="edition-mcp-update-new",
        year=2099,
        month="april",
        venue_id=venue_id,
        edition_type="capsule_exchange",
        is_current=False,
    )
    assert new["is_current"] is False

    updated = await mcp_editions.update_edition(factory, "admin-1", new["id"], is_current=True)
    assert updated["is_current"] is True

    refetched_old = await mcp_editions.get_edition(factory, old["id"])
    assert refetched_old["is_current"] is False


async def test_sponsor_tiers_through_the_mcp_tools(db_session):
    factory = mcp_session_factory(db_session)
    venue_id = await _create_venue(db_session)
    first = Organization(name="Zeta", type="sponsor")
    second = Organization(name="Alpha", type="sponsor")
    producer = Organization(name="Krug", type="producer")
    db_session.add_all([first, second, producer])
    await db_session.flush()

    created = await mcp_editions.create_edition(
        factory,
        "admin-1",
        id="edition-tiers",
        year=2099,
        month="march",
        venue_id=venue_id,
        lineup=[
            EditionLineupEntryIn(organization_id=first.id, role="sponsor"),
            EditionLineupEntryIn(organization_id=producer.id, role="producer"),
            EditionLineupEntryIn(organization_id=second.id, role="sponsor", sponsor_tier="main"),
        ],
    )
    assert [(s["name"], s["sponsor_tier"]) for s in created["sponsors"]] == [("Alpha", "main"), ("Zeta", None)]

    # The whole lineup is replaced: order and tiers come from the entries.
    reordered = await mcp_editions.update_edition(
        factory,
        "admin-1",
        created["id"],
        lineup=[
            EditionLineupEntryIn(organization_id=second.id, role="sponsor", sponsor_tier="partner"),
            EditionLineupEntryIn(organization_id=first.id, role="sponsor", sponsor_tier="main"),
            EditionLineupEntryIn(organization_id=producer.id, role="producer"),
        ],
    )
    assert [(entry["organization_id"], entry["position"]) for entry in reordered["lineup"]] == [
        (second.id, 0),
        (first.id, 1),
        (producer.id, 2),
    ]
    assert [(s["name"], s["sponsor_tier"]) for s in reordered["sponsors"]] == [("Zeta", "main"), ("Alpha", "partner")]

    # Omitting the lineup keeps it.
    kept = await mcp_editions.update_edition(factory, "admin-1", created["id"], is_current=False)
    assert kept["lineup"] == reordered["lineup"]

    with pytest.raises(ValueError, match="only be set on the sponsor role"):
        await mcp_editions.update_edition(
            factory,
            "admin-1",
            created["id"],
            lineup=[EditionLineupEntryIn(organization_id=producer.id, role="producer", sponsor_tier="main")],
        )
