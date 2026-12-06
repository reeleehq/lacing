"""Tests for the ``subject-placement/v1`` body schema (lacing#193): registration, validation
through the registry, the region and duplicate-subject rules, the lock left unchanged, a round
trip through a store, and the JSON Schema export."""

from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import ValidationError

from lacing import schema as lacing_schema
from lacing.bodies.reference_lock import ReferenceLockBodyV1
from lacing.bodies.subject_placement import (
    SUBJECT_PLACEMENT_BODY_SCHEMA_URI,
    PlacementV1,
    RegionV1,
    SubjectPlacementBodyV1,
)
from lacing.model import Annotation, MediaRef, Provenance
from lacing.store import MemoryStore
from lacing.tier import Tier
from lacing.time import RationalTime, TimeInterval


def _body(**kw):
    kwargs = dict(
        shot_ref="shot:1",
        placements=(
            PlacementV1(
                subject_kind="character",
                subject_id="char:alex",
                lock_id="lock:alex",
                region=RegionV1(x=0.05, y=0.1, w=0.4, h=0.8),
                depth_order=0,
                role="speaker",
            ),
            PlacementV1(subject_kind="character", subject_id="char:sam", depth_order=1),
        ),
    )
    kwargs.update(kw)
    return SubjectPlacementBodyV1(**kwargs)


def test_registered_under_the_canonical_uri_and_validates_through_the_registry():
    import lacing.bodies  # noqa: F401

    assert SUBJECT_PLACEMENT_BODY_SCHEMA_URI == "annot://schema/subject-placement/v1"
    assert lacing_schema.parse_uri(SUBJECT_PLACEMENT_BODY_SCHEMA_URI) == ("subject-placement", 1)
    assert lacing_schema.get_body_schema(SUBJECT_PLACEMENT_BODY_SCHEMA_URI) is SubjectPlacementBodyV1
    raw = {
        "shot_ref": "shot:1",
        "placements": [{"subject_kind": "character", "subject_id": "char:alex"}],
    }
    out = lacing_schema.validate(raw, SUBJECT_PLACEMENT_BODY_SCHEMA_URI)
    assert isinstance(out, SubjectPlacementBodyV1)
    assert out.placements[0].region is None and out.placements[0].lock_id is None


def test_a_placement_without_a_region_still_says_the_subject_is_in_the_shot():
    body = _body()
    assert body.placement_of("char:sam").region is None
    assert body.placement_of("char:alex").region == RegionV1(x=0.05, y=0.1, w=0.4, h=0.8)
    assert body.placement_of("char:nobody") is None


@pytest.mark.parametrize(
    "region",
    [
        dict(x=-0.1, y=0.0, w=0.5, h=0.5),  # left of the frame
        dict(x=0.0, y=1.2, w=0.5, h=0.5),  # below it
        dict(x=0.0, y=0.0, w=1.5, h=0.5),  # wider than it
        dict(x=0.6, y=0.0, w=0.5, h=0.5),  # runs off the right edge
        dict(x=0.0, y=0.6, w=0.5, h=0.5),  # runs off the bottom edge
        dict(x=0.0, y=0.0, w=0.0, h=0.5),  # no width
    ],
)
def test_a_region_outside_the_frame_is_rejected(region):
    with pytest.raises(ValidationError):
        RegionV1(**region)


def test_a_region_may_fill_the_frame_exactly():
    assert RegionV1(x=0.0, y=0.0, w=1.0, h=1.0).w == 1.0
    assert RegionV1(x=0.7, y=0.1, w=0.3, h=0.9)  # 0.7 + 0.3 is 1.0 up to float noise


def test_one_subject_cannot_be_placed_twice_in_a_shot():
    twice = (
        PlacementV1(subject_kind="character", subject_id="char:alex"),
        PlacementV1(subject_kind="character", subject_id="char:alex", depth_order=1),
    )
    with pytest.raises(ValidationError, match="placed twice"):
        _body(placements=twice)
    # the same id as a different kind is a different subject
    both = (
        PlacementV1(subject_kind="character", subject_id="alex"),
        PlacementV1(subject_kind="prop", subject_id="alex"),
    )
    assert len(_body(placements=both).placements) == 2


def test_an_empty_shot_or_blank_ids_are_rejected():
    with pytest.raises(ValidationError):
        _body(placements=())
    with pytest.raises(ValidationError):
        _body(shot_ref="")
    with pytest.raises(ValidationError):
        PlacementV1(subject_kind="character", subject_id="")
    with pytest.raises(ValidationError):
        PlacementV1(subject_kind="character", subject_id="a", depth_order=-1)
    with pytest.raises(ValidationError):
        PlacementV1(subject_kind="nope", subject_id="a")


def test_frozen_and_extra_forbidden():
    body = _body()
    with pytest.raises(ValidationError):
        body.shot_ref = "other"
    with pytest.raises(ValidationError):
        SubjectPlacementBodyV1(shot_ref="s", placements=body.placements, mood="x")
    with pytest.raises(ValidationError):
        PlacementV1(subject_kind="character", subject_id="a", mood="x")


def test_the_reference_lock_is_unchanged_and_still_single_subject():
    fields = set(ReferenceLockBodyV1.model_fields)
    assert fields == {
        "subject_kind", "subject_id", "locked_artifact_ids", "primary_artifact_id", "scope",
        "scope_ref", "checklist", "hard_gates", "min_similarity", "supersedes", "notes", "params",
    }


def test_round_trips_through_a_store_as_an_annotation_body():
    body = _body()
    ann = Annotation(
        id=uuid4(),
        tier="placements",
        reference=MediaRef(asset_id="blake3:test", interval=TimeInterval(RationalTime(0), RationalTime(10))),
        body=body.model_dump(mode="json"),
        body_schema_uri=SUBJECT_PLACEMENT_BODY_SCHEMA_URI,
        provenance=Provenance(
            was_generated_by="user:test", was_attributed_to="test", generated_at_time=RationalTime(0)
        ),
    )
    store = MemoryStore()
    store.add_tier(Tier("placements"))
    store.add(ann)
    (back,) = store.all()
    assert lacing_schema.validate(back.body, back.body_schema_uri) == body


def test_placement_of_asks_for_the_kind_when_an_id_is_ambiguous():
    both = _body(
        placements=(
            PlacementV1(subject_kind="character", subject_id="alex"),
            PlacementV1(subject_kind="prop", subject_id="alex", depth_order=2),
        )
    )
    assert both.placement_of("alex", subject_kind="prop").depth_order == 2
    with pytest.raises(ValueError, match="say which"):
        both.placement_of("alex")
    assert both.placement_of("alex", subject_kind="location") is None


def test_regions_reject_nan_and_a_blank_lock_id_and_two_placements_may_share_a_lock():
    for bad in (float("nan"), float("inf")):
        with pytest.raises(ValidationError):
            RegionV1(x=bad, y=0.0, w=0.5, h=0.5)
    with pytest.raises(ValidationError):
        PlacementV1(subject_kind="character", subject_id="a", lock_id="")
    shared = _body(
        placements=(
            PlacementV1(subject_kind="character", subject_id="a", lock_id="lock:crowd"),
            PlacementV1(subject_kind="character", subject_id="b", lock_id="lock:crowd"),
        )
    )
    assert len(shared.placements) == 2


def test_json_schema_export_names_every_field():
    js = lacing_schema.json_schema(SUBJECT_PLACEMENT_BODY_SCHEMA_URI)
    assert set(js["properties"]) == {"shot_ref", "placements"}
    assert set(js["required"]) == {"shot_ref", "placements"}
    placement = js["$defs"]["PlacementV1"]["properties"]
    assert set(placement) == {"subject_kind", "subject_id", "lock_id", "region", "depth_order", "role"}
    assert set(js["$defs"]["RegionV1"]["properties"]) == {"x", "y", "w", "h"}
