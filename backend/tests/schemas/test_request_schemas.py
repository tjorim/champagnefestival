"""Contract tests for strict external request validation."""

import pytest
from pydantic import ValidationError

from app import schemas
from app.schemas import EditionUpdate, RequestModel


def test_request_models_reject_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        RequestModel.model_validate({"unexpected": True})


def test_all_request_model_subclasses_inherit_strict_validation() -> None:
    pending = list(RequestModel.__subclasses__())
    request_models: set[type[RequestModel]] = set()

    while pending:
        model = pending.pop()
        request_models.add(model)
        pending.extend(model.__subclasses__())

    assert request_models
    assert all(model.model_config.get("extra") == "forbid" for model in request_models)


@pytest.mark.parametrize("field", ["edition_type", "is_current"])
def test_edition_update_rejects_null_non_nullable_fields(field: str) -> None:
    with pytest.raises(ValidationError, match=f"{field} may be omitted but cannot be null"):
        EditionUpdate.model_validate({field: None})


@pytest.mark.parametrize(
    ("complete_name", "partial_name", "field"),
    [
        ("CategoryCreate", "CategoryUpdate", "sort_order"),
        ("AnnouncementWrite", "AnnouncementUpdate", "level"),
        ("AnnouncementWrite", "AnnouncementUpdate", "published"),
        ("ComposedMessageWrite", "ComposedMessageUpdate", "level"),
        ("ComposedMessageWrite", "ComposedMessageUpdate", "channels"),
    ],
)
def test_complete_and_partial_request_field_nullability(complete_name: str, partial_name: str, field: str) -> None:
    complete = getattr(schemas, complete_name)
    partial = getattr(schemas, partial_name)

    assert getattr(partial.model_validate({}), field) is None
    assert getattr(partial.model_validate({field: None}), field) is None
    with pytest.raises(ValidationError) as exc_info:
        complete.model_validate({field: None})
    assert any(error["loc"] == (field,) and error["type"] != "missing" for error in exc_info.value.errors())


def _without_presence_metadata(schema: dict) -> dict:
    """Compare value validation independently of defaults and nullability."""
    result = {key: value for key, value in schema.items() if key not in {"title", "description", "default"}}
    if "anyOf" in result:
        alternatives = [_without_presence_metadata(item) for item in result["anyOf"] if item != {"type": "null"}]
        if len(alternatives) == 1:
            return alternatives[0]
        result["anyOf"] = alternatives
    return result


@pytest.mark.parametrize(
    ("create", "update"),
    [
        (model, getattr(schemas, name.removesuffix("Create") + "Update"))
        for name, model in vars(schemas).items()
        if name.endswith("Create")
        and isinstance(model, type)
        and hasattr(schemas, name.removesuffix("Create") + "Update")
    ],
    ids=lambda model: model.__name__,
)
def test_create_update_value_constraints_match(create: type[RequestModel], update: type[RequestModel]) -> None:
    create_fields = create.model_json_schema()["properties"]
    update_fields = update.model_json_schema()["properties"]
    for field in create_fields.keys() & update_fields.keys():
        assert _without_presence_metadata(create_fields[field]) == _without_presence_metadata(update_fields[field]), (
            field
        )


@pytest.mark.parametrize("model", [schemas.TableUpdate, schemas.RoomUpdate])
@pytest.mark.parametrize("name", ["", "x" * 201])
def test_layout_name_updates_reject_names_that_creation_rejects(model: type[RequestModel], name: str) -> None:
    with pytest.raises(ValidationError):
        model.model_validate({"name": name})


@pytest.mark.parametrize("model", [schemas.PollOptionCreate, schemas.PollOptionUpdate])
def test_poll_label_text_is_trimmed_and_blank_becomes_none(
    model: type[schemas.PollOptionCreate] | type[schemas.PollOptionUpdate],
) -> None:
    payload = {"question_id": "question"} if model is schemas.PollOptionCreate else {}
    assert model.model_validate({**payload, "label_nl": "  Dinner  "}).label_nl == "Dinner"
    if model is schemas.PollOptionUpdate:  # the service rejects a missing Dutch label on the merged result
        assert model.model_validate({"label_nl": "  ", "label_fr": "x"}).label_nl is None


def test_poll_option_creation_requires_a_dutch_label() -> None:
    with pytest.raises(ValidationError, match="Dutch label"):
        schemas.PollOptionCreate.model_validate({"question_id": "question", "label_nl": "   "})
    with pytest.raises(ValidationError, match="Dutch label"):
        schemas.PollOptionCreate.model_validate({"question_id": "question", "label_en": "Dinner"})


def test_edition_month_is_normalized_and_validated():
    from app.schemas import EditionCreate, EditionUpdate

    edition = EditionCreate.model_validate({"id": "edition", "year": 2026, "venue_id": "venue", "month": " Octobre "})
    assert edition.month == "october"
    assert EditionUpdate.model_validate({"month": "maart"}).month == "march"
    assert EditionUpdate().model_fields_set == set()
    for invalid in ("spring", "", None):
        with pytest.raises(ValidationError):
            EditionUpdate.model_validate({"month": invalid})
