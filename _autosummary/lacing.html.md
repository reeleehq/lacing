# lacing

lacing — interval annotation system.

Standoff, interval-keyed annotations with rational time, ELAN tier
stereotypes, Allen’s interval algebra, and a `MutableMapping` facade.

Quick start:

```pycon
>>> from lacing import RationalTime, TimeInterval, Annotation, MemoryStore
>>> # Load a TextGrid, query overlaps, save as WebVTT — see misc/docs/.
```

Read `CLAUDE.md` and `misc/docs/Lacing Development Roadmap.md` for the
full story. `.claude/skills/` contains the rules.

### Functions

| [`generated_by_model`](#lacing.generated_by_model)(was_generated_by, \*[, ...])    | Whether `was_generated_by` names a model or service, or `None` when it cannot be told.                                                                                                                                                                                                                                                                                                                                                  |
|-----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`generator_id_findings`](#lacing.generator_id_findings)(value, \*[, prefixes, ...])  | What `value` does differently from the documented convention; empty if nothing.                                                                                                                                                                                                                                                                                                                                                         |
| [`owes_ai_disclosure`](#lacing.owes_ai_disclosure)(was_generated_by, \*[, ...])    | Whether an artifact with this provenance must be disclosed as AI-made.                                                                                                                                                                                                                                                                                                                                                                  |
| [`check_id_slug`](#lacing.check_id_slug)(value, \*[, label, max_length, ...]) | Return `value` if it is an id slug, else raise [`IdSlugError`](#lacing.IdSlugError).                                                                                                                                                                                                                                                                                                                            |
| [`distinct_id_slug`](#lacing.distinct_id_slug)(value, \*[, max_length, ...])     | `value` itself when it is already an id slug, else its slug plus a short digest of `value`.                                                                                                                                                                                                                                                                                                                                             |
| [`is_id_slug`](#lacing.is_id_slug)(value, \*[, max_length])                | Whether `value` is a string that satisfies the id-slug rule.                                                                                                                                                                                                                                                                                                                                                                            |
| [`slugify_id`](#lacing.slugify_id)(value, \*[, max_length, fallback])      | A best-effort id slug for `value`: the *suggestion* in a refusal.                                                                                                                                                                                                                                                                                                                                                                       |
| [`parse_generator_id`](#lacing.parse_generator_id)(value)                          | Parse `value`, or return `None` when it is not of the generator-id shape.                                                                                                                                                                                                                                                                                                                                                               |
| [`warn_if_malformed`](#lacing.warn_if_malformed)(value)                           | Emit a [`GeneratorIdWarning`](#lacing.GeneratorIdWarning), pointed at the caller outside lacing, when `value` is not of the generator-id shape; return `value`.                                                                                                                                                                                                                                                        |
| [`restriction_breach`](#lacing.restriction_breach)(restriction[, use, checks])     | Why `use` breaks `restriction`, or `None` (an unstated use by default).                                                                                                                                                                                                                                                                                                                                                                 |
| [`normalize_territory`](#lacing.normalize_territory)(territory)                     | `territory` as an ISO 3166-1 alpha-2 code (or `WORLDWIDE`), `None` when unstated.                                                                                                                                                                                                                                                                                                                                                       |
| [`territory_excluded`](#lacing.territory_excluded)(excluded, territory, \*[, ...]) | Whether a use in `territory` falls in `excluded` (a region covers its members).                                                                                                                                                                                                                                                                                                                                                         |
| [`unplaceable_codes`](#lacing.unplaceable_codes)(codes, \*[, regions])            | The recorded `codes` no use can be placed against, as recorded: one that is not an ISO code, an alias of one, or a region, and `WORLDWIDE` (everywhere).                                                                                                                                                                                                                                                                                |
| [`keep_rights`](#lacing.keep_rights)(record, previous, \*[, content_hash])  | `record`, carrying forward the `rights` of the record it replaces when it states none for the same bytes (lacing#60; the choice is in lacing#94).                                                                                                                                                                                                                                                                                       |
| [`resolve_in_mall`](#lacing.resolve_in_mall)(ref, mall, \*, default_store)      | What `ref` names in `mall` (store names -> [`ArtifactStore`](#lacing.ArtifactStore)).                                                                                                                                                                                                                                                                                                                             |
| [`content_hash_of`](#lacing.content_hash_of)(record)                            | The content hash naming `record`'s bytes in the blob store, if it has one.                                                                                                                                                                                                                                                                                                                                                              |
| [`hash_bytes`](#lacing.hash_bytes)(data)                                   | Return the canonical `asset_id` (SHA-256 hex) for `data`.                                                                                                                                                                                                                                                                                                                                                                               |
| [`hash_file`](#lacing.hash_file)(path, \*[, chunk_size])                  | Return the canonical `asset_id` (SHA-256 hex) for the file at `path`.                                                                                                                                                                                                                                                                                                                                                                   |
| [`annotation_value_digest`](#lacing.annotation_value_digest)(annotation, \*[, ...])     | Return the SHA-256 hex digest of `annotation`'s value.                                                                                                                                                                                                                                                                                                                                                                                  |
| [`annotation_body_digest`](#lacing.annotation_body_digest)(annotation)                 | Return the SHA-256 hex digest of `{body, body_schema_uri}` only.                                                                                                                                                                                                                                                                                                                                                                        |
| [`value_digest_matches`](#lacing.value_digest_matches)(annotation, recorded, \*)     | Whether `recorded`, a value digest a trace stored under `scheme`, still describes `annotation`'s value.                                                                                                                                                                                                                                                                                                                                 |
| [`accepted_value_digests`](#lacing.accepted_value_digests)(annotation, \*[, ...])      | Every digest [`value_digest_matches()`](#lacing.value_digest_matches) accepts for `annotation`.                                                                                                                                                                                                                                                                                                                          |
| [`registered_prefills`](#lacing.registered_prefills)(uri)                           | The [`lacing.Derived`](#lacing.Derived) paths of the body schema registered at `uri`, each mapped to its pre-fill value ([`lacing.derived_prefills()`](#lacing.derived_prefills)): the default `resolve_derived` of [`annotation_value_digest()`](#lacing.annotation_value_digest) and [`value_digest_matches()`](#lacing.value_digest_matches) (lacing#109). |
| [`register_store_migration`](#lacing.register_store_migration)(\*, store_kind, ...)      | Register a forward store migration from `from_version` to `to_version`.                                                                                                                                                                                                                                                                                                                                                                 |
| [`migrate_annot_file`](#lacing.migrate_annot_file)(path, \*[, to_version])         | Migrate a `.annot` file in place, returning `(from, to)` versions.                                                                                                                                                                                                                                                                                                                                                                      |
| [`replay_oplog`](#lacing.replay_oplog)(log, \*[, until_clock, ...])          | Rebuild a store by replaying `log` up to (and including) `until_clock`.                                                                                                                                                                                                                                                                                                                                                                 |
| [`register_processor`](#lacing.register_processor)([func, name])                   | Register a processor under `name` (defaults to the function name).                                                                                                                                                                                                                                                                                                                                                                      |
| [`registered_processors`](#lacing.registered_processors)()                            | Names of every registered processor, sorted.                                                                                                                                                                                                                                                                                                                                                                                            |
| [`run_processor_async`](#lacing.run_processor_async)(name, \*, store, oplog, ...)   | Run a processor in the current event loop.                                                                                                                                                                                                                                                                                                                                                                                              |
| [`run_processor_sync`](#lacing.run_processor_sync)(name, \*, store, oplog, ...)    | Run a processor synchronously and return its result.                                                                                                                                                                                                                                                                                                                                                                                    |
| [`get_tracer`](#lacing.get_tracer)([name, version])                        | Return a tracer or a no-op fallback.                                                                                                                                                                                                                                                                                                                                                                                                    |
| [`maybe_span`](#lacing.maybe_span)(tracer, name, \*\*attributes)           | Open a span on `tracer`, attaching `attributes` if supported.                                                                                                                                                                                                                                                                                                                                                                           |
| [`traced`](#lacing.traced)(tracer[, span_name, record_args])           | Decorator: wrap a function in a span on `tracer`.                                                                                                                                                                                                                                                                                                                                                                                       |
| [`instrument_otel`](#lacing.instrument_otel)(app, \*[, tracer_name])            | Add OpenTelemetry instrumentation to a FastAPI app.                                                                                                                                                                                                                                                                                                                                                                                     |
| [`is_otel_active`](#lacing.is_otel_active)()                                   | Quick check: is OTel installed AND a TracerProvider configured?                                                                                                                                                                                                                                                                                                                                                                         |
| [`cohen_kappa`](#lacing.cohen_kappa)(a, b)                                  | Cohen's kappa for two annotators on a categorical label.                                                                                                                                                                                                                                                                                                                                                                                |
| [`krippendorff_alpha`](#lacing.krippendorff_alpha)(annotations, \*[, distance])    | Krippendorff's α across any number of annotators.                                                                                                                                                                                                                                                                                                                                                                                       |
| [`interval_iou`](#lacing.interval_iou)(a, b)                                 | Intersection-over-Union for two time intervals.                                                                                                                                                                                                                                                                                                                                                                                         |
| [`boundary_iou`](#lacing.boundary_iou)(a, b)                                 | Mean IoU between two sets of intervals via greedy best-match.                                                                                                                                                                                                                                                                                                                                                                           |
| [`register_body_schema`](#lacing.register_body_schema)(uri, model, \*[, force, ...]) | Register `model` as the validator for `uri`.                                                                                                                                                                                                                                                                                                                                                                                            |
| [`on_register`](#lacing.on_register)(listener, \*[, replay])                | Call `listener(uri, model)` whenever a body schema is registered.                                                                                                                                                                                                                                                                                                                                                                       |
| [`body_locations`](#lacing.body_locations)(uri)                                | The location-marked fields of the body schema for `uri` (see [`lacing.locations`](lacing.locations.html.md#module-lacing.locations)): `{field spelling: "url" | "path"}`.                                                                                                                                                                                                                                            |
| [`derived_paths`](#lacing.derived_paths)(model)                               | The paths, from the root of a `model` body, of its [`Derived`](#lacing.Derived) fields.                                                                                                                                                                                                                                                                                                                     |
| [`derived_prefills`](#lacing.derived_prefills)(model)                            | Every path of [`derived_paths()`](#lacing.derived_paths), mapped to the value its field holds before it is filled: its declared JSON default, or `None` when there is none (see `derived_defaults()` for which paths have one).                                                                                                                                                                                   |
| [`location_fields`](#lacing.location_fields)(model)                             | `{field spelling: kind}` for the [`Location`](#lacing.Location)-marked fields of `model` and of the models nested in it.                                                                                                                                                                                                                                                                                     |
| [`register_migration`](#lacing.register_migration)(\*, schema_name, ...[, force])  | Register a forward migration from `v<from_version>` to `v<to_version>`.                                                                                                                                                                                                                                                                                                                                                                 |
| [`default_version`](#lacing.default_version)(schema_name)                       | The major version `schema_name` resolves to, or None if none is registered.                                                                                                                                                                                                                                                                                                                                                             |
| [`migrate_to_default`](#lacing.migrate_to_default)(body, \*, from_uri)             | Migrate `body` to the [`default_version()`](#lacing.default_version) of its schema.                                                                                                                                                                                                                                                                                                                                 |
| [`json_schema`](#lacing.json_schema)(uri)                                   | Return the JSON Schema for the body model registered at `uri`.                                                                                                                                                                                                                                                                                                                                                                          |
| [`export_json_schemas`](#lacing.export_json_schemas)(target_dir, \*[, ...])         | Write every registered schema as JSON files under `target_dir`.                                                                                                                                                                                                                                                                                                                                                                         |
| [`render_artifact_exhibit`](#lacing.render_artifact_exhibit)(annotations, \*, out_dir)  | Render an annotation graph as a human-readable artifact exhibit.                                                                                                                                                                                                                                                                                                                                                                        |
| [`migrate`](#lacing.migrate)(body, \*, from_uri, to_uri)                | Migrate `body` from `from_uri` to `to_uri` via registered steps.                                                                                                                                                                                                                                                                                                                                                                        |
| [`validate_body`](#lacing.validate_body)(body, uri)                           | Validate `body` against the schema registered for `uri`.                                                                                                                                                                                                                                                                                                                                                                                |

### Classes

| [`RationalTime`](#lacing.RationalTime)(value[, rate])                       | A point in time as `value / rate` seconds.                                                                                                                                                                         |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`TimeInterval`](#lacing.TimeInterval)(start, end)                          | A half-open interval `[start, end)`.                                                                                                                                                                               |
| [`Tier`](#lacing.Tier)(name, \*[, stereotype, parent, metadata])    | A named annotation layer with optional parent and stereotype.                                                                                                                                                      |
| [`TierStereotype`](#lacing.TierStereotype)(\*values)                          | Constraints on how a child tier relates to its parent tier.                                                                                                                                                        |
| [`Annotation`](#lacing.Annotation)(\*, id, tier, reference, body, ...)    | The single annotation envelope.                                                                                                                                                                                    |
| [`MediaRef`](#lacing.MediaRef)(\*[, kind])                              | Reference to a region of a content-addressed media asset.                                                                                                                                                          |
| [`NodeRef`](#lacing.NodeRef)(\*[, kind])                               | Reference to a node in a structured scene/document graph.                                                                                                                                                          |
| [`AnnotationRef`](#lacing.AnnotationRef)(\*[, kind, interval])               | Reference to another annotation (for discussion threads, review, derivations).                                                                                                                                     |
| [`Provenance`](#lacing.Provenance)(\*, was_generated_by, ...[, ...])      | W3C PROV-O subset, embedded inline on every annotation.                                                                                                                                                            |
| [`GeneratorId`](#lacing.GeneratorId)(prefix, name[, version])              | A parsed `was_generated_by`: `<prefix>:<name>[@<version>]`.                                                                                                                                                        |
| [`Artifact`](#lacing.Artifact)(\*, asset_id, kind[, path, url, ...])    | A content-addressed generated file with provenance.                                                                                                                                                                |
| [`Rights`](#lacing.Rights)(\*, provider[, id, title, license, ...])   | Who owns the bytes of an *acquired* artifact, and on what terms.                                                                                                                                                   |
| [`Restriction`](#lacing.Restriction)(\*, kind[, terms])                    | One usage restriction that a licence code does not imply (lacing#106).                                                                                                                                             |
| [`Use`](#lacing.Use)(\*[, revenue_usd, territory, standalone])     | One use of an asset, as the restrictions on it ask about it.                                                                                                                                                       |
| [`ArtifactStore`](#lacing.ArtifactStore)(catalog[, blobs, on_write, ...])    | Facade over an artifact `catalog` and an optional `blobs` store.                                                                                                                                                   |
| [`ResolvedArtifact`](#lacing.ResolvedArtifact)(key, record, content_hash, data) | What [`ArtifactStore.resolve()`](#lacing.ArtifactStore.resolve) found.                                                                                                                               |
| [`ArtifactRef`](#lacing.ArtifactRef)(key[, store, pin])                    | A reference to an artifact: its `key`, the `store` that files it when known, and the content `pin` when it names one: the store's content hash, 64 hex digits of SHA-256 (an `Artifact.asset_id`), kept lowercase. |
| [`AllenRelation`](#lacing.AllenRelation)(\*values)                           | The thirteen Allen relations.                                                                                                                                                                                      |
| [`IntervalAnnotationStore`](#lacing.IntervalAnnotationStore)(\*args, \*\*kwargs)       | Protocol for any interval-keyed annotation store.                                                                                                                                                                  |
| [`MemoryStore`](#lacing.MemoryStore)()                                     | `IntervalAnnotationStore` implementation over `intervaltree`.                                                                                                                                                      |
| [`MappingStore`](#lacing.MappingStore)(mapping, \*[, codec, tiers_key])     | An `IntervalAnnotationStore` persisted to an injected `MutableMapping`.                                                                                                                                            |
| [`SqliteStore`](#lacing.SqliteStore)(path, \*[, check_same_thread, ...])   | SQLite-backed `IntervalAnnotationStore`.                                                                                                                                                                           |
| [`OpLog`](#lacing.OpLog)(\*args, \*\*kwargs)                         | Append-only log of mutations.                                                                                                                                                                                      |
| [`OpLogEntry`](#lacing.OpLogEntry)(clock, operation, target_id, payload)  | One row of the op-log.                                                                                                                                                                                             |
| [`InMemoryOpLog`](#lacing.InMemoryOpLog)()                                   | Simple list-backed op-log.                                                                                                                                                                                         |
| [`SqliteOpLog`](#lacing.SqliteOpLog)(path, \*[, check_same_thread])        | Op-log backed by a SQLite table.                                                                                                                                                                                   |
| [`Location`](#lacing.Location)(kind)                                    | Field marker: this body field holds a location of `kind`.                                                                                                                                                          |
| [`Derived`](#lacing.Derived)(source)                                   | Field marker: this body field is derivable from the sibling field `source`.                                                                                                                                        |

### Exceptions

| [`LossyTimeConversionError`](#lacing.LossyTimeConversionError)                    | Raised when a rate or seconds conversion would lose precision.                                                                            |
|----------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------|
| [`GeneratorIdWarning`](#lacing.GeneratorIdWarning)                          | A `was_generated_by` that is not of the `<prefix>:<name>[@<version>]` shape.                                                              |
| [`IdSlugError`](#lacing.IdSlugError)(message, \*, value, label, ...) | An id refused by [`check_id_slug()`](#lacing.check_id_slug).                                                        |
| [`NonStringBodyKeyError`](#lacing.NonStringBodyKeyError)                       | An annotation `body` contains a mapping key that is not a `str`.                                                                          |
| [`SchemaMismatchError`](#lacing.SchemaMismatchError)                         | Raised when opening a `.annot` file with an incompatible schema.                                                                          |
| [`StoreMigrationError`](#lacing.StoreMigrationError)                         | Raised when a store migration step is missing or fails.                                                                                   |
| [`ProcessorError`](#lacing.ProcessorError)                              | Raised when a registered processor's invocation fails.                                                                                    |
| [`RegistryConflictError`](#lacing.RegistryConflictError)                       | A registration would replace a *different* object already registered under its key.                                                       |
| [`RegistryConflictWarning`](#lacing.RegistryConflictWarning)                     | No longer emitted: a conflicting registration raises [`RegistryConflictError`](#lacing.RegistryConflictError) (lacing#121). |
| [`BodySchemaError`](#lacing.BodySchemaError)                             | Raised when a body fails validation against its registered schema.                                                                        |
| [`EmptySchemaRegistryError`](#lacing.EmptySchemaRegistryError)                    | Raised when an export would write an empty registry over real artifacts.                                                                  |
| [`UnknownBodySchemaError`](#lacing.UnknownBodySchemaError)                      | Raised when an annotation's body_schema_uri has no registered model.                                                                      |
| [`MigrationError`](#lacing.MigrationError)                              | Raised when a migration step is missing or fails.                                                                                         |

### *class* lacing.AllenRelation(\*values)

Bases: [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Enum`](https://docs.python.org/3/library/enum.html#enum.Enum)

The thirteen Allen relations.

Symbols match Allen (1983); inverse pairs end in `i`.

#### inverse()

The inverse relation.

* **Return type:**
  [`AllenRelation`](lacing.allen.html.md#lacing.allen.AllenRelation)

### *class* lacing.Annotation(`*`, id, tier, reference, body, body_schema_uri, provenance, confidence=None)

Bases: `SchemaModel`

The single annotation envelope. `body` is typed by `body_schema_uri`.

#### *property* interval *: [TimeInterval](lacing.time.html.md#lacing.time.TimeInterval) | [None](https://docs.python.org/3/builtins/constants.html#None)*

the reference’s interval, if any.

* **Type:**
  Convenience

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.AnnotationRef(`*`, kind='annotation', target_id, interval=None)

Bases: `SchemaModel`

Reference to another annotation (for discussion threads, review, derivations).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.Artifact(`*`, asset_id, kind, path=None, url=None, bytes_size, duration_s=None, mime=None, provenance, cost_usd=None, producer_call_id=None, rights=None)

Bases: `BaseModel`

A content-addressed generated file with provenance.

`asset_id` is the SHA-256 hex digest of the artifact’s bytes. Two
artifacts with the same `asset_id` are byte-identical regardless of
where they live — so caches keyed on `asset_id` are safe across
machines and re-runs.

`provenance` reuses [`lacing.Provenance`](#lacing.Provenance) so the lineage chain
(`was_derived_from`, `was_generated_by`) is the same for artifacts
and annotations. An annotation referencing an artifact does so via
`MediaRef(asset_id=artifact.asset_id, …)`.

#### *classmethod* from_bytes(data, `*`, kind, was_generated_by, was_attributed_to, path=None, url=None, was_derived_from=(), activity='create', generated_at_time=None, duration_s=None, mime=None, cost_usd=None, producer_call_id=None, rights=None)

Create an Artifact from in-memory bytes.

* **Return type:**
  [`Artifact`](lacing.artifact.html.md#lacing.artifact.Artifact)

#### *classmethod* from_path(path, `*`, kind, was_generated_by, was_attributed_to, was_derived_from=(), activity='create', generated_at_time=None, duration_s=None, mime=None, cost_usd=None, producer_call_id=None, rights=None)

Create an Artifact from a local file. Hashes the file’s bytes.

* **Return type:**
  [`Artifact`](lacing.artifact.html.md#lacing.artifact.Artifact)

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

#### to_media_ref(interval)

Return a [`lacing.MediaRef`](#lacing.MediaRef) pointing at this artifact.

Use this to attach an annotation to a region of the artifact:
`MediaRef(asset_id=artifact.asset_id, interval=…)`.

* **Return type:**
  MediaRef

### *class* lacing.ArtifactRef(key, store=None, pin=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A reference to an artifact: its `key`, the `store` that files it when
known, and the content `pin` when it names one: the store’s content hash,
64 hex digits of SHA-256 (an `Artifact.asset_id`), kept lowercase.

Raises `ValueError` for a reference that would not read back as itself: an
empty key or one with whitespace, a key starting with `/` or ending in
`@<sha256>`, a store with `/` in it, or a pin that is not 64 hex digits.

#### format()

The reference as text: `artifact:[<store>/]<key>[@<pin>]`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### locate(mall, `*`, default_store)

This reference with its `store` decided against `mall`.

A `store` already set is kept. Otherwise the key’s first segment names
a store of `mall` when the rest is itself a key (so `takes/` and
`takes//a` stay whole) and that store holds it, or when
`default_store` does not hold the whole key (so a pinned reference
whose key was since deleted still finds its store); else the whole key
belongs to `default_store`.

```pycon
>>> mall = {"transcripts": {}, "takes": {"a": 1}}
>>> ArtifactRef.parse("artifact:takes/a").locate(mall, default_store="transcripts")
ArtifactRef(key='a', store='takes', pin=None)
>>> ArtifactRef.parse("artifact:k").locate(mall, default_store="transcripts")
ArtifactRef(key='k', store='transcripts', pin=None)
```

* **Return type:**
  [`ArtifactRef`](lacing.artifact_ref.html.md#lacing.artifact_ref.ArtifactRef)

#### *classmethod* parse(text, `*`, require_prefix=True)

The reference `text` spells, with the whole name as `key`
(`store` is `None`; see [`locate()`](#lacing.ArtifactRef.locate)).

`require_prefix=False` also reads a name without `artifact:`, the
`<store>/<key>@<sha256>` that an records in a take’s manifest.

Anything it refuses raises `ValueError("not an artifact reference: ...")`,
chained to the key’s own error when that is the reason.

```pycon
>>> ArtifactRef.parse("  artifact:k  ")
ArtifactRef(key='k', store=None, pin=None)
>>> ArtifactRef.parse("take.srt")
Traceback (most recent call last):
...
ValueError: not an artifact reference: 'take.srt'
>>> ArtifactRef.parse("takes/a", require_prefix=False)
ArtifactRef(key='takes/a', store=None, pin=None)
```

* **Return type:**
  [`ArtifactRef`](lacing.artifact_ref.html.md#lacing.artifact_ref.ArtifactRef)

### *class* lacing.ArtifactStore(catalog, blobs=None, \*, on_write=<function keep_rights>, content_hash_of=<function content_hash_of>)

Bases: [`MutableMapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.MutableMapping)

Facade over an artifact `catalog` and an optional `blobs` store.

The object *is* a `MutableMapping[str, record]` over the catalog —
`store[artifact_id]`, iteration, `len`, `get`, `clear` and the
rest of the mapping surface all act on artifact **metadata records**. The
heavier byte operations ([`put_blob()`](#lacing.ArtifactStore.put_blob), [`get_blob()`](#lacing.ArtifactStore.get_blob),
[`has_blob()`](#lacing.ArtifactStore.has_blob)) are rich methods that are deliberately *not* squeezed
into the mapping protocol.

* **Parameters:**
  * **catalog** ([`MutableMapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.MutableMapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), `BaseModel`]) – Injected `id -> record` store. Records are pydantic models
    (`lacing.Artifact` by default, but any `BaseModel` works). The
    store itself does not inspect the record’s shape; the default
    `on_write` policy reads a `rights` field when there is one.
  * **blobs** ([`MutableMapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.MutableMapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Injected `content_hash -> bytes` store, or `None` for a
    catalog-only store (Stage-1 metadata persistence). Blob methods
    raise / no-op when it is `None`. This is the *raw* backend:
    on a filesystem backend its own `del` and iteration do no
    containment check, so go through [`delete_blob()`](#lacing.ArtifactStore.delete_blob) and
    [`iter_blobs()`](#lacing.ArtifactStore.iter_blobs) (and the read methods) rather than touching
    `store.blobs` directly (lacing#55).
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Keyword-only. `on_write(record, previous) -> record`, the
    policy every catalog write through the facade (`store[k] = r`,
    [`save()`](#lacing.ArtifactStore.save), `update`) passes through. `previous()` reads the
    record being replaced: `None` for a new key; it raises
    `ValueError` when that record cannot be read (it may hold rights,
    so delete it to write over it). The default,
    [`keep_rights()`](#lacing.keep_rights), keeps the `rights` of a record replaced by a
    rights-less one for the same bytes (lacing#60); `None` writes
    records as given (last write wins). The default policy matches
    records by the store’s `content_hash_of`; a policy that wraps
    [`keep_rights()`](#lacing.keep_rights) passes it on itself (`content_hash=`). Writes straight to
    `catalog` bypass it.
  * **content_hash_of** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – Keyword-only. `content_hash_of(record) -> str | None`, how
    the store reads the blob hash a record names. [`resolve()`](#lacing.ArtifactStore.resolve),
    [`count_refs()`](#lacing.ArtifactStore.count_refs) and the default `on_write` ([`keep_rights()`](#lacing.keep_rights))
    all use it. Defaults to [`content_hash_of()`](#lacing.content_hash_of); [`from_sql()`](#lacing.ArtifactStore.from_sql)
    sets it from its `content_hash_of` argument, so the store and
    its `content_hash` column agree.

Construct one with [`in_memory()`](#lacing.ArtifactStore.in_memory) or [`from_directory()`](#lacing.ArtifactStore.from_directory) rather than
wiring the backing stores by hand, unless you are injecting a custom
backend.

#### blob_location(content_hash)

Resolve the cheapest *servable* location for a blob — without
reading its bytes. The capability the HTTP layer probes to serve a
blob the most efficient way, generalizing [`blob_path()`](#lacing.ArtifactStore.blob_path) so
filesystem / S3 / R2 backends all answer one probe:

- **object-store** backends (S3/R2) that expose a presigned-URL
  capability — a `url_for(content_hash)` callable — return a \*\*URL
  string\*\*, so the caller can 302-redirect and let the object store
  serve the bytes (and HTTP `Range`) directly, off the app process;
- **filesystem** backends return a local **Path** (see
  [`blob_path()`](#lacing.ArtifactStore.blob_path)) so the caller hands the OS the file (Range free);
- everything else (plain `dict`, or a missing blob) returns
  `None` — the cue to fall back to [`iter_blob()`](#lacing.ArtifactStore.iter_blob) streaming.

Callers treat `None` as “stream it”, not as an error.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### blob_path(content_hash)

Return the local filesystem path of the blob, or `None`.

The store’s blob backend is opaque (any `MutableMapping`), but some
backends — notably the filesystem-backed `dol.Files` produced by
[`from_directory()`](#lacing.ArtifactStore.from_directory) — store each blob as one file under a known
root directory. This method exposes that path *when available*, so a
caller (e.g. a FastAPI route serving video) can hand the OS the file
descriptor and let it answer HTTP `Range` requests directly. It
returns `None` for:

- blob stores without a `rootdir` attribute (e.g. plain `dict`,
  object-store backends — callers should fall back to
  [`iter_blob()`](#lacing.ArtifactStore.iter_blob));
- blobs that are not present.
- a `content_hash` that does not resolve to a path *inside*
  `rootdir` (path traversal, e.g. `"../../etc/passwd"` or an
  absolute path, or a same-named symlink pointing outside the
  store) — refused rather than served (lacing#50).

Callers must treat `None` as the cue to use the streaming read
path, not as an error. Deleting and listing blobs have contained
counterparts too ([`delete_blob()`](#lacing.ArtifactStore.delete_blob), [`iter_blobs()`](#lacing.ArtifactStore.iter_blobs)), and the
[`from_directory()`](#lacing.ArtifactStore.from_directory) catalog confines artifact ids the same way
(lacing#55).

The containment check is *point-in-time*: the returned path is the
fully resolved, symlink-free location of a regular file that was
inside `rootdir` when checked. The caller opens it later, by name,
so if untrusted parties can write into `rootdir` itself, open it
with `O_NOFOLLOW` — or serve via [`iter_blob()`](#lacing.ArtifactStore.iter_blob), which reads
through a descriptor and has no such window.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### content_hash_of()

The content hash naming `record`’s bytes in the blob store, if it has one.

Its `asset_id` (a [`lacing.Artifact`](#lacing.Artifact)) when that is a string, else its
`content_hash` (reelee’s records) when that is, else `None` (a record
filed before its bytes exist).

```pycon
>>> from types import SimpleNamespace as Record
>>> content_hash_of(Record(asset_id="a1", content_hash="c1"))
'a1'
>>> content_hash_of(Record(content_hash="c1")), content_hash_of(Record())
('c1', None)
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### count_refs(content_hash)

How many catalog records point at `content_hash` (a blob).

The reference count that a garbage collector needs: a blob is safe to
delete only when **no** catalog record still names its content hash.
Content-addressed blobs are deduplicated, so two artifacts can share
one blob — deleting the blob the moment one of them goes away would
orphan the other.

This is the *probe* half of a capability pair (mirroring
[`blob_location()`](#lacing.ArtifactStore.blob_location) probing a blob store for `url_for`): a catalog
backend that can answer the count cheaply — the SQL catalog from
[`from_sql()`](#lacing.ArtifactStore.from_sql), via an indexed `content_hash` column — exposes a
`refcount_by_content_hash` callable, and this method uses it so the
count is **one indexed query, not a full catalog scan**. Any other
catalog (dict, `Files`) falls back to scanning every record. The
facade is unchanged either way; only the speed differs. The scan reads
each record’s hash with the store’s `content_hash_of`, the accessor
[`from_sql()`](#lacing.ArtifactStore.from_sql) also fills its column with, so both agree.

* **Parameters:**
  **content_hash** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The blob’s content hash (`Artifact.asset_id`).
* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)
* **Returns:**
  The number of catalog records whose content hash equals
  `content_hash`.

#### delete_blob(content_hash)

Delete the blob `content_hash`; `KeyError` if there is none.

The contained counterpart of `del store.blobs[content_hash]`
(lacing#55). On a filesystem-backed store (one exposing `rootdir`)
a key is deleted only if [`has_blob()`](#lacing.ArtifactStore.has_blob) would say it exists — a
regular file that resolves inside `rootdir` (see
`_ContainedDirStore`, the same gate the catalog of
[`from_directory()`](#lacing.ArtifactStore.from_directory) uses). A key that escapes (`..`, an absolute path, a
NUL, a symlink pointing outside) raises `KeyError` exactly like a
missing blob, as does any key with a `..` segment, and nothing
outside the root is touched. The deletion itself is delegated to the
backend’s own `__delitem__` on the key as given (normalised), so the
backend’s delete policy (e.g. `dol.Files` moving files to the
trash) is unchanged, and deleting an in-root symlink removes the
link, never the blob it points at.

The check is point-in-time, like [`blob_path()`](#lacing.ArtifactStore.blob_path): a party that can
write into `rootdir` and swap a *directory* component of a nested
key for a symlink between the check and the delete can still redirect
it. Flat content-hash keys, which is all this store writes, have no
such component.

Backends without a `rootdir` (`dict`, object stores) have no
filesystem to escape; the key passes through to their `del`.

* **Raises:**
  [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – no such blob, the key escapes the root, or no blob store
      is configured.
* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### *classmethod* from_aws(bucket_name, uri, \*, record_type=<class 'lacing.artifact.Artifact'>, collection_name='artifact_catalog', prefix=None, s3_kwargs=None, sql_kwargs=None, on_write=<function keep_rights>)

The production pairing: **S3-compatible blobs + SQL catalog**.

A thin convenience over [`from_s3()`](#lacing.ArtifactStore.from_s3) (blobs) and [`from_sql()`](#lacing.ArtifactStore.from_sql)
(catalog) so the common cloud deployment is one call. The blob store is
an `S3Store` (AWS S3 / Cloudflare R2 / MinIO / Supabase); the catalog
is the durable, queryable SQL table — Postgres in production, SQLite for
a smoke test. Vendor specifics live only in the two kwargs dicts.

* **Parameters:**
  * **bucket_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Object-store bucket for the content-addressed blobs.
  * **uri** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – SQLAlchemy URI for the catalog (`postgresql://…` in prod).
  * **record_type** ([`type`](https://docs.python.org/3/builtins/functions.html#type)[`BaseModel`]) – Pydantic model the catalog (de)serializes.
  * **collection_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – SQL table name for the catalog.
  * **prefix** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Optional key prefix within the bucket.
  * **s3_kwargs** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Extra kwargs forwarded to [`from_s3()`](#lacing.ArtifactStore.from_s3) (credentials,
    `endpoint_url` for R2/MinIO/Supabase, `region_name`, …).
  * **sql_kwargs** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Extra kwargs forwarded to [`from_sql()`](#lacing.ArtifactStore.from_sql)
    (`content_hash_of`, SQLAlchemy engine kwargs, …).
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](#lacing.ArtifactStore)).
* **Return type:**
  [`ArtifactStore`](lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

#### *classmethod* from_directory(root, \*, record_type=<class 'lacing.artifact.Artifact'>, blob_delete_func=None, catalog_delete_func=None, on_write=<function keep_rights>, create=True)

An ArtifactStore persisted under `root`.

Lays out two subdirectories: `catalog/` (one `<id>.json` file per
record) and `blobs/` (one file per content hash). Both are `dol`
filesystem stores, so the same facade works unchanged over any other
`dol` backend (object storage, etc.) when injected directly.

Artifact ids are confined to `catalog/` (lacing#55): an id whose
`<id>.json` would resolve outside it — `..` segments, an absolute
path, a NUL, or a symlink pointing out — is refused with `KeyError`
on get, save and delete, and is simply not `in` the store. Nested
ids (`"a/b"`) that stay inside keep working (`save` creates the
missing parent directory), and listing never
follows a symlinked directory out of `catalog/`. See
`_ContainedDirStore`.

* **Parameters:**
  * **root** ([`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Directory to hold the store. Created if missing (see
    `create`).
  * **record_type** ([`type`](https://docs.python.org/3/builtins/functions.html#type)[`BaseModel`]) – The pydantic model the catalog deserializes JSON into.
    Defaults to [`Artifact`](lacing.artifact.html.md#lacing.artifact.Artifact); callers with
    their own record schema pass their model here.
  * **blob_delete_func** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – How the blob store deletes a file, given its
    path. `None` keeps `dol.Files`’ default (move to the OS
    trash); pass `os.remove` when blobs are derived data and a
    delete should free the disk.
  * **catalog_delete_func** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The same for the catalog’s record files.
    `None` keeps `dol.Files`’ default (move to the OS trash,
    a sensible default for records); pass `os.remove` for a
    delete that is final.
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](#lacing.ArtifactStore)).
  * **create** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Lay out `catalog/` and `blobs/` now (the default).
    `False` makes nothing until the first write, so a host that
    opens stores over many roots leaves no empty folders behind
    (lacing#155): a missing folder reads as empty, each write
    makes the folder it needs, and a failed write removes it
    again. `store.blobs` is then a `dol.mk_dirs_if_missing`
    store, so a raw nested key (`store.blobs["a/b"]`) makes
    `blobs/a/`; keys leaving `blobs/` are still refused.
* **Return type:**
  [`ArtifactStore`](lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

```pycon
>>> import tempfile
>>> root = Path(tempfile.mkdtemp()) / "lazy"
>>> store = ArtifactStore.from_directory(root, create=False)
>>> root.exists(), list(store.catalog)
(False, [])
```

#### *classmethod* from_s3(bucket_name, \*, catalog=None, prefix=None, on_write=<function keep_rights>, \*\*s3_kwargs)

An ArtifactStore with **blobs in an S3-compatible object store**
(AWS S3 / Cloudflare R2 / MinIO / Supabase) via `s3dol`.

Content-addressed blobs are a natural fit for object storage: flat,
immutable, dedup-friendly, forever-cacheable keys. [`blob_location()`](#lacing.ArtifactStore.blob_location)
returns a presigned GET URL (via s3dol’s `url_for`) so a serving layer
can 302-redirect and let the store deliver the bytes (and HTTP `Range`)
directly, off the app process.

The blob and catalog backends are independent by design: the catalog
defaults to an in-memory dict here — swap in a durable catalog (e.g. a
Postgres-backed `MutableMapping`) for production.

* **Parameters:**
  * **bucket_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The object-store bucket.
  * **catalog** ([`MutableMapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.MutableMapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The `id -> record` catalog `MutableMapping`. Defaults
    to `{}` (in-memory).
  * **prefix** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Optional key prefix within the bucket (e.g. `"blobs"`).
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](#lacing.ArtifactStore)).
  * **\*\*s3_kwargs** – Forwarded to `s3dol.s3_store` — `endpoint_url`
    (set for R2 / MinIO / Supabase), `region_name`, `profile`,
    `credentials`, `preset`, `anon`, `on_missing_bucket`.
    The pre-v1 spellings (`aws_access_key_id` /
    `aws_secret_access_key` / `aws_session_token` /
    `profile_name` / `make_bucket`) are still accepted and
    translated, with a `DeprecationWarning`.
* **Return type:**
  [`ArtifactStore`](lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

Requires `s3dol>=1` (and `boto3`) — imported lazily so the
dependency is only needed when this constructor is used.

#### *classmethod* from_sql(uri, \*, blobs=None, record_type=<class 'lacing.artifact.Artifact'>, collection_name='artifact_catalog', content_hash_of=None, on_write=<function keep_rights>, create_content_hash_index=True, \*\*db_kwargs)

An ArtifactStore with a **SQL-backed catalog** (durable, queryable)
via `sqldol` — the SQL counterpart of [`from_s3()`](#lacing.ArtifactStore.from_s3)’s object store.

The catalog row schema is deliberately minimal and **vendor-neutral**:
one `TEXT` column holds the record serialized exactly as
[`from_directory()`](#lacing.ArtifactStore.from_directory) serializes it (`record.model_dump_json` out,
`record_type.model_validate_json` in), and one indexed `content_hash`
column carries the record’s blob hash so the GC reference count
([`count_refs()`](#lacing.ArtifactStore.count_refs)) and the holder of pinned bytes whose key moved
([`resolve()`](#lacing.ArtifactStore.resolve)) are each a single indexed query rather than a full
scan. The index (`ix_<collection_name>_content_hash`) is created on
open when it is missing, so an existing database gains it too.

Because the connection is just a SQLAlchemy URI, the *same* code runs
on SQLite for tests and on Postgres in production — that is the whole
point of the facade. Pick the backend with the `uri` alone:

```default
ArtifactStore.from_sql("sqlite:///artifacts.db")          # local / tests
ArtifactStore.from_sql("postgresql://u:p@host:5432/db")   # production
```

The catalog and blob backends are independent: pass `blobs` to pair a
SQL catalog with any blob store (e.g. `from_s3`’s `S3Store`), or
leave it `None` for a catalog-only store (Stage-1 metadata
persistence; see [`from_aws()`](#lacing.ArtifactStore.from_aws) for the common S3 + SQL pairing).

* **Parameters:**
  * **uri** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – SQLAlchemy connection URI (`sqlite:///…` or
    `postgresql://…`). The single knob that selects the vendor.
  * **blobs** ([`MutableMapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.MutableMapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Optional `content_hash -> bytes` blob store. `None` for a
    catalog-only store.
  * **record_type** ([`type`](https://docs.python.org/3/builtins/functions.html#type)[`BaseModel`]) – The pydantic model the catalog deserializes JSON into.
    Defaults to [`Artifact`](lacing.artifact.html.md#lacing.artifact.Artifact); callers with
    their own record schema pass their model here.
  * **collection_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The SQL table name for the catalog.
  * **content_hash_of** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – How to read a record’s blob hash for the indexed
    `content_hash` column. Defaults to `asset_id` (the canonical
    Artifact field), then `content_hash`. Pass a callable for a
    record whose hash lives elsewhere; records without a hash store
    an empty string. It becomes the store’s `content_hash_of` (see
    [`ArtifactStore`](#lacing.ArtifactStore)), so [`resolve()`](#lacing.ArtifactStore.resolve), [`count_refs()`](#lacing.ArtifactStore.count_refs)
    and [`keep_rights()`](#lacing.keep_rights) read the same hash as the column.
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](#lacing.ArtifactStore)).
  * **create_content_hash_index** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Create the `content_hash` index on open
    (best-effort, `IF NOT EXISTS`). Pass `False` where the index
    is managed out of band, e.g. built `CONCURRENTLY` on a large
    Postgres table, which a plain build would lock for writes.
  * **\*\*db_kwargs** – Forwarded to `sqldol.SQLAlchemyStore` /
    SQLAlchemy’s `create_engine` (e.g. `connect_args`,
    `pool_size`).
* **Return type:**
  [`ArtifactStore`](lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

Requires `sqldol` (and `SQLAlchemy`) — imported lazily so the
dependency is only needed when this constructor is used.

#### get_blob(content_hash)

Return the bytes for `content_hash`, or `None` if absent.

On a filesystem-backed store (one exposing `rootdir`) the bytes are
read through `_open_within()`, never by re-opening the path by
name, so a key that would land outside `rootdir` — by `..`, an
absolute path, or a symlink, including one swapped in *after* the
containment check (lacing#50) — reads as absent.

* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### has_blob(content_hash)

Whether the blob store holds `content_hash`.

On a filesystem-backed store this is exactly “would [`get_blob()`](#lacing.ArtifactStore.get_blob)
return bytes”: `False` for a key that resolves outside `rootdir`
or names anything but a regular file — see `_open_within()`.
Backends without a `rootdir` (`dict`, object stores) have no
filesystem to escape, so their keys pass through unfiltered.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### *classmethod* in_memory(\*, on_write=<function keep_rights>)

An ArtifactStore backed entirely by in-memory dicts.

For tests, scratch work, and as the trivial reference backend. Nothing
persists across processes. `on_write` is the write policy (see
[`ArtifactStore`](#lacing.ArtifactStore)).

* **Return type:**
  [`ArtifactStore`](lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

#### index()

Return the whole catalog as a plain dict (e.g. for UI hydration).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), `BaseModel`]

#### interrupted_writes()

The staging files of writes that never finished (lacing#104, #118).

[`put_blob_stream()`](#lacing.ArtifactStore.put_blob_stream) (and so [`put_blob()`](#lacing.ArtifactStore.put_blob)) stages into a hidden
temp file beside the blobs (`dol.write_content_addressed`’s
`.<name>.<hex>.tmp`; an older lacing’s `.blob-*.part` is listed
too), and a filesystem catalog writes
each record through `dol.atomic_write` (a hidden
`.<name>.<hex>.tmp` sibling); both rename into place when complete,
and a failed write unlinks its file. A process killed mid-write
(SIGKILL, power loss) cannot, and the file, possibly a whole video,
stays where no listing sees it. This lists those files, for a collector
to delete.

It also lists writes **in flight right now**: a collector should spare
a file modified recently (`an cache gc` does, by mtime). Paths are
absolute. Empty for a store whose blobs are not on a filesystem (no
`rootdir`), for one with no blob store, and when the blob folder does
not exist.

* **Raises:**
  [**OSError**](https://docs.python.org/3/builtins/exceptions.html#OSError) – a folder exists but cannot be listed (not a directory, no
      permission, or any other listing error). Nothing is known, so
      a collector should delete nothing.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

#### iter_blob(content_hash, `*`, chunk_size=65536)

Yield the blob’s bytes in `chunk_size` chunks.

The streaming counterpart to [`get_blob()`](#lacing.ArtifactStore.get_blob) — what an HTTP response
body iterates over when serving a large blob without holding it all
in process memory. The default implementation reads the whole blob
via [`get_blob()`](#lacing.ArtifactStore.get_blob) and re-chunks it; a filesystem-backed store can
be swapped for a true streaming reader without changing this API.

* **Raises:**
  [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – no blob exists for `content_hash`.
* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes)]

#### iter_blobs()

Yield the content hash (key) of every blob in the blob store.

The contained counterpart of `iter(store.blobs)` (lacing#55). On a
filesystem-backed store it yields exactly the keys [`has_blob()`](#lacing.ArtifactStore.has_blob)
accepts — regular files inside `rootdir` — and never descends into
a symlinked directory (`dol.Files` does, so its listing can yield
files that live outside the root, or loop on a symlink cycle).
Hidden entries are skipped, as `dol.Files` skips them, which also
keeps the in-flight staging files of [`put_blob_stream()`](#lacing.ArtifactStore.put_blob_stream) (dol’s
hidden `.<name>.<hex>.tmp`, or an older version’s `.blob-*.part`)
out of the listing.

Yields nothing when no blob store is configured; other backends are
iterated as they are.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### on_write(previous, \*, content_hash=<function content_hash_of>)

`record`, carrying forward the `rights` of the record it replaces when
it states none for the same bytes (lacing#60; the choice is in lacing#94).

[`ArtifactStore`](#lacing.ArtifactStore)’s default `on_write` policy. Identical bytes carry
the same third-party obligations whoever records them again, and
`rights is None` reads as “we made this”, so a rights-less re-record must
not erase them. An explicit `rights` replaces the old one; other bytes
(another [`content_hash_of()`](#lacing.content_hash_of)) do not inherit; to clear rights on
purpose, delete the record first.

`previous` is called only when a carry is possible: `record` is a
pydantic model with a `rights` field set to `None` and a content hash.
Anything else (a dict, a record without `rights`, a record filed before
its bytes exist) is returned as given, without reading the catalog. A
rights-less record *with* a content hash costs one catalog read. The
guarantee holds for one writer at a time: the read and the write are not
atomic. `content_hash` reads a record’s hash (as the default policy,
[`ArtifactStore`](#lacing.ArtifactStore) passes its own `content_hash_of`).

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – the carried `rights` do not validate on `record`’s
      type, or the replaced record cannot be read. Refusing the write
      beats silently erasing obligations.
* **Return type:**
  `BaseModel`

```pycon
>>> from lacing import Artifact, Rights
>>> def made(rights=None):
...     return Artifact.from_bytes(b"x", kind="image", was_generated_by="user:t",
...                                was_attributed_to="u", rights=rights)
>>> acquired = made(Rights(provider="openverse"))
>>> keep_rights(made(), lambda: acquired).rights.provider
'openverse'
>>> keep_rights(made(), lambda: None).rights is None  # a new key
True
```

#### put_blob(data)

Store `data` content-addressed; return its content hash.

Idempotent: identical bytes always map to the same hash. On a
filesystem store a blob already there with the same size is kept, not
rewritten (lacing#192), so a re-put does not repair a same-size blob
whose bytes went bad on disk; [`verify_blobs()`](#lacing.ArtifactStore.verify_blobs) finds such a blob
and [`repair_blob()`](#lacing.ArtifactStore.repair_blob) rewrites it. Its file mode is kept too.
Delegates to [`put_blob_stream()`](#lacing.ArtifactStore.put_blob_stream) so there is one write path for new
blobs, and therefore one atomicity story (lacing#25); [`repair_blob()`](#lacing.ArtifactStore.repair_blob), which
overwrites a bad one, goes through the same dol write path.

* **Raises:**
  [**RuntimeError**](https://docs.python.org/3/builtins/exceptions.html#RuntimeError) – no blob store is configured.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### put_blob_stream(chunks)

Stream `chunks` content-addressed; return their SHA-256 hash.

The streaming-friendly counterpart to [`put_blob()`](#lacing.ArtifactStore.put_blob) — callers hand
in an iterable (e.g. `requests.Response.iter_content`) instead of
materializing the whole bytestring upfront. The hash is computed on
the fly.

When the blob store is filesystem-backed (exposes `rootdir`, as the
default directory store does), the bytes spool straight to a
same-directory tempfile and are renamed into place with
`os.replace` once the hash is known (lacing#25). Consequences a
caller may rely on:

- **peak memory is one chunk**, not 2× the payload — 100 MB videos
  flow through without a 200 MB spike;
- **a partial blob is never observable under its content address** —
  the name a reader could find only exists after the rename, which is
  atomic on POSIX and on Windows for same-directory renames — so
  `has_blob(h) == True` really does mean the full bytes are there;
- a failed or abandoned stream leaves nothing behind (the tempfile is
  unlinked);
- a blob already stored with the same size is kept, not rewritten
  (lacing#192): a re-put neither repairs a same-size blob whose bytes
  went bad ([`repair_blob()`](#lacing.ArtifactStore.repair_blob) does) nor resets its file mode.

Backends without a `rootdir` (plain `dict`, object-store
mappings) fall back to buffering the payload and assigning it whole —
their `__setitem__` is the atomicity story there.

* **Raises:**
  [**RuntimeError**](https://docs.python.org/3/builtins/exceptions.html#RuntimeError) – no blob store is configured.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### repair_blob(content_hash, data)

Rewrite blob `content_hash` with `data` if its stored bytes are bad.

`data` is the whole blob as bytes, or an iterable of chunks (a video need not
be held in memory, as for [`put_blob_stream()`](#lacing.ArtifactStore.put_blob_stream)). It must hash to
`content_hash` (`ValueError` otherwise, nothing written; an iterable is only checked
when a write happens), so a repair can only ever put back the right bytes. Returns `False` when the stored blob already hashes
to its name (nothing written, a chunk iterable is not consumed), `True` when it
was missing or corrupt and has been rewritten. On a filesystem store the rewrite
goes through the one write path of [`put_blob_stream()`](#lacing.ArtifactStore.put_blob_stream)
(`dol.write_content_addressed`, `keep_existing="if_hash_matches"`): the chunks
are staged in a same-folder temp and renamed over the name, so a reader sees the old
bytes or the new, never a mix, and whatever sits under the name, a symlink included,
is replaced itself by the rename and never written through, with no window between
a check and a write. The file is synced to disk and has the blob file mode.

```pycon
>>> store = ArtifactStore.in_memory()
>>> h = store.put_blob(b"hello")
>>> store.blobs[h] = b"hellO"  # went bad
>>> store.repair_blob(h, [b"he", b"llo"]), store.get_blob(h)
(True, b'hello')
>>> store.repair_blob(h, b"hello")
False
```

* **Raises:**
  * [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – `data` does not hash to `content_hash`.
  * [**RuntimeError**](https://docs.python.org/3/builtins/exceptions.html#RuntimeError) – no blob store is configured.
  * [**OSError**](https://docs.python.org/3/builtins/exceptions.html#OSError) – something other than a file holds the name (a folder).
* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### resolve(ref, `*`, read=True)

The record and bytes `ref` names in this store.

`ref` is an [`lacing.ArtifactRef`](#lacing.ArtifactRef) or its text. Its `store` is not
consulted: this store is the one it names. References spanning a mall go
through [`resolve_in_mall()`](#lacing.resolve_in_mall), which picks the store first.

Unpinned, it reads the record at `ref.key` and the bytes its content
hash names (the store’s `content_hash_of`). Pinned, it reads the pinned bytes
even when the key has since been saved with other content or removed. A
pin is the store’s content hash: the SHA-256 hex digest of the bytes, as
[`save()`](#lacing.ArtifactStore.save) and [`put_blob()`](#lacing.ArtifactStore.put_blob) compute it. The record is the one at
the key if it still holds those bytes, else the first other record that
does, else `None`. That other record comes from one indexed lookup
when the catalog offers it (the SQL catalog of [`from_sql()`](#lacing.ArtifactStore.from_sql)), else
from a scan of the catalog.

With `read=False` it only checks that the bytes exist
([`has_blob()`](#lacing.ArtifactStore.has_blob)) and leaves `data` as `None`, so a caller that
streams (a video, say) can use [`iter_blob()`](#lacing.ArtifactStore.iter_blob) or [`blob_path()`](#lacing.ArtifactStore.blob_path)
on `content_hash`. That mode does **not** check the bytes against the
pin; with `read=True` a pinned read does.

* **Raises:**
  * [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – no record at the key (unpinned), a record with no content
        yet, no blob store (`blobs=None`), or no bytes for the content.
  * [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – `ref` text is not a reference, the record at the key
        is damaged (unpinned; pydantic’s error), or the bytes read do
        not hash to the pin.
* **Return type:**
  [`ResolvedArtifact`](lacing.artifact_store.html.md#lacing.artifact_store.ResolvedArtifact)

```pycon
>>> from lacing import Artifact, ArtifactRef
>>> st = ArtifactStore.in_memory()
>>> first = Artifact.from_bytes(b"v1", kind="text", was_generated_by="user:t",
...                             was_attributed_to="u")
>>> _ = st.save("k", first, data=b"v1")
>>> pinned = ArtifactRef("k", pin=first.asset_id)
>>> second = Artifact.from_bytes(b"v2", kind="text", was_generated_by="user:t",
...                              was_attributed_to="u")
>>> _ = st.save("k", second, data=b"v2")
>>> st.resolve("artifact:k").data, st.resolve(pinned).data
(b'v2', b'v1')
>>> st.resolve(pinned).key is None  # no record holds v1 any more
True
```

#### save(artifact_id, record, `*`, data=None)

Persist one artifact, optionally with its bytes.

Writes the blob (if `data` is given) **before** the catalog row, so a
crash never leaves the catalog pointing at missing bytes. Idempotent on
`artifact_id` — and, for the blob, on content — so retries are safe.

* **Parameters:**
  * **artifact_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The stable string id this artifact is filed under.
  * **record** (`BaseModel`) – The metadata record to store in the catalog.
  * **data** ([`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Optional raw bytes. When given, they are stored
    content-addressed and the content hash is returned; the caller
    is responsible for also recording that hash on `record`.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)
* **Returns:**
  The blob’s content hash if `data` was written, else `None`.
* **Raises:**
  * [**RuntimeError**](https://docs.python.org/3/builtins/exceptions.html#RuntimeError) – `data` was given but no blob store is configured.
  * [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – the catalog refuses `artifact_id`. A catalog that
        exposes `check_write(artifact_id, record)` (a dry run of its
        write: it raises what the write would, and writes nothing;
        [`from_directory()`](#lacing.ArtifactStore.from_directory)’s does) is asked first, so a refused
        id or record leaves no blob (lacing#160). Catalogs without one
        (dict, SQL, S3) refuse nothing a dry run could predict. A
        write that fails for another reason (a read-only folder, a full
        disk) still leaves the blob, which is content-addressed and so
        harmless to keep.

#### verify_blobs()

Yield the name of every blob whose bytes do not hash to that name.

The check plain reads skip (lacing#232): [`get_blob()`](#lacing.ArtifactStore.get_blob) serves what is
on disk, and [`put_blob()`](#lacing.ArtifactStore.put_blob) keeps a same-size blob already there
rather than rewriting it, so a flipped byte or a zero-filled file after
a power loss would otherwise go unnoticed until a pinned
[`resolve()`](#lacing.ArtifactStore.resolve). Re-hashes every entry listed by [`iter_blobs()`](#lacing.ArtifactStore.iter_blobs),
streaming a filesystem blob in chunks. Repair one with
[`repair_blob()`](#lacing.ArtifactStore.repair_blob).

It reports entries, not only blobs: a stray file in the blob folder has
a name no content hashes to, so it is yielded too, as is an entry that
is there but cannot be read (refused, an I/O error). An entry gone by
the time it is hashed is skipped: it is missing, not corrupt, and
repairing it would bring back a blob deleted on purpose.

```pycon
>>> store = ArtifactStore.in_memory()
>>> good = store.put_blob(b"hello")
>>> store.blobs[good[::-1]] = b"hello"  # a name its bytes do not match
>>> list(store.verify_blobs()) == [good[::-1]]
True
```

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### *exception* lacing.BodySchemaError

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

Raised when a body fails validation against its registered schema.

### *class* lacing.Derived(source)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Field marker: this body field is derivable from the sibling field `source`.

### *exception* lacing.EmptySchemaRegistryError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised when an export would write an empty registry over real artifacts.

Almost always means the caller forgot `import lacing.bodies`: the
registry is populated by importing the body modules, so exporting without
that import silently truncates `index.json` to `{}` and leaves the
committed `v<N>.json` files orphaned.

### *class* lacing.GeneratorId(prefix, name, version=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A parsed `was_generated_by`: `<prefix>:<name>[@<version>]`.

### *exception* lacing.GeneratorIdWarning

Bases: [`UserWarning`](https://docs.python.org/3/builtins/exceptions.html#UserWarning)

A `was_generated_by` that is not of the `<prefix>:<name>[@<version>]` shape.

### *exception* lacing.IdSlugError(message, `*`, value, label, problem, suggestion)

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

An id refused by [`check_id_slug()`](#lacing.check_id_slug).

`problem` is `"charset"` (wrong characters, or empty), `"length"` (the
characters are fine, it is too long) or `"type"` (not a string), so a
caller can phrase its own message; `suggestion` is [`slugify_id()`](#lacing.slugify_id) of the
value (`None` for `"type"`).

### *class* lacing.InMemoryOpLog

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Simple list-backed op-log. Thread-safe via an RLock.

#### append(operation, `*`, target_id=None, payload=None, actor='anonymous')

Append an entry to the log.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

#### entries(`*`, until_clock=None, from_clock=None)

Iterate over the logged entries.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`OpLogEntry`](lacing.oplog.html.md#lacing.oplog.OpLogEntry)]

#### latest_clock()

Return the highest logical clock in the log.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### *class* lacing.IntervalAnnotationStore(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

Protocol for any interval-keyed annotation store.

Conceptually a `MutableMapping[TimeInterval, list[Annotation]]`: keys
are `TimeInterval`; values are lists because multiple annotations can
share an interval (different tiers, multiple annotators, soft labels).

We use `Protocol` rather than inheriting from `MutableMapping` so
backends (in-memory, SQLite, Postgres) can structurally conform without
forcing a single class hierarchy. The mapping methods below match the
`MutableMapping` ABC; concrete backends like [`MemoryStore`](#lacing.MemoryStore)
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
Raises `KeyError` when no annotation has that id — use [`add()`](#lacing.IntervalAnnotationStore.add)
for a new one.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *class* lacing.Location(kind)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Field marker: this body field holds a location of `kind`.

### *exception* lacing.LossyTimeConversionError

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

Raised when a rate or seconds conversion would lose precision.

### *class* lacing.MappingStore(mapping, \*, codec=(<function <lambda>>, <function <lambda>>), tiers_key='_\_lacing_tiers_\_')

Bases: [`MemoryStore`](lacing.store.memory.html.md#lacing.store.memory.MemoryStore)

An `IntervalAnnotationStore` persisted to an injected `MutableMapping`.

```pycon
>>> from lacing.store import MappingStore
>>> backing = {}
>>> store = MappingStore(backing)
>>> len(backing)  # nothing written until something is added
0
```

Reopening over the same mapping sees the same annotations and tiers.

Raises `ValueError` on a duplicate annotation id (as `SqliteStore`
does) and when an annotation is assigned under a key that is not its own
interval; both would otherwise not survive a reload.

#### add(annotation)

Add an annotation to the store.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### add_tier(tier)

Register a tier; replaces one of the same name.

`StoreRefusedError` for a parent cycle.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### close()

No-op. Writes go through immediately and the mapping is the caller’s.

Present so code that calls `store.close()` after each use (as it does
for `SqliteStore`) can treat both alike; the store stays usable.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove(annotation_id)

Remove the annotation with the given id; return it, or `None` if absent.

* **Return type:**
  [`Annotation`](lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove_tier(name)

Unregister an unused tier; return it, or `None` if absent.

Raises `lacing.tier.TierInUseError` while annotations or child tiers
refer to it.

* **Return type:**
  [`Tier`](lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### update(annotation)

Replace the stored annotation that has the same id.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *class* lacing.MediaRef(`*`, kind='media', asset_id, interval)

Bases: `SchemaModel`

Reference to a region of a content-addressed media asset.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.MemoryStore

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

`IntervalAnnotationStore` implementation over `intervaltree`.

Conforms to the protocol in `lacing.store.base`. We don’t formally
inherit from `IntervalAnnotationStore` because it’s a `Protocol`
with method bodies — structural typing is enough.

#### add(annotation)

Add an annotation to the store.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### add_tier(tier)

Register a tier; replaces one of the same name.

`StoreRefusedError` for a parent cycle.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### all()

Iterate over every annotation in the store.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### at_tier(tier_name, query)

Yield annotations of one tier that intersect the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### by_id(annotation_id)

The annotation with this id, or `None`.

* **Return type:**
  [`Annotation`](lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### by_tier(tier_name)

Iterate over the annotations of one tier.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### contains(query)

Yield annotations that contain the query interval (Allen `contains`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### during(query)

Yield annotations lying strictly during the query interval (Allen `during`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### equals(query)

Yield annotations whose interval equals the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### extend(annotations)

Add several annotations at once.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### find_by_parameters_digest(digest)

Every annotation produced under `digest` (lacing#111).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### finishes(query)

Yield annotations that finish with the query interval but start later (Allen `finishes`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### get_tier(name)

Return the tier with the given name, or `None`.

* **Return type:**
  [`Tier`](lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### intersects(query)

Yield annotations whose interval intersects the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### lock(key)

Exclusive lock named `key` among the threads of this process.

* **Return type:**
  [`AbstractContextManager`](https://docs.python.org/3/library/contextlib.html#contextlib.AbstractContextManager)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

#### meets(query)

Yield annotations that end exactly where the query interval starts (Allen `meets`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### overlaps(query)

Yield annotations that overlap the start of the query interval (Allen `overlaps`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### relate(query, relations)

Yield annotations standing in the given Allen relation to the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### remove(annotation_id)

Remove the annotation with the given id; return it, or `None` if absent.

* **Return type:**
  [`Annotation`](lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove_tier(name)

Unregister an unused tier; return it, or `None` if absent.

Raises `lacing.tier.TierInUseError` while annotations or child tiers
refer to it.

* **Return type:**
  [`Tier`](lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### starts(query)

Yield annotations that start with the query interval but end earlier (Allen `starts`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### tiers()

Return the registered tiers.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Tier`](lacing.tier.html.md#lacing.tier.Tier)]

#### update(annotation)

Replace the stored annotation that has the same id.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### update_many(annotations)

[`update()`](#lacing.MemoryStore.update) several at once: all of them, or none.

Raises `KeyError` before writing anything if an id is not in the store. A
failed write is rolled back, which a crash of the process cannot be.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *exception* lacing.MigrationError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised when a migration step is missing or fails.

### *class* lacing.NodeRef(`*`, kind='node', scene_path, interval)

Bases: `SchemaModel`

Reference to a node in a structured scene/document graph.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *exception* lacing.NonStringBodyKeyError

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

### *class* lacing.OpLog(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

Append-only log of mutations.

Implementations must guarantee that the clock returned by
[`append()`](#lacing.OpLog.append) is strictly greater than every previously-returned
clock value across the lifetime of the log.

#### append(operation, `*`, target_id=None, payload=None, actor='anonymous')

Append an entry; return its assigned clock.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

#### entries(`*`, until_clock=None, from_clock=None)

Iterate entries, optionally bounded by clock range (inclusive).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`OpLogEntry`](lacing.oplog.html.md#lacing.oplog.OpLogEntry)]

#### latest_clock()

Highest clock currently in the log; 0 if empty.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### *class* lacing.OpLogEntry(clock, operation, target_id, payload, actor='anonymous', received_at=<factory>)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One row of the op-log.

#### actor *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

A generator identifier, `<prefix>:<name>[@<version>]`; see `lacing.generator_id`.

#### clock *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Monotonic Lamport clock starting at 1. Strictly increasing per log.

#### *classmethod* from_dict(d)

Rebuild an entry from [`to_dict()`](#lacing.OpLogEntry.to_dict) output.

* **Return type:**
  [`OpLogEntry`](lacing.oplog.html.md#lacing.oplog.OpLogEntry)

#### operation *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

`add_annotation`, `remove_annotation`, `update_annotation`,
`add_tier`, `remove_tier`, `set_meta`, `import_batch`.

* **Type:**
  One of

#### payload *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]*

JSON-serializable payload sufficient to replay the operation.

#### received_at *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Wall-clock time the operation was received (seconds since epoch).

#### target_id *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)*

Annotation id, tier name, meta key, or None for batch ops.

#### to_dict()

Serialise the entry to a plain dict.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### *exception* lacing.ProcessorError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised when a registered processor’s invocation fails.

### *class* lacing.Provenance(\*, was_generated_by, was_attributed_to, was_derived_from=<factory>, generated_at_time, activity='create', parameters_digest=None, was_derived_from_roles=None, made_at_time=None)

Bases: `SchemaModel`

W3C PROV-O subset, embedded inline on every annotation.

#### *property* generated_at_is_known *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

`False` when `generated_at_time` is the `UNKNOWN_GENERATED_AT` sentinel.

The one test every freshness or ordering consumer should make before
comparing `generated_at_time` values: an unknown time cannot be
ordered against a known one, and a consumer that compares anyway
reads the row as older than everything (lacing#44).

```pycon
>>> from lacing.time import RationalTime
>>> kw = dict(was_generated_by="user:x", was_attributed_to="x")
>>> Provenance(generated_at_time=RationalTime(0, 1000), **kw).generated_at_is_known
False
>>> Provenance(generated_at_time=RationalTime.now(), **kw).generated_at_is_known
True
```

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.RationalTime(value, rate=24000)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A point in time as `value / rate` seconds.

Immutable. Two `RationalTime` values with different rates compare via
their rational value, so `RationalTime(24, 24) == RationalTime(1, 1)`.

### Examples

```pycon
>>> RationalTime(24000) == RationalTime(1, 1)
True
>>> RationalTime.from_seconds("1.5", rate=2).value
3
```

#### *classmethod* from_fraction(f, rate=24000)

Build from a number of seconds given as a [`Fraction`](https://docs.python.org/3/library/fractions.html#fractions.Fraction).

* **Return type:**
  [`RationalTime`](lacing.time.html.md#lacing.time.RationalTime)

#### *classmethod* from_seconds(seconds, rate=24000)

Build from seconds. Quantizes to `rate`; raises if lossy.

`seconds` may be a `str` like `"1.001"` to avoid float ingestion,
or any real number (see [`from_seconds_lossy()`](#lacing.RationalTime.from_seconds_lossy)).

* **Return type:**
  [`RationalTime`](lacing.time.html.md#lacing.time.RationalTime)

#### *classmethod* from_seconds_lossy(seconds, `*`, rate=24000, mode='round')

Build from seconds, quantizing to the nearest sample at `rate`.

Unlike [`from_seconds()`](#lacing.RationalTime.from_seconds) — which raises
[`LossyTimeConversionError`](#lacing.LossyTimeConversionError) when the value cannot be
represented exactly — this method always succeeds by quantizing.
`mode` selects the rounding rule:

- `"round"` — nearest sample, ties to even (default)
- `"floor"` — largest sample <= `seconds`
- `"ceil"`  — smallest sample >= `seconds`

`seconds` is a `str` (parsed exactly), or any real number: a
`Rational` (`int`, `Fraction`, `np.int64`) is taken exactly, any
other `numbers.Real` (`float`, `np.float32`, `np.float64`) as
the float’s own value. `bool` and non-finite values are refused.

Use this when sample-level quantization is knowingly acceptable —
the common case for user-supplied durations. Use [`from_seconds()`](#lacing.RationalTime.from_seconds)
when exactness matters and a lossy conversion should be an error.

### Examples

```pycon
>>> RationalTime.from_seconds_lossy("0.1", rate=3).value
0
>>> RationalTime.from_seconds_lossy("0.1", rate=3, mode="ceil").value
1
```

* **Return type:**
  [`RationalTime`](lacing.time.html.md#lacing.time.RationalTime)

#### *classmethod* from_wire(d)

Build from the wire form. Unknown keys are an error, not ignored.

`RATIONAL_TIME_JSON_SCHEMA` sets `additionalProperties: false` and
lacing-ui’s Zod mirror is `.strict()`; accepting extras here would
make Python the one lax end of a contract both other ends enforce, so
a `{"v": 0, "r": 1, "seconds": 0.0}` payload would round-trip through
Python and then be rejected by the frontend.

* **Return type:**
  [`RationalTime`](lacing.time.html.md#lacing.time.RationalTime)

#### *classmethod* now(rate=24000)

Wall-clock time as a [`RationalTime`](#lacing.RationalTime), quantized to `rate`.

Uses `time.time_ns()` and builds the value directly, sidestepping
the float-quantization landmine of `from_seconds(float)`. Every
producer of an annotation or artifact needs this for
`Provenance.generated_at_time` — the only value that field reads
as a *known* time. Tick 0 there is the UNKNOWN sentinel
(`lacing.model.UNKNOWN_GENERATED_AT`), never the epoch.

* **Return type:**
  [`RationalTime`](lacing.time.html.md#lacing.time.RationalTime)

#### *property* rate *: [int](https://docs.python.org/3/builtins/functions.html#int)*

The tick rate (ticks per second).

#### to_fraction()

Return the time in seconds as an exact [`Fraction`](https://docs.python.org/3/library/fractions.html#fractions.Fraction).

* **Return type:**
  [`Fraction`](https://docs.python.org/3/library/fractions.html#fractions.Fraction)

#### to_rate(new_rate)

Re-express at `new_rate`. Raises `LossyTimeConversionError` on loss.

* **Return type:**
  [`RationalTime`](lacing.time.html.md#lacing.time.RationalTime)

#### to_seconds()

Float seconds — for display only. Never round-trip through this.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

#### to_wire()

Serialise to the JSON wire format.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`int`](https://docs.python.org/3/builtins/functions.html#int)]

#### *property* value *: [int](https://docs.python.org/3/builtins/functions.html#int)*

The tick count.

#### *classmethod* zero(rate=24000)

Tick 0 at `rate` — the start of a media timeline.

Not a wall-clock timestamp: as a `Provenance.generated_at_time` it
is the UNKNOWN sentinel (`lacing.model.UNKNOWN_GENERATED_AT`), not
the epoch. Producers stamp [`now()`](#lacing.RationalTime.now) there.

* **Return type:**
  [`RationalTime`](lacing.time.html.md#lacing.time.RationalTime)

### *exception* lacing.RegistryConflictError

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

A registration would replace a *different* object already registered under
its key. Pass `force=True` to the register function to replace on purpose.

### *exception* lacing.RegistryConflictWarning

Bases: [`FutureWarning`](https://docs.python.org/3/builtins/exceptions.html#FutureWarning)

No longer emitted: a conflicting registration raises
[`RegistryConflictError`](#lacing.RegistryConflictError) (lacing#121). Kept so a `-W` filter or a
`pytest.warns` naming it still imports.

### *class* lacing.ResolvedArtifact(key, record, content_hash, data)

Bases: [`NamedTuple`](https://docs.python.org/3/library/typing.html#typing.NamedTuple)

What [`ArtifactStore.resolve()`](#lacing.ArtifactStore.resolve) found.

- `key`: the catalog key whose `record` was used; `None`, as is
  `record`, for pinned bytes no record holds any more.
- `content_hash`: the blob’s key (the pin, when the reference had one).
- `data`: the bytes, or `None` when resolved with `read=False`.

#### content_hash *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Alias for field number 2

#### data *: [bytes](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [None](https://docs.python.org/3/builtins/constants.html#None)*

Alias for field number 3

#### key *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)*

Alias for field number 0

#### record *: BaseModel | [None](https://docs.python.org/3/builtins/constants.html#None)*

Alias for field number 1

### *class* lacing.Restriction(`*`, kind, terms=None, \*\*extra_data)

Bases: `BaseModel`

One usage restriction that a licence code does not imply (lacing#106).

A `kind`, the `terms` that impose it, and the kind’s own parameters as
further fields. For example a CC BY sound edited with a model whose
licence caps revenue:

```default
Rights(provider="freesound", license="CC-BY-4.0", restrictions=[
    Restriction(kind=REVENUE_CAP, usd=1_000_000, terms="stability-community"),
    Restriction(kind=TERRITORY_EXCLUDED, codes=["EU", "GB", "KR"]),
])
```

`kind` is an open vocabulary, like `Rights.license`: lacing records a
restriction and never classifies it. The well-known kinds
(`REVENUE_CAP`, `TERRITORY_EXCLUDED`, and the parameterless
`NO_STANDALONE_REDISTRIBUTION`) have their parameters
checked; any other kind is kept as given. \*\*A consumer that does not know
a kind must treat the artifact as not cleared\*\*, never skip the
restriction.

```pycon
>>> Restriction(kind=REVENUE_CAP, usd=1_000_000).usd
1000000
>>> Restriction(kind=REVENUE_CAP, usd="lots")
Traceback (most recent call last):
...
pydantic_core._pydantic_core.ValidationError: 1 validation error for Restriction
...
```

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'allow', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.Rights(`*`, provider, id=None, title=None, license=None, license_url=None, attribution=None, source_page_url=None, author=None, author_url=None, cacheable=None, restrictions=())

Bases: `BaseModel`

Who owns the bytes of an *acquired* artifact, and on what terms.

The fields a Creative-Commons-family licence needs to discharge its
attribution duty (title, author, source, licence: “TASL”), named
literal-for-literal after the two records the federation already keeps —
`illustration.ImageResult` and `an.ir.assets.AssetSource` — so both map
onto this one without a rename table (`provider`, `id`, `license`,
`license_url`, `attribution`, `source_page_url`, `author`,
`author_url`, `cacheable`).

Semantics worth the trap they avoid:

- **\`\`Artifact.rights is None\`\` means “we made this”**, not “unknown”. An
  acquired artifact whose terms nobody recorded is a `Rights` with only
  `provider` set.
- **\`\`license is None\`\` means UNKNOWN, never unencumbered.** Free of
  obligations is stated, e.g. `license="cc0-1.0"`.
- **\`\`cacheable is None\`\` means not stated**; `False` forbids keeping the
  bytes, `True` permits it.
- `license` is an SPDX id (`"CC-BY-4.0"`) or a provider’s own code
  (`"by-sa"`); lacing records it verbatim and never classifies it
  (classification lives with the consumer, e.g. `an`’s licence classes).
- The record describes **this artifact’s own bytes**. A render that embeds
  a third-party image carries no `Rights` of its own; its obligations
  travel through `provenance.was_derived_from` and are rolled up by the
  consumer. `rights is None` on a derivative is *not* a clearance.
- **A generated artifact can still owe its generator’s terms** (lacing#61,
  decided in lacing#98): record them as a `Rights` with
  `provider=<generator>`, `license=<its terms code>` and
  `license_url=<the terms>` (a Stability Community licence’s revenue cap is a
  [`Restriction`](#lacing.Restriction); an output whose terms depend on the account’s plan tier
  > names the tier in `license`). `rights is None` then narrows to “we made it
  > and nothing is owed”. There is no separate field for the AI disclosure: it is
  > derived from `provenance.was_generated_by` by

  [`lacing.owes_ai_disclosure()`](#lacing.owes_ai_disclosure) (fail-closed: only a generator known not
  : to be a model, `user:`, `adapter:`, `system:`, is left undisclosed),
    so the two cannot disagree, and a consumer
    that lists credits shows the disclosure from provenance and the terms from here.
- `restrictions` carries what a licence code cannot: a revenue cap, an
  excluded territory ([`Restriction`](#lacing.Restriction)). Consumers classify by
  `license` and enforce every restriction on top.

`model_copy(update=...)` skips validation (pydantic’s rule); build a new
`Rights` to change a field.

`provider` is required, so an empty `Rights()` cannot exist: an
artifact either has no record (we made it) or says where it came from.
Text fields are `None` or non-blank; a blank string is refused.

An artifact catalog is often keyed by `asset_id` (the content hash), so
two records for the *same bytes* are one row. By default
[`lacing.ArtifactStore`](#lacing.ArtifactStore) keeps the existing `rights` when a record
with `rights=None` replaces one for the same bytes (its default
`on_write` policy, [`lacing.keep_rights()`](#lacing.keep_rights); lacing#60): the bytes’
obligations do not lapse because someone recorded them again. An explicit
`rights` replaces the old one; to clear rights, delete the record first.
`on_write=None` restores last-write-wins, and a policy that refuses such
a write instead is a small function passed as `on_write`.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *exception* lacing.SchemaMismatchError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised when opening a `.annot` file with an incompatible schema.

### *class* lacing.SqliteOpLog(path, `*`, check_same_thread=True)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Op-log backed by a SQLite table.

Designed to share a database file with `SqliteStore` so the store
snapshot + the op-log live together and survive a single
`cp project.annot project.backup` step.

#### append(operation, `*`, target_id=None, payload=None, actor='anonymous')

Append an entry to the log.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

#### close()

Release the underlying resources.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### entries(`*`, until_clock=None, from_clock=None)

Iterate over the logged entries.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`OpLogEntry`](lacing.oplog.html.md#lacing.oplog.OpLogEntry)]

#### latest_clock()

Return the highest logical clock in the log.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### *class* lacing.SqliteStore(path, `*`, check_same_thread=True, migrate=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

SQLite-backed `IntervalAnnotationStore`.

* **Parameters:**
  * **path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike)) – Path to the `.annot` file. Use `":memory:"` for an
    ephemeral in-memory database.
  * **check_same_thread** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Forwarded to `sqlite3.connect`. We hold a
    single connection guarded by a lock; pass `False` when
    sharing across threads.
  * **migrate** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Opt-in to upgrading a file written at an older
    `schema_version` on open, via the ladder in
    [`lacing.store.migrations`](lacing.store.migrations.html.md#module-lacing.store.migrations). Off by default — silently
    rewriting someone’s file on open is worse than refusing.
    Every open-time schema failure — refusal *or* failed migration
    — raises [`SchemaMismatchError`](#lacing.SchemaMismatchError); a failed migration
    chains the ladder’s `StoreMigrationError` as its cause.

#### add(annotation)

Add an annotation to the store.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### add_tier(tier)

Register a tier, replacing one of the same name;
`StoreRefusedError` for a parent it lacks or a parent cycle.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### all()

Iterate over every annotation in the store.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### at_tier(tier_name, query)

Yield annotations of one tier that intersect the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### by_id(annotation_id)

The annotation with this id, or `None`.

* **Return type:**
  [`Annotation`](lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### by_tier(tier_name)

Iterate over the annotations of one tier.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### close()

Release the underlying resources.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### contains(query)

Yield annotations that contain the query interval (Allen `contains`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### copy_to(target)

Copy the whole database, metadata included, to a new file and open it.

Goes through this store’s own connection, never the file: closing a second
descriptor of a live SQLite file drops the locks the first one holds on it
([https://www.sqlite.org/howtocorrupt.html](https://www.sqlite.org/howtocorrupt.html), section 2.2), and a copy of the
file alone lacks what is still in the write-ahead log. So the store must be
open and used from a thread it accepts; it waits for the copy to end.

Raises `FileExistsError` if `target` has content, and `RuntimeError`
inside an unfinished write of this store.

* **Return type:**
  [`SqliteStore`](lacing.store.sqlite.html.md#lacing.store.sqlite.SqliteStore)

#### during(query)

Yield annotations lying strictly during the query interval (Allen `during`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### equals(query)

Yield annotations whose interval equals the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### extend(annotations)

Add several annotations at once.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### find_by_parameters_digest(digest)

Every annotation produced under `digest` (indexed; lacing#111).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### finishes(query)

Yield annotations that finish with the query interval but start later (Allen `finishes`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### get_meta(key)

Return the metadata value stored under `key`, or `None`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### get_tier(name)

Return the tier with the given name, or `None`.

* **Return type:**
  [`Tier`](lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### intersects(query)

Yield annotations whose interval intersects the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### lock(key)

Exclusive lock named `key`: a file lock beside the database.

Excludes other threads and other processes on this host that open the
same `.annot` file; the kernel frees it if the holder dies. An
in-memory database (`":memory:"`) has no file, so it falls back to a
process-local lock.

* **Return type:**
  [`AbstractContextManager`](https://docs.python.org/3/library/contextlib.html#contextlib.AbstractContextManager)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

#### meets(query)

Yield annotations that end exactly where the query interval starts (Allen `meets`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### overlaps(query)

Yield annotations that overlap the start of the query interval (Allen `overlaps`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### *property* path *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [PathLike](https://docs.python.org/3/library/os.html#os.PathLike)*

Filesystem path of the backing database file.

#### relate(query, relations)

Yield annotations standing in the given Allen relation to the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### remove(annotation_id)

Remove the annotation with the given id; return it, or `None` if absent.

* **Return type:**
  [`Annotation`](lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove_tier(name)

Unregister an unused tier; return it, or `None` if absent.

Raises `lacing.tier.TierInUseError` while annotations or child tiers
refer to it.

* **Return type:**
  [`Tier`](lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### *property* schema_version *: [int](https://docs.python.org/3/builtins/functions.html#int)*

The schema version recorded in the store.

#### set_meta(key, value)

Store a metadata value under `key`.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### starts(query)

Yield annotations that start with the query interval but end earlier (Allen `starts`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](lacing.model.html.md#lacing.model.Annotation)]

#### tiers()

Return the registered tiers.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Tier`](lacing.tier.html.md#lacing.tier.Tier)]

#### update(annotation)

Replace the row with this id (and its R\*Tree entry) in one transaction.

Readers take the same lock (`_fetchall()`), so on a connection
shared between threads — where a reader would otherwise see this
transaction’s uncommitted state — they get the old annotation or the
new one, never neither (lacing#66).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### update_many(annotations)

[`update()`](#lacing.SqliteStore.update) several in one transaction: all of them, or none.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *exception* lacing.StoreMigrationError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised when a store migration step is missing or fails.

### *class* lacing.Tier(name, `*`, stereotype=TierStereotype.NONE, parent=None, metadata=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A named annotation layer with optional parent and stereotype.

Tiers are pure metadata; they don’t own annotations. The store is keyed
by interval, not by tier — annotations carry their tier name as a field.
This matches ELAN’s TIME_ORDER indirection (see ANN-DOC §C).

#### *classmethod* from_wire(d)

Rebuild from [`to_wire()`](#lacing.Tier.to_wire) output.

* **Return type:**
  [`Tier`](lacing.tier.html.md#lacing.tier.Tier)

#### *property* metadata *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

A copy of the tier’s metadata.

#### *property* name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The tier’s name.

#### *property* parent *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)*

Name of the parent tier, or `None`.

#### *property* stereotype *: [TierStereotype](lacing.tier.html.md#lacing.tier.TierStereotype)*

The tier’s [`TierStereotype`](#lacing.TierStereotype).

#### to_wire()

Serialise to the JSON wire format.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### *class* lacing.TierStereotype(\*values)

Bases: [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Enum`](https://docs.python.org/3/library/enum.html#enum.Enum)

Constraints on how a child tier relates to its parent tier.

Names match ELAN exactly so EAF round-trips are trivial.

#### INCLUDED_IN *= 'INCLUDED_IN'*

Children lie within the parent but gaps between siblings are allowed.

#### NONE *= 'NONE'*

No parent constraint. Top-level tier.

#### SYMBOLIC_ASSOCIATION *= 'SYMBOLIC_ASSOCIATION'*

One-to-one association with parent; child shares parent’s interval exactly.

#### SYMBOLIC_SUBDIVISION *= 'SYMBOLIC_SUBDIVISION'*

Ordered subdivision; children share parent’s interval as a sequence (no times).

#### TIME_SUBDIVISION *= 'TIME_SUBDIVISION'*

Children fully partition the parent’s interval (no gaps, no overlap).

### *class* lacing.TimeInterval(start, end)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A half-open interval `[start, end)`.

`start == end` is a valid point annotation, not a degenerate case.
Always `start <= end`; constructor raises `ValueError` otherwise.

#### *property* duration *: [RationalTime](lacing.time.html.md#lacing.time.RationalTime)*

`end - start` at the same rate as `start`.

#### *property* end *: [RationalTime](lacing.time.html.md#lacing.time.RationalTime)*

The (exclusive) end time.

#### *classmethod* from_seconds(start, end, rate=24000)

Build an interval from start and end given in seconds.

* **Return type:**
  [`TimeInterval`](lacing.time.html.md#lacing.time.TimeInterval)

#### *classmethod* from_seconds_lossy(start, end, `*`, rate=24000, mode='round')

Build from seconds, quantizing each end to a tick at `rate`.

The interval form of [`RationalTime.from_seconds_lossy()`](#lacing.RationalTime.from_seconds_lossy), with
its exact rule (the float’s own value as a `Fraction`, then
`mode`: `"round"`, ties to even; `"floor"`; `"ceil"`), so
every caller holding computed float timings quantizes the same way
instead of each writing `round(x * rate)`, which rounds the float
product and disagrees on inputs such as `0.0005`. Both ends use
`mode`, which keeps `start <= end` and puts the shared edge of two
adjacent windows on one tick; a window shorter than a tick can collapse
to a point. Use [`from_seconds()`](#lacing.TimeInterval.from_seconds) when a lossy conversion should be
an error.

### Examples

```pycon
>>> TimeInterval.from_seconds_lossy(3.48, 4.0, rate=1000)
TimeInterval(RationalTime(3480, 1000), RationalTime(4000, 1000))
>>> TimeInterval.from_seconds_lossy("0.1", "0.2", rate=3, mode="ceil").start.value
1
```

* **Return type:**
  [`TimeInterval`](lacing.time.html.md#lacing.time.TimeInterval)

#### *classmethod* from_wire(d)

Build from the wire form. See [`RationalTime.from_wire()`](#lacing.RationalTime.from_wire) on extras.

* **Return type:**
  [`TimeInterval`](lacing.time.html.md#lacing.time.TimeInterval)

#### *property* is_point *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether the interval is a point (`start == end`).

#### *classmethod* point(t)

Build a point interval at `t`.

* **Return type:**
  [`TimeInterval`](lacing.time.html.md#lacing.time.TimeInterval)

#### shift(by)

Return the interval moved by `by`.

* **Return type:**
  [`TimeInterval`](lacing.time.html.md#lacing.time.TimeInterval)

#### *property* start *: [RationalTime](lacing.time.html.md#lacing.time.RationalTime)*

The (inclusive) start time.

#### to_wire()

Serialise to the JSON wire format.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`int`](https://docs.python.org/3/builtins/functions.html#int)]]

### *exception* lacing.UnknownBodySchemaError

Bases: [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError)

Raised when an annotation’s body_schema_uri has no registered model.

### *class* lacing.Use(`*`, revenue_usd=None, territory=None, standalone=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One use of an asset, as the restrictions on it ask about it.

`revenue_usd` is the user’s annual revenue in whole US dollars and
`territory` where the use happens (an ISO 3166-1 alpha-2 code, an alias
such as `"UK"`, or [`lacing.territory.WORLDWIDE`](lacing.territory.html.md#lacing.territory.WORLDWIDE)); `standalone`
is whether the use redistributes the asset by itself (`True`) or only
inside a larger work (`False`). `None` leaves any of them unstated,
which fails closed against a restriction that asks.

```pycon
>>> Use(territory=" uk ", revenue_usd=5_000)
Use(revenue_usd=5000, territory='GB', standalone=None)
>>> Use()
Use(revenue_usd=None, territory=None, standalone=None)
```

* **Raises:**
  * [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – If `territory` is not one a gate can place (a name, an
        alpha-3 code, a region such as `"EU"`), or `revenue_usd` is
        negative.
  * [**TypeError**](https://docs.python.org/3/builtins/exceptions.html#TypeError) – If `revenue_usd` is not an `int` (a `bool` is not).

### lacing.accepted_value_digests(annotation, `*`, scheme='lacing/annotation-value-digest/v2', resolve_derived=None, max_mixed_fills=1024, max_mixed_bytes=4000000)

Every digest [`value_digest_matches()`](#lacing.value_digest_matches) accepts for `annotation`.

For a verifier that memoizes per annotation and scheme and checks many
recorded digests against one set; `value_digest_matches` stays the lazy
one-off check. `resolve_derived`, `max_mixed_fills` and `max_mixed_bytes`
are as in [`value_digest_matches()`](#lacing.value_digest_matches).

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.annotation_body_digest(annotation)

Return the SHA-256 hex digest of `{body, body_schema_uri}` only.

The narrow sibling of [`annotation_value_digest()`](#lacing.annotation_value_digest). It drops the
**entire** `reference` — *which asset* / *which node* / \*which
annotation\*, not merely *when* — plus `tier` and `confidence`. So the
same caption over two **different assets** digests identically here, as
does the same body asserted on two different tiers or at two different
confidences.

That is a correctness bug in any consumer that reads any of those. Reach
for it only when the consumer demonstrably depends on nothing but what the
annotation *says*; prefer [`annotation_value_digest()`](#lacing.annotation_value_digest) otherwise.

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

### lacing.annotation_value_digest(annotation, `*`, scheme='lacing/annotation-value-digest/v2', resolve_derived=None)

Return the SHA-256 hex digest of `annotation`’s value.

Covers `body`, `body_schema_uri`, `tier`, `reference` and
`confidence`. Excludes `id` and `provenance`, so a regeneration that
produces identical content produces an identical digest. Also excludes the
body’s [`lacing.Derived`](#lacing.Derived) fields (scheme `v2` onwards): a value
derivable from another field of the body does not change what a render reads.

A body with no derived fields (no marker, or a schema that is not
registered) digests exactly as under `v1`, so only marked schemas change
digest. To check a digest a trace recorded, call [`value_digest_matches()`](#lacing.value_digest_matches).

`scheme` selects which computation to run, so a digest recorded under an
older scheme can be re-verified (see `VALUE_DIGEST_SCHEMES`).
`resolve_derived` maps a `body_schema_uri` to the paths to leave out; the
default reads the registered body schema ([`registered_prefills()`](#lacing.registered_prefills)), and
a schema that is not registered excludes nothing. It may return a plain
collection of paths, or a `Mapping` of path to pre-fill value: the value
an unfilled field holds, which [`value_digest_matches()`](#lacing.value_digest_matches) tries besides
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

### lacing.body_locations(uri)

The location-marked fields of the body schema for `uri`
(see [`lacing.locations`](lacing.locations.html.md#module-lacing.locations)): `{field spelling: "url" | "path"}`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[`'url'`, `'path'`]]

### lacing.boundary_iou(a, b)

Mean IoU between two sets of intervals via greedy best-match.

For each interval in `a`, finds its highest-IoU match in `b` (without
replacement — once a `b` interval is matched it’s removed from the pool).
Unmatched intervals in either set contribute 0.0 to the mean.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)
* **Returns:**
  Mean IoU ∈ [0, 1]. Returns 0.0 if both sets are empty (defensible
  as a “no agreement to measure” baseline).

### lacing.check_id_slug(value, `*`, label='id', max_length=255, reason='', hint='', fallback='id')

Return `value` if it is an id slug, else raise [`IdSlugError`](#lacing.IdSlugError).

The refusal names `label` (the caller’s word for the thing: `"project
id"`, `"panel id"`) and suggests [`slugify_id()`](#lacing.slugify_id)’s form. It refuses
rather than silently transliterating, because a caller who asked for one
name and got another back is a worse surprise than a clear no. `reason`,
when given, says why this caller needs the rule (`"it travels in the
X-Reelee-Project header"`) and is added to the charset message; `hint`, when
given, ends every message (`"Keep the original text as the display name."`);
`fallback` is the suggestion when nothing of the value survives slugifying.

The charset and the length are reported separately, because they have
different causes and different fixes. When both are wrong the charset
message wins: its suggestion also fixes the length.

```pycon
>>> check_id_slug("bedtime_story", label="project id")
'bedtime_story'
>>> check_id_slug("a/b", label="panel id")
Traceback (most recent call last):
    ...
lacing.id_slug.IdSlugError: invalid panel id 'a/b': it must be an ASCII slug (letters, digits, '.', '_', '-'; starting with a letter or digit). Try 'a-b'.
>>> check_id_slug("x" * 300)
Traceback (most recent call last):
    ...
lacing.id_slug.IdSlugError: invalid id: 300 characters is over the 255-character limit...
>>> try:
...     check_id_slug("Café", reason="it is a folder name")
... except IdSlugError as e:
...     (e.problem, e.suggestion)
('charset', 'Cafe')
>>> check_id_slug("我的", label="project id", fallback="project", hint="Keep the text as its name.")
Traceback (most recent call last):
    ...
lacing.id_slug.IdSlugError: invalid project id '我的': ... Try 'project'. Keep the text as its name.
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.cohen_kappa(a, b)

Cohen’s kappa for two annotators on a categorical label.

* **Parameters:**
  * **a** ([`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[`T`]) – Annotator A’s labels.
  * **b** ([`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[`T`]) – Annotator B’s labels (must be the same length).
* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)
* **Returns:**
  κ ∈ [-1, 1]. 1 = perfect agreement, 0 = chance, negative = worse than chance.
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – If sequences differ in length or are empty.

Edge cases:
: If only one category appears across both annotators, both observed
  and expected agreement are 1.0; we return 1.0 by convention.

### lacing.content_hash_of(record)

The content hash naming `record`’s bytes in the blob store, if it has one.

Its `asset_id` (a [`lacing.Artifact`](#lacing.Artifact)) when that is a string, else its
`content_hash` (reelee’s records) when that is, else `None` (a record
filed before its bytes exist).

```pycon
>>> from types import SimpleNamespace as Record
>>> content_hash_of(Record(asset_id="a1", content_hash="c1"))
'a1'
>>> content_hash_of(Record(content_hash="c1")), content_hash_of(Record())
('c1', None)
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.default_version(schema_name)

The major version `schema_name` resolves to, or None if none is registered.

The version declared with `register_body_schema(..., default=True)`, else
`latest_version()`. Declaring it is what keeps publishing a new version
from silently redirecting every [`migrate_to_default()`](#lacing.migrate_to_default) caller.

* **Raises:**
  [**UnknownBodySchemaError**](#lacing.UnknownBodySchemaError) – the declared default’s schema is no longer
      registered (falling back to the highest would be the silent redirect
      the declaration exists to prevent).
* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.derived_paths(model)

The paths, from the root of a `model` body, of its [`Derived`](#lacing.Derived) fields.

A step is an object key or `ANY_ITEM` (every list element / map value).
Keys are spelled as in `model`’s JSON Schema in both modes, so a field’s
name, `alias` and `serialization_alias` all count, as in
[`lacing.location_fields()`](#lacing.location_fields). Cached per model class.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – a marker names a source that is not a non-derived sibling,
      or sits on a container item / union member instead of a whole field.
* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]]

### lacing.derived_prefills(model)

Every path of [`derived_paths()`](#lacing.derived_paths), mapped to the value its field holds
before it is filled: its declared JSON default, or `None` when there is
none (see `derived_defaults()` for which paths have one).

A fresh deep copy on every call, so mutating it cannot reach the cache.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – as [`derived_paths()`](#lacing.derived_paths).
* **Return type:**
  [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### lacing.distinct_id_slug(value, `*`, max_length=255, digest_chars=6, fallback='id')

`value` itself when it is already an id slug, else its slug plus a short
digest of `value`.

An input that is already a slug comes back unchanged, and any other input
gets its slug plus a short digest of itself. This is what an id *derived*
from a caller’s text needs (a panel id from a beat id), where
[`slugify_id()`](#lacing.slugify_id) alone maps `"Opening scene"` and `"Opening/scene"` to
one id.

It is **not injective**. Two inputs that are not slugs differ in their
results up to the digest (a hash collision), but a slug-shaped input is
returned as is, so it can equal another input’s *derived* form: an input
already spelled `<stem>-<digest>` collides with the text it was derived
from. A non-string is digested through its `repr`, so `b"a b"` and the
string `"b'a b'"` share a result. Callers that need a strict one-to-one
map must refuse slug-shaped inputs of that shape themselves.

```pycon
>>> distinct_id_slug("b03")
'b03'
>>> distinct_id_slug("Opening scene")
'Opening-scene-8ba344'
>>> distinct_id_slug("Opening scene") != distinct_id_slug("Opening/scene")
True
>>> distinct_id_slug("Opening-scene-8ba344") == distinct_id_slug("Opening scene")
True
>>> distinct_id_slug(b"a b") == distinct_id_slug("b'a b'")
True
>>> len(distinct_id_slug("x " * 300)) <= MAX_ID_SLUG_LENGTH
True
>>> is_id_slug(distinct_id_slug("我的项目"))
True
```

`max_length` must leave room for at least one character, a `-` and the
digest (`ValueError` otherwise).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.export_json_schemas(target_dir, `*`, overwrite=True, include_meta=True, allow_empty=False)

Write every registered schema as JSON files under `target_dir`.

Layout: `<target_dir>/<name>/v<N>.json`. Returns the list of paths
written, in registration order.

* **Parameters:**
  * **target_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Output directory. Created if missing.
  * **overwrite** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If False, refuse to write a file that already exists.
  * **include_meta** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, also write a `<target_dir>/index.json`
    mapping every URI to its file path and the Pydantic model’s
    qualified name (helps the codegen pipeline).
  * **allow_empty** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, permit an export from an empty registry. The
    default refuses, because the overwhelmingly likely cause is a
    missing `import lacing.bodies` and the write would destroy the
    committed artifacts.
* **Raises:**
  [**EmptySchemaRegistryError**](#lacing.EmptySchemaRegistryError) – Nothing is registered and `allow_empty`
      is False.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### lacing.generated_by_model(was_generated_by, `*`, prefixes=frozenset({'agent'}), non_model=frozenset({'adapter', 'system', 'user'}))

Whether `was_generated_by` names a model or service, or `None` when it
cannot be told. A generated artifact’s AI disclosure is derived from this,
read from provenance rather than stored beside it (lacing#98, #61).

`True` for a model prefix (`prefixes`), `False` for a prefix known not to
be one (`non_model`), and `None` for anything else: a value not of the
generator-id shape (written before the convention, or by a tool that ignores
it: `"fal-ai/flux"`, `""`), and a prefix that may or may not wrap a model
call (`transform:`, `server:`, an undocumented one). So “cannot tell” never
reads as “no” (lacing#231). A prefix in both sets reads as a model (fail
closed). `None` is falsy: to decide whether to disclose, use
[`owes_ai_disclosure()`](#lacing.owes_ai_disclosure), which fails closed, not `if`. A caller that knows
its own `fetch:` or `server:` sources are not models widens `non_model`.

```pycon
>>> generated_by_model("agent:stable-audio-open@sha256:9f2c")
True
>>> generated_by_model("user:thor")
False
>>> generated_by_model("fal-ai/flux") is None  # a model, maybe: cannot tell
True
>>> generated_by_model("transform:panel_to_clip.fal@1") is None
True
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.generator_id_findings(value, `*`, prefixes={'adapter': 'an import/export format adapter: \`\`adapter:<format>@<version>\`\`', 'agent': 'a model or service: \`\`agent:<model>@<version digest or snapshot>\`\`', 'fetch': 'a retrieval from an external source: \`\`fetch:<source>\`\`', 'processor': 'a lacing processor: \`\`processor:<name>\`\`', 'server': 'a server-side operation: \`\`server:<service>\`\`', 'system': "the application's own bookkeeping (project init, seeds, migrations): \`\`system:<operation>\`\`", 'transform': 'a pipeline transform: \`\`transform:<name>@<version>\`\`', 'user': 'a person acting through a UI or API: \`\`user:<handle>\`\`'}, versioned=frozenset({'agent'}))

What `value` does differently from the documented convention; empty if nothing.

Advisory: nothing here rejects. `prefixes` is the set of known prefixes and
`versioned` the ones that ask for an `@<version>`; pass your own to check
against a wider or stricter convention.

```pycon
>>> generator_id_findings("agent:flux@sha256:9f2c")
[]
>>> generator_id_findings("agent:nw.graph")
["prefix 'agent' expects an @<version>"]
>>> generator_id_findings("test:doctest")
["undocumented prefix 'test'"]
>>> generator_id_findings("t")
["not of the shape '<prefix>:<name>[@<version>]'"]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.get_tracer(name='lacing', version=None)

Return a tracer or a no-op fallback.

* **Parameters:**
  * **name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Instrumentation name (typically `__name__` of the caller’s
    module or a logical name like `"lacing.server"`).
  * **version** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Optional package version string.
* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)
* **Returns:**
  `opentelemetry.trace.Tracer` if OTel is installed, else a no-op
  object whose `start_as_current_span()` is a context manager
  yielding a no-op span.

### lacing.hash_bytes(data)

Return the canonical `asset_id` (SHA-256 hex) for `data`.

```pycon
>>> hash_bytes(b"hello world")[:8]
'b94d27b9'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.hash_file(path, `*`, chunk_size=1048576)

Return the canonical `asset_id` (SHA-256 hex) for the file at `path`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.instrument_otel(app, `*`, tracer_name='lacing.server')

Add OpenTelemetry instrumentation to a FastAPI app.

Wraps every request in a span; tags the span with the response’s
`X-Lacing-Clock` header value (when present) as `lacing.clock`.

No-op when OTel isn’t installed — the app is returned unchanged.

* **Parameters:**
  * **app** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – The FastAPI app (from `lacing.server.create_app()`).
  * **tracer_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name passed to [`get_tracer()`](#lacing.get_tracer).
* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)
* **Returns:**
  The same app, with middleware installed if OTel is available.

### lacing.interval_iou(a, b)

Intersection-over-Union for two time intervals.

Returns 1.0 if both are equal point intervals at the same instant; 0.0
if they don’t intersect (including when only one is a point).

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### lacing.is_id_slug(value, `*`, max_length=255)

Whether `value` is a string that satisfies the id-slug rule.

Anything that is not a `str` is `False` rather than an error, so it can
guard untrusted input directly.

```pycon
>>> is_id_slug("p3f7c1"), is_id_slug("1.a_b"), is_id_slug("x" * 255)
(True, True, True)
>>> is_id_slug(""), is_id_slug(".."), is_id_slug(".hidden"), is_id_slug("-x")
(False, False, False, False)
>>> is_id_slug(None), is_id_slug(b"abc"), is_id_slug("x" * 256)
(False, False, False)
>>> is_id_slug("abcd", max_length=3)
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.is_otel_active()

Quick check: is OTel installed AND a TracerProvider configured?

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.json_schema(uri)

Return the JSON Schema for the body model registered at `uri`.

Pydantic’s `model_json_schema()` output, plus a `default` for every
zero-argument `default_factory` field (see
`lacing.json_schema.DefaultFactoryJsonSchema`), whatever base class
the registered model has.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### lacing.keep_rights(record, previous, \*, content_hash=<function content_hash_of>)

`record`, carrying forward the `rights` of the record it replaces when
it states none for the same bytes (lacing#60; the choice is in lacing#94).

[`ArtifactStore`](#lacing.ArtifactStore)’s default `on_write` policy. Identical bytes carry
the same third-party obligations whoever records them again, and
`rights is None` reads as “we made this”, so a rights-less re-record must
not erase them. An explicit `rights` replaces the old one; other bytes
(another [`content_hash_of()`](#lacing.content_hash_of)) do not inherit; to clear rights on
purpose, delete the record first.

`previous` is called only when a carry is possible: `record` is a
pydantic model with a `rights` field set to `None` and a content hash.
Anything else (a dict, a record without `rights`, a record filed before
its bytes exist) is returned as given, without reading the catalog. A
rights-less record *with* a content hash costs one catalog read. The
guarantee holds for one writer at a time: the read and the write are not
atomic. `content_hash` reads a record’s hash (as the default policy,
[`ArtifactStore`](#lacing.ArtifactStore) passes its own `content_hash_of`).

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – the carried `rights` do not validate on `record`’s
      type, or the replaced record cannot be read. Refusing the write
      beats silently erasing obligations.
* **Return type:**
  `BaseModel`

```pycon
>>> from lacing import Artifact, Rights
>>> def made(rights=None):
...     return Artifact.from_bytes(b"x", kind="image", was_generated_by="user:t",
...                                was_attributed_to="u", rights=rights)
>>> acquired = made(Rights(provider="openverse"))
>>> keep_rights(made(), lambda: acquired).rights.provider
'openverse'
>>> keep_rights(made(), lambda: None).rights is None  # a new key
True
```

### lacing.krippendorff_alpha(annotations, `*`, distance='nominal')

Krippendorff’s α across any number of annotators.

Computed by the coincidence-matrix method (Krippendorff 2011, “Computing
Krippendorff’s Alpha-Reliability”): only *pairable* units (two or more
non-missing values) count, and each ordered pair of values within a unit of
`m` values weighs `1 / (m - 1)`, so every pairable value contributes
exactly one to the coincidences, whatever the number of annotators who
rated its unit. The observed disagreement sums, unit by unit, the distance
over ordered pairs of distinct values (weighted by their counts in the
unit) divided by `m - 1`; the expected disagreement does the same over
the marginal value counts `n_c` of all pairable values, divided by
`n - 1`. Pairs of equal values never contribute.

* **Parameters:**
  * **annotations** ([`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[`T`]]]) – A list of annotators, each a sequence of labels (one per
    unit). Use `None` (or a float NaN, as pandas gives) for a missing
    annotation by that annotator on that unit. Labels are hashed and
    compared with `==`, so `1`, `1.0` and `True` are one value.
  * **distance** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[`'nominal'`, `'ordinal'`, `'interval'`, `'ratio'`], [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[`T`, `T`], [`float`](https://docs.python.org/3/builtins/functions.html#float)]]) – Krippendorff’s metric level, `"nominal"` (the default,
    0/1), `"ordinal"` (ranks, scaled by how the values are spread;
    labels must be orderable), `"interval"` (`(x - y) ** 2`) or
    `"ratio"` (`((x - y) / (x + y)) ** 2`); or any function
    `(x, y) -> float` measuring disagreement between two distinct
    label values.
* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)
* **Returns:**
  α. 1.0 = perfect agreement, 0.0 = chance. 1.0 also when the pairable
  values show no variation at all (no expected disagreement).
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – If sequences differ in length, fewer than 2 annotators
      given, or no unit has two or more non-missing values.

Krippendorff’s 2011 worked example: four annotators, twelve units, with
missing ratings (canonical nominal α = 0.743):

```pycon
>>> A = [1, 2, 3, 3, 2, 1, 4, 1, 2, None, None, None]
>>> B = [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, None, 3]
>>> C = [None, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, None]
>>> D = [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, None]
>>> round(krippendorff_alpha([A, B, C, D]), 3)
0.743
>>> [round(krippendorff_alpha([A, B, C, D], distance=level), 3)
...  for level in ("ordinal", "interval", "ratio")]
[0.815, 0.849, 0.797]
```

### lacing.location_fields(model)

`{field spelling: kind}` for the [`Location`](#lacing.Location)-marked fields of `model`
and of the models nested in it.

Spellings are the property names of `model`’s JSON Schema in both modes,
so a field’s name (`populate_by_name`), `alias`, `validation_alias` and `serialization_alias`
all count. A name marked with two kinds is an error.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[`'url'`, `'path'`]]

### lacing.maybe_span(tracer, name, \*\*attributes)

Open a span on `tracer`, attaching `attributes` if supported.

Works with both real OTel tracers and the no-op fallback.

### lacing.migrate(body, `*`, from_uri, to_uri)

Migrate `body` from `from_uri` to `to_uri` via registered steps.

Composes single-step migrations. Raises [`MigrationError`](#lacing.MigrationError) if any
step is missing.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### lacing.migrate_annot_file(path, `*`, to_version=None)

Migrate a `.annot` file in place, returning `(from, to)` versions.

`to_version` defaults to the current build’s
[`lacing.store.sqlite.SCHEMA_VERSION`](lacing.store.sqlite.html.md#lacing.store.sqlite.SCHEMA_VERSION). Already-current files are a
no-op (`from == to`). Each step runs in its own `BEGIN IMMEDIATE`
transaction with the version re-checked under the lock, so concurrent
migrators converge and an interrupted chain resumes from the last
version that completed (idempotent).

Raises [`StoreMigrationError`](#lacing.StoreMigrationError) when the file does not exist, is
not a `.annot` file, a step is missing, fails, or breaks one of the
runner’s in-transaction guarantees.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`int`](https://docs.python.org/3/builtins/functions.html#int)]

### lacing.migrate_to_default(body, `*`, from_uri)

Migrate `body` to the [`default_version()`](#lacing.default_version) of its schema.

Returns `(migrated_body, target_uri)`. A body already *above* a declared
default raises [`MigrationError`](#lacing.MigrationError) (migrations run forward only), which
could not happen while the target was always the highest version.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.normalize_territory(territory)

`territory` as an ISO 3166-1 alpha-2 code (or `WORLDWIDE`), `None` when unstated.

```pycon
>>> normalize_territory("world")
'WORLD'
```

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – If it is not a country code (a name, an alpha-3 code, a
      region): a gate cannot judge a use it cannot place.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.on_register(listener, `*`, replay=True)

Call `listener(uri, model)` whenever a body schema is registered.

For consumers that keep a process-wide view derived from the registry (e.g. one
vocabulary of [`body_locations()`](#lacing.body_locations) over every schema) and so must hear about
schemas registered after they first looked. With `replay` (default) the
listener is first called for every schema already registered, so subscribing
late loses nothing. Re-registering a URI notifies again. `clear_registry()`
does not notify and keeps the listeners.

A listener that raises does not stop the others from being told; the first
error is re-raised to the caller of [`register_body_schema()`](#lacing.register_body_schema) (the schema
stays registered). Returns a zero-argument function that unsubscribes the
listener (idempotent).

```pycon
>>> seen = []
>>> off = on_register(lambda uri, model: seen.append(uri), replay=False)
>>> class _B(BaseModel):
...     pass
>>> _ = register_body_schema("annot://schema/doctest-on-register/v1", _B)
>>> seen
['annot://schema/doctest-on-register/v1']
>>> off()
>>> _ = _BODY_REGISTRY.pop("annot://schema/doctest-on-register/v1")  # test cleanup
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], [`None`](https://docs.python.org/3/builtins/constants.html#None)]

### lacing.owes_ai_disclosure(was_generated_by, `*`, prefixes=frozenset({'agent'}), non_model=frozenset({'adapter', 'system', 'user'}))

Whether an artifact with this provenance must be disclosed as AI-made.

Fails closed: `True` unless [`generated_by_model()`](#lacing.generated_by_model) can tell it was not
made by a model, so a provenance that does not parse, or whose prefix may wrap
a model call (`transform:`, `server:`), is disclosed (lacing#231).

```pycon
>>> owes_ai_disclosure("agent:flux@sha256:9f2c"), owes_ai_disclosure("fal-ai/flux")
(True, True)
>>> owes_ai_disclosure("user:thor")
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.parse_generator_id(value)

Parse `value`, or return `None` when it is not of the generator-id shape.

```pycon
>>> parse_generator_id("agent:fal-ai/flux@sha256:9f2c")
GeneratorId(prefix='agent', name='fal-ai/flux', version='sha256:9f2c')
>>> parse_generator_id("adapter:textgrid")
GeneratorId(prefix='adapter', name='textgrid', version=None)
>>> parse_generator_id("thor") is None
True
```

* **Return type:**
  [`GeneratorId`](lacing.generator_id.html.md#lacing.generator_id.GeneratorId) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.register_body_schema(uri, model, `*`, force=False, default=False)

Register `model` as the validator for `uri`. Returns `model`.

`default=True` declares `uri`’s version the default of its schema name
(see [`default_version()`](#lacing.default_version)). Re-registering the identical model is a
no-op (listeners are still told); a different model, or a different
declared default, raises ([`lacing.RegistryConflictError`](#lacing.RegistryConflictError)) and
replaces nothing, unless `force`.

* **Return type:**
  [`type`](https://docs.python.org/3/builtins/functions.html#type)[`BaseModel`]

### lacing.register_migration(`*`, schema_name, from_version, to_version, force=False)

Register a forward migration from `v<from_version>` to `v<to_version>`.

Decorated function takes a body `dict` and returns a new body `dict`.
Migrations must be one major-version step at a time
(`to_version == from_version + 1`).

Re-registering the same function for the same step is a no-op; a
different one raises ([`lacing.RegistryConflictError`](#lacing.RegistryConflictError)) and replaces
nothing, unless `force` (tests, hot-reload).

### lacing.register_processor(func=None, `*`, name=None)

Register a processor under `name` (defaults to the function name).

The function may be sync or async; we wrap sync funcs to a coroutine.

### lacing.register_store_migration(`*`, store_kind, from_version, to_version)

Register a forward store migration from `from_version` to `to_version`.

The decorated function takes the backend’s open connection and must
perform every change of the step — DDL, row rewrites, and the
`meta.schema_version` write. Steps must be one version at a time
(`to_version == from_version + 1`); the runner chains them.

Step authors: read the module docstring’s rules — no `executescript`
/ `COMMIT` / `ROLLBACK` inside a step, preserve rowids on table
rebuilds, and rebuild the interval index with
`rebuild_annotations_rtree()` if the `annotations` table was
rebuilt.

Re-registering the same `(store_kind, from_version)` pair replaces the
previous entry.

### lacing.registered_prefills(uri)

The [`lacing.Derived`](#lacing.Derived) paths of the body schema registered at `uri`,
each mapped to its pre-fill value ([`lacing.derived_prefills()`](#lacing.derived_prefills)): the
default `resolve_derived` of [`annotation_value_digest()`](#lacing.annotation_value_digest) and
[`value_digest_matches()`](#lacing.value_digest_matches) (lacing#109).

Empty for an unregistered `uri`, as `registered_derived_paths()`.

* **Return type:**
  [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### lacing.registered_processors()

Names of every registered processor, sorted.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.render_artifact_exhibit(annotations, \*, out_dir, formats=('html', 'pdf', 'md'), title='Artifact exhibit', image_resolver=None, label=<function label_from_fields.<locals>.label>, edges=(ExhibitEdge(targets=<function \_derived_from_targets>, forward='derived from', backward='feeds into'), ))

Render an annotation graph as a human-readable artifact exhibit.

Lays every annotation out as a card — body, panel images, and
in-document hyperlinks to the artifacts it derives from / feeds
into. **HTML is authored**; the PDF and Markdown derive from it.

Panel images are written once as content-addressed sibling files
under `<out_dir>/images/` and referenced relatively, so the HTML
and Markdown stay small; the PDF embeds them and stays a single
self-contained file. The `images/` directory is created only when
the graph actually has images.

* **Parameters:**
  * **annotations** ([`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)) – the lacing annotations to exhibit (any iterable).
    Order is preserved — pass them chain-ordered for a document
    that reads top-to-bottom.
  * **out_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – directory the `exhibit.{html,pdf,md}` files land in.
  * **formats** ([`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – which of `html` / `pdf` / `md` to write. The HTML
    is always built in memory (the others derive from it).
  * **title** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – document title.
  * **image_resolver** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)], [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]]) – `image-reference → local file path` callback.
    Defaults to reading the reference’s own `path` field; a
    caller whose images live behind URLs passes a resolver that
    downloads / caches them (keeping this module media-agnostic).
  * **label** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any)], [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – `annotation → card title` (`None` or blank: the card is
    titled by its kind; long titles are cut). Defaults to the first
    of `DEFAULT_LABEL_FIELDS` in the body; a graph whose text
    lives elsewhere passes `label_from_fields("title", "text")` or
    any function.
  * **edges** ([`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`ExhibitEdge`](lacing.exhibit.html.md#lacing.exhibit.ExhibitEdge)]) – which links to draw, as `ExhibitEdge` strategies, in
    order. Defaults to provenance (`DERIVED_FROM`); add
    `ANNOTATES` for `AnnotationRef` links, or define your own.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]
* **Returns:**
  The written file paths.
* **Raises:**
  [**RuntimeError**](https://docs.python.org/3/builtins/exceptions.html#RuntimeError) – when `pdf` / `md` is requested but its optional
      converter (`weasyprint` / `dn`) is not installed — the
      message names the install command.

### lacing.replay_oplog(log, `*`, until_clock=None, target_factory=None)

Rebuild a store by replaying `log` up to (and including) `until_clock`.

* **Parameters:**
  * **log** ([`OpLog`](lacing.oplog.html.md#lacing.oplog.OpLog)) – Source op-log.
  * **until_clock** ([`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Stop at this clock (inclusive). None = replay all.
  * **target_factory** – Zero-arg callable returning a fresh empty store.
    Defaults to `MemoryStore`. Pass a `SqliteStore` factory to
    replay into a persistent file.
* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)
* **Returns:**
  The rebuilt store. Operations whose payload references unknown
  body schemas or tier parents are still applied; the caller is
  responsible for any post-replay validation.

### lacing.resolve_in_mall(ref, mall, `*`, default_store, read=True)

What `ref` names in `mall` (store names -> [`ArtifactStore`](#lacing.ArtifactStore)).

The store is the one [`ArtifactRef.locate()`](#lacing.ArtifactRef.locate) picks; the rest is that
store’s [`ArtifactStore.resolve()`](#lacing.ArtifactStore.resolve).

* **Raises:**
  * [**LookupError**](https://docs.python.org/3/builtins/exceptions.html#LookupError) – the store is not in `mall` (the message names those
        that are); a plain `LookupError`, so `except KeyError` still
        tells “no such key” from “no such store”.
  * [**TypeError**](https://docs.python.org/3/builtins/exceptions.html#TypeError) – the store has no `resolve` method.
  * [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError)**,** [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – what [`ArtifactStore.resolve()`](#lacing.ArtifactStore.resolve) raises.
* **Return type:**
  [`ResolvedArtifact`](lacing.artifact_store.html.md#lacing.artifact_store.ResolvedArtifact)

```pycon
>>> from lacing import Artifact
>>> takes = ArtifactStore.in_memory()
>>> art = Artifact.from_bytes(b"x", kind="text", was_generated_by="user:t",
...                           was_attributed_to="u")
>>> _ = takes.save("a", art, data=b"x")
>>> mall = {"transcripts": ArtifactStore.in_memory(), "takes": takes}
>>> resolve_in_mall("artifact:takes/a", mall, default_store="transcripts").data
b'x'
```

### lacing.restriction_breach(restriction, use=Use(revenue_usd=None, territory=None, standalone=None), \*, checks={'no_standalone_redistribution': <function \_no_standalone_redistribution>, 'revenue_cap': <function \_revenue_cap>, 'territory_excluded': <function \_territory_excluded>})

Why `use` breaks `restriction`, or `None` (an unstated use by default).

The reason leads with the restriction’s `terms` when it names them. A kind
with no entry in `checks` is never cleared (lacing#106’s consumer rule).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *async* lacing.run_processor_async(name, `*`, store, oplog, \*\*kwargs)

Run a processor in the current event loop. For async callers.

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

### lacing.run_processor_sync(name, `*`, store, oplog, \*\*kwargs)

Run a processor synchronously and return its result.

If the processor is async, we call it via `asyncio.run` (when no
loop is running) or schedule and wait on it (when a loop is already
active). Most callers from sync code want the former.

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

### lacing.slugify_id(value, `*`, max_length=255, fallback='id')

A best-effort id slug for `value`: the *suggestion* in a refusal.

Transliterates through NFKD (`é` becomes `e`), drops what will not
transliterate, turns every other run of characters into one `-`, trims
separators from both ends and truncates to `max_length`. Never raises;
returns `fallback` when nothing usable survives (or `value` is not a
string).

Two different inputs can give the same slug (`"a b"` and `"a/b"`); use
[`distinct_id_slug()`](#lacing.distinct_id_slug) when the slug becomes an id that must not collide.
`fallback` must itself be an id slug within `max_length` (`ValueError`
otherwise), so the result always is one.

```pycon
>>> slugify_id("Café Noir")
'Cafe-Noir'
>>> slugify_id("我的项目", fallback="project")
'project'
>>> slugify_id("../../etc/passwd")
'etc-passwd'
>>> slugify_id("a" * 300) == "a" * 255
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.territory_excluded(excluded, territory, `*`, regions={'EU': frozenset({'AT', 'AX', 'BE', 'BG', 'CY', 'CZ', 'DE', 'DK', 'EE', 'ES', 'FI', 'FR', 'GF', 'GP', 'GR', 'HR', 'HU', 'IE', 'IT', 'LT', 'LU', 'LV', 'MF', 'MQ', 'MT', 'NL', 'PL', 'PT', 'RE', 'RO', 'SE', 'SI', 'SK', 'YT'})})

Whether a use in `territory` falls in `excluded` (a region covers its members).

It fails closed on both sides. Whenever anything is excluded, an unstated
territory (`None`), a worldwide one, and one that is not a country code
all count as excluded. And a recorded code is read through its aliases: one
that names no country, no key of `regions` and not `WORLDWIDE`
(a typo such as `"Franc"`) excludes every use, since nobody can tell what
it meant; a recorded `"WORLD"` excludes every use by definition.

```pycon
>>> territory_excluded({"KR"}, None), territory_excluded({"UK"}, "gb")
(True, True)
>>> territory_excluded({"KR"}, "Korea"), territory_excluded(set(), None)
(True, False)
>>> territory_excluded({"KR"}, "WORLD"), territory_excluded(set(), "WORLD")
(True, False)
>>> territory_excluded({"Franc"}, "US"), territory_excluded({"WORLD"}, "US")
(True, True)
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.traced(tracer, span_name=None, `*`, record_args=False)

Decorator: wrap a function in a span on `tracer`.

* **Parameters:**
  * **tracer** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – From [`get_tracer()`](#lacing.get_tracer).
  * **span_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Override the span name. Default: `func.__qualname__`.
  * **record_args** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, attach (str-coerced) positional + keyword
    args as span attributes `arg.<n>` / `kwarg.<name>`. Off
    by default — args may contain large or sensitive data.

### lacing.unplaceable_codes(codes, `*`, regions={'EU': frozenset({'AT', 'AX', 'BE', 'BG', 'CY', 'CZ', 'DE', 'DK', 'EE', 'ES', 'FI', 'FR', 'GF', 'GP', 'GR', 'HR', 'HU', 'IE', 'IT', 'LT', 'LU', 'LV', 'MF', 'MQ', 'MT', 'NL', 'PL', 'PT', 'RE', 'RO', 'SE', 'SI', 'SK', 'YT'})})

The recorded `codes` no use can be placed against, as recorded: one that
is not an ISO code, an alias of one, or a region, and `WORLDWIDE`
(everywhere). A restriction recording any of them excludes every use.

```pycon
>>> unplaceable_codes(["eu", "Franc", "uk", "WORLD"])
['Franc', 'WORLD']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.validate_body(body, uri)

Validate `body` against the schema registered for `uri`.

Returns the parsed Pydantic instance. Raises [`BodySchemaError`](#lacing.BodySchemaError)
on validation failure (wrapping the underlying `pydantic.ValidationError`)
or [`UnknownBodySchemaError`](#lacing.UnknownBodySchemaError) if the URI isn’t registered.

* **Return type:**
  `BaseModel`

### lacing.value_digest_matches(annotation, recorded, `*`, scheme='lacing/annotation-value-digest/v2', resolve_derived=None, max_mixed_fills=1024, max_mixed_bytes=4000000)

Whether `recorded`, a value digest a trace stored under `scheme`, still
describes `annotation`’s value.

The check a freshness verifier makes, instead of comparing
[`annotation_value_digest()`](#lacing.annotation_value_digest) with `recorded` by hand. Besides the
digest computed now, it accepts the ones a producer that did not know the
body’s [`lacing.Derived`](#lacing.Derived) paths (no marker yet, or schema not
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
[`annotation_value_digest()`](#lacing.annotation_value_digest).

Derived fields filled one occurrence at a time (each image of a panel)
leave bodies recorded in **mixed** states: one occurrence filled, another
`null`, a third absent. Those are accepted too, each occurrence in any of
its states (lacing#152), and for the same reason: every mix agrees with the
current body outside `D`. They are tried last, likeliest first
(lacing#157): moving only the occurrences filled now before moving those
still `null` or at their pre-fill, fewest occurrences moved first, each
at its pre-fill value before `null` before absent; and at most
`max_mixed_fills` of them (`MAX_MIXED_FILLS`), and no more than
`max_mixed_bytes` of canonical JSON in all (`MAX_MIXED_BYTES`, so a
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

### lacing.warn_if_malformed(value)

Emit a [`GeneratorIdWarning`](#lacing.GeneratorIdWarning), pointed at the caller outside lacing,
when `value` is not of the generator-id shape; return `value`.

The advisory check [`lacing.Provenance`](#lacing.Provenance) runs on `was_generated_by`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### Modules

| [`adapters`](lacing.adapters.html.md#module-lacing.adapters)             | I/O adapter registry.                                                                                           |
|----------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------|
| [`align`](lacing.align.html.md#module-lacing.align)                   | The aligner registry: text plus audio-side evidence in, an aligned track out (lacing#178).                      |
| [`allen`](lacing.allen.html.md#module-lacing.allen)                   | Allen's 13 interval relations as pure predicates.                                                               |
| [`artifact`](lacing.artifact.html.md#module-lacing.artifact)             | Content-addressed artifact references.                                                                          |
| [`artifact_ref`](lacing.artifact_ref.html.md#module-lacing.artifact_ref)     | One spelling for a reference to an artifact: `artifact:[<store>/]<key>[@<sha256>]`.                             |
| [`artifact_store`](lacing.artifact_store.html.md#module-lacing.artifact_store) | Artifact store — a metadata catalog and a blob store behind one facade.                                         |
| [`bodies`](lacing.bodies.html.md#module-lacing.bodies)                 | Built-in body schemas.                                                                                          |
| [`cli`](lacing.cli.html.md#module-lacing.cli)                       | Command-line interface for lacing.                                                                              |
| [`derived`](lacing.derived.html.md#module-lacing.derived)               | Which body fields are *derived* from another field of the same object.                                          |
| [`digest`](lacing.digest.html.md#module-lacing.digest)                 | Content digests over an annotation's *value* — the freshness primitive.                                         |
| [`exhibit`](lacing.exhibit.html.md#module-lacing.exhibit)               | Artifact exhibit — render an annotation graph as a readable document.                                           |
| [`generator_id`](lacing.generator_id.html.md#module-lacing.generator_id)     | The grammar of `Provenance.was_generated_by`, and an advisory check of it.                                      |
| [`id_slug`](lacing.id_slug.html.md#module-lacing.id_slug)               | The federation's one **id-slug** rule: a traversal-safe path segment.                                           |
| [`locations`](lacing.locations.html.md#module-lacing.locations)           | Which body fields hold locations (urls, file paths).                                                            |
| [`model`](lacing.model.html.md#module-lacing.model)                   | Annotation envelope, references, and provenance.                                                                |
| [`oplog`](lacing.oplog.html.md#module-lacing.oplog)                   | Operation log for time-travel debug + audit.                                                                    |
| [`otel`](lacing.otel.html.md#module-lacing.otel)                     | Optional OpenTelemetry instrumentation for the lacing server.                                                   |
| [`processors`](lacing.processors.html.md#module-lacing.processors)         | Background processors — pluggable jobs that run against a store + op-log.                                       |
| [`quality`](lacing.quality.html.md#module-lacing.quality)               | Inter-annotator agreement and boundary metrics.                                                                 |
| [`registry`](lacing.registry.html.md#module-lacing.registry)             | The replacement rule shared by lacing's registries (lacing#19).                                                 |
| [`restrictions`](lacing.restrictions.html.md#module-lacing.restrictions)     | What a [`lacing.Restriction`](#lacing.Restriction) means for one use (reeleehq/an#743). |
| [`schema`](lacing.schema.html.md#module-lacing.schema)                 | Body schema registry, JSON Schema export, and migrations.                                                       |
| [`store`](lacing.store.html.md#module-lacing.store)                   | Interval-keyed annotation stores.                                                                               |
| [`territory`](lacing.territory.html.md#module-lacing.territory)           | Territories: the vocabulary a `territory_excluded` restriction is written in.                                   |
| [`testing`](lacing.testing.html.md#module-lacing.testing)               | Test helpers that downstream packages can import (lacing#166).                                                  |
| [`tier`](lacing.tier.html.md#module-lacing.tier)                     | Tiers and the five ELAN stereotypes.                                                                            |
| [`time`](lacing.time.html.md#module-lacing.time)                     | Rational time and half-open intervals — the foundations.                                                        |
| [`tracks`](lacing.tracks.html.md#module-lacing.tracks)                 | High-level "track-shaped" facades on top of `lacing`.                                                           |
| [`worker`](lacing.worker.html.md#module-lacing.worker)                 | Optional Arq integration — queue processors through Redis.                                                      |
