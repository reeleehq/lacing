"""Annotation envelope, references, and provenance.

One envelope, typed body. The ``body: dict`` is validated by the schema at
``body_schema_uri`` (semver). No polymorphic class hierarchy. See BACK-DOC §2.1
and ``.claude/skills/lacing-schema-codegen/SKILL.md``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from lacing.digest import reject_non_string_keys
from lacing.generator_id import (
    GENERATOR_ID_SHAPE,
    GENERATOR_PREFIXES,
    warn_if_malformed,
)
from lacing.json_schema import SchemaModel
from lacing.time import RationalTime, TimeInterval


# --- References --------------------------------------------------------------
# A Reference points an annotation at *what* it annotates. Three flavors:
# media (a region of an external asset), node (a path into a scene graph),
# annotation (annotating another annotation — for review/discussion threads).


class MediaRef(SchemaModel):
    """Reference to a region of a content-addressed media asset."""

    model_config = {"frozen": True, "extra": "forbid"}

    kind: Literal["media"] = "media"
    asset_id: str = Field(
        ..., description="Content hash (BLAKE3 / SHA-256) of the source asset."
    )
    interval: TimeInterval = Field(..., description="Region within the asset.")


class NodeRef(SchemaModel):
    """Reference to a node in a structured scene/document graph."""

    model_config = {"frozen": True, "extra": "forbid"}

    kind: Literal["node"] = "node"
    scene_path: str = Field(
        ..., description="Slash-separated path identifying the node."
    )
    interval: TimeInterval = Field(
        ..., description="Region within the node's local time."
    )


class AnnotationRef(SchemaModel):
    """Reference to another annotation (for discussion threads, review, derivations)."""

    model_config = {"frozen": True, "extra": "forbid"}

    kind: Literal["annotation"] = "annotation"
    target_id: UUID = Field(..., description="ID of the target annotation.")
    interval: TimeInterval | None = Field(
        None,
        description="Optional sub-interval of the target (e.g., commenting on part of it).",
    )


Reference = Annotated[MediaRef | NodeRef | AnnotationRef, Field(discriminator="kind")]
"""Discriminated union on ``kind``."""


# --- Provenance --------------------------------------------------------------
# Inline on every annotation. Subset of W3C PROV-O. See ANN-DOC §C, BACK-DOC §4.5.


AssetId = Annotated[str, Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")]
"""A content-addressed artifact identity — the SHA-256 of the artifact's
bytes, as :class:`lacing.Artifact` enforces: **bare 64-hex only**.
``MediaRef.asset_id``-style prefixed identifiers (``blake3:…``,
``sha256:…``) are a different, free-form vocabulary and are NOT
provenance refs — copying one in here is a loud ``ValidationError``, by
design. Format-disjoint from a UUID string (36 hyphenated chars), so the
:data:`ProvenanceRef` union is unambiguous."""

ProvenanceRef = UUID | AssetId
"""One upstream reference in ``was_derived_from``: an annotation ``id``
(UUID) or an artifact ``asset_id`` (64-hex SHA-256). Widened from bare
``list[UUID]`` by lacing#14 (defect D5) so artifact-to-artifact lineage —
the tier where the expensive things live — is representable at all.
Consumers that walk lineage discriminate with
:func:`partition_provenance_refs`. Derivation *roles* (lacing#17) will
arrive as a separate additive qualification field, PROV-O-style — this
list stays the simple edge walk."""


def partition_provenance_refs(
    refs: "list[ProvenanceRef]",
) -> tuple[list[UUID], list[str]]:
    """Split ``was_derived_from`` into ``(annotation_ids, asset_ids)``.

    The one discriminator every lineage walker needs, provided centrally so
    no consumer re-derives (or half-derives) the union rule.

    ``refs`` must come from a **validated** :class:`Provenance` — the split
    is by runtime type (``UUID`` vs ``str``), so a raw wire list that never
    passed validation would land every UUID *string* in the asset bucket.
    """
    annotation_ids: list[UUID] = []
    asset_ids: list[str] = []
    for ref in refs:
        if isinstance(ref, UUID):
            annotation_ids.append(ref)
        else:
            asset_ids.append(ref)
    return annotation_ids, asset_ids


UNKNOWN_GENERATED_AT: RationalTime = RationalTime.zero()
"""The ``generated_at_time`` an annotation carries when its generation time is
**unknown** — tick 0, at any rate.

This is a sentinel, never a timestamp. ``RationalTime`` is wall-clock time
in the provenance role (``RationalTime.now()``), and tick 0 is *not* "the
epoch, 1970-01-01": no annotation was generated then. It is what a writer
stamps when it has nothing better (the REST path did so until lacing#35),
and what every row written that way still carries, since lacing does no
backfill (lacing#44). ``RationalTime(0, r) == RationalTime(0, s)`` for any
rates, so comparing against this constant is rate-independent.

Consumers must read it as *unknown*, and unknown resolves the safe way:
an annotation whose own generation time — or whose upstream parent's — is
unknown is **unverifiable**, hence stale, never "the oldest thing in the
project". Test with :attr:`Provenance.generated_at_is_known`; never order
a tick-0 annotation against a real timestamp.
"""


PROVENANCE_ACTIVITIES: Mapping[str, str] = {
    "create": "authored or generated fresh",
    "import": "read from an external format by an adapter",
    "derive": "computed from other annotations or artifacts",
    "migrate": "rewritten by a schema or store migration",
    "infer": "predicted by a model",
    "cache-hit": (
        "answered from a cache: no generation ran and nothing was billed; "
        "``was_derived_from`` names the cached result"
    ),
}
"""The documented values of :attr:`Provenance.activity`, each with its meaning.

Not enforced: ``activity`` stays a plain ``str``, since tightening it to a
``Literal`` would reject persisted data nobody has surveyed (lacing#17)."""


class Provenance(SchemaModel):
    """W3C PROV-O subset, embedded inline on every annotation."""

    model_config = {"frozen": True, "extra": "forbid"}

    was_generated_by: str = Field(
        ...,
        description=f"Generator identifier, ``{GENERATOR_ID_SHAPE}``. Prefixes: "
        + "; ".join(GENERATOR_PREFIXES.values())
        + ". Grammar and the advisory check: ``lacing.generator_id``.",
    )
    was_attributed_to: str = Field(
        ..., description="Responsible party (user, org, or agent)."
    )
    was_derived_from: list[ProvenanceRef] = Field(
        default_factory=list,
        description=(
            "Upstream references this one is derived from: annotation IDs "
            "(UUID) and/or artifact asset_ids (64-hex SHA-256)."
        ),
    )
    generated_at_time: RationalTime = Field(
        ...,
        description=(
            "When the annotation was generated, as wall-clock rational time "
            "(``RationalTime.now()``). Tick 0 means UNKNOWN, never the epoch; "
            "see ``UNKNOWN_GENERATED_AT`` and ``generated_at_is_known``."
        ),
    )
    activity: str = Field(
        "create",
        description="One of: "
        + "; ".join(
            f"``{name}`` ({meaning})" for name, meaning in PROVENANCE_ACTIVITIES.items()
        )
        + ".",
    )
    parameters_digest: AssetId | None = Field(
        None,
        description=(
            "64-hex SHA-256 of the parameter set this was produced under "
            "(``lacing.digest.parameters_digest``); the parameters themselves "
            "stay with the producer. Optional (lacing#111, store schema "
            "SQLite v3 / Postgres v4). Not part of the value digest."
        ),
    )
    was_derived_from_roles: dict[str, str] | None = Field(
        None,
        description=(
            "PROV-O qualification of ``was_derived_from``: maps a ref "
            "(UUID or asset id, as written there) to the input role it "
            "filled. Keys must appear in ``was_derived_from``. Optional "
            "(lacing#112); ``was_derived_from`` keeps its bare-ref shape."
        ),
    )
    made_at_time: RationalTime | None = Field(
        None,
        description=(
            "When the annotation was first *made*, set by the producer "
            "next to ``generated_at_time`` and never moved by an edit "
            "(which re-stamps ``generated_at_time``). Optional "
            "(lacing#105). Not part of the value digest."
        ),
    )

    @model_validator(mode="after")
    def _roles_name_derived_refs(self) -> "Provenance":
        if self.was_derived_from_roles:
            known = {str(ref).lower() for ref in self.was_derived_from}
            stray = sorted(
                key for key in self.was_derived_from_roles if key.lower() not in known
            )
            if stray:
                raise ValueError(
                    "was_derived_from_roles keys must appear in "
                    f"was_derived_from; not found: {stray}"
                )
        return self

    @field_validator("was_generated_by")
    @classmethod
    def _flag_malformed_generator_id(cls, value: str) -> str:
        """Advisory (lacing#17): warn, never reject, on a value of the wrong shape."""
        return warn_if_malformed(value)

    @property
    def generated_at_is_known(self) -> bool:
        """``False`` when ``generated_at_time`` is the :data:`UNKNOWN_GENERATED_AT` sentinel.

        The one test every freshness or ordering consumer should make before
        comparing ``generated_at_time`` values: an unknown time cannot be
        ordered against a known one, and a consumer that compares anyway
        reads the row as older than everything (lacing#44).

        >>> from lacing.time import RationalTime
        >>> kw = dict(was_generated_by="user:x", was_attributed_to="x")
        >>> Provenance(generated_at_time=RationalTime(0, 1000), **kw).generated_at_is_known
        False
        >>> Provenance(generated_at_time=RationalTime.now(), **kw).generated_at_is_known
        True
        """
        return self.generated_at_time != UNKNOWN_GENERATED_AT


def import_provenance(
    generated_by: str,
    attributed_to: str,
    *,
    generated_at: RationalTime | None = None,
    activity: str = "import",
) -> Provenance:
    """The provenance a loader stamps on what it brings in (lacing#176, #189): who
    generated it (``generated_by``, the loader's generator id), who is
    responsible (``attributed_to``), when (``generated_at``; now by default)
    and as which activity (``import``; ``infer`` for what is derived).

    >>> p = import_provenance("adapter:srt@1.0.0", "thor")
    >>> p.activity, p.was_generated_by, p.was_attributed_to
    ('import', 'adapter:srt@1.0.0', 'thor')
    """
    return Provenance(
        was_generated_by=generated_by,
        was_attributed_to=attributed_to,
        generated_at_time=RationalTime.now() if generated_at is None else generated_at,
        activity=activity,
    )


# --- Annotation envelope -----------------------------------------------------


class Annotation(SchemaModel):
    """The single annotation envelope. ``body`` is typed by ``body_schema_uri``."""

    model_config = {"frozen": True, "extra": "forbid"}

    id: UUID = Field(..., description="Stable identifier.")
    tier: str = Field(..., description="Name of the tier this annotation belongs to.")
    reference: Reference = Field(..., description="What this annotation annotates.")
    body: dict = Field(
        ..., description="Domain-specific payload, validated by body_schema_uri."
    )
    body_schema_uri: str = Field(
        ...,
        pattern=r"^annot://schema/[a-z0-9-]+/v\d+$",
        description="e.g., ``annot://schema/named-entity/v1``",
    )
    provenance: Provenance = Field(
        ..., description="Who/when/why this annotation was created."
    )
    confidence: float | None = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Optional [0,1] confidence — for soft labels and AI-generated annotations.",
    )

    @field_validator("body")
    @classmethod
    def _body_keys_must_be_strings(cls, value: dict) -> dict:
        # The contract already exists on paper — body is "validated by
        # body_schema_uri" and JSON Schema object keys are strings — this
        # enforces it where the data enters, before a store round-trip can
        # silently annihilate an entry (lacing#24).
        reject_non_string_keys(value)
        return value

    @property
    def interval(self) -> TimeInterval | None:
        """Convenience: the reference's interval, if any."""
        return self.reference.interval
