"""``MappingStore`` — an ``IntervalAnnotationStore`` persisted to any ``MutableMapping``.

Where :class:`~lacing.store.sqlite.SqliteStore` owns a file, ``MappingStore``
owns nothing: the caller injects the persistence as a ``MutableMapping`` (a
plain ``dict``, a ``dol`` ``JsonFiles`` / ``Files`` store, an application's
"mall" entry, an S3-backed mapping, ...). An app that already keeps its data
in mappings can hand one to lacing as its annotation graph, so there is no
second persistence path beside the one it already has.

Layout inside the mapping
-------------------------
* **One key per annotation**: ``str(annotation.id)`` (a UUID string) ->
  ``annotation.model_dump(mode="json")``, the same JSON shape every other
  lacing surface (server, MCP, op-log) uses for an ``Annotation``.
* **Tiers under one reserved key** (``tiers_key``, default
  ``"__lacing_tiers__"``): ``{"tiers": [<Tier.to_wire()>, ...]}``. The key
  can never collide with an annotation key because a UUID string is exactly
  36 characters of hex and hyphens.

The mapping holds **JSON-ready dicts** by default. That is what a plain
``dict`` and ``dol``'s ``JsonFiles`` both want (``JsonFiles`` does the
``json.dumps`` itself). For a mapping that stores ``bytes`` or ``str`` (a raw
``Files`` store, a blob bucket), pass ``codec=JSON_BYTES_CODEC`` or
``JSON_STR_CODEC``, or your own :class:`MappingCodec`.

The interval index is :class:`~lacing.store.memory.MemoryStore`'s: the whole
mapping is loaded into it on construction and every mutation is written
through to the mapping *first* and applied to the index only if that write
succeeded. All Allen-relation queries are the in-memory ones; there is no
re-implementation here.

Lifecycle
---------
``close()`` is a harmless no-op that leaves the store usable (write-through
means there is nothing to flush, and the mapping is not ours to close).

Concurrency
-----------
**Single writer.** ``store.lock(key)`` excludes the threads of this process
over the same mapping *object*: every ``MappingStore`` built over it shares its
named locks (two wrappers over one folder or table are different objects and do
not; nor does it reach other processes). Unlike ``SqliteStore`` there is no cross-process
lock: the index is a snapshot taken at construction, so a second
``MappingStore`` over the same mapping (in this or another process) does not
see the first one's later writes, and two writers can overwrite each other's
tier registry. Serialise writers yourself, or open one store per process
lifetime. Keys foreign to the layout (anything that is neither a UUID string
nor ``tiers_key``) make construction raise rather than be silently skipped, so
point the store at a mapping (or a sub-mapping) dedicated to it.
"""

from __future__ import annotations

import json
import threading
import weakref
from collections.abc import Callable, Iterable, MutableMapping
from typing import Any, NamedTuple
from uuid import UUID

from lacing.model import Annotation
from lacing.store.base import StoreRefusedError, require_acyclic_parent
from lacing.store.locking import NamedLocks
from lacing.store.memory import MemoryStore
from lacing.store.memory import _key as _bucket_key
from lacing.tier import Tier, require_unused
from lacing.time import TimeInterval

DEFAULT_TIERS_KEY = "__lacing_tiers__"


class MappingCodec(NamedTuple):
    """How a JSON-ready ``dict`` is turned into what the mapping stores, and back."""

    encode: Callable[[dict], Any]
    decode: Callable[[Any], dict]


DICT_CODEC = MappingCodec(encode=lambda d: d, decode=lambda v: v)
"""Store the JSON-ready dict itself (``dict``, dol ``JsonFiles``). The default."""

JSON_BYTES_CODEC = MappingCodec(
    encode=lambda d: json.dumps(d).encode("utf-8"),
    decode=lambda v: json.loads(bytes(v).decode("utf-8")),
)
"""Store UTF-8 JSON ``bytes`` (a raw dol ``Files`` store, a blob bucket)."""

JSON_STR_CODEC = MappingCodec(
    encode=json.dumps,
    decode=lambda v: json.loads(v if isinstance(v, str) else bytes(v).decode("utf-8")),
)
"""Store JSON ``str``."""


def _is_annotation_key(key: object) -> bool:
    if not isinstance(key, str):
        return False
    try:
        return str(UUID(key)) == key
    except ValueError:
        return False


#: Process-wide named locks, one registry per backing mapping *object*, keyed
#: by ``id(mapping)`` so two stores over one mapping exclude each other. Weakly
#: valued: an entry lives only while some store holds its ``NamedLocks``, and
#: that store keeps the mapping alive, so a key's id cannot be recycled while
#: its entry exists. (A plain ``dict`` cannot itself be weak-referenced.)
_MAPPING_LOCKS: "weakref.WeakValueDictionary[int, NamedLocks]" = (
    weakref.WeakValueDictionary()
)
_MAPPING_LOCKS_GUARD = threading.Lock()


def _locks_for(mapping: MutableMapping) -> NamedLocks:
    with _MAPPING_LOCKS_GUARD:
        locks = _MAPPING_LOCKS.get(id(mapping))
        if locks is None:
            locks = _MAPPING_LOCKS[id(mapping)] = NamedLocks()
        return locks


class MappingStore(MemoryStore):
    """An ``IntervalAnnotationStore`` persisted to an injected ``MutableMapping``.

    >>> from lacing.store import MappingStore
    >>> backing = {}
    >>> store = MappingStore(backing)
    >>> len(backing)  # nothing written until something is added
    0

    Reopening over the same mapping sees the same annotations and tiers.

    Raises ``ValueError`` on a duplicate annotation id (as ``SqliteStore``
    does) and when an annotation is assigned under a key that is not its own
    interval; both would otherwise not survive a reload.
    """

    def __init__(
        self,
        mapping: MutableMapping,
        *,
        codec: MappingCodec = DICT_CODEC,
        tiers_key: str = DEFAULT_TIERS_KEY,
    ) -> None:
        if _is_annotation_key(tiers_key):
            raise ValueError(
                f"tiers_key {tiers_key!r} looks like an annotation id; "
                "choose a key that is not a UUID string"
            )
        super().__init__()
        self._mapping = mapping
        self._named_locks = _locks_for(mapping)
        self._codec = codec
        self._tiers_key = tiers_key
        self._ids: set[UUID] = set()
        self._load()

    # --- loading --------------------------------------------------------------

    def _load(self) -> None:
        for key in list(self._mapping):
            if key == self._tiers_key:
                for wire in self._codec.decode(self._mapping[key]).get("tiers", ()):
                    super().add_tier(Tier.from_wire(wire))
            elif _is_annotation_key(key):
                ann = Annotation.model_validate(self._codec.decode(self._mapping[key]))
                self._ids.add(ann.id)
                super().add(ann)
            else:
                raise ValueError(
                    f"MappingStore found foreign key {key!r} in the mapping: it is "
                    f"neither an annotation id nor the tiers key {self._tiers_key!r}. "
                    "Give the store a mapping (or sub-mapping) dedicated to it."
                )

    # --- write-through helpers ------------------------------------------------

    def _put(self, annotation: Annotation) -> None:
        self._mapping[str(annotation.id)] = self._codec.encode(
            annotation.model_dump(mode="json")
        )

    def _put_tiers(self, tiers: Iterable[Tier]) -> None:
        payload = {"tiers": [t.to_wire() for t in tiers]}
        self._mapping[self._tiers_key] = self._codec.encode(payload)

    # --- MutableMapping interface ---------------------------------------------

    def __setitem__(self, key: TimeInterval, value: list[Annotation]) -> None:
        with self._lock:
            self._set_bucket(key, value)

    def _set_bucket(self, key: TimeInterval, value: list[Annotation]) -> None:
        value = list(value)
        for ann in value:
            if ann.interval != key:
                raise ValueError(
                    f"annotation {ann.id} has interval {ann.interval}, "
                    f"not the key {key}; it would not survive a reload"
                )
        new_ids = {a.id for a in value}
        if len(new_ids) != len(value):
            raise ValueError("duplicate annotation ids in value")
        old = self._buckets.get(_bucket_key(key), [])
        old_ids = {a.id for a in old}
        clash = (new_ids & self._ids) - old_ids
        if clash:
            raise ValueError(
                f"annotation id(s) already in the store: {sorted(map(str, clash))}"
            )
        for ann in value:
            self._put(ann)
        for gone in old_ids - new_ids:
            del self._mapping[str(gone)]
        self._ids -= old_ids - new_ids
        self._ids |= new_ids
        super().__setitem__(key, value)

    def __delitem__(self, key: TimeInterval) -> None:
        with self._lock:
            self._del_bucket(key)

    def _del_bucket(self, key: TimeInterval) -> None:
        bucket = self._buckets.get(_bucket_key(key))
        if bucket is None:
            raise KeyError(key)
        ids = [a.id for a in bucket]
        for i in ids:
            del self._mapping[str(i)]
        self._ids.difference_update(ids)
        super().__delitem__(key)

    # --- annotation-level -----------------------------------------------------

    def add(self, annotation: Annotation) -> None:
        """Add an annotation to the store."""
        with self._lock:
            if annotation.id in self._ids:
                raise StoreRefusedError(
                    f"annotation id {annotation.id} already in the store"
                )
            self._put(annotation)
            self._ids.add(annotation.id)
            super().add(annotation)

    def remove(self, annotation_id: UUID) -> Annotation | None:
        """Remove the annotation with the given id; return it, or ``None`` if absent."""
        with self._lock:
            if annotation_id not in self._ids:
                return None
            del self._mapping[str(annotation_id)]
            self._ids.discard(annotation_id)
            return super().remove(annotation_id)

    def update(self, annotation: Annotation) -> None:
        """Replace the stored annotation that has the same id."""
        with self._lock:
            if annotation.id not in self._ids:
                raise KeyError(annotation.id)
            self._put(annotation)  # one key overwritten: never absent in the mapping
            super().update(annotation)

    # --- tier registry --------------------------------------------------------

    def add_tier(self, tier: Tier) -> None:
        """Register a tier; replaces one of the same name.

        :class:`StoreRefusedError` for a parent cycle."""
        merged = {t.name: t for t in self.tiers()}
        require_acyclic_parent(tier, merged.get)
        merged[tier.name] = tier
        self._put_tiers(merged.values())
        super().add_tier(tier)

    def remove_tier(self, name: str) -> Tier | None:
        """Unregister an unused tier; return it, or ``None`` if absent.

        Raises ``lacing.tier.TierInUseError`` while annotations or child tiers
        refer to it.
        """
        with self._lock:
            if self.get_tier(name) is None:
                return None
            require_unused(name, tiers=self.tiers(), annotations=self.by_tier(name))
            self._put_tiers([t for t in self.tiers() if t.name != name])
            return super().remove_tier(name)

    # --- lifecycle --------------------------------------------------------------

    def close(self) -> None:
        """No-op. Writes go through immediately and the mapping is the caller's.

        Present so code that calls ``store.close()`` after each use (as it does
        for ``SqliteStore``) can treat both alike; the store stays usable.
        """

    # --- misc -------------------------------------------------------------------

    def __repr__(self) -> str:
        return (
            f"MappingStore(<{len(self)} keys, {len(self._ids)} annotations, "
            f"over {type(self._mapping).__name__}>)"
        )
