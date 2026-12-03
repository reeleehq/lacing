"""Content digests over an annotation's *value* — the freshness primitive.

lacing has **three** digests and they answer **three different questions**.
Collapsing any two of them is a silent correctness bug, so the boundary is
spelled out here and cross-referenced from the other two:

- :func:`lacing.hash_bytes` / :func:`lacing.hash_file` — SHA-256 over an
  **artifact's bytes**. Answers *"are these two files the same file?"*. This
  is the ``Artifact.asset_id`` contract (:mod:`lacing.artifact`).
- :func:`lacing.server.etag.annotation_etag` — BLAKE2b-128 over the **whole
  annotation**, ``id`` and ``provenance`` included. Answers *"has this record
  been touched since I read it?"*. This is the ``If-Match`` / HTTP 412
  optimistic-concurrency primitive, and it is *deliberately* unstable across
  regenerations.
- :func:`annotation_value_digest` (this module) — SHA-256 over an annotation's
  **value**, ``id`` and ``provenance`` excluded. Answers *"did the answer
  actually change?"*. This is the freshness / early-cutoff primitive.

A regeneration that produces byte-identical content mints a fresh ``uuid4``
``id`` and a fresh ``provenance.generated_at_time``, so ``annotation_etag``
changes while ``annotation_value_digest`` does not. That difference is the
entire point: it lets a downstream freshness check key on *upstream output
values* rather than on *upstream keys*, and stop propagating invalidation
when nothing actually changed.

Why this lives in core and not under ``lacing/server/``
--------------------------------------------------------
``annotation_etag`` sits at ``lacing/server/etag.py``. Its own imports are
cheap, but importing any submodule of ``lacing.server`` executes
``lacing/server/__init__.py``, which imports the FastAPI app. The value
digest is consumed by the *execution* tier (``nw``, ``falaw``), which must
not drag a web framework in. This module therefore has **no runtime imports
beyond the standard library** — the :class:`~lacing.model.Annotation` import
is type-checking only.

The inclusion boundary — and why each call was made
----------------------------------------------------
Getting this boundary wrong is a silent wrong-cache-**hit**, not a miss, so
each field is justified rather than assumed.

**Included** (:data:`VALUE_FIELDS`):

- ``body`` — it *is* the annotation's value. Trivially included.
- ``body_schema_uri`` — the same ``dict`` means different things under
  different schemas, and a schema-version bump is a semantic change even when
  the payload bytes are unchanged. Excluding it would let a ``.../v1`` body
  satisfy a ``.../v2`` consumer's cache lookup.
- ``tier`` — the tier is part of what the annotation asserts (which layer of
  the analysis this claim belongs to), and lacing's tier stereotypes impose
  structural constraints. Two identical bodies on different tiers are
  different claims.
- ``reference`` — what the annotation is *about*: the asset and the interval.
  Re-timing an annotation changes its value. This is the one genuinely
  contested call (see below); it is included here and excluded from
  :func:`annotation_body_digest`, so the consumer chooses rather than guesses.
- ``confidence`` — a soft label whose confidence moved is a changed assertion.
  Downstream thresholding consumes it directly.

**Excluded**:

- ``id`` — a fresh ``uuid4`` on every regeneration. Including it makes the
  digest change unconditionally, which is exactly the ``annotation_etag``
  behaviour this function exists to avoid.
- ``provenance`` — ``generated_at_time`` changes on every run, and
  ``was_generated_by`` / ``was_derived_from`` describe *how* the value was
  reached, not *what* it is. Two byte-identical answers produced by different
  activities are the same answer. (If a consumer needs to invalidate on a
  changed producer, that belongs in its **cache key** — which is keyed on
  inputs — not in the **value digest**, which addresses the output.)

Rule of thumb, stated once: *key the cache on inputs; address the value by
content; record both in the trace.* A system with only the first cannot cut
off early.

``reference``: two functions, not a boolean
--------------------------------------------
Whether ``reference`` belongs in a value digest is genuinely
consumer-dependent. A :class:`~lacing.model.MediaRef` carries an
``interval``, so re-timing busts every downstream digest — **correct** when
downstream consumes the timing (an animatic, a cut list), **wasteful** when
it consumes only the body (a caption translation). Rather than a boolean flag
or a wrong guess that needs migrating later, this module ships both:

- :func:`annotation_value_digest` — the full value, ``reference`` included.
  **The default.** Use it unless you can state why the rest is irrelevant.
- :func:`annotation_body_digest` — ``{body, body_schema_uri}`` only.

**Be precise about what the narrow one drops, because "re-timing" undersells
it.** ``annotation_body_digest`` drops the *entire* ``reference`` — the asset
identity as well as the interval — plus ``tier`` and ``confidence``. Two
annotations carrying the same body over **different assets** digest alike
under it. Reach for it only when the consumer depends on nothing but what the
annotation *says*.

They are domain-separated (see :data:`VALUE_DIGEST_SCHEME`), so the two can
never collide even on an annotation whose payloads coincide.

Stability guarantees, and their limits
---------------------------------------
The digest is stable **across processes**, **across dict insertion order**
(``sort_keys=True`` canonicalises recursively) and **across a store
round-trip** (memory → ``.annot`` → memory).

The safety claim, stated precisely
-----------------------------------
**For a body that honours the ``body`` contract — i.e. contains only JSON
types, which is what validating against JSON Schema means — this digest never
returns a wrong cache *hit*.** Two annotations with different values never
digest alike. It can return a spurious *miss*; that only costs a recompute.

That claim is bounded by the contract, and it is worth knowing exactly where
the boundary is, because an unbounded version of it would be false:

1. **Non-``str`` mapping keys raise** :class:`NonStringBodyKeyError`.
   ``model_dump(mode="json")`` coerces keys to strings, so a body like
   ``{1: "a", "1": "b"}`` collapses to ``{"1": "b"}`` — an entire entry is
   annihilated, and two bodies differing only in the annihilated entry would
   digest **alike**. That is a wrong hit, so it is refused rather than
   documented. Such a body is already broken data: it does not survive a
   round-trip through any lacing store either (JSON object keys are strings).
2. **Python container types that JSON cannot distinguish digest alike** —
   ``(1, 2)`` and ``[1, 2]`` both serialise to ``[1, 2]``. This is *not* a
   wrong hit within the contract: as JSON they are the same value, and a
   contract-honouring body cannot contain a tuple. A ``set`` additionally
   serialises in an order not stable across processes (a spurious miss), and
   a type pydantic cannot serialise at all raises
   ``PydanticSerializationError`` rather than digesting a ``repr`` that embeds
   a memory address.
3. **Equal-but-differently-serialised rationals digest differently.**
   :class:`~lacing.time.RationalTime` serialises as ``{"v": …, "r": …}``, so
   ``RationalTime(1, 24)`` and ``RationalTime(2, 48)`` compare **equal** but
   digest differently — a rate change moves the digest even when the instant
   is unchanged. This is a spurious *miss*. (``annotation_etag`` has the same
   property.)

Changing :data:`VALUE_FIELDS` or the canonicalisation is a **breaking cache
invalidation event** for every consumer: every digest changes at once. Bump
the scheme string when you do it, so the change is legible in a trace.

Verifying a recorded digest: use :func:`value_digest_matches`
-------------------------------------------------------------
Which body fields ``v2`` leaves out depends on the :class:`lacing.Derived`
markers registered when the digest is computed, so a recorded digest is checked
with :func:`value_digest_matches`, whose docstring says what it accepts and why
(lacing#89).

The verifier must register the same markers as the producer, or the producer
none; otherwise a match it should find reads changed (a spurious miss, never a
wrong hit). So a marker *added to a schema that already had one* is a spurious
miss, unless the trace recorded the exclusion set.

A digest of the exclusion set in the scheme tag would not help: a trace records
one scheme for parents of many body schemas. A trace that records each entry's
exclusion set ``D'`` itself can verify under it, through
``resolve_derived=lambda uri: D'``, but only while ``D'`` is a subset of today's
derived paths: a marker since removed means the field now counts, and verifying
under the old ``D'`` would be a wrong hit. That is a trace-format concern for
consumers.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import re
from collections.abc import Callable, Collection, Iterator, Mapping
from typing import TYPE_CHECKING, Any, Sequence

if TYPE_CHECKING:  # pragma: no cover - typing only, keeps this module import-light
    from lacing.model import Annotation


__all__ = [
    "parameters_digest",
    "PARAMETERS_DIGEST_SCHEME",
    "annotation_value_digest",
    "annotation_body_digest",
    "value_digest_matches",
    "accepted_value_digests",
    "NonStringBodyKeyError",
    "VALUE_FIELDS",
    "BODY_FIELDS",
    "VALUE_DIGEST_SCHEME",
    "VALUE_DIGEST_SCHEMES",
    "BODY_DIGEST_SCHEME",
    "MAX_MIXED_BYTES",
    "MAX_MIXED_FILLS",
    "registered_prefills",
    "registered_derived_paths",
]

#: What ``resolve_derived`` returns for a ``body_schema_uri``: the derived paths,
#: or a ``Mapping`` of each path to the value its field holds before the fill
#: (a pre-fill value that is not JSON is tried as ``None``).
DerivedResolver = Callable[
    [str], Collection[Sequence[str | None]] | Mapping[Sequence[str | None], Any]
]


class NonStringBodyKeyError(TypeError):
    """An annotation ``body`` contains a mapping key that is not a ``str``.

    JSON object keys are strings, so ``model_dump(mode="json")`` coerces
    non-string keys — and two distinct keys can coerce to the *same* string,
    silently annihilating an entry. ``{1: "a", "1": "b"}`` dumps to
    ``{"1": "b"}``; a body differing only in the lost entry would digest
    identically, which is a wrong cache **hit**.

    Since lacing#24 the *envelope* refuses such a body at validation — the
    producer-side fix. This error lives here rather than in ``lacing.model``
    because this module is deliberately import-light (stdlib only, pinned by
    test) and the model can import from it, not vice versa.
    """


def reject_non_string_keys(value: Any, path: str = "body") -> None:
    """Raise :class:`NonStringBodyKeyError` for any non-``str`` mapping key.

    Walks nested mappings and sequences, because the key-collapse hazard is
    just as real one level down: ``{"k": {1: "a", "1": "b"}}`` loses an entry
    exactly the same way. ``path`` is threaded through so the error names the
    offending location rather than just the annotation.

    The single implementation behind two enforcement points: the
    ``Annotation.body`` validator (the primary gate, lacing#24) and this
    module's pre-digest re-check (defense-in-depth — ``model_copy`` /
    ``model_construct`` bypass validators, and a wrong digest is a wrong
    cache *hit*).
    """
    if isinstance(value, dict):
        for key, sub in value.items():
            if not isinstance(key, str):
                raise NonStringBodyKeyError(
                    f"{path} has a non-str key {key!r} of type "
                    f"{type(key).__name__}. JSON object keys are strings, so "
                    f"this key would be coerced — and a coercion collision "
                    f"silently drops an entry, which would make two different "
                    f"annotations digest alike. Fix the producer so the body "
                    f"contains only JSON types."
                )
            reject_non_string_keys(sub, f"{path}[{key!r}]")
    elif isinstance(value, (list, tuple)):
        for index, sub in enumerate(value):
            reject_non_string_keys(sub, f"{path}[{index}]")


VALUE_FIELDS: tuple[str, ...] = (
    "body",
    "body_schema_uri",
    "confidence",
    "reference",
    "tier",
)
"""Annotation fields that constitute its *value*. See the module docstring for
why each is in, and why ``id`` and ``provenance`` are out."""

BODY_FIELDS: tuple[str, ...] = ("body", "body_schema_uri")
"""The narrower payload for :func:`annotation_body_digest`.

Note what this drops, which is more than timing: the **entire** ``reference``
(*which asset* / *which node* / *which annotation*, not just *when*), plus
``tier`` and ``confidence``. Two annotations over different assets digest
alike here."""

VALUE_DIGEST_SCHEME = "lacing/annotation-value-digest/v2"
"""Domain-separation tag mixed into :func:`annotation_value_digest` by default.

``v2`` leaves the body's :class:`lacing.Derived` fields out (see
:mod:`lacing.derived`); ``v1`` digested the whole body. A trace that recorded a
``v1`` digest is still verifiable: pass ``scheme="lacing/annotation-value-digest/v1"``.
Verify a recorded digest with :func:`value_digest_matches`, not by recomputing it."""

_V1_SCHEME = "lacing/annotation-value-digest/v1"

VALUE_DIGEST_SCHEMES: tuple[str, ...] = (_V1_SCHEME, VALUE_DIGEST_SCHEME)
"""Every scheme :func:`annotation_value_digest` can compute, oldest first. Only
the latest excludes derived fields."""

MAX_MIXED_BYTES = 4_000_000
"""Default budget of canonical JSON bytes :func:`value_digest_matches` hashes over
mixed-state bodies (lacing#161, lacing#181), beside :data:`MAX_MIXED_FILLS`: a miss
stops once the candidates it hashed add up to this (at least one is tried), so a
small body gets the whole count and a large one a bounded cost. ``None`` is no
byte budget.

Each candidate is rendered from pre-rendered segments (:class:`_SegmentedCanonical`)
rather than dumped whole, which made a hashed byte about a quarter of its old cost
(the SHA-256 is now most of it), so the budget grew from 1.5 MB at about the same
miss cost: about 35 ms at 1,000 images (measured on an M-series Mac). A body whose
segments would not repay their setup is dumped whole, charged
:data:`WHOLE_DUMP_BYTE_COST` per byte, at the old cost.

What it costs in reach: reaching a fill on the ``k``-th image needs about ``k``
candidates (``2k`` with a non-null pre-fill), so the byte budget limits a last-fill
trace to about ``sqrt(MAX_MIXED_BYTES / bytes_per_image)`` images: 220 at 80 bytes
each, 70 at 800 (135 and 45 before lacing#181). Panels of a few dozen images, the
realistic case, are not limited; a verifier over larger ones can pass
``max_mixed_bytes=None`` (or a larger budget) for the full count and its cost."""

SEGMENT_SETUP_BYTES_PER_CONTAINER = 2_000
"""The cost of building the segments (lacing#181), in bytes of whole dump, per
dict that holds a derived site: measured at 11-17 us a container, about 1,000
bytes of dump each, doubled for margin. Segments are built only when the
candidates the budgets allow would dump more than this times the containers;
setup grows with the containers, not the body, so a large body with a few
sites always gets them."""

WHOLE_DUMP_BYTE_COST = 8 / 3
"""How many budget bytes one byte of a whole-dumped candidate costs (when the
segments do not pay off): dumping a byte costs about this much more than joining
and hashing it, so that path keeps the miss cost of the 1.5 MB budget it had
before lacing#181."""

MAX_MIXED_FILLS = 1024
"""Default budget of mixed-state bodies :func:`value_digest_matches` tries
(lacing#152, lacing#157): a body whose derived fields were filled one
occurrence at a time was recorded with each occurrence in its own state (as
now, absent, ``null``, at its pre-fill value), and every combination is a
candidate. There are ``3**n`` of them or more, so they are tried likeliest
first (see :func:`value_digest_matches`), and at most this many.

What it reaches, by enumeration, for a body small enough that the count is
the limit (:data:`MAX_MIXED_BYTES` // body size is at least this: bodies up to
about 1.4 KB; see the byte budget for larger ones), counting only the images filled now (those
still ``null`` now are held as they are): with a ``null`` pre-fill (artful's
``PanelImage``), a trace recorded before a panel's last fill on up to 1024
images when that image was ``null`` then, 512 when absent; before its last two
on up to 43 when both were ``null``, 22 when one was absent and one ``null``;
before its last three, all ``null``, on up to 15. A non-null pre-fill adds a
state per image: 512, 341, 31, 15 and 11. Past the budget, a body recorded in
a less likely state reads as changed: a spurious miss, never a wrong hit. An
occurrence ``null`` now but absent when recorded is moved only after every
combination of the filled ones, so with seven or more filled images it is past
the budget.

Cost: a miss computes up to this many more digests, each over the whole body,
so at most :data:`MAX_MIXED_BYTES` of body bytes (lacing#161): about 0.36 s at
1,000 images without that budget (3.2 s before lacing#181), about 40 ms with it."""

BODY_DIGEST_SCHEME = "lacing/annotation-body-digest/v1"
"""Domain-separation tag mixed into :func:`annotation_body_digest`."""


def annotation_value_digest(
    annotation: "Annotation",
    *,
    scheme: str = VALUE_DIGEST_SCHEME,
    resolve_derived: DerivedResolver | None = None,
) -> str:
    """Return the SHA-256 hex digest of ``annotation``'s value.

    Covers ``body``, ``body_schema_uri``, ``tier``, ``reference`` and
    ``confidence``. Excludes ``id`` and ``provenance``, so a regeneration that
    produces identical content produces an identical digest. Also excludes the
    body's :class:`lacing.Derived` fields (scheme ``v2`` onwards): a value
    derivable from another field of the body does not change what a render reads.

    A body with no derived fields (no marker, or a schema that is not
    registered) digests exactly as under ``v1``, so only marked schemas change
    digest. To check a digest a trace recorded, call :func:`value_digest_matches`.

    ``scheme`` selects which computation to run, so a digest recorded under an
    older scheme can be re-verified (see :data:`VALUE_DIGEST_SCHEMES`).
    ``resolve_derived`` maps a ``body_schema_uri`` to the paths to leave out; the
    default reads the registered body schema (:func:`registered_prefills`), and
    a schema that is not registered excludes nothing. It may return a plain
    collection of paths, or a ``Mapping`` of path to pre-fill value: the value
    an unfilled field holds, which :func:`value_digest_matches` tries besides
    ``None`` (a collection means ``None`` for each).

    Use this for freshness and early cutoff. For optimistic concurrency use
    :func:`lacing.server.etag.annotation_etag` instead — two digests, two
    jobs, and neither substitutes for the other.

    >>> from uuid import uuid4
    >>> from lacing import Annotation, MediaRef, Provenance
    >>> from lacing import RationalTime, TimeInterval
    >>> def make(**kw):
    ...     base = dict(
    ...         id=uuid4(),
    ...         tier="words",
    ...         reference=MediaRef(
    ...             asset_id="sha256:abc",
    ...             interval=TimeInterval(RationalTime(0), RationalTime(24000)),
    ...         ),
    ...         body={"text": "hello"},
    ...         body_schema_uri="annot://schema/word/v1",
    ...         provenance=Provenance(
    ...             was_generated_by="agent:m@1",
    ...             was_attributed_to="thor",
    ...             generated_at_time=RationalTime.now(),
    ...         ),
    ...     )
    ...     base.update(kw)
    ...     return Annotation(**base)

    A regeneration — new ``id``, new timestamp, same content — digests the same:

    >>> a = make()
    >>> b = make(provenance=Provenance(
    ...     was_generated_by="agent:m@1",
    ...     was_attributed_to="thor",
    ...     generated_at_time=RationalTime(999),
    ... ))
    >>> annotation_value_digest(a) == annotation_value_digest(b)
    True

    A changed body does not:

    >>> annotation_value_digest(make(body={"text": "goodbye"})) == (
    ...     annotation_value_digest(a)
    ... )
    False
    """
    return next(_value_digests(annotation, scheme, resolve_derived))


def value_digest_matches(
    annotation: "Annotation",
    recorded: str,
    *,
    scheme: str = VALUE_DIGEST_SCHEME,
    resolve_derived: DerivedResolver | None = None,
    max_mixed_fills: int = MAX_MIXED_FILLS,
    max_mixed_bytes: int | None = MAX_MIXED_BYTES,
) -> bool:
    """Whether ``recorded``, a value digest a trace stored under ``scheme``, still
    describes ``annotation``'s value.

    The check a freshness verifier makes, instead of comparing
    :func:`annotation_value_digest` with ``recorded`` by hand. Besides the
    digest computed now, it accepts the ones a producer that did not know the
    body's :class:`lacing.Derived` paths (no marker yet, or schema not
    registered) would have recorded for the same value, all ``v1``-tagged: the
    whole current body (nothing changed since); the current body with the
    derived fields dropped (they were absent then and have been filled since,
    the change ``v2`` exists to ignore); and the current body with the derived
    fields set to ``None``, or to their pre-fill values (they were stored that
    way then: by default the JSON default each field declares, which is what a
    ``model_dump()`` stores for a plain default, not for a ``default_factory``,
    which declares none, nor through a ``field_serializer``).
    It does so under ``v1`` as well, where the whole-body digest is the computed
    one: which fields are derivable belongs to the schema, not to the scheme.

    None of these is a wrong cache hit. With ``D`` today's derived paths, the
    whole-body digest matches only if the recorded body *is* the current one,
    the dropped one only if it is the current body minus ``D``, and the filled
    ones only if it is the current body with ``D`` set to ``None`` or to the
    pre-fill values. Dropping and filling touch nothing outside ``D``, so either
    way the two bodies agree outside ``D``, which is exactly what the ``v2``
    digest already accepts. ``resolve_derived`` is as in
    :func:`annotation_value_digest`.

    Derived fields filled one occurrence at a time (each image of a panel)
    leave bodies recorded in **mixed** states: one occurrence filled, another
    ``null``, a third absent. Those are accepted too, each occurrence in any of
    its states (lacing#152), and for the same reason: every mix agrees with the
    current body outside ``D``. They are tried last, likeliest first
    (lacing#157): moving only the occurrences filled now before moving those
    still ``null`` or at their pre-fill, fewest occurrences moved first, each
    at its pre-fill value before ``null`` before absent; and at most
    ``max_mixed_fills`` of them (:data:`MAX_MIXED_FILLS`), and no more than
    ``max_mixed_bytes`` of canonical JSON in all (:data:`MAX_MIXED_BYTES`, so a
    body of a thousand occurrences costs about 50 ms, not seconds). A body
    recorded in a state past either budget reads as changed.

    >>> from uuid import uuid4
    >>> from lacing import Annotation, MediaRef, Provenance
    >>> from lacing import RationalTime, TimeInterval
    >>> def make(body):
    ...     return Annotation(
    ...         id=uuid4(), tier="panels",
    ...         reference=MediaRef(
    ...             asset_id="sha256:abc",
    ...             interval=TimeInterval(RationalTime(0), RationalTime(24000)),
    ...         ),
    ...         body=body,
    ...         body_schema_uri="annot://schema/panel/v1",
    ...         provenance=Provenance(
    ...             was_generated_by="agent:m@1",
    ...             was_attributed_to="thor",
    ...             generated_at_time=RationalTime.now(),
    ...         ),
    ...     )
    >>> recorded = annotation_value_digest(make({"artifact_id": "a1"}))

    The schema then gains a marker (``asset_id`` derives from ``artifact_id``),
    and the derived field is filled:

    >>> marked = lambda uri: {("asset_id",)}
    >>> filled = make({"artifact_id": "a1", "asset_id": "sha256:h"})
    >>> annotation_value_digest(filled, resolve_derived=marked) == recorded
    False
    >>> value_digest_matches(filled, recorded, resolve_derived=marked)
    True
    >>> value_digest_matches(
    ...     make({"artifact_id": "a2"}), recorded, resolve_derived=marked
    ... )
    False
    """
    return recorded in _value_digests(
        annotation,
        scheme,
        resolve_derived,
        max_mixed_fills=max_mixed_fills,
        max_mixed_bytes=max_mixed_bytes,
    )


def accepted_value_digests(
    annotation: "Annotation",
    *,
    scheme: str = VALUE_DIGEST_SCHEME,
    resolve_derived: DerivedResolver | None = None,
    max_mixed_fills: int = MAX_MIXED_FILLS,
    max_mixed_bytes: int | None = MAX_MIXED_BYTES,
) -> frozenset[str]:
    """Every digest :func:`value_digest_matches` accepts for ``annotation``.

    For a verifier that memoizes per annotation and scheme and checks many
    recorded digests against one set; ``value_digest_matches`` stays the lazy
    one-off check. ``resolve_derived``, ``max_mixed_fills`` and ``max_mixed_bytes``
    are as in :func:`value_digest_matches`.
    """
    return frozenset(
        _value_digests(
            annotation,
            scheme,
            resolve_derived,
            max_mixed_fills=max_mixed_fills,
            max_mixed_bytes=max_mixed_bytes,
        )
    )


def annotation_body_digest(annotation: "Annotation") -> str:
    """Return the SHA-256 hex digest of ``{body, body_schema_uri}`` only.

    The narrow sibling of :func:`annotation_value_digest`. It drops the
    **entire** ``reference`` — *which asset* / *which node* / *which
    annotation*, not merely *when* — plus ``tier`` and ``confidence``. So the
    same caption over two **different assets** digests identically here, as
    does the same body asserted on two different tiers or at two different
    confidences.

    That is a correctness bug in any consumer that reads any of those. Reach
    for it only when the consumer demonstrably depends on nothing but what the
    annotation *says*; prefer :func:`annotation_value_digest` otherwise.

    >>> from uuid import uuid4
    >>> from lacing import Annotation, MediaRef, Provenance
    >>> from lacing import RationalTime, TimeInterval
    >>> def over(asset):
    ...     return Annotation(
    ...         id=uuid4(), tier="words",
    ...         reference=MediaRef(
    ...             asset_id=asset,
    ...             interval=TimeInterval(RationalTime(0), RationalTime(24000)),
    ...         ),
    ...         body={"text": "hello"},
    ...         body_schema_uri="annot://schema/word/v1",
    ...         provenance=Provenance(
    ...             was_generated_by="agent:m@1",
    ...             was_attributed_to="thor",
    ...             generated_at_time=RationalTime.now(),
    ...         ),
    ...     )

    Different **assets**, identical body digest — this is the footgun:

    >>> annotation_body_digest(over("sha256:interview")) == (
    ...     annotation_body_digest(over("sha256:broadcast"))
    ... )
    True
    >>> annotation_value_digest(over("sha256:interview")) == (
    ...     annotation_value_digest(over("sha256:broadcast"))
    ... )
    False

    >>> from uuid import uuid4
    >>> from lacing import Annotation, MediaRef, Provenance
    >>> from lacing import RationalTime, TimeInterval
    >>> def make(interval):
    ...     return Annotation(
    ...         id=uuid4(),
    ...         tier="words",
    ...         reference=MediaRef(asset_id="sha256:abc", interval=interval),
    ...         body={"text": "hello"},
    ...         body_schema_uri="annot://schema/word/v1",
    ...         provenance=Provenance(
    ...             was_generated_by="agent:m@1",
    ...             was_attributed_to="thor",
    ...             generated_at_time=RationalTime.now(),
    ...         ),
    ...     )
    >>> early = make(TimeInterval(RationalTime(0), RationalTime(24000)))
    >>> late = make(TimeInterval(RationalTime(24000), RationalTime(48000)))
    >>> annotation_body_digest(early) == annotation_body_digest(late)
    True
    >>> annotation_value_digest(early) == annotation_value_digest(late)
    False
    """
    return _digest(BODY_DIGEST_SCHEME, _payload(annotation, BODY_FIELDS))


def registered_prefills(uri: str) -> Mapping[tuple[str | None, ...], Any]:
    """The :class:`lacing.Derived` paths of the body schema registered at ``uri``,
    each mapped to its pre-fill value (:func:`lacing.derived_prefills`): the
    default ``resolve_derived`` of :func:`annotation_value_digest` and
    :func:`value_digest_matches` (lacing#109).

    Empty for an unregistered ``uri``, as :func:`registered_derived_paths`.
    """
    from lacing.derived import derived_prefills
    from lacing.schema import UnknownBodySchemaError, get_body_schema

    try:
        model = get_body_schema(uri)
    except UnknownBodySchemaError:
        return {}
    return derived_prefills(model)


def registered_derived_paths(uri: str) -> frozenset[tuple[str | None, ...]]:
    """The :class:`lacing.Derived` paths of the body schema registered at ``uri``:
    the paths-only form of :func:`registered_prefills`.

    Empty for an unregistered ``uri``: excluding less can only cost a spurious
    miss, never a wrong hit. Imports :mod:`lacing.schema` on first use, so this
    module stays stdlib-only at import time.
    """
    from lacing.schema import body_derived, is_registered

    return body_derived(uri) if is_registered(uri) else frozenset()


# --- internals ---------------------------------------------------------------


def _value_digests(
    annotation: "Annotation",
    scheme: str,
    resolve_derived: DerivedResolver | None,
    *,
    max_mixed_fills: int = MAX_MIXED_FILLS,
    max_mixed_bytes: int | None = MAX_MIXED_BYTES,
) -> Iterator[str]:
    """The digest of ``annotation`` under ``scheme``, then (lazily) the digests a
    producer unaware of the derived paths would have recorded under the same tag
    for the same value. See :func:`value_digest_matches` for why those are safe.

    The first digest costs what it always did: the body is dropped in place, and
    the whole body is dumped again only when a caller asks for a fallback."""
    if scheme not in VALUE_DIGEST_SCHEMES:
        raise ValueError(
            f"unknown value digest scheme {scheme!r}; known: {VALUE_DIGEST_SCHEMES}"
        )
    payload = _payload(annotation, VALUE_FIELDS)
    is_v1 = scheme == _V1_SCHEME
    if is_v1:  # v1 digests the whole body, and never consults the resolver for it
        yield _digest(_V1_SCHEME, payload)
    paths = (resolve_derived or registered_prefills)(annotation.body_schema_uri)
    if not paths:  # nothing to leave out: byte-identical to v1
        if not is_v1:
            yield _digest(_V1_SCHEME, payload)
        return
    from lacing.derived import fill_paths

    # A pre-fill that is not JSON (a datetime) cannot be in a recorded body:
    # try null for it instead.
    prefills = {
        tuple(path): prefill if _is_json(prefill) else None
        for path in paths
        for prefill in [paths[path] if isinstance(paths, Mapping) else None]
    }
    dropped = _pop_entries(payload["body"], prefills)  # private dump: edit it
    if not is_v1:
        yield _digest(VALUE_DIGEST_SCHEME, payload)
        yield _digest(_V1_SCHEME, _payload(annotation, VALUE_FIELDS))  # unchanged
    if not dropped:  # no derived field present: every fallback is the whole body
        return
    yield _digest(_V1_SCHEME, payload)  # derived fields absent when recorded
    seen = set()  # the null and pre-fill bodies coincide when every occurrence
    # present is of a path whose pre-fill is null: yield that body's digest once
    for fills in _distinct_fills(prefills):  # derived fields stored as null, or
        filled = _payload(annotation, VALUE_FIELDS)  # at their default, then
        if fill_paths(filled["body"], fills):  # else it is the whole body again
            digest = _digest(_V1_SCHEME, filled)
            if digest not in seen:
                seen.add(digest)
                yield digest
    # last, each occurrence in its own state, as canonical text (lacing#181)
    for canonical in _mixed_fills(
        payload, dropped, limit=max_mixed_fills, max_bytes=max_mixed_bytes
    ):
        yield _digest_canonical(_V1_SCHEME, canonical)


def _is_json(value: Any) -> bool:
    try:
        json.dumps(value)
    except (TypeError, ValueError):
        return False
    return True


def _pop_entries(body: dict, prefills: dict) -> list[tuple]:
    """Delete in place every entry of ``body`` a path of ``prefills`` names (as
    :func:`lacing.derived.drop_paths` does), and return each as
    ``(container, key, value, prefill)``, path by path, each in document order."""
    from lacing.derived import occurrences

    dropped = []
    # Shortest paths first: when a custom resolver names both an entry and one
    # inside it, the outer one is popped first, and the inner is then gone.
    for path, prefill in sorted(prefills.items(), key=lambda item: len(item[0])):
        for *parents, key in occurrences(body, path):
            container = _get(body, parents)
            dropped.append((container, key, container.pop(key), prefill))
    return dropped


_ABSENT = object()
"""The state of an occurrence recorded without its key (every other state is
the value it held)."""


def _mixed_fills(
    payload: dict, dropped: list, *, limit: int, max_bytes: int | None = None
) -> Iterator[str]:
    """``payload``, whose derived entries ``dropped`` were removed, with each of
    them in its own state: as now, absent, ``None``, or its path's pre-fill
    value. Only the mixed combinations (the bodies of the uniform ones were
    tried before), at most ``limit`` of them and until about ``max_bytes`` of
    canonical JSON have been hashed (at least one), the likeliest first, so a
    miss costs ``limit`` digests, never ``3**n``. Each is yielded as its
    canonical JSON text, rendered from segments (:class:`_SegmentedCanonical`,
    lacing#181) rather than dumped whole.

    Likeliest first (lacing#157): the occurrences filled now (not ``None``, not
    at their pre-fill) are where a late fill happened, so the combinations that
    move only those come first, each other occurrence held as now (still
    ``null`` or at its pre-fill now, it most likely was then too); then those
    that also move the others. Each in :func:`_by_distance` order.

    The segments leave ``payload`` as now; the whole-dump fallback edits it in
    place from one combination to the next, so a caller must not read it after."""
    from lacing.derived import memoized_same_json

    same_json = memoized_same_json()

    if len(dropped) < 2 or limit < 1:  # one site: every combination is uniform
        return
    options = [_states(value, prefill, same_json) for _, _, value, prefill in dropped]

    def uniform(fills: Sequence) -> dict[int, Any]:
        """The combination a uniform fill leaves the sites in: each at the
        state equal to its fill, else as now (it already held it)."""
        return {
            i: state
            for i, (states, fill) in enumerate(zip(options, fills))
            for state in states
            if same_json(state, fill)
        }

    n = len(dropped)
    tried = [
        uniform([_ABSENT] * n),
        uniform([None] * n),
        uniform([prefill for *_, prefill in dropped]),
    ]
    filled = [
        i
        for i, (_, _, value, prefill) in enumerate(dropped)
        if value is not None and not same_json(value, prefill)
    ]
    unfilled = set(range(n)).difference(filled)
    first = (
        {filled[j]: state for j, state in combo.items()}
        for combo in _by_distance([options[i] for i in filled], same=same_json)
    )
    then = (
        combo
        for combo in _by_distance(options, same=same_json)
        if not unfilled.isdisjoint(combo)
    )
    combos = itertools.chain(first, then if unfilled else ())

    def place(i: int, state: Any) -> None:
        container, key, *_ = dropped[i]
        if state is _ABSENT:
            del container[key]
        else:
            container[key] = state

    for container, key, value, _ in dropped:  # start from the body as now
        container[key] = value
    size = max(len(_canonical(payload)), 1)
    expected = limit if max_bytes is None else min(limit, max(1, max_bytes // size))
    containers = len({id(container) for container, *_ in dropped})
    # segments repay their setup, which grows with the containers, over enough candidates
    render = (
        _SegmentedCanonical.of(payload, dropped)
        if expected * size > SEGMENT_SETUP_BYTES_PER_CONTAINER * containers
        else None
    )
    cost = 1.0 if render is not None else WHOLE_DUMP_BYTE_COST
    hashed = 0.0
    applied: dict[int, Any] = {}  # the sites ``payload`` holds off "as now"
    for combo in itertools.islice((c for c in combos if c not in tried), limit):
        if render is not None:
            canonical = render.text(combo)
        else:  # a body the segments cannot render: dump it whole, as before
            for i in applied.keys() - combo.keys():
                place(i, dropped[i][2])
            for i, state in combo.items():
                if i not in applied or applied[i] is not state:
                    place(i, state)
            applied = combo
            canonical = _canonical(payload)
        yield canonical
        hashed += len(canonical) * cost
        if max_bytes is not None and hashed >= max_bytes:
            return


def _by_distance(
    options: Sequence[Sequence],
    *,
    same: Callable[[Any, Any], bool],
) -> Iterator[dict[int, Any]]:
    """Every combination of the sites' states other than "all as now", each as
    ``{site: state}`` for the sites it moves off "as now"; ``options[i]`` lists
    the states site ``i`` may be moved to, likeliest first.

    Fewest sites moved first: a trace recorded just before the last fill or two
    (the common case, lacing#157) is reached after about ``n`` or ``n**2``
    bodies, not ``3**n``. At each distance, the combinations whose moved sites
    share one state (``same``) come before those mixing states (one absent, one
    ``null``: images appended by different writers), the states taken in the
    order the sites rank them.

    >>> list(_by_distance([["a", "b"], ["a"]], same=lambda x, y: x == y))
    [{0: 'a'}, {1: 'a'}, {0: 'b'}, {0: 'a', 1: 'a'}, {0: 'b', 1: 'a'}]
    """
    forms: list = []  # every distinct state, in the order the sites rank them
    for rank in range(max(map(len, options), default=0)):
        for states in options:
            if rank < len(states) and not any(same(states[rank], f) for f in forms):
                forms.append(states[rank])
    sharing = [
        [(i, s) for i, states in enumerate(options) for s in states if same(s, form)]
        for form in forms
    ]
    for distance in range(1, len(options) + 1):
        for eligible in sharing:
            yield from map(dict, itertools.combinations(eligible, distance))
        for moved in itertools.combinations(range(len(options)), distance):
            for chosen in itertools.product(*(options[i] for i in moved)):
                if not all(same(s, chosen[0]) for s in chosen[1:]):
                    yield dict(zip(moved, chosen))


def _states(current: Any, prefill: Any, same: Callable[[Any, Any], bool]) -> list:
    """The states one occurrence may have been recorded in besides its current
    value, likeliest first: its pre-fill value (what ``model_dump()`` writes for
    a plain default), ``None``, absent; one equal to the current value or to an
    earlier one is left out."""
    states: list = []
    for state in (prefill, None, _ABSENT):
        if not any(same(state, other) for other in (current, *states)):
            states.append(state)
    return states


def _get(value: Any, address: Sequence) -> Any:
    for step in address:
        value = value[step]
    return value


def _distinct_fills(prefills: dict) -> list[dict]:
    """The pre-fill bodies worth trying: every derived path ``None`` (a writer
    that stores null), then each at its declared pre-fill value, when that
    differs (a ``model_dump()`` of a field defaulting to ``""``)."""
    nulled = dict.fromkeys(prefills)
    return [nulled] if prefills == nulled else [nulled, prefills]


def _payload(annotation: "Annotation", fields: Sequence[str]) -> dict[str, Any]:
    """Project ``annotation``'s JSON-mode dump onto ``fields``.

    Dumping the whole model once and projecting is deliberate: it routes every
    field through pydantic's JSON serializer, so ``RationalTime`` reaches the
    canonicaliser in its ``{v, r}`` wire form. Hand-assembling the payload from
    raw attributes bypasses that.

    The dump is preceded by :func:`reject_non_string_keys` over the *raw*
    body, because the check has to happen **before** the coercion it exists to
    catch — once dumped, the annihilated entry is already gone.
    """
    # Defense-in-depth, not the primary gate: the envelope validator refuses
    # these at construction (lacing#24), but model_copy/model_construct
    # bypass validators, and a wrong digest here is a wrong cache HIT.
    reject_non_string_keys(annotation.body, "body")
    dumped = annotation.model_dump(mode="json")
    return {field: dumped[field] for field in fields}


PARAMETERS_DIGEST_SCHEME = "lacing/parameters-digest/v1"
"""Domain-separation tag of :func:`parameters_digest`."""


def parameters_digest(params: Mapping[str, Any]) -> str:
    """The 64-hex SHA-256 identifying one parameter set (lacing#111).

    Canonical JSON (sorted keys, so dict order never matters), domain-separated
    by :data:`PARAMETERS_DIGEST_SCHEME`. Record it as
    ``Provenance.parameters_digest``; the parameters stay with the producer.

    >>> parameters_digest({"a": 1, "b": 2}) == parameters_digest({"b": 2, "a": 1})
    True
    >>> parameters_digest({"a": 1}) == parameters_digest({"a": 2})
    False
    >>> len(parameters_digest({}))
    64
    """
    if not isinstance(params, Mapping):
        raise TypeError(f"params must be a Mapping, got {type(params).__name__}")
    reject_non_string_keys(dict(params), "params")
    return _digest_canonical(PARAMETERS_DIGEST_SCHEME, _canonical(dict(params)))


def _canonical(value: Any) -> str:
    """The canonical JSON of ``value``: what every digest here hashes."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _digest_canonical(scheme: str, canonical: str) -> str:
    """:func:`_digest` of a payload whose canonical JSON is ``canonical``."""
    return hashlib.sha256(f"{scheme}\n{canonical}".encode("utf-8")).hexdigest()


class _SegmentedCanonical:
    """The canonical JSON of a payload whose derived sites change state, built from
    pre-rendered slots instead of dumped whole (lacing#181).

    The payload as now is rendered once into a flat list of slots: fixed text, one
    slot per entry of a dict that holds a site (a site's *container*) and one per
    comma between its entries. A candidate copies the list, re-renders only the
    containers it moves a site of (an absent site's slot and its comma go empty, so
    no stray comma is left), and joins: a list copy and a C-level join instead of a
    dump, which was 85-95% of a candidate's cost.

    The text is byte for byte :func:`_canonical` of the payload in that state (every
    piece goes through the same ``json.dumps``). :meth:`of` returns ``None``, and the
    caller dumps whole, when a token's text also occurs in the payload, or a site's
    container is not a dict.
    """

    _TOKEN = "\x00lacing-site-container-{}\x00"

    def __init__(
        self, slots: list, layout: dict, site_slot: list, keys: list, current: list
    ):
        self._slots = slots  # the payload as now
        self._layout = (
            layout  # container -> [(comma slot, site index or None, entry slot)]
        )
        self._site_slot = site_slot  # site i -> (container, its entry's position)
        self._keys = keys  # site i -> its '"key":' text
        self._current = current  # site i -> its value as now
        self._state_text: dict[tuple[int, int], tuple[Any, str]] = {}

    #: A container's token as ``json.dumps`` renders it (the ``\x00`` escaped).
    _RENDERED_TOKEN = re.compile(r'"\\u0000lacing-site-container-(\d+)\\u0000"')

    @classmethod
    def of(cls, payload: dict, dropped: list) -> "_SegmentedCanonical | None":
        order: dict[int, int] = {}  # id(container) -> container index
        by_index: list[dict] = []
        for container, *_ in dropped:
            if not isinstance(container, dict):
                return None
            if id(container) not in order:
                order[id(container)] = len(by_index)
                by_index.append(container)

        def shadow(value: Any) -> Any:
            if isinstance(value, dict):
                if id(value) in order:
                    return cls._TOKEN.format(order[id(value)])
                return {k: shadow(v) for k, v in value.items()}
            if isinstance(value, list):
                return [shadow(v) for v in value]
            return value

        site_of = {(order[id(c)], k): i for i, (c, k, *_) in enumerate(dropped)}
        top = _canonical(shadow(payload))
        entry_texts = {
            ci: [
                site_of.get(
                    (ci, key), json.dumps(key) + ":" + _canonical(shadow(c[key]))
                )
                for key in sorted(c)
            ]
            for ci, c in enumerate(by_index)
        }
        found = [int(m.group(1)) for m in cls._RENDERED_TOKEN.finditer(top)]
        found += [
            int(m.group(1))
            for es in entry_texts.values()
            for e in es
            if isinstance(e, str)
            for m in cls._RENDERED_TOKEN.finditer(e)
        ]
        if sorted(found) != list(range(len(by_index))):
            return None  # a token's text also occurs in the body itself

        keys = [json.dumps(key) + ":" for _c, key, *_ in dropped]
        current = [value for _c, _k, value, _p in dropped]
        if any(_canonical(shadow(v)) != _canonical(v) for v in current):
            return None  # a container is also reached through a site's value
        slots: list[str] = []
        variable: set[int] = set()  # the slots a candidate may change
        layout: dict[int, list] = {}
        site_slot: list = [None] * len(dropped)

        def emit(text: str) -> None:
            """``text`` into the slots, each container token expanded."""
            pos = 0
            for m in cls._RENDERED_TOKEN.finditer(text):
                slots.append(text[pos : m.start()])
                container(int(m.group(1)))
                pos = m.end()
            slots.append(text[pos:])

        def container(ci: int) -> None:
            slots.append("{")
            layout[ci] = []
            after_site = False  # a comma moves only once a site before it may be absent
            for n, entry in enumerate(entry_texts[ci]):
                comma = len(slots)
                slots.append("," if n else "")
                if isinstance(entry, int):  # a site, present as now
                    site_slot[entry] = (ci, n)
                    variable.update((comma, len(slots)))
                    layout[ci].append((comma, entry, len(slots)))
                    slots.append(keys[entry] + _canonical(current[entry]))
                    after_site = True
                else:
                    if after_site:
                        variable.add(comma)
                    layout[ci].append((comma if after_site else None, None, None))
                    emit(entry)
            slots.append("}")

        emit(top)
        # merge every run of fixed slots into one, so a candidate joins only the
        # variable slots and the fixed text between them
        merged: list[str] = []
        new_index: dict[int, int] = {}
        run: list[str] = []
        for i, slot in enumerate(slots):
            if i in variable:
                merged.append("".join(run))
                run = []
                new_index[i] = len(merged)
                merged.append(slot)
            else:
                run.append(slot)
        merged.append("".join(run))
        layout = {
            ci: [
                (
                    None if comma is None else new_index[comma],
                    site,
                    None if slot is None else new_index[slot],
                )
                for comma, site, slot in entries
            ]
            for ci, entries in layout.items()
        }
        return cls(merged, layout, site_slot, keys, current)

    def _site_text(self, i: int, state: Any) -> str:
        """``"key":value`` of site ``i`` in ``state`` (``""``: absent)."""
        if state is _ABSENT:
            return ""
        memo = (i, id(state))
        held = self._state_text.get(memo)
        if (
            held is None or held[0] is not state
        ):  # the state is kept, so its id is not reused
            held = self._state_text[memo] = (state, self._keys[i] + _canonical(state))
        return held[1]

    def text(self, combo: Mapping[int, Any]) -> str:
        """The canonical JSON of the payload with the sites of ``combo`` in their
        states and every other site as now."""
        slots = self._slots.copy()
        for ci in {self._site_slot[i][0] for i in combo}:
            first = True
            for comma, site, slot in self._layout[ci]:
                if site is not None:
                    state = combo.get(site, self._current[site])
                    if state is _ABSENT:
                        slots[comma] = slots[slot] = ""
                        continue
                    if site in combo:
                        slots[slot] = self._site_text(site, state)
                if comma is not None:  # None: no site before it, so it never moves
                    slots[comma] = "" if first else ","
                first = False
        return "".join(slots)


def _digest(scheme: str, payload: dict[str, Any]) -> str:
    """SHA-256 hex over ``scheme`` plus the canonical JSON of ``payload``.

    ``sort_keys=True`` canonicalises dict ordering recursively, which is what
    makes the digest independent of insertion order and stable across
    processes. ``scheme`` is a domain-separation tag: without it, two digest
    functions in this module whose payloads happened to coincide would return
    the same hex for different questions.
    """
    return _digest_canonical(scheme, _canonical(payload))
