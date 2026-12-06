"""Body schema for *subject placement* — who is in a shot, and where.

URI: ``annot://schema/subject-placement/v1``

A shot with two locked characters in frame has two independent
``reference-lock/v1`` annotations and nothing that says which reference
conditions which figure, or where each figure is. A **subject placement** is
that relation, one per shot (or panel):

- ``shot_ref`` names the annotation (the shot / panel) the subjects are placed in;
- ``placements`` has one entry per subject: its ``subject_kind`` and ``subject_id``
  (as in the lock), optionally the ``lock_id`` of the reference-lock annotation
  that anchors it in this shot, optionally a ``region`` (a box in normalised
  frame coordinates, 0..1, origin top left), a ``depth_order`` (0 is nearest the
  camera) and a free ``role`` (``"speaker"``, ``"foreground"``, ...).

A placement without a region still says "this subject is in this shot", which
is what a reference-capable image model needs to pick the right references;
a region lets a model that takes per-region conditioning (masks, boxes) use it.

The lock stays single-subject and unchanged (no migration): the lock answers
"what is canonical for X", the placement "who is where in this shot", which
changes per shot while the lock does not. This is a wire contract with no
consumer in this repository yet; the first is reelee's verifier
(reeleehq/reelee#173).

Reference: lacing #193; sibling of :mod:`lacing.bodies.reference_lock`.

>>> body = SubjectPlacementBodyV1(
...     shot_ref="shot:12",
...     placements=(
...         PlacementV1(subject_kind="character", subject_id="char:alex",
...                     region=RegionV1(x=0.1, y=0.2, w=0.3, h=0.6), depth_order=0),
...         PlacementV1(subject_kind="character", subject_id="char:sam"),
...     ),
... )
>>> [p.subject_id for p in body.placements], body.placement_of("char:alex").depth_order
(['char:alex', 'char:sam'], 0)
"""

from __future__ import annotations

from typing import Optional

from pydantic import Field, model_validator

from lacing.bodies.reference_lock import SubjectKind
from lacing.json_schema import SchemaModel
from lacing.schema import register_body_schema

SUBJECT_PLACEMENT_BODY_SCHEMA_URI = "annot://schema/subject-placement/v1"

#: Slack for a box that ends exactly on the frame edge after float arithmetic.
_EDGE_EPS = 1e-9


class RegionV1(SchemaModel):
    """A box in normalised frame coordinates: ``x``, ``y`` the top left corner, ``w``,
    ``h`` its size, all in 0..1 of the frame, inside the frame (``x + w`` and ``y + h`` at
    most 1, a rule JSON Schema cannot express: a mirror in another language checks it itself)."""

    model_config = {"frozen": True, "extra": "forbid"}

    x: float = Field(
        ..., ge=0.0, le=1.0, description="Left edge, 0..1 of the frame width."
    )
    y: float = Field(
        ..., ge=0.0, le=1.0, description="Top edge, 0..1 of the frame height."
    )
    w: float = Field(..., gt=0.0, le=1.0, description="Width, 0..1 of the frame width.")
    h: float = Field(
        ..., gt=0.0, le=1.0, description="Height, 0..1 of the frame height."
    )

    @model_validator(mode="after")
    def _inside_the_frame(self) -> "RegionV1":
        if self.x + self.w > 1.0 + _EDGE_EPS or self.y + self.h > 1.0 + _EDGE_EPS:
            raise ValueError(
                f"region must lie inside the frame (x + w and y + h at most 1; got "
                f"x={self.x}, w={self.w}, y={self.y}, h={self.h})."
            )
        return self


class PlacementV1(SchemaModel):
    """One subject in the shot."""

    model_config = {"frozen": True, "extra": "forbid"}

    subject_kind: SubjectKind = Field(
        ..., description="What the subject is — as in ``reference-lock/v1``."
    )
    subject_id: str = Field(
        ..., min_length=1, description="Id of the subject — the lock's ``subject_id``."
    )
    lock_id: Optional[str] = Field(
        None,
        min_length=1,
        description=(
            "Id of the ``reference-lock/v1`` annotation that anchors this subject in "
            "this shot (which reference conditions this figure). None: not stated."
        ),
    )
    region: Optional[RegionV1] = Field(
        None,
        description="Where the subject is in the frame. None: in the shot, place unstated.",
    )
    depth_order: Optional[int] = Field(
        None,
        ge=0,
        description="0 is nearest the camera, larger is farther; ties are allowed. None: unstated.",
    )
    role: Optional[str] = Field(
        None,
        min_length=1,
        description='Free role in the shot ("speaker", "foreground", ...). None: unstated.',
    )


class SubjectPlacementBodyV1(SchemaModel):
    """Body of a subject-placement annotation: the subjects of ``shot_ref`` and where they are."""

    model_config = {"frozen": True, "extra": "forbid"}

    shot_ref: str = Field(
        ...,
        min_length=1,
        description="The annotation (shot or panel) these subjects are placed in.",
    )
    placements: tuple[PlacementV1, ...] = Field(
        ...,
        min_length=1,
        description=(
            "One entry per subject in the shot; a (subject_kind, subject_id) appears once "
            "(a rule JSON Schema cannot express: a mirror in another language checks it itself)."
        ),
    )

    @model_validator(mode="after")
    def _one_placement_per_subject(self) -> "SubjectPlacementBodyV1":
        seen: set[tuple[str, str]] = set()
        for p in self.placements:
            key = (p.subject_kind, p.subject_id)
            if key in seen:
                raise ValueError(
                    f"subject {p.subject_id!r} ({p.subject_kind}) is placed twice in "
                    f"{self.shot_ref!r}; one placement per subject."
                )
            seen.add(key)
        return self

    def placement_of(
        self, subject_id: str, *, subject_kind: Optional[str] = None
    ) -> Optional[PlacementV1]:
        """The placement of ``subject_id`` (of ``subject_kind``, when given), or ``None``
        when it is not in the shot; ``ValueError`` when the id is placed under more than
        one kind and no ``subject_kind`` says which.

        >>> b = SubjectPlacementBodyV1(shot_ref="s", placements=(
        ...     PlacementV1(subject_kind="character", subject_id="x"),
        ...     PlacementV1(subject_kind="prop", subject_id="x")))
        >>> b.placement_of("x", subject_kind="prop").subject_kind
        'prop'
        """
        found = [
            p
            for p in self.placements
            if p.subject_id == subject_id
            and (subject_kind is None or p.subject_kind == subject_kind)
        ]
        if len(found) > 1:
            raise ValueError(
                f"{subject_id!r} is placed as {sorted(p.subject_kind for p in found)}: "
                "say which with subject_kind=."
            )
        return found[0] if found else None


register_body_schema(SUBJECT_PLACEMENT_BODY_SCHEMA_URI, SubjectPlacementBodyV1)
