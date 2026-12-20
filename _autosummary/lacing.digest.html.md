# lacing.digest

Content digests over an annotation’s *value* — the freshness primitive.

lacing has **three** digests and they answer **three different questions**.
Collapsing any two of them is a silent correctness bug, so the boundary is
spelled out here and cross-referenced from the other two:

- [`lacing.hash_bytes()`](lacing.html.md#lacing.hash_bytes) / [`lacing.hash_file()`](lacing.html.md#lacing.hash_file) — SHA-256 over an
  **artifact’s bytes**. Answers  *“are these two files the same file?”*. This
  is the `Artifact.asset_id` contract ([`lacing.artifact`](lacing.artifact.html.md#module-lacing.artifact)).
- `lacing.server.etag.annotation_etag()` — BLAKE2b-128 over the \*\*whole
  annotation\*\*, `id` and `provenance` included. Answers  *“has this record
  been touched since I read it?”*. This is the `If-Match` / HTTP 412
  optimistic-concurrency primitive, and it is *deliberately* unstable across
  regenerations.
- [`annotation_value_digest()`](#lacing.digest.annotation_value_digest) (this module) — SHA-256 over an annotation’s
  **value**, `id` and `provenance` excluded. Answers  *“did the answer
  actually change?”*. This is the freshness / early-cutoff primitive.

A regeneration that produces byte-identical content mints a fresh `uuid4`
`id` and a fresh `provenance.generated_at_time`, so `annotation_etag`
changes while `annotation_value_digest` does not. That difference is the
entire point: it lets a downstream freshness check key on \*upstream output
values\* rather than on *upstream keys*, and stop propagating invalidation
when nothing actually changed.

## Why this lives in core and not under `lacing/server/`

`annotation_etag` sits at `lacing/server/etag.py`. Its own imports are
cheap, but importing any submodule of `lacing.server` executes
`lacing/server/__init__.py`, which imports the FastAPI app. The value
digest is consumed by the *execution* tier (`nw`, `falaw`), which must
not drag a web framework in. This module therefore has \*\*no runtime imports
beyond the standard library\*\* — the [`Annotation`](lacing.model.html.md#lacing.model.Annotation) import
is type-checking only.

## The inclusion boundary — and why each call was made

Getting this boundary wrong is a silent wrong-cache-**hit**, not a miss, so
each field is justified rather than assumed.

**Included** ([`VALUE_FIELDS`](#lacing.digest.VALUE_FIELDS)):

- `body` — it *is* the annotation’s value. Trivially included.
- `body_schema_uri` — the same `dict` means different things under
  different schemas, and a schema-version bump is a semantic change even when
  the payload bytes are unchanged. Excluding it would let a `.../v1` body
  satisfy a `.../v2` consumer’s cache lookup.
- `tier` — the tier is part of what the annotation asserts (which layer of
  the analysis this claim belongs to), and lacing’s tier stereotypes impose
  structural constraints. Two identical bodies on different tiers are
  different claims.
- `reference` — what the annotation is *about*: the asset and the interval.
  Re-timing an annotation changes its value. This is the one genuinely
  contested call (see below); it is included here and excluded from
  [`annotation_body_digest()`](#lacing.digest.annotation_body_digest), so the consumer chooses rather than guesses.
- `confidence` — a soft label whose confidence moved is a changed assertion.
  Downstream thresholding consumes it directly.

**Excluded**:

- `id` — a fresh `uuid4` on every regeneration. Including it makes the
  digest change unconditionally, which is exactly the `annotation_etag`
  behaviour this function exists to avoid.
- `provenance` — `generated_at_time` changes on every run, and
  `was_generated_by` / `was_derived_from` describe *how* the value was
  reached, not *what* it is. Two byte-identical answers produced by different
  activities are the same answer. (If a consumer needs to invalidate on a
  changed producer, that belongs in its **cache key** — which is keyed on
  inputs — not in the **value digest**, which addresses the output.)

Rule of thumb, stated once: \*key the cache on inputs; address the value by
content; record both in the trace.\* A system with only the first cannot cut
off early.

## `reference`: two functions, not a boolean

Whether `reference` belongs in a value digest is genuinely
consumer-dependent. A [`MediaRef`](lacing.model.html.md#lacing.model.MediaRef) carries an
`interval`, so re-timing busts every downstream digest — **correct** when
downstream consumes the timing (an animatic, a cut list), **wasteful** when
it consumes only the body (a caption translation). Rather than a boolean flag
or a wrong guess that needs migrating later, this module ships both:

- [`annotation_value_digest()`](#lacing.digest.annotation_value_digest) — the full value, `reference` included.
  **The default.** Use it unless you can state why the rest is irrelevant.
- [`annotation_body_digest()`](#lacing.digest.annotation_body_digest) — `{body, body_schema_uri}` only.

\*\*Be precise about what the narrow one drops, because “re-timing” undersells
it.\*\* `annotation_body_digest` drops the *entire* `reference` — the asset
identity as well as the interval — plus `tier` and `confidence`. Two
annotations carrying the same body over **different assets** digest alike
under it. Reach for it only when the consumer depends on nothing but what the
annotation *says*.

They are domain-separated (see [`VALUE_DIGEST_SCHEME`](#lacing.digest.VALUE_DIGEST_SCHEME)), so the two can
never collide even on an annotation whose payloads coincide.

## Stability guarantees, and their limits

The digest is stable **across processes**, **across dict insertion order**
(`sort_keys=True` canonicalises recursively) and \*\*across a store
round-trip\*\* (memory → `.annot` → memory).

## The safety claim, stated precisely

\*\*For a body that honours the `body` contract — i.e. contains only JSON
types, which is what validating against JSON Schema means — this digest never
returns a wrong cache *hit*.\*\* Two annotations with different values never
digest alike. It can return a spurious *miss*; that only costs a recompute.

That claim is bounded by the contract, and it is worth knowing exactly where
the boundary is, because an unbounded version of it would be false:

1. \*\*Non-`str` mapping keys raise\*\* [`NonStringBodyKeyError`](#lacing.digest.NonStringBodyKeyError).
   `model_dump(mode="json")` coerces keys to strings, so a body like
   `{1: "a", "1": "b"}` collapses to `{"1": "b"}` — an entire entry is
   annihilated, and two bodies differing only in the annihilated entry would
   digest **alike**. That is a wrong hit, so it is refused rather than
   documented. Such a body is already broken data: it does not survive a
   round-trip through any lacing store either (JSON object keys are strings).
2. **Python container types that JSON cannot distinguish digest alike** —
   `(1, 2)` and `[1, 2]` both serialise to `[1, 2]`. This is *not* a
   wrong hit within the contract: as JSON they are the same value, and a
   contract-honouring body cannot contain a tuple. A `set` additionally
   serialises in an order not stable across processes (a spurious miss), and
   a type pydantic cannot serialise at all raises
   `PydanticSerializationError` rather than digesting a `repr` that embeds
   a memory address.
3. **Equal-but-differently-serialised rationals digest differently.**
   [`RationalTime`](lacing.time.html.md#lacing.time.RationalTime) serialises as `{"v": …, "r": …}`, so
   > `RationalTime(1, 24)` and `RationalTime(2, 48)` compare **equal** but
   > digest differently — a rate change moves the digest even when the instant
   > is unchanged. This is a spurious *miss*. (`annotation_etag` has the same
   > property.)

Changing [`VALUE_FIELDS`](#lacing.digest.VALUE_FIELDS) or the canonicalisation is a \*\*breaking cache
invalidation event\*\* for every consumer: every digest changes at once. Bump
the scheme string when you do it, so the change is legible in a trace.

## Verifying a recorded digest: use [`value_digest_matches()`](#lacing.digest.value_digest_matches)

Which body fields `v2` leaves out depends on the [`lacing.Derived`](lacing.html.md#lacing.Derived)
markers registered when the digest is computed, so a recorded digest is checked
with [`value_digest_matches()`](#lacing.digest.value_digest_matches), whose docstring says what it accepts and why
(lacing#89).

The verifier must register the same markers as the producer, or the producer
none; otherwise a match it should find reads changed (a spurious miss, never a
wrong hit). So a marker *added to a schema that already had one* is a spurious
miss, unless the trace recorded the exclusion set.

A digest of the exclusion set in the scheme tag would not help: a trace records
one scheme for parents of many body schemas. A trace that records each entry’s
exclusion set `D'` itself can verify under it, through
`resolve_derived=lambda uri: D'`, but only while `D'` is a subset of today’s
derived paths: a marker since removed means the field now counts, and verifying
under the old `D'` would be a wrong hit. That is a trace-format concern for
consumers.

### Module Attributes

| [`VALUE_FIELDS`](#lacing.digest.VALUE_FIELDS)             | Annotation fields that constitute its *value*.                                                                                                                                                                                                                                                                                                                                                           |
|---------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`BODY_FIELDS`](#lacing.digest.BODY_FIELDS)              | The narrower payload for [`annotation_body_digest()`](#lacing.digest.annotation_body_digest).                                                                                                                                                                                                                                                                                                      |
| [`VALUE_DIGEST_SCHEME`](#lacing.digest.VALUE_DIGEST_SCHEME)      | Domain-separation tag mixed into [`annotation_value_digest()`](#lacing.digest.annotation_value_digest) by default.                                                                                                                                                                                                                                                                                  |
| [`VALUE_DIGEST_SCHEMES`](#lacing.digest.VALUE_DIGEST_SCHEMES)     | Every scheme [`annotation_value_digest()`](#lacing.digest.annotation_value_digest) can compute, oldest first.                                                                                                                                                                                                                                                                                       |
| [`MAX_MIXED_BYTES`](#lacing.digest.MAX_MIXED_BYTES)          | Default budget of canonical JSON bytes [`value_digest_matches()`](#lacing.digest.value_digest_matches) hashes over mixed-state bodies (lacing#161, lacing#181), beside [`MAX_MIXED_FILLS`](#lacing.digest.MAX_MIXED_FILLS): a miss stops once the candidates it hashed add up to this (at least one is tried), so a small body gets the whole count and a large one a bounded cost. |
| [`MAX_MIXED_FILLS`](#lacing.digest.MAX_MIXED_FILLS)          | Default budget of mixed-state bodies [`value_digest_matches()`](#lacing.digest.value_digest_matches) tries (lacing#152, lacing#157): a body whose derived fields were filled one occurrence at a time was recorded with each occurrence in its own state (as now, absent, `null`, at its pre-fill value), and every combination is a candidate.                                                  |
| [`BODY_DIGEST_SCHEME`](#lacing.digest.BODY_DIGEST_SCHEME)       | Domain-separation tag mixed into [`annotation_body_digest()`](#lacing.digest.annotation_body_digest).                                                                                                                                                                                                                                                                                              |
| [`PARAMETERS_DIGEST_SCHEME`](#lacing.digest.PARAMETERS_DIGEST_SCHEME) | Domain-separation tag of [`parameters_digest()`](#lacing.digest.parameters_digest).                                                                                                                                                                                                                                                                                                           |

### Functions

| [`parameters_digest`](#lacing.digest.parameters_digest)(params)                      | The 64-hex SHA-256 identifying one parameter set (lacing#111).                                                                                                                                                                                                                                                                                                                                                                                                                 |
|-------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`annotation_value_digest`](#lacing.digest.annotation_value_digest)(annotation, \*[, ...]) | Return the SHA-256 hex digest of `annotation`'s value.                                                                                                                                                                                                                                                                                                                                                                                                                         |
| [`annotation_body_digest`](#lacing.digest.annotation_body_digest)(annotation)             | Return the SHA-256 hex digest of `{body, body_schema_uri}` only.                                                                                                                                                                                                                                                                                                                                                                                                               |
| [`value_digest_matches`](#lacing.digest.value_digest_matches)(annotation, recorded, \*) | Whether `recorded`, a value digest a trace stored under `scheme`, still describes `annotation`'s value.                                                                                                                                                                                                                                                                                                                                                                        |
| [`accepted_value_digests`](#lacing.digest.accepted_value_digests)(annotation, \*[, ...])  | Every digest [`value_digest_matches()`](#lacing.digest.value_digest_matches) accepts for `annotation`.                                                                                                                                                                                                                                                                                                                                                                 |
| [`registered_prefills`](#lacing.digest.registered_prefills)(uri)                       | The [`lacing.Derived`](lacing.html.md#lacing.Derived) paths of the body schema registered at `uri`, each mapped to its pre-fill value ([`lacing.derived_prefills()`](lacing.html.md#lacing.derived_prefills)): the default `resolve_derived` of [`annotation_value_digest()`](#lacing.digest.annotation_value_digest) and [`value_digest_matches()`](#lacing.digest.value_digest_matches) (lacing#109). |
| [`registered_derived_paths`](#lacing.digest.registered_derived_paths)(uri)                  | The [`lacing.Derived`](lacing.html.md#lacing.Derived) paths of the body schema registered at `uri`: the paths-only form of [`registered_prefills()`](#lacing.digest.registered_prefills).                                                                                                                                                                                                                                                |

### Exceptions

| [`NonStringBodyKeyError`](#lacing.digest.NonStringBodyKeyError)   | An annotation `body` contains a mapping key that is not a `str`.   |
|--------------------------------------------------------------------------|--------------------------------------------------------------------|

### lacing.digest.BODY_DIGEST_SCHEME *= 'lacing/annotation-body-digest/v1'*

Domain-separation tag mixed into [`annotation_body_digest()`](#lacing.digest.annotation_body_digest).

### lacing.digest.BODY_FIELDS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('body', 'body_schema_uri')*

The narrower payload for [`annotation_body_digest()`](#lacing.digest.annotation_body_digest).

Note what this drops, which is more than timing: the **entire** `reference`
(*which asset* / *which node* / *which annotation*, not just *when*), plus
`tier` and `confidence`. Two annotations over different assets digest
alike here.

### lacing.digest.MAX_MIXED_BYTES *= 4000000*

Default budget of canonical JSON bytes [`value_digest_matches()`](#lacing.digest.value_digest_matches) hashes over
mixed-state bodies (lacing#161, lacing#181), beside [`MAX_MIXED_FILLS`](#lacing.digest.MAX_MIXED_FILLS): a miss
stops once the candidates it hashed add up to this (at least one is tried), so a
small body gets the whole count and a large one a bounded cost. `None` is no
byte budget.

Each candidate is rendered from pre-rendered segments (`_SegmentedCanonical`)
rather than dumped whole, which made a hashed byte about a quarter of its old cost
(the SHA-256 is now most of it), so the budget grew from 1.5 MB at about the same
miss cost: about 35 ms at 1,000 images (measured on an M-series Mac). A body whose
segments would not repay their setup is dumped whole, charged
`WHOLE_DUMP_BYTE_COST` per byte, at the old cost.

What it costs in reach: reaching a fill on the `k`-th image needs about `k`
candidates (`2k` with a non-null pre-fill), so the byte budget limits a last-fill
trace to about `sqrt(MAX_MIXED_BYTES / bytes_per_image)` images: 220 at 80 bytes
each, 70 at 800 (135 and 45 before lacing#181). Panels of a few dozen images, the
realistic case, are not limited; a verifier over larger ones can pass
`max_mixed_bytes=None` (or a larger budget) for the full count and its cost.

### lacing.digest.MAX_MIXED_FILLS *= 1024*

Default budget of mixed-state bodies [`value_digest_matches()`](#lacing.digest.value_digest_matches) tries
(lacing#152, lacing#157): a body whose derived fields were filled one
occurrence at a time was recorded with each occurrence in its own state (as
now, absent, `null`, at its pre-fill value), and every combination is a
candidate. There are `3**n` of them or more, so they are tried likeliest
first (see [`value_digest_matches()`](#lacing.digest.value_digest_matches)), and at most this many.

What it reaches, by enumeration, for a body small enough that the count is
the limit ([`MAX_MIXED_BYTES`](#lacing.digest.MAX_MIXED_BYTES) // body size is at least this: bodies up to
about 1.4 KB; see the byte budget for larger ones), counting only the images filled now (those
still `null` now are held as they are): with a `null` pre-fill (artful’s
`PanelImage`), a trace recorded before a panel’s last fill on up to 1024
images when that image was `null` then, 512 when absent; before its last two
on up to 43 when both were `null`, 22 when one was absent and one `null`;
before its last three, all `null`, on up to 15. A non-null pre-fill adds a
state per image: 512, 341, 31, 15 and 11. Past the budget, a body recorded in
a less likely state reads as changed: a spurious miss, never a wrong hit. An
occurrence `null` now but absent when recorded is moved only after every
combination of the filled ones, so with seven or more filled images it is past
the budget.

Cost: a miss computes up to this many more digests, each over the whole body,
so at most [`MAX_MIXED_BYTES`](#lacing.digest.MAX_MIXED_BYTES) of body bytes (lacing#161): about 0.36 s at
1,000 images without that budget (3.2 s before lacing#181), about 40 ms with it.

### *exception* lacing.digest.NonStringBodyKeyError

Bases: [`TypeError`](https://docs.python.org/3/builtins/exceptions.html#TypeError)

An annotation `body` contains a mapping key that is not a `str`.

JSON object keys are strings, so `model_dump(mode="json")` coerces
non-string keys — and two distinct keys can coerce to the *same* string,
silently annihilating an entry. `{1: "a", "1": "b"}` dumps to
`{"1": "b"}`; a body differing only in the lost entry would digest
identically, which is a wrong cache **hit**.

Since lacing#24 the *envelope* refuses such a body at validation — the
producer-side fix. This error lives here rather than in `lacing.model`
because this module is deliberately import-light (stdlib only, pinned by
test) and the model can import from it, not vice versa.

### lacing.digest.PARAMETERS_DIGEST_SCHEME *= 'lacing/parameters-digest/v1'*

Domain-separation tag of [`parameters_digest()`](#lacing.digest.parameters_digest).

### lacing.digest.VALUE_DIGEST_SCHEME *= 'lacing/annotation-value-digest/v2'*

Domain-separation tag mixed into [`annotation_value_digest()`](#lacing.digest.annotation_value_digest) by default.

`v2` leaves the body’s [`lacing.Derived`](lacing.html.md#lacing.Derived) fields out (see
[`lacing.derived`](lacing.derived.html.md#module-lacing.derived)); `v1` digested the whole body. A trace that recorded a
`v1` digest is still verifiable: pass `scheme="lacing/annotation-value-digest/v1"`.
Verify a recorded digest with [`value_digest_matches()`](#lacing.digest.value_digest_matches), not by recomputing it.

### lacing.digest.VALUE_DIGEST_SCHEMES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('lacing/annotation-value-digest/v1', 'lacing/annotation-value-digest/v2')*

Every scheme [`annotation_value_digest()`](#lacing.digest.annotation_value_digest) can compute, oldest first. Only
the latest excludes derived fields.

### lacing.digest.VALUE_FIELDS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('body', 'body_schema_uri', 'confidence', 'reference', 'tier')*

Annotation fields that constitute its *value*. See the module docstring for
why each is in, and why `id` and `provenance` are out.

### lacing.digest.accepted_value_digests(annotation, `*`, scheme='lacing/annotation-value-digest/v2', resolve_derived=None, max_mixed_fills=1024, max_mixed_bytes=4000000)

Every digest [`value_digest_matches()`](#lacing.digest.value_digest_matches) accepts for `annotation`.

For a verifier that memoizes per annotation and scheme and checks many
recorded digests against one set; `value_digest_matches` stays the lazy
one-off check. `resolve_derived`, `max_mixed_fills` and `max_mixed_bytes`
are as in [`value_digest_matches()`](#lacing.digest.value_digest_matches).

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.digest.annotation_body_digest(annotation)

Return the SHA-256 hex digest of `{body, body_schema_uri}` only.

The narrow sibling of [`annotation_value_digest()`](#lacing.digest.annotation_value_digest). It drops the
**entire** `reference` — *which asset* / *which node* / \*which
annotation\*, not merely *when* — plus `tier` and `confidence`. So the
same caption over two **different assets** digests identically here, as
does the same body asserted on two different tiers or at two different
confidences.

That is a correctness bug in any consumer that reads any of those. Reach
for it only when the consumer demonstrably depends on nothing but what the
annotation *says*; prefer [`annotation_value_digest()`](#lacing.digest.annotation_value_digest) otherwise.

```pycon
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
```

Different **assets**, identical body digest — this is the footgun:

```pycon
>>> annotation_body_digest(over("sha256:interview")) == (
...     annotation_body_digest(over("sha256:broadcast"))
... )
True
>>> annotation_value_digest(over("sha256:interview")) == (
...     annotation_value_digest(over("sha256:broadcast"))
... )
False
```

```pycon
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
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.digest.annotation_value_digest(annotation, `*`, scheme='lacing/annotation-value-digest/v2', resolve_derived=None)

Return the SHA-256 hex digest of `annotation`’s value.

Covers `body`, `body_schema_uri`, `tier`, `reference` and
`confidence`. Excludes `id` and `provenance`, so a regeneration that
produces identical content produces an identical digest. Also excludes the
body’s [`lacing.Derived`](lacing.html.md#lacing.Derived) fields (scheme `v2` onwards): a value
derivable from another field of the body does not change what a render reads.

A body with no derived fields (no marker, or a schema that is not
registered) digests exactly as under `v1`, so only marked schemas change
digest. To check a digest a trace recorded, call [`value_digest_matches()`](#lacing.digest.value_digest_matches).

`scheme` selects which computation to run, so a digest recorded under an
older scheme can be re-verified (see [`VALUE_DIGEST_SCHEMES`](#lacing.digest.VALUE_DIGEST_SCHEMES)).
`resolve_derived` maps a `body_schema_uri` to the paths to leave out; the
default reads the registered body schema ([`registered_prefills()`](#lacing.digest.registered_prefills)), and
a schema that is not registered excludes nothing. It may return a plain
collection of paths, or a `Mapping` of path to pre-fill value: the value
an unfilled field holds, which [`value_digest_matches()`](#lacing.digest.value_digest_matches) tries besides
`None` (a collection means `None` for each).

Use this for freshness and early cutoff. For optimistic concurrency use
`lacing.server.etag.annotation_etag()` instead — two digests, two
jobs, and neither substitutes for the other.

```pycon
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
```

A regeneration — new `id`, new timestamp, same content — digests the same:

```pycon
>>> a = make()
>>> b = make(provenance=Provenance(
...     was_generated_by="agent:m@1",
...     was_attributed_to="thor",
...     generated_at_time=RationalTime(999),
... ))
>>> annotation_value_digest(a) == annotation_value_digest(b)
True
```

A changed body does not:

```pycon
>>> annotation_value_digest(make(body={"text": "goodbye"})) == (
...     annotation_value_digest(a)
... )
False
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.digest.parameters_digest(params)

The 64-hex SHA-256 identifying one parameter set (lacing#111).

Canonical JSON (sorted keys, so dict order never matters), domain-separated
by [`PARAMETERS_DIGEST_SCHEME`](#lacing.digest.PARAMETERS_DIGEST_SCHEME). Record it as
`Provenance.parameters_digest`; the parameters stay with the producer.

```pycon
>>> parameters_digest({"a": 1, "b": 2}) == parameters_digest({"b": 2, "a": 1})
True
>>> parameters_digest({"a": 1}) == parameters_digest({"a": 2})
False
>>> len(parameters_digest({}))
64
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.digest.registered_derived_paths(uri)

The [`lacing.Derived`](lacing.html.md#lacing.Derived) paths of the body schema registered at `uri`:
the paths-only form of [`registered_prefills()`](#lacing.digest.registered_prefills).

Empty for an unregistered `uri`: excluding less can only cost a spurious
miss, never a wrong hit. Imports [`lacing.schema`](lacing.schema.html.md#module-lacing.schema) on first use, so this
module stays stdlib-only at import time.

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]]

### lacing.digest.registered_prefills(uri)

The [`lacing.Derived`](lacing.html.md#lacing.Derived) paths of the body schema registered at `uri`,
each mapped to its pre-fill value ([`lacing.derived_prefills()`](lacing.html.md#lacing.derived_prefills)): the
default `resolve_derived` of [`annotation_value_digest()`](#lacing.digest.annotation_value_digest) and
[`value_digest_matches()`](#lacing.digest.value_digest_matches) (lacing#109).

Empty for an unregistered `uri`, as [`registered_derived_paths()`](#lacing.digest.registered_derived_paths).

* **Return type:**
  [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### lacing.digest.value_digest_matches(annotation, recorded, `*`, scheme='lacing/annotation-value-digest/v2', resolve_derived=None, max_mixed_fills=1024, max_mixed_bytes=4000000)

Whether `recorded`, a value digest a trace stored under `scheme`, still
describes `annotation`’s value.

The check a freshness verifier makes, instead of comparing
[`annotation_value_digest()`](#lacing.digest.annotation_value_digest) with `recorded` by hand. Besides the
digest computed now, it accepts the ones a producer that did not know the
body’s [`lacing.Derived`](lacing.html.md#lacing.Derived) paths (no marker yet, or schema not
registered) would have recorded for the same value, all `v1`-tagged: the
whole current body (nothing changed since); the current body with the
derived fields dropped (they were absent then and have been filled since,
the change `v2` exists to ignore); and the current body with the derived
fields set to `None`, or to their pre-fill values (they were stored that
way then: by default the JSON default each field declares, which is what a
`model_dump()` stores for a plain default, not for a `default_factory`,
which declares none, nor through a `field_serializer`).
It does so under `v1` as well, where the whole-body digest is the computed
one: which fields are derivable belongs to the schema, not to the scheme.

None of these is a wrong cache hit. With `D` today’s derived paths, the
whole-body digest matches only if the recorded body *is* the current one,
the dropped one only if it is the current body minus `D`, and the filled
ones only if it is the current body with `D` set to `None` or to the
pre-fill values. Dropping and filling touch nothing outside `D`, so either
way the two bodies agree outside `D`, which is exactly what the `v2`
digest already accepts. `resolve_derived` is as in
[`annotation_value_digest()`](#lacing.digest.annotation_value_digest).

Derived fields filled one occurrence at a time (each image of a panel)
leave bodies recorded in **mixed** states: one occurrence filled, another
`null`, a third absent. Those are accepted too, each occurrence in any of
its states (lacing#152), and for the same reason: every mix agrees with the
current body outside `D`. They are tried last, likeliest first
(lacing#157): moving only the occurrences filled now before moving those
still `null` or at their pre-fill, fewest occurrences moved first, each
at its pre-fill value before `null` before absent; and at most
`max_mixed_fills` of them ([`MAX_MIXED_FILLS`](#lacing.digest.MAX_MIXED_FILLS)), and no more than
`max_mixed_bytes` of canonical JSON in all ([`MAX_MIXED_BYTES`](#lacing.digest.MAX_MIXED_BYTES), so a
body of a thousand occurrences costs about 50 ms, not seconds). A body
recorded in a state past either budget reads as changed.

```pycon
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
```

The schema then gains a marker (`asset_id` derives from `artifact_id`),
and the derived field is filled:

```pycon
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
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)
