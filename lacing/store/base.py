"""``IntervalAnnotationStore`` — the headline Pythonic API.

A ``MutableMapping[TimeInterval, list[Annotation]]`` facade with methods
named after Allen's relations. See ANN-DOC §C ("a natural design target")
and BACK-DOC §4.1.

The facade hides the index. Phase 0 ships ``MemoryStore`` over
``intervaltree``. Phase 1 adds SQLite + R*Tree (``.annot``) and PostgreSQL
+ ``tstzrange`` GiST. The mapping interface is the same in all three.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import AbstractContextManager
from typing import Protocol, runtime_checkable

from lacing.allen import RELATION_BY_NAME, RELATION_NAMES, AllenRelation
from lacing.model import Annotation
from lacing.tier import Tier
from lacing.time import TimeInterval


class StoreRefusedError(ValueError):
    """A write the store's integrity rules refuse (lacing#240): an annotation on
    a tier it lacks, a tier whose parent it lacks, an id it already holds.

    Every backend raises this one type for it, whatever its own error is
    (``sqlite3.IntegrityError``, psycopg's ``IntegrityError``), so a caller (the
    server maps it to 422) never imports a backend's driver to tell a refused
    request from a failure.
    """


#: The metadata keys a store writes itself (its format, its creation, its tick rate).
#: A surface may show them and never sets them for a client.
STORE_WRITTEN_META_KEYS = frozenset({"schema_version", "created_at", "rate"})


def require_acyclic_parent(tier: Tier, get_tier) -> None:
    """Raise :class:`StoreRefusedError` if registering ``tier`` would close a
    parent cycle (lacing#244): walking up from its parent, through the tiers
    ``get_tier`` (name -> :class:`Tier` or ``None``) knows, must never meet it.

    >>> from lacing.tier import Tier, TierStereotype
    >>> a = Tier("a")
    >>> b = Tier("b", stereotype=TierStereotype.INCLUDED_IN, parent="a")
    >>> known = {"a": a, "b": b}
    >>> require_acyclic_parent(Tier("c", stereotype=TierStereotype.INCLUDED_IN, parent="b"), known.get)
    >>> require_acyclic_parent(
    ...     Tier("a", stereotype=TierStereotype.INCLUDED_IN, parent="b"), known.get)
    Traceback (most recent call last):
    ...
    lacing.store.base.StoreRefusedError: store refused: tier 'a' cannot descend from itself: a -> b -> a
    """
    chain, cursor, seen = [tier.name], tier.parent, set()
    while cursor is not None:
        chain.append(cursor)
        if cursor in seen:  # a cycle already stored, not through ``tier``
            break
        seen.add(cursor)
        if cursor == tier.name:
            raise StoreRefusedError(
                f"store refused: tier {tier.name!r} cannot descend from itself: "
                + " -> ".join(chain)
            )
        known = get_tier(cursor)
        cursor = known.parent if known is not None else None


#: The relations every store has its own method for, asked first: Postgres's ``during``
#: finds points, its ``relate`` does not. ``relate`` answers the others.
_RELATIONS_WITH_A_METHOD = frozenset(
    {
        "intersects",
        "during",
        "contains",
        "overlaps",
        "meets",
        "starts",
        "finishes",
        "equals",
    }
)


def related(
    store: IntervalAnnotationStore, query: TimeInterval, relation: str = "intersects"
) -> Iterator[Annotation]:
    """The annotations of ``store`` whose interval has the *named* ``relation`` to
    ``query``: how a surface that gets the name from its client asks a store.

    ``relation`` is one of :data:`lacing.allen.RELATION_NAMES`, spelled exactly so;
    any other name raises ``ValueError``.

    >>> from lacing.store import MemoryStore
    >>> from lacing.time import RationalTime, TimeInterval
    >>> second = TimeInterval(RationalTime(0, 1), RationalTime(1, 1))
    >>> list(related(MemoryStore(), second, "met_by"))
    []
    >>> related(MemoryStore(), second, "near")
    Traceback (most recent call last):
    ...
    ValueError: unknown relation 'near'; expected one of: intersects, before, ...
    """
    if relation not in RELATION_NAMES:
        raise ValueError(
            f"unknown relation {relation!r}; expected one of: "
            f"{', '.join(RELATION_NAMES)}"
        )
    if relation in _RELATIONS_WITH_A_METHOD:
        return getattr(store, relation)(query)
    return store.relate(query, {RELATION_BY_NAME[relation]})


@runtime_checkable
class IntervalAnnotationStore(Protocol):
    """Protocol for any interval-keyed annotation store.

    Conceptually a ``MutableMapping[TimeInterval, list[Annotation]]``: keys
    are ``TimeInterval``; values are lists because multiple annotations can
    share an interval (different tiers, multiple annotators, soft labels).

    We use ``Protocol`` rather than inheriting from ``MutableMapping`` so
    backends (in-memory, SQLite, Postgres) can structurally conform without
    forcing a single class hierarchy. The mapping methods below match the
    ``MutableMapping`` ABC; concrete backends like :class:`MemoryStore`
    implement the full interface.
    """

    # --- Mapping interface (from MutableMapping) -----------------------------
    # Indexing by TimeInterval returns the annotations at that exact key.
    # For "everything that overlaps t" use .intersects(t).

    def __getitem__(self, key: TimeInterval) -> list[Annotation]: ...
    def __setitem__(self, key: TimeInterval, value: list[Annotation]) -> None: ...
    def __delitem__(self, key: TimeInterval) -> None: ...
    def __iter__(self) -> Iterator[TimeInterval]: ...
    def __len__(self) -> int: ...

    # --- Annotation-level convenience ---------------------------------------

    def add(self, annotation: Annotation) -> None:
        """Append ``annotation`` to the list at its reference interval."""
        ...

    def remove(self, annotation_id) -> Annotation | None:
        """Remove and return the annotation with this id, or None if absent."""
        ...

    def update(self, annotation: Annotation) -> None:
        """Replace the stored annotation that has ``annotation.id``, atomically.

        One commit: a concurrent reader sees the old annotation or the new one,
        never neither (``remove(id)`` then ``add(...)`` leaves a gap in
        between). The replacement may move to a different interval or tier.
        Raises ``KeyError`` when no annotation has that id — use :meth:`add`
        for a new one.
        """
        ...

    def all(self) -> Iterator[Annotation]:
        """Iterate every annotation in the store, order unspecified."""
        ...

    def lock(self, key: str) -> AbstractContextManager[None]:
        """Exclusive lock named ``key``, held for the ``with`` block.

        Scoped to this store's data (for ``PostgresStore``, its owner and
        project): holders of the same key exclude each other, different keys do
        not. The reach of the exclusion is the backend's: ``MemoryStore``
        excludes threads of this process, ``SqliteStore`` also other processes
        on the host, ``PostgresStore`` every client of the database, on any
        host. A holder that dies releases the lock. Not re-entrant.
        """
        ...

    # --- Allen-relation queries ---------------------------------------------
    # Each returns annotations whose reference interval has the named relation
    # to ``query``. ``intersects`` is the union of nine non-disjoint relations.

    def intersects(self, query: TimeInterval) -> Iterator[Annotation]:
        """Annotations whose interval shares any time with ``query``."""
        ...

    def during(self, query: TimeInterval) -> Iterator[Annotation]:
        """Annotations whose interval is strictly inside ``query`` (Allen ``d``)."""
        ...

    def contains(self, query: TimeInterval) -> Iterator[Annotation]:
        """Annotations whose interval strictly contains ``query`` (Allen ``di``)."""
        ...

    def overlaps(self, query: TimeInterval) -> Iterator[Annotation]:
        """Strict Allen ``o``: ``a.start < q.start < a.end < q.end``."""
        ...

    def meets(self, query: TimeInterval) -> Iterator[Annotation]:
        """Allen ``m``: ``a.end == q.start``."""
        ...

    def starts(self, query: TimeInterval) -> Iterator[Annotation]:
        """Allen ``s``: same start, earlier end."""
        ...

    def finishes(self, query: TimeInterval) -> Iterator[Annotation]:
        """Allen ``f``: later start, same end."""
        ...

    def equals(self, query: TimeInterval) -> Iterator[Annotation]:
        """Allen ``=``: identical interval."""
        ...

    def relate(
        self, query: TimeInterval, relations: Iterable[AllenRelation]
    ) -> Iterator[Annotation]:
        """Annotations whose interval has any of the named ``relations`` to ``query``.

        Generic dispatch — useful when relations are computed at runtime.
        """
        ...

    # --- Tier filters --------------------------------------------------------

    def by_tier(self, tier_name: str) -> Iterator[Annotation]:
        """All annotations on ``tier_name``, regardless of interval."""
        ...

    def find_by_parameters_digest(self, digest: str) -> Iterator[Annotation]:
        """Every annotation whose ``provenance.parameters_digest`` is ``digest``."""
        ...

    def at_tier(self, tier_name: str, query: TimeInterval) -> Iterator[Annotation]:
        """Annotations on ``tier_name`` that intersect ``query``."""
        ...

    # --- Tier registry -------------------------------------------------------

    def tiers(self) -> Iterator[Tier]:
        """Registered tiers. Annotations may reference tiers not yet registered;
        callers decide whether that's an error."""
        ...

    def add_tier(self, tier: Tier) -> None:
        """Register a tier."""
        ...

    def get_tier(self, name: str) -> Tier | None:
        """Return the tier with the given name, or ``None``."""
        ...

    # --- Bulk -----------------------------------------------------------------

    def extend(self, annotations: Iterable[Annotation]) -> None:
        """Add many; equivalent to repeated ``.add`` but adapters can optimize."""
        ...
