# lacing.store.base

`IntervalAnnotationStore` — the headline Pythonic API.

A `MutableMapping[TimeInterval, list[Annotation]]` facade with methods
named after Allen’s relations. See ANN-DOC §C (“a natural design target”)
and BACK-DOC §4.1.

The facade hides the index. Phase 0 ships `MemoryStore` over
`intervaltree`. Phase 1 adds SQLite + R\*Tree (`.annot`) and PostgreSQL

+ `tstzrange` GiST. The mapping interface is the same in all three.

### Module Attributes

| [`STORE_WRITTEN_META_KEYS`](#lacing.store.base.STORE_WRITTEN_META_KEYS)   | The metadata keys a store writes itself (its format, its creation, its tick rate).   |
|----------------------------------------------------------------------------|--------------------------------------------------------------------------------------|

### Functions

| [`related`](#lacing.store.base.related)(store, query[, relation])      | The annotations of `store` whose interval has the *named* `relation` to `query`: how a surface that gets the name from its client asks a store.                                                                                                        |
|-----------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`require_acyclic_parent`](#lacing.store.base.require_acyclic_parent)(tier, get_tier) | Raise [`StoreRefusedError`](#lacing.store.base.StoreRefusedError) if registering `tier` would close a parent cycle (lacing#244): walking up from its parent, through the tiers `get_tier` (name -> `Tier` or `None`) knows, must never meet it. |

### Classes

| [`IntervalAnnotationStore`](#lacing.store.base.IntervalAnnotationStore)(\*args, \*\*kwargs)   | Protocol for any interval-keyed annotation store.   |
|------------------------------------------------------------------------------------------------|-----------------------------------------------------|

### Exceptions

| [`StoreRefusedError`](#lacing.store.base.StoreRefusedError)   | A write the store's integrity rules refuse (lacing#240): an annotation on a tier it lacks, a tier whose parent it lacks, an id it already holds.   |
|----------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------|

### *class* lacing.store.base.IntervalAnnotationStore(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

Protocol for any interval-keyed annotation store.

Conceptually a `MutableMapping[TimeInterval, list[Annotation]]`: keys
are `TimeInterval`; values are lists because multiple annotations can
share an interval (different tiers, multiple annotators, soft labels).

We use `Protocol` rather than inheriting from `MutableMapping` so
backends (in-memory, SQLite, Postgres) can structurally conform without
forcing a single class hierarchy. The mapping methods below match the
`MutableMapping` ABC; concrete backends like `MemoryStore`
implement the full interface.

#### add(annotation)

Append `annotation` to the list at its reference interval.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### add_tier(tier)

Register a tier.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### all()

Iterate every annotation in the store, order unspecified.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### at_tier(tier_name, query)

Annotations on `tier_name` that intersect `query`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### by_tier(tier_name)

All annotations on `tier_name`, regardless of interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### contains(query)

Annotations whose interval strictly contains `query` (Allen `di`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### during(query)

Annotations whose interval is strictly inside `query` (Allen `d`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### equals(query)

Allen `=`: identical interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### extend(annotations)

Add many; equivalent to repeated `.add` but adapters can optimize.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### find_by_parameters_digest(digest)

Every annotation whose `provenance.parameters_digest` is `digest`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### finishes(query)

Allen `f`: later start, same end.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### get_tier(name)

Return the tier with the given name, or `None`.

* **Return type:**
  [`Tier`](lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### intersects(query)

Annotations whose interval shares any time with `query`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### lock(key)

Exclusive lock named `key`, held for the `with` block.

Scoped to this store’s data (for `PostgresStore`, its owner and
project): holders of the same key exclude each other, different keys do
not. The reach of the exclusion is the backend’s: `MemoryStore`
excludes threads of this process, `SqliteStore` also other processes
on the host, `PostgresStore` every client of the database, on any
host. A holder that dies releases the lock. Not re-entrant.

* **Return type:**
  [`AbstractContextManager`](https://docs.python.org/3/library/contextlib.html#contextlib.AbstractContextManager)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

#### meets(query)

Allen `m`: `a.end == q.start`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### overlaps(query)

Strict Allen `o`: `a.start < q.start < a.end < q.end`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### relate(query, relations)

Annotations whose interval has any of the named `relations` to `query`.

Generic dispatch — useful when relations are computed at runtime.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### remove(annotation_id)

Remove and return the annotation with this id, or None if absent.

* **Return type:**
  [`Annotation`](lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### starts(query)

Allen `s`: same start, earlier end.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### tiers()

Registered tiers. Annotations may reference tiers not yet registered;
callers decide whether that’s an error.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Tier`](lacing.tier.html.md#lacing.tier.Tier)]

#### update(annotation)

Replace the stored annotation that has `annotation.id`, atomically.

One commit: a concurrent reader sees the old annotation or the new one,
never neither (`remove(id)` then `add(...)` leaves a gap in
between). The replacement may move to a different interval or tier.
Raises `KeyError` when no annotation has that id — use [`add()`](#lacing.store.base.IntervalAnnotationStore.add)
for a new one.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.store.base.STORE_WRITTEN_META_KEYS *= frozenset({'created_at', 'rate', 'schema_version'})*

The metadata keys a store writes itself (its format, its creation, its tick rate).
A surface may show them and never sets them for a client.

### *exception* lacing.store.base.StoreRefusedError

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

A write the store’s integrity rules refuse (lacing#240): an annotation on
a tier it lacks, a tier whose parent it lacks, an id it already holds.

Every backend raises this one type for it, whatever its own error is
(`sqlite3.IntegrityError`, psycopg’s `IntegrityError`), so a caller (the
server maps it to 422) never imports a backend’s driver to tell a refused
request from a failure.

### lacing.store.base.related(store, query, relation='intersects')

The annotations of `store` whose interval has the *named* `relation` to
`query`: how a surface that gets the name from its client asks a store.

`relation` is one of [`lacing.allen.RELATION_NAMES`](lacing.allen.html.md#lacing.allen.RELATION_NAMES), spelled exactly so;
any other name raises `ValueError`.

```pycon
>>> from lacing.store import MemoryStore
>>> from lacing.time import RationalTime, TimeInterval
>>> second = TimeInterval(RationalTime(0, 1), RationalTime(1, 1))
>>> list(related(MemoryStore(), second, "met_by"))
[]
>>> related(MemoryStore(), second, "near")
Traceback (most recent call last):
...
ValueError: unknown relation 'near'; expected one of: intersects, before, ...
```

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

### lacing.store.base.require_acyclic_parent(tier, get_tier)

Raise [`StoreRefusedError`](#lacing.store.base.StoreRefusedError) if registering `tier` would close a
parent cycle (lacing#244): walking up from its parent, through the tiers
`get_tier` (name -> `Tier` or `None`) knows, must never meet it.

```pycon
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
```

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)
