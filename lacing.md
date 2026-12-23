> built 2026-12-23 02:02 UTC from 7760c68 (main) · lacing 0.0.154. Details: build_info.json

# index.html.md

# lacing

A standoff, interval-keyed annotation system for time-based media (audio, video, speech, music), usable for any 1-D interval domain. The core is a `MutableMapping[TimeInterval, list[Annotation]]` facade with rational time, ELAN-style tier stereotypes, and Allen’s interval algebra. Load a Praat TextGrid, query it, write it back out as WebVTT, and keep it in memory, SQLite or Postgres.

```bash
pip install lacing
```

> **Status:** Phase 0–2 complete. In the box: the data model; in-memory, SQLite and Postgres stores; thirteen round-trip adapters (Praat TextGrid, WebVTT, SubRip, LRC, ASS/SSA, W3C Web Annotation, `.annot` SQLite, ELAN EAF, JAMS, Label Studio JSON, OpenTimelineIO, Podcasting 2.0 transcript and chapters); a body-schema registry with JSON Schema export and migrations; inter-annotator agreement metrics; a `lacing` CLI; a FastAPI HTTP server (REST CRUD, ETag, import/export, op-log, `/state-at` time-travel); an MCP server (10 tools); a processor registry with optional Arq integration; and opt-in OpenTelemetry. A frontend is on the roadmap (see `misc/docs/Lacing Development Roadmap.md`).

## Optional extras

```bash
pip install 'lacing[textgrid]'    # + Praat TextGrid support (praatio)
pip install 'lacing[eaf]'         # + ELAN EAF support (pympi-ling)
pip install 'lacing[jams]'        # + JAMS (MIR annotation) support
pip install 'lacing[postgres]'    # + PostgresStore (psycopg + GiST + EXCLUDE)
pip install 'lacing[server]'      # + FastAPI HTTP server
pip install 'lacing[mcp]'         # + MCP server (agents as first-class clients)
pip install 'lacing[arq]'         # + Arq background workers (Redis-backed)
pip install 'lacing[otio]'        # + OpenTimelineIO adapter
pip install 'lacing[otel]'        # + OpenTelemetry instrumentation
```

## 30-second tour

```python
from lacing.adapters import textgrid, webvtt, web_annotation  # registers each
from lacing.adapters import load, dump

# Load a Praat TextGrid → an in-memory store keyed by interval
store = load("speech.TextGrid", rate=1000)

# Query overlaps using Allen's relations
from lacing.time import RationalTime, TimeInterval

window = TimeInterval(RationalTime(500, 1000), RationalTime(1500, 1000))

for ann in store.intersects(window):
    print(ann.tier, ann.body["text"])

for ann in store.during(window):  # strictly inside the window
    ...

# Save out as WebVTT
dump(store, "speech.vtt", format="webvtt")

# Or as W3C Web Annotation JSON-LD
dump(store, "speech.jsonld", format="web_annotation")
```

## Track facades — opinionated bundles of tiers

Some tier shapes recur often enough to deserve a friendly builder. `lacing.tracks.subtitle` is the first: a `(sections, lines, words)` trio over one audio asset, with float-second times and the `Annotation` / `MediaRef` / `Provenance` plumbing hidden:

```python
from lacing import MemoryStore
from lacing.tracks.subtitle import SubtitleBuilder, SubtitleTrack

store = MemoryStore()
with SubtitleBuilder(store, asset_id="song/audio.mp3") as b:
    b.section("intro", 0.0, 12.5)
    b.section("verse_1", 12.5, 35.0)
    b.line(
        "I came down to the river",
        12.5,
        16.2,
        section="verse_1",
        line_index=0,
        words=[
            ("I", 12.5, 12.7),
            ("came", 12.7, 13.0, 0.95),  # optional confidence
            ("down", 13.0, 13.3),
        ],
    )

track = SubtitleTrack(store, asset_id="song/audio.mp3")
track.lines_in(15.0, 17.0)  # lines overlapping the window
track.words_in(12.5, 13.5)  # words overlapping the window
track.sections_covering(20.0)  # sections containing this instant
```

The facade reuses `at_tier` / `by_tier` under the hood; anything you can build with it could also be hand-built with the raw API. Body schemas (`annot://schema/song-section/v1`, `lyric-line/v1`, `word/v1`) are lacing built-in bodies, registered on import: sections and lines keep any extra fields you pass, words use the strict `word/v1`.

## What’s in the core

```default
lacing/
├── time.py          RationalTime + TimeInterval — rational, half-open, never float
├── model.py         Annotation envelope + Reference union + Provenance (PROV-O subset)
├── tier.py          Tier + 5 ELAN tier stereotypes + constraint validator
├── allen.py         13 Allen relations + intersects + relate + composition
├── digest.py        annotation_value_digest — content digest for freshness / early cutoff
├── store/
│   ├── base.py      IntervalAnnotationStore (MutableMapping facade)
│   ├── memory.py    MemoryStore over `intervaltree`
│   ├── mapping.py   MappingStore — persisted to any injected MutableMapping (dict, dol JsonFiles, an app's store)
│   ├── sqlite.py    SqliteStore — persistent backend + .annot file format
│   └── postgres.py  PostgresStore — int8range + GiST + per-tier EXCLUDE
├── adapters/
│   ├── textgrid.py        Praat .TextGrid (interval + point tiers)
│   ├── webvtt.py          .vtt subtitles/captions
│   ├── srt.py             .srt SubRip subtitles
│   ├── lrc.py             .lrc lyrics, plain and enhanced (word timing)
│   ├── podcast_transcript.py  Podcasting 2.0 podcast:transcript JSON (.transcript.json)
│   ├── podcast_chapters.py    Podcasting 2.0 podcast:chapters JSON (.chapters.json)
│   ├── ass.py             .ass/.ssa subtitles: styles, override tags, \k karaoke
│   ├── web_annotation.py  W3C Web Annotation Data Model (JSON-LD)
│   ├── annot.py           .annot SQLite portable file format (lossless)
│   ├── eaf.py             ELAN EAF (4 stereotypes verbatim)
│   └── jams.py            JAMS (Music Information Retrieval) — namespaces → tiers
├── cli.py           `lacing` CLI: convert, query, validate, list-formats
├── quality.py       Cohen's κ, Krippendorff's α, interval IoU, boundary IoU
├── schema.py        Body schema registry + JSON Schema export + migrations
├── bodies/          Built-in body schemas (word, named-entity, ...)
└── server/          FastAPI HTTP server (Phase 2)
    ├── app.py           create_app(); ready-to-run `app` for uvicorn
    ├── deps.py          dependency-injection (store factory)
    ├── etag.py          ETag computation + If-Match parsing
    └── routers/         REST endpoints: annotations, tiers, adapters, meta
```

## Design rules in one breath

1. **Time is rational** — `RationalTime(value: int, rate: int)`. Wire format `{v, r}`. Never floats.
2. **Standoff** — annotations reference media by `(asset_id, interval)`; source is immutable.
3. **One envelope, typed body** — `Annotation.body: dict` validated by `body_schema_uri` (semver).
4. **Allen’s algebra is the public predicate API** — never write ad-hoc overlap checks.
5. **ELAN tier stereotypes verbatim** — `NONE`, `TIME_SUBDIVISION`, `INCLUDED_IN`, `SYMBOLIC_SUBDIVISION`, `SYMBOLIC_ASSOCIATION`.
6. **PROV-O provenance inline on every annotation** — `was_generated_by`, `was_attributed_to`, `was_derived_from`, `generated_at_time`. `generated_at_time` is wall-clock (`RationalTime.now()`); tick 0 is `UNKNOWN_GENERATED_AT`, never the epoch — consumers read it as unverifiable, not oldest.
7. **MIT/BSD/Apache licenses only.**

The full reasoning lives in [`misc/docs/`](misc/docs/) — four design docs covering annotation systems generally, backend architecture, frontend UI, and an OSS deep-dive of what to build on. The synthesized plan is in [`misc/docs/Lacing Development Roadmap.md`](misc/docs/Lacing%20Development%20Roadmap.md).

## Concrete recipes

### Build annotations programmatically

```python
from uuid import uuid4
from lacing import (
    Annotation,
    MediaRef,
    MemoryStore,
    Provenance,
    RationalTime,
    TimeInterval,
    Tier,
)

store = MemoryStore()
store.add_tier(Tier("words"))

store.add(
    Annotation(
        id=uuid4(),
        tier="words",
        reference=MediaRef(
            asset_id="blake3:abc123",
            interval=TimeInterval.from_seconds("0.0", "0.5", rate=1000),
        ),
        body={"text": "hello"},
        body_schema_uri="annot://schema/word/v1",
        provenance=Provenance(
            was_generated_by="user:thor",
            was_attributed_to="thor",
            generated_at_time=RationalTime.now(),
        ),
    )
)
```

### Query with Allen’s relations

```python
from lacing.allen import AllenRelation
from lacing.time import RationalTime, TimeInterval

w = TimeInterval(RationalTime(0, 1000), RationalTime(500, 1000))

list(store.intersects(w))  # any overlap
list(store.during(w))  # strictly inside w
list(store.contains(w))  # strictly contains w
list(store.relate(w, [AllenRelation.MEETS]))  # ends at w.start
```

### Persist annotations

```python
from lacing.store import SqliteStore

# Open or create a .annot file (SQLite under the hood)
store = SqliteStore("project.annot")
store.add_tier(...)
store.add(...)  # writes go straight to disk
store.set_meta("project", "demo")

# Same MutableMapping + Allen-relation interface as MemoryStore
for ann in store.intersects(window):
    ...
store.close()
```

The `.annot` file is the recommended portable handoff format — single-file SQLite, Git-trackable, lossless round-trip with `MemoryStore`.

Already keep your data in a mapping (a `dict`, a `dol` `JsonFiles`, an app’s store)? Hand it over and there is no second persistence path:

```python
from lacing.store import MappingStore

store = MappingStore(
    my_mapping
)  # one key per annotation id -> its JSON; tiers under one reserved key
store.add(...)  # writes through to my_mapping
store = MappingStore(my_mapping)  # reopening sees the same annotations and tiers
```

Single writer, no cross-process locking (unlike `SqliteStore`). Pass `codec=JSON_BYTES_CODEC` for a mapping that stores bytes.

For multi-user / production scale, the same facade is available over PostgreSQL:

```python
from lacing.store import PostgresStore
from lacing.tier import Tier

store = PostgresStore("postgresql://localhost/myproject", rate=1000)

# Per-tier non-overlap is enforced declaratively by the database — try to
# add an overlapping annotation in this tier and Postgres rejects the insert.
store.add_tier(Tier("speakers"), enforce_no_overlap=True)
```

The Postgres backend uses `int8range` + GiST (sub-millisecond overlap queries at million-row scale) and exposes the same Allen-relation methods. Times are normalized to a project-wide rate stored in `meta`.

### CLI

After `pip install -e .` the `lacing` command is on your PATH:

```bash
lacing list-formats                                          # show registered adapters
lacing convert speech.TextGrid speech.annot                  # convert between formats
lacing query speech.annot --start 1.0 --end 5.0 --rate 1000  # JSON-lines
lacing validate speech.annot                                 # parse + summary
```

### Body schemas, validation, migrations

Every annotation has a `body: dict` validated against the schema named by its `body_schema_uri` (e.g., `annot://schema/named-entity/v2`). Register your own with a Pydantic v2 model:

```python
from pydantic import BaseModel, Field
from lacing.schema import register_body_schema, register_migration, validate, migrate


class WordBodyV1(BaseModel):
    model_config = {"frozen": True, "extra": "forbid"}
    text: str = Field(...)
    speaker: str | None = None


register_body_schema("annot://schema/word/v1", WordBodyV1)

# Validate at runtime:
validate({"text": "hello"}, "annot://schema/word/v1")


# Register a forward migration v1 -> v2:
@register_migration(schema_name="word", from_version=1, to_version=2)
def _v1_to_v2(body: dict) -> dict:
    return {**body, "lemma": None}


# Migrate stored data:
migrated = migrate(
    {"text": "ran"}, from_uri="annot://schema/word/v1", to_uri="annot://schema/word/v2"
)
```

Export every registered schema to JSON Schema (the upstream for downstream Zod codegen):

```python
from lacing.schema import export_json_schemas

export_json_schemas("./schema/")  # writes <name>/v<N>.json + index.json
```

Built-in body schemas live under `lacing/bodies/` (`word`, `named-entity`, `reference-lock`, and `subject-placement`: who is in a shot and where, beside the single-subject lock). They register themselves on import.

### Run the HTTP server

```bash
pip install 'lacing[server]'
uvicorn lacing.server:app --reload
```

By default the server starts with an in-memory `SqliteStore`. Wire your own backend (e.g., a `PostgresStore` or an `.annot` file) via FastAPI’s dependency-override:

```python
from lacing.server import create_app
from lacing.server.deps import get_store
from lacing.store import SqliteStore

store = SqliteStore("project.annot", check_same_thread=False)
app = create_app()
app.dependency_overrides[get_store] = lambda: store
```

The REST surface (Phase 2.0):

```default
GET    /health
GET    /tiers                              list
POST   /tiers                              create or update
GET    /tiers/{name}                       get one
POST   /annotations                        create (returns ETag)
GET    /annotations                        list with optional ?tier&start&end&relation&rate (relation: intersects or one of Allen's 13, e.g. met_by)
GET    /annotations/{id}                   get one (returns ETag)
PATCH  /annotations/{id}                   partial update; If-Match required
PATCH  /annotations                        [{id, patch, if_match}], all or none
GET    /trash                              deleted annotations, newest first
POST   /trash/{id}/restore                 put one back
DELETE /trash/{id}                         drop it from the trash (the op-log keeps it)
DELETE /annotations/{id}
POST   /import?format=webvtt               upload a file in any registered format
GET    /export?format=eaf                  dump store as a file
GET    /formats                            list registered adapters
GET    /schemas                            list registered body_schema_uris
GET    /schemas/{uri}                      JSON Schema for a URI
GET    /meta, PUT /meta/{key}              key/value metadata (schema_version, created_at and rate are read-only)
GET    /oplog                              list mutations (filterable by clock)
GET    /oplog/latest-clock                 current Lamport clock value
GET    /state-at?clock=N                   replay log to clock N → snapshot
```

Every mutation gets a Lamport clock returned in the `X-Lacing-Clock` response header. The op-log + `/state-at` endpoint give you full time-travel debug — pick any past clock value and reconstruct exactly what the system saw.

Every write (each mutating route, each MCP tool, the built-in processors) holds the store’s write lock, `lacing.store.locking.writing(store)`, from its read and `If-Match` check to its op-log append, so an edit is never overtaken. The lock reaches every process sharing the data: other processes on the host for a `.annot` file (a `<file>.<hex>.lock` sidecar appears beside it), every client for Postgres (an advisory lock, which needs a direct connection or a session-mode pooler, not a transaction-mode one). A program or processor of your own that writes the same store holds it too: `with writing(store): ...`. The wait blocks the calling thread, an event loop’s included.

A deleted annotation goes to the trash bin, which forgets an entry after 30 days (at the next deletion once its scan is due, at most hourly) and keeps at most 1000 (`lacing.server.trash_bin.BoundedTrash`, both keyword arguments). The default bin is in memory, so it empties on restart. For one that survives a restart, opt in to `persistent_trash(store)`, a folder of JSON files beside the store’s file: `app.dependency_overrides[get_trash] = lambda: persistent_trash(store)`, and pass the same bin to `build_mcp_server(..., trash=...)`. One process per folder.

### MCP server — agents as first-class clients

```python
from lacing.oplog import InMemoryOpLog
from lacing.server.mcp import build_mcp_server
from lacing.store import SqliteStore

store = SqliteStore("project.annot", check_same_thread=False)
oplog = InMemoryOpLog()
server = build_mcp_server(store, oplog)
server.run()  # stdio transport by default
```

Tools registered (all take seconds — no need to construct rational-time wire dicts): `add_annotation`, `query_annotations`, `get_annotation`, `delete_annotation`, `accept_ai_suggestion`, `add_tier`, `list_tiers`, `list_formats`, `latest_clock`, `state_at`. The MCP server shares the same `store` + `oplog` as the FastAPI app, so a human edit via REST and an agent edit via MCP land in the same op-log with the same Lamport clock.

`accept_ai_suggestion` returns **two** records — `{"annotation": …, "review": …}` — because a review is two facts, not one. The reviewed annotation keeps its `id` *and its provenance*: it was still generated by the agent, so `was_generated_by` / `was_attributed_to` are left alone and only `confidence` moves to 1.0 / 0.0. The human’s decision becomes its own standoff `approval` review annotation on the `review` tier, pointing at what it judged (`AnnotationRef`, **no interval**), attributed to the reviewer and stamped with the review time. Rewriting the agent’s provenance in place — which is what this used to do — erased the one record proving the annotation was ever AI-generated (lacing#18).

The review carries no interval on purpose: a verdict about a whole annotation has no position of its own on the media timeline, so it stays out of untiered interval queries and out of every timeline export. Giving it the reviewed annotation’s interval would put a blank cue at that annotation’s exact timestamps in WebVTT, an empty interval in a TextGrid tier, and an asset-less item in a Web Annotation collection — one per accept.

### Freshness — “did the answer actually change?”

lacing has **three** digests answering three different questions. Picking the wrong one is a silent correctness bug, so they are named apart:

| Digest                               | Over                      | Question                                                           |
|--------------------------------------|---------------------------|--------------------------------------------------------------------|
| `hash_bytes` / `hash_file`           | an artifact’s **bytes**   | *are these two files the same file?* (`Artifact.asset_id`)         |
| `lacing.server.etag.annotation_etag` | the **whole** annotation  | *has this record been touched since I read it?* (`If-Match` / 412) |
| `annotation_value_digest`            | an annotation’s **value** | *did the answer actually change?* (freshness / early cutoff)       |

A regeneration mints a fresh `id` and a fresh `provenance.generated_at_time`, so `annotation_etag` changes even when the content is byte-identical. The value digest excludes both — which is what lets a downstream freshness check key on *upstream output values* rather than *upstream keys*, and stop propagating invalidation when nothing actually changed.

```python
from lacing import annotation_value_digest, annotation_body_digest

# Same content, regenerated: same value digest, different id + timestamp.
assert annotation_value_digest(original) == annotation_value_digest(regenerated)

# Included in the value: body, body_schema_uri, tier, reference, confidence.
# Excluded: id, provenance.

# The narrow sibling — {body, body_schema_uri} only. It drops the ENTIRE
# reference (which asset, not just when) plus tier and confidence, so the same
# body over two DIFFERENT assets digests alike. Use it only when the consumer
# depends on nothing but what the annotation says.
assert annotation_body_digest(over_interview) == annotation_body_digest(over_broadcast)
```

A `body` must contain only JSON types. A non-`str` mapping key raises `NonStringBodyKeyError` rather than digesting: JSON object keys are strings, so `{1: "a", "1": "b"}` would collapse to `{"1": "b"}` and silently lose an entry — two different annotations digesting alike. Within that contract the digest never returns a wrong cache *hit*; it can return a spurious miss, which only costs a recompute.

`lacing/digest.py` justifies each inclusion/exclusion in its docstring; read it before changing the boundary, because changing it invalidates every consumer’s cache at once.

### Inter-annotator agreement

```python
from lacing.quality import cohen_kappa, krippendorff_alpha, boundary_iou

# Two annotators on a categorical task
kappa = cohen_kappa(["A", "B", "A", "B"], ["A", "A", "A", "B"])

# Three annotators with missing data
alpha = krippendorff_alpha(
    [
        ["A", "B", None, "C"],
        ["A", "B", "B", "C"],
        ["A", "A", "B", "C"],
    ]
)

# One implementation of alpha for the whole fleet: a package that keeps its own front
# door (another default level, numpy input) writes an adapter over `krippendorff_alpha`
# and runs the shared contract in its own tests:
#   from lacing.testing.alpha_contract import check_alpha_adapter
#   check_alpha_adapter(lambda rows, level: my_alpha(rows, level=level))

# Compare two segmentations
score = boundary_iou(
    [a.interval for a in store_a.by_tier("speakers")],
    [a.interval for a in store_b.by_tier("speakers")],
)
```

## License

Apache-2.0 — see [LICENSE](LICENSE).


# api.html.md

# API reference

| [`lacing`](_autosummary/lacing.html.md#module-lacing)   | lacing — interval annotation system.   |
|-------------------------------------------------------------------------|----------------------------------------|


# _autosummary/lacing.html.md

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

| [`generated_by_model`](_autosummary/lacing.html.md#lacing.generated_by_model)(was_generated_by, \*[, ...])    | Whether `was_generated_by` names a model or service, or `None` when it cannot be told.                                                                                                                                                                                                                                                                                                                                                  |
|-----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`generator_id_findings`](_autosummary/lacing.html.md#lacing.generator_id_findings)(value, \*[, prefixes, ...])  | What `value` does differently from the documented convention; empty if nothing.                                                                                                                                                                                                                                                                                                                                                         |
| [`owes_ai_disclosure`](_autosummary/lacing.html.md#lacing.owes_ai_disclosure)(was_generated_by, \*[, ...])    | Whether an artifact with this provenance must be disclosed as AI-made.                                                                                                                                                                                                                                                                                                                                                                  |
| [`check_id_slug`](_autosummary/lacing.html.md#lacing.check_id_slug)(value, \*[, label, max_length, ...]) | Return `value` if it is an id slug, else raise [`IdSlugError`](_autosummary/lacing.html.md#lacing.IdSlugError).                                                                                                                                                                                                                                                                                                                            |
| [`distinct_id_slug`](_autosummary/lacing.html.md#lacing.distinct_id_slug)(value, \*[, max_length, ...])     | `value` itself when it is already an id slug, else its slug plus a short digest of `value`.                                                                                                                                                                                                                                                                                                                                             |
| [`is_id_slug`](_autosummary/lacing.html.md#lacing.is_id_slug)(value, \*[, max_length])                | Whether `value` is a string that satisfies the id-slug rule.                                                                                                                                                                                                                                                                                                                                                                            |
| [`slugify_id`](_autosummary/lacing.html.md#lacing.slugify_id)(value, \*[, max_length, fallback])      | A best-effort id slug for `value`: the *suggestion* in a refusal.                                                                                                                                                                                                                                                                                                                                                                       |
| [`parse_generator_id`](_autosummary/lacing.html.md#lacing.parse_generator_id)(value)                          | Parse `value`, or return `None` when it is not of the generator-id shape.                                                                                                                                                                                                                                                                                                                                                               |
| [`warn_if_malformed`](_autosummary/lacing.html.md#lacing.warn_if_malformed)(value)                           | Emit a [`GeneratorIdWarning`](_autosummary/lacing.html.md#lacing.GeneratorIdWarning), pointed at the caller outside lacing, when `value` is not of the generator-id shape; return `value`.                                                                                                                                                                                                                                                        |
| [`restriction_breach`](_autosummary/lacing.html.md#lacing.restriction_breach)(restriction[, use, checks])     | Why `use` breaks `restriction`, or `None` (an unstated use by default).                                                                                                                                                                                                                                                                                                                                                                 |
| [`normalize_territory`](_autosummary/lacing.html.md#lacing.normalize_territory)(territory)                     | `territory` as an ISO 3166-1 alpha-2 code (or `WORLDWIDE`), `None` when unstated.                                                                                                                                                                                                                                                                                                                                                       |
| [`territory_excluded`](_autosummary/lacing.html.md#lacing.territory_excluded)(excluded, territory, \*[, ...]) | Whether a use in `territory` falls in `excluded` (a region covers its members).                                                                                                                                                                                                                                                                                                                                                         |
| [`unplaceable_codes`](_autosummary/lacing.html.md#lacing.unplaceable_codes)(codes, \*[, regions])            | The recorded `codes` no use can be placed against, as recorded: one that is not an ISO code, an alias of one, or a region, and `WORLDWIDE` (everywhere).                                                                                                                                                                                                                                                                                |
| [`keep_rights`](_autosummary/lacing.html.md#lacing.keep_rights)(record, previous, \*[, content_hash])  | `record`, carrying forward the `rights` of the record it replaces when it states none for the same bytes (lacing#60; the choice is in lacing#94).                                                                                                                                                                                                                                                                                       |
| [`resolve_in_mall`](_autosummary/lacing.html.md#lacing.resolve_in_mall)(ref, mall, \*, default_store)      | What `ref` names in `mall` (store names -> [`ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore)).                                                                                                                                                                                                                                                                                                                             |
| [`content_hash_of`](_autosummary/lacing.html.md#lacing.content_hash_of)(record)                            | The content hash naming `record`'s bytes in the blob store, if it has one.                                                                                                                                                                                                                                                                                                                                                              |
| [`hash_bytes`](_autosummary/lacing.html.md#lacing.hash_bytes)(data)                                   | Return the canonical `asset_id` (SHA-256 hex) for `data`.                                                                                                                                                                                                                                                                                                                                                                               |
| [`hash_file`](_autosummary/lacing.html.md#lacing.hash_file)(path, \*[, chunk_size])                  | Return the canonical `asset_id` (SHA-256 hex) for the file at `path`.                                                                                                                                                                                                                                                                                                                                                                   |
| [`annotation_value_digest`](_autosummary/lacing.html.md#lacing.annotation_value_digest)(annotation, \*[, ...])     | Return the SHA-256 hex digest of `annotation`'s value.                                                                                                                                                                                                                                                                                                                                                                                  |
| [`annotation_body_digest`](_autosummary/lacing.html.md#lacing.annotation_body_digest)(annotation)                 | Return the SHA-256 hex digest of `{body, body_schema_uri}` only.                                                                                                                                                                                                                                                                                                                                                                        |
| [`value_digest_matches`](_autosummary/lacing.html.md#lacing.value_digest_matches)(annotation, recorded, \*)     | Whether `recorded`, a value digest a trace stored under `scheme`, still describes `annotation`'s value.                                                                                                                                                                                                                                                                                                                                 |
| [`accepted_value_digests`](_autosummary/lacing.html.md#lacing.accepted_value_digests)(annotation, \*[, ...])      | Every digest [`value_digest_matches()`](_autosummary/lacing.html.md#lacing.value_digest_matches) accepts for `annotation`.                                                                                                                                                                                                                                                                                                                          |
| [`registered_prefills`](_autosummary/lacing.html.md#lacing.registered_prefills)(uri)                           | The [`lacing.Derived`](_autosummary/lacing.html.md#lacing.Derived) paths of the body schema registered at `uri`, each mapped to its pre-fill value ([`lacing.derived_prefills()`](_autosummary/lacing.html.md#lacing.derived_prefills)): the default `resolve_derived` of [`annotation_value_digest()`](_autosummary/lacing.html.md#lacing.annotation_value_digest) and [`value_digest_matches()`](_autosummary/lacing.html.md#lacing.value_digest_matches) (lacing#109). |
| [`register_store_migration`](_autosummary/lacing.html.md#lacing.register_store_migration)(\*, store_kind, ...)      | Register a forward store migration from `from_version` to `to_version`.                                                                                                                                                                                                                                                                                                                                                                 |
| [`migrate_annot_file`](_autosummary/lacing.html.md#lacing.migrate_annot_file)(path, \*[, to_version])         | Migrate a `.annot` file in place, returning `(from, to)` versions.                                                                                                                                                                                                                                                                                                                                                                      |
| [`replay_oplog`](_autosummary/lacing.html.md#lacing.replay_oplog)(log, \*[, until_clock, ...])          | Rebuild a store by replaying `log` up to (and including) `until_clock`.                                                                                                                                                                                                                                                                                                                                                                 |
| [`register_processor`](_autosummary/lacing.html.md#lacing.register_processor)([func, name])                   | Register a processor under `name` (defaults to the function name).                                                                                                                                                                                                                                                                                                                                                                      |
| [`registered_processors`](_autosummary/lacing.html.md#lacing.registered_processors)()                            | Names of every registered processor, sorted.                                                                                                                                                                                                                                                                                                                                                                                            |
| [`run_processor_async`](_autosummary/lacing.html.md#lacing.run_processor_async)(name, \*, store, oplog, ...)   | Run a processor in the current event loop.                                                                                                                                                                                                                                                                                                                                                                                              |
| [`run_processor_sync`](_autosummary/lacing.html.md#lacing.run_processor_sync)(name, \*, store, oplog, ...)    | Run a processor synchronously and return its result.                                                                                                                                                                                                                                                                                                                                                                                    |
| [`get_tracer`](_autosummary/lacing.html.md#lacing.get_tracer)([name, version])                        | Return a tracer or a no-op fallback.                                                                                                                                                                                                                                                                                                                                                                                                    |
| [`maybe_span`](_autosummary/lacing.html.md#lacing.maybe_span)(tracer, name, \*\*attributes)           | Open a span on `tracer`, attaching `attributes` if supported.                                                                                                                                                                                                                                                                                                                                                                           |
| [`traced`](_autosummary/lacing.html.md#lacing.traced)(tracer[, span_name, record_args])           | Decorator: wrap a function in a span on `tracer`.                                                                                                                                                                                                                                                                                                                                                                                       |
| [`instrument_otel`](_autosummary/lacing.html.md#lacing.instrument_otel)(app, \*[, tracer_name])            | Add OpenTelemetry instrumentation to a FastAPI app.                                                                                                                                                                                                                                                                                                                                                                                     |
| [`is_otel_active`](_autosummary/lacing.html.md#lacing.is_otel_active)()                                   | Quick check: is OTel installed AND a TracerProvider configured?                                                                                                                                                                                                                                                                                                                                                                         |
| [`cohen_kappa`](_autosummary/lacing.html.md#lacing.cohen_kappa)(a, b)                                  | Cohen's kappa for two annotators on a categorical label.                                                                                                                                                                                                                                                                                                                                                                                |
| [`krippendorff_alpha`](_autosummary/lacing.html.md#lacing.krippendorff_alpha)(annotations, \*[, distance])    | Krippendorff's α across any number of annotators.                                                                                                                                                                                                                                                                                                                                                                                       |
| [`interval_iou`](_autosummary/lacing.html.md#lacing.interval_iou)(a, b)                                 | Intersection-over-Union for two time intervals.                                                                                                                                                                                                                                                                                                                                                                                         |
| [`boundary_iou`](_autosummary/lacing.html.md#lacing.boundary_iou)(a, b)                                 | Mean IoU between two sets of intervals via greedy best-match.                                                                                                                                                                                                                                                                                                                                                                           |
| [`register_body_schema`](_autosummary/lacing.html.md#lacing.register_body_schema)(uri, model, \*[, force, ...]) | Register `model` as the validator for `uri`.                                                                                                                                                                                                                                                                                                                                                                                            |
| [`on_register`](_autosummary/lacing.html.md#lacing.on_register)(listener, \*[, replay])                | Call `listener(uri, model)` whenever a body schema is registered.                                                                                                                                                                                                                                                                                                                                                                       |
| [`body_locations`](_autosummary/lacing.html.md#lacing.body_locations)(uri)                                | The location-marked fields of the body schema for `uri` (see [`lacing.locations`](_autosummary/lacing.locations.html.md#module-lacing.locations)): `{field spelling: "url" | "path"}`.                                                                                                                                                                                                                                            |
| [`derived_paths`](_autosummary/lacing.html.md#lacing.derived_paths)(model)                               | The paths, from the root of a `model` body, of its [`Derived`](_autosummary/lacing.html.md#lacing.Derived) fields.                                                                                                                                                                                                                                                                                                                     |
| [`derived_prefills`](_autosummary/lacing.html.md#lacing.derived_prefills)(model)                            | Every path of [`derived_paths()`](_autosummary/lacing.html.md#lacing.derived_paths), mapped to the value its field holds before it is filled: its declared JSON default, or `None` when there is none (see `derived_defaults()` for which paths have one).                                                                                                                                                                                   |
| [`location_fields`](_autosummary/lacing.html.md#lacing.location_fields)(model)                             | `{field spelling: kind}` for the [`Location`](_autosummary/lacing.html.md#lacing.Location)-marked fields of `model` and of the models nested in it.                                                                                                                                                                                                                                                                                     |
| [`register_migration`](_autosummary/lacing.html.md#lacing.register_migration)(\*, schema_name, ...[, force])  | Register a forward migration from `v<from_version>` to `v<to_version>`.                                                                                                                                                                                                                                                                                                                                                                 |
| [`default_version`](_autosummary/lacing.html.md#lacing.default_version)(schema_name)                       | The major version `schema_name` resolves to, or None if none is registered.                                                                                                                                                                                                                                                                                                                                                             |
| [`migrate_to_default`](_autosummary/lacing.html.md#lacing.migrate_to_default)(body, \*, from_uri)             | Migrate `body` to the [`default_version()`](_autosummary/lacing.html.md#lacing.default_version) of its schema.                                                                                                                                                                                                                                                                                                                                 |
| [`json_schema`](_autosummary/lacing.html.md#lacing.json_schema)(uri)                                   | Return the JSON Schema for the body model registered at `uri`.                                                                                                                                                                                                                                                                                                                                                                          |
| [`export_json_schemas`](_autosummary/lacing.html.md#lacing.export_json_schemas)(target_dir, \*[, ...])         | Write every registered schema as JSON files under `target_dir`.                                                                                                                                                                                                                                                                                                                                                                         |
| [`render_artifact_exhibit`](_autosummary/lacing.html.md#lacing.render_artifact_exhibit)(annotations, \*, out_dir)  | Render an annotation graph as a human-readable artifact exhibit.                                                                                                                                                                                                                                                                                                                                                                        |
| [`migrate`](_autosummary/lacing.html.md#lacing.migrate)(body, \*, from_uri, to_uri)                | Migrate `body` from `from_uri` to `to_uri` via registered steps.                                                                                                                                                                                                                                                                                                                                                                        |
| [`validate_body`](_autosummary/lacing.html.md#lacing.validate_body)(body, uri)                           | Validate `body` against the schema registered for `uri`.                                                                                                                                                                                                                                                                                                                                                                                |

### Classes

| [`RationalTime`](_autosummary/lacing.html.md#lacing.RationalTime)(value[, rate])                       | A point in time as `value / rate` seconds.                                                                                                                                                                         |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`TimeInterval`](_autosummary/lacing.html.md#lacing.TimeInterval)(start, end)                          | A half-open interval `[start, end)`.                                                                                                                                                                               |
| [`Tier`](_autosummary/lacing.html.md#lacing.Tier)(name, \*[, stereotype, parent, metadata])    | A named annotation layer with optional parent and stereotype.                                                                                                                                                      |
| [`TierStereotype`](_autosummary/lacing.html.md#lacing.TierStereotype)(\*values)                          | Constraints on how a child tier relates to its parent tier.                                                                                                                                                        |
| [`Annotation`](_autosummary/lacing.html.md#lacing.Annotation)(\*, id, tier, reference, body, ...)    | The single annotation envelope.                                                                                                                                                                                    |
| [`MediaRef`](_autosummary/lacing.html.md#lacing.MediaRef)(\*[, kind])                              | Reference to a region of a content-addressed media asset.                                                                                                                                                          |
| [`NodeRef`](_autosummary/lacing.html.md#lacing.NodeRef)(\*[, kind])                               | Reference to a node in a structured scene/document graph.                                                                                                                                                          |
| [`AnnotationRef`](_autosummary/lacing.html.md#lacing.AnnotationRef)(\*[, kind, interval])               | Reference to another annotation (for discussion threads, review, derivations).                                                                                                                                     |
| [`Provenance`](_autosummary/lacing.html.md#lacing.Provenance)(\*, was_generated_by, ...[, ...])      | W3C PROV-O subset, embedded inline on every annotation.                                                                                                                                                            |
| [`GeneratorId`](_autosummary/lacing.html.md#lacing.GeneratorId)(prefix, name[, version])              | A parsed `was_generated_by`: `<prefix>:<name>[@<version>]`.                                                                                                                                                        |
| [`Artifact`](_autosummary/lacing.html.md#lacing.Artifact)(\*, asset_id, kind[, path, url, ...])    | A content-addressed generated file with provenance.                                                                                                                                                                |
| [`Rights`](_autosummary/lacing.html.md#lacing.Rights)(\*, provider[, id, title, license, ...])   | Who owns the bytes of an *acquired* artifact, and on what terms.                                                                                                                                                   |
| [`Restriction`](_autosummary/lacing.html.md#lacing.Restriction)(\*, kind[, terms])                    | One usage restriction that a licence code does not imply (lacing#106).                                                                                                                                             |
| [`Use`](_autosummary/lacing.html.md#lacing.Use)(\*[, revenue_usd, territory, standalone])     | One use of an asset, as the restrictions on it ask about it.                                                                                                                                                       |
| [`ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore)(catalog[, blobs, on_write, ...])    | Facade over an artifact `catalog` and an optional `blobs` store.                                                                                                                                                   |
| [`ResolvedArtifact`](_autosummary/lacing.html.md#lacing.ResolvedArtifact)(key, record, content_hash, data) | What [`ArtifactStore.resolve()`](_autosummary/lacing.html.md#lacing.ArtifactStore.resolve) found.                                                                                                                               |
| [`ArtifactRef`](_autosummary/lacing.html.md#lacing.ArtifactRef)(key[, store, pin])                    | A reference to an artifact: its `key`, the `store` that files it when known, and the content `pin` when it names one: the store's content hash, 64 hex digits of SHA-256 (an `Artifact.asset_id`), kept lowercase. |
| [`AllenRelation`](_autosummary/lacing.html.md#lacing.AllenRelation)(\*values)                           | The thirteen Allen relations.                                                                                                                                                                                      |
| [`IntervalAnnotationStore`](_autosummary/lacing.html.md#lacing.IntervalAnnotationStore)(\*args, \*\*kwargs)       | Protocol for any interval-keyed annotation store.                                                                                                                                                                  |
| [`MemoryStore`](_autosummary/lacing.html.md#lacing.MemoryStore)()                                     | `IntervalAnnotationStore` implementation over `intervaltree`.                                                                                                                                                      |
| [`MappingStore`](_autosummary/lacing.html.md#lacing.MappingStore)(mapping, \*[, codec, tiers_key])     | An `IntervalAnnotationStore` persisted to an injected `MutableMapping`.                                                                                                                                            |
| [`SqliteStore`](_autosummary/lacing.html.md#lacing.SqliteStore)(path, \*[, check_same_thread, ...])   | SQLite-backed `IntervalAnnotationStore`.                                                                                                                                                                           |
| [`OpLog`](_autosummary/lacing.html.md#lacing.OpLog)(\*args, \*\*kwargs)                         | Append-only log of mutations.                                                                                                                                                                                      |
| [`OpLogEntry`](_autosummary/lacing.html.md#lacing.OpLogEntry)(clock, operation, target_id, payload)  | One row of the op-log.                                                                                                                                                                                             |
| [`InMemoryOpLog`](_autosummary/lacing.html.md#lacing.InMemoryOpLog)()                                   | Simple list-backed op-log.                                                                                                                                                                                         |
| [`SqliteOpLog`](_autosummary/lacing.html.md#lacing.SqliteOpLog)(path, \*[, check_same_thread])        | Op-log backed by a SQLite table.                                                                                                                                                                                   |
| [`Location`](_autosummary/lacing.html.md#lacing.Location)(kind)                                    | Field marker: this body field holds a location of `kind`.                                                                                                                                                          |
| [`Derived`](_autosummary/lacing.html.md#lacing.Derived)(source)                                   | Field marker: this body field is derivable from the sibling field `source`.                                                                                                                                        |

### Exceptions

| [`LossyTimeConversionError`](_autosummary/lacing.html.md#lacing.LossyTimeConversionError)                    | Raised when a rate or seconds conversion would lose precision.                                                                            |
|----------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------|
| [`GeneratorIdWarning`](_autosummary/lacing.html.md#lacing.GeneratorIdWarning)                          | A `was_generated_by` that is not of the `<prefix>:<name>[@<version>]` shape.                                                              |
| [`IdSlugError`](_autosummary/lacing.html.md#lacing.IdSlugError)(message, \*, value, label, ...) | An id refused by [`check_id_slug()`](_autosummary/lacing.html.md#lacing.check_id_slug).                                                        |
| [`NonStringBodyKeyError`](_autosummary/lacing.html.md#lacing.NonStringBodyKeyError)                       | An annotation `body` contains a mapping key that is not a `str`.                                                                          |
| [`SchemaMismatchError`](_autosummary/lacing.html.md#lacing.SchemaMismatchError)                         | Raised when opening a `.annot` file with an incompatible schema.                                                                          |
| [`StoreMigrationError`](_autosummary/lacing.html.md#lacing.StoreMigrationError)                         | Raised when a store migration step is missing or fails.                                                                                   |
| [`ProcessorError`](_autosummary/lacing.html.md#lacing.ProcessorError)                              | Raised when a registered processor's invocation fails.                                                                                    |
| [`RegistryConflictError`](_autosummary/lacing.html.md#lacing.RegistryConflictError)                       | A registration would replace a *different* object already registered under its key.                                                       |
| [`RegistryConflictWarning`](_autosummary/lacing.html.md#lacing.RegistryConflictWarning)                     | No longer emitted: a conflicting registration raises [`RegistryConflictError`](_autosummary/lacing.html.md#lacing.RegistryConflictError) (lacing#121). |
| [`BodySchemaError`](_autosummary/lacing.html.md#lacing.BodySchemaError)                             | Raised when a body fails validation against its registered schema.                                                                        |
| [`EmptySchemaRegistryError`](_autosummary/lacing.html.md#lacing.EmptySchemaRegistryError)                    | Raised when an export would write an empty registry over real artifacts.                                                                  |
| [`UnknownBodySchemaError`](_autosummary/lacing.html.md#lacing.UnknownBodySchemaError)                      | Raised when an annotation's body_schema_uri has no registered model.                                                                      |
| [`MigrationError`](_autosummary/lacing.html.md#lacing.MigrationError)                              | Raised when a migration step is missing or fails.                                                                                         |

### *class* lacing.AllenRelation(\*values)

Bases: [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Enum`](https://docs.python.org/3/library/enum.html#enum.Enum)

The thirteen Allen relations.

Symbols match Allen (1983); inverse pairs end in `i`.

#### inverse()

The inverse relation.

* **Return type:**
  [`AllenRelation`](_autosummary/lacing.allen.html.md#lacing.allen.AllenRelation)

### *class* lacing.Annotation(`*`, id, tier, reference, body, body_schema_uri, provenance, confidence=None)

Bases: `SchemaModel`

The single annotation envelope. `body` is typed by `body_schema_uri`.

#### *property* interval *: [TimeInterval](_autosummary/lacing.time.html.md#lacing.time.TimeInterval) | [None](https://docs.python.org/3/builtins/constants.html#None)*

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

`provenance` reuses [`lacing.Provenance`](_autosummary/lacing.html.md#lacing.Provenance) so the lineage chain
(`was_derived_from`, `was_generated_by`) is the same for artifacts
and annotations. An annotation referencing an artifact does so via
`MediaRef(asset_id=artifact.asset_id, …)`.

#### *classmethod* from_bytes(data, `*`, kind, was_generated_by, was_attributed_to, path=None, url=None, was_derived_from=(), activity='create', generated_at_time=None, duration_s=None, mime=None, cost_usd=None, producer_call_id=None, rights=None)

Create an Artifact from in-memory bytes.

* **Return type:**
  [`Artifact`](_autosummary/lacing.artifact.html.md#lacing.artifact.Artifact)

#### *classmethod* from_path(path, `*`, kind, was_generated_by, was_attributed_to, was_derived_from=(), activity='create', generated_at_time=None, duration_s=None, mime=None, cost_usd=None, producer_call_id=None, rights=None)

Create an Artifact from a local file. Hashes the file’s bytes.

* **Return type:**
  [`Artifact`](_autosummary/lacing.artifact.html.md#lacing.artifact.Artifact)

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

#### to_media_ref(interval)

Return a [`lacing.MediaRef`](_autosummary/lacing.html.md#lacing.MediaRef) pointing at this artifact.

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
  [`ArtifactRef`](_autosummary/lacing.artifact_ref.html.md#lacing.artifact_ref.ArtifactRef)

#### *classmethod* parse(text, `*`, require_prefix=True)

The reference `text` spells, with the whole name as `key`
(`store` is `None`; see [`locate()`](_autosummary/lacing.html.md#lacing.ArtifactRef.locate)).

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
  [`ArtifactRef`](_autosummary/lacing.artifact_ref.html.md#lacing.artifact_ref.ArtifactRef)

### *class* lacing.ArtifactStore(catalog, blobs=None, \*, on_write=<function keep_rights>, content_hash_of=<function content_hash_of>)

Bases: [`MutableMapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.MutableMapping)

Facade over an artifact `catalog` and an optional `blobs` store.

The object *is* a `MutableMapping[str, record]` over the catalog —
`store[artifact_id]`, iteration, `len`, `get`, `clear` and the
rest of the mapping surface all act on artifact **metadata records**. The
heavier byte operations ([`put_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.put_blob), [`get_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.get_blob),
[`has_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.has_blob)) are rich methods that are deliberately *not* squeezed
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
    containment check, so go through [`delete_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.delete_blob) and
    [`iter_blobs()`](_autosummary/lacing.html.md#lacing.ArtifactStore.iter_blobs) (and the read methods) rather than touching
    `store.blobs` directly (lacing#55).
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Keyword-only. `on_write(record, previous) -> record`, the
    policy every catalog write through the facade (`store[k] = r`,
    [`save()`](_autosummary/lacing.html.md#lacing.ArtifactStore.save), `update`) passes through. `previous()` reads the
    record being replaced: `None` for a new key; it raises
    `ValueError` when that record cannot be read (it may hold rights,
    so delete it to write over it). The default,
    [`keep_rights()`](_autosummary/lacing.html.md#lacing.keep_rights), keeps the `rights` of a record replaced by a
    rights-less one for the same bytes (lacing#60); `None` writes
    records as given (last write wins). The default policy matches
    records by the store’s `content_hash_of`; a policy that wraps
    [`keep_rights()`](_autosummary/lacing.html.md#lacing.keep_rights) passes it on itself (`content_hash=`). Writes straight to
    `catalog` bypass it.
  * **content_hash_of** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – Keyword-only. `content_hash_of(record) -> str | None`, how
    the store reads the blob hash a record names. [`resolve()`](_autosummary/lacing.html.md#lacing.ArtifactStore.resolve),
    [`count_refs()`](_autosummary/lacing.html.md#lacing.ArtifactStore.count_refs) and the default `on_write` ([`keep_rights()`](_autosummary/lacing.html.md#lacing.keep_rights))
    all use it. Defaults to [`content_hash_of()`](_autosummary/lacing.html.md#lacing.content_hash_of); [`from_sql()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_sql)
    sets it from its `content_hash_of` argument, so the store and
    its `content_hash` column agree.

Construct one with [`in_memory()`](_autosummary/lacing.html.md#lacing.ArtifactStore.in_memory) or [`from_directory()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_directory) rather than
wiring the backing stores by hand, unless you are injecting a custom
backend.

#### blob_location(content_hash)

Resolve the cheapest *servable* location for a blob — without
reading its bytes. The capability the HTTP layer probes to serve a
blob the most efficient way, generalizing [`blob_path()`](_autosummary/lacing.html.md#lacing.ArtifactStore.blob_path) so
filesystem / S3 / R2 backends all answer one probe:

- **object-store** backends (S3/R2) that expose a presigned-URL
  capability — a `url_for(content_hash)` callable — return a \*\*URL
  string\*\*, so the caller can 302-redirect and let the object store
  serve the bytes (and HTTP `Range`) directly, off the app process;
- **filesystem** backends return a local **Path** (see
  [`blob_path()`](_autosummary/lacing.html.md#lacing.ArtifactStore.blob_path)) so the caller hands the OS the file (Range free);
- everything else (plain `dict`, or a missing blob) returns
  `None` — the cue to fall back to [`iter_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.iter_blob) streaming.

Callers treat `None` as “stream it”, not as an error.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### blob_path(content_hash)

Return the local filesystem path of the blob, or `None`.

The store’s blob backend is opaque (any `MutableMapping`), but some
backends — notably the filesystem-backed `dol.Files` produced by
[`from_directory()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_directory) — store each blob as one file under a known
root directory. This method exposes that path *when available*, so a
caller (e.g. a FastAPI route serving video) can hand the OS the file
descriptor and let it answer HTTP `Range` requests directly. It
returns `None` for:

- blob stores without a `rootdir` attribute (e.g. plain `dict`,
  object-store backends — callers should fall back to
  [`iter_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.iter_blob));
- blobs that are not present.
- a `content_hash` that does not resolve to a path *inside*
  `rootdir` (path traversal, e.g. `"../../etc/passwd"` or an
  absolute path, or a same-named symlink pointing outside the
  store) — refused rather than served (lacing#50).

Callers must treat `None` as the cue to use the streaming read
path, not as an error. Deleting and listing blobs have contained
counterparts too ([`delete_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.delete_blob), [`iter_blobs()`](_autosummary/lacing.html.md#lacing.ArtifactStore.iter_blobs)), and the
[`from_directory()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_directory) catalog confines artifact ids the same way
(lacing#55).

The containment check is *point-in-time*: the returned path is the
fully resolved, symlink-free location of a regular file that was
inside `rootdir` when checked. The caller opens it later, by name,
so if untrusted parties can write into `rootdir` itself, open it
with `O_NOFOLLOW` — or serve via [`iter_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.iter_blob), which reads
through a descriptor and has no such window.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### content_hash_of()

The content hash naming `record`’s bytes in the blob store, if it has one.

Its `asset_id` (a [`lacing.Artifact`](_autosummary/lacing.html.md#lacing.Artifact)) when that is a string, else its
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
[`blob_location()`](_autosummary/lacing.html.md#lacing.ArtifactStore.blob_location) probing a blob store for `url_for`): a catalog
backend that can answer the count cheaply — the SQL catalog from
[`from_sql()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_sql), via an indexed `content_hash` column — exposes a
`refcount_by_content_hash` callable, and this method uses it so the
count is **one indexed query, not a full catalog scan**. Any other
catalog (dict, `Files`) falls back to scanning every record. The
facade is unchanged either way; only the speed differs. The scan reads
each record’s hash with the store’s `content_hash_of`, the accessor
[`from_sql()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_sql) also fills its column with, so both agree.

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
a key is deleted only if [`has_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.has_blob) would say it exists — a
regular file that resolves inside `rootdir` (see
`_ContainedDirStore`, the same gate the catalog of
[`from_directory()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_directory) uses). A key that escapes (`..`, an absolute path, a
NUL, a symlink pointing outside) raises `KeyError` exactly like a
missing blob, as does any key with a `..` segment, and nothing
outside the root is touched. The deletion itself is delegated to the
backend’s own `__delitem__` on the key as given (normalised), so the
backend’s delete policy (e.g. `dol.Files` moving files to the
trash) is unchanged, and deleting an in-root symlink removes the
link, never the blob it points at.

The check is point-in-time, like [`blob_path()`](_autosummary/lacing.html.md#lacing.ArtifactStore.blob_path): a party that can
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

A thin convenience over [`from_s3()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_s3) (blobs) and [`from_sql()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_sql)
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
  * **s3_kwargs** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Extra kwargs forwarded to [`from_s3()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_s3) (credentials,
    `endpoint_url` for R2/MinIO/Supabase, `region_name`, …).
  * **sql_kwargs** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Extra kwargs forwarded to [`from_sql()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_sql)
    (`content_hash_of`, SQLAlchemy engine kwargs, …).
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore)).
* **Return type:**
  [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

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
    Defaults to [`Artifact`](_autosummary/lacing.artifact.html.md#lacing.artifact.Artifact); callers with
    their own record schema pass their model here.
  * **blob_delete_func** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – How the blob store deletes a file, given its
    path. `None` keeps `dol.Files`’ default (move to the OS
    trash); pass `os.remove` when blobs are derived data and a
    delete should free the disk.
  * **catalog_delete_func** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The same for the catalog’s record files.
    `None` keeps `dol.Files`’ default (move to the OS trash,
    a sensible default for records); pass `os.remove` for a
    delete that is final.
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore)).
  * **create** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Lay out `catalog/` and `blobs/` now (the default).
    `False` makes nothing until the first write, so a host that
    opens stores over many roots leaves no empty folders behind
    (lacing#155): a missing folder reads as empty, each write
    makes the folder it needs, and a failed write removes it
    again. `store.blobs` is then a `dol.mk_dirs_if_missing`
    store, so a raw nested key (`store.blobs["a/b"]`) makes
    `blobs/a/`; keys leaving `blobs/` are still refused.
* **Return type:**
  [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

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
immutable, dedup-friendly, forever-cacheable keys. [`blob_location()`](_autosummary/lacing.html.md#lacing.ArtifactStore.blob_location)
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
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore)).
  * **\*\*s3_kwargs** – Forwarded to `s3dol.s3_store` — `endpoint_url`
    (set for R2 / MinIO / Supabase), `region_name`, `profile`,
    `credentials`, `preset`, `anon`, `on_missing_bucket`.
    The pre-v1 spellings (`aws_access_key_id` /
    `aws_secret_access_key` / `aws_session_token` /
    `profile_name` / `make_bucket`) are still accepted and
    translated, with a `DeprecationWarning`.
* **Return type:**
  [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

Requires `s3dol>=1` (and `boto3`) — imported lazily so the
dependency is only needed when this constructor is used.

#### *classmethod* from_sql(uri, \*, blobs=None, record_type=<class 'lacing.artifact.Artifact'>, collection_name='artifact_catalog', content_hash_of=None, on_write=<function keep_rights>, create_content_hash_index=True, \*\*db_kwargs)

An ArtifactStore with a **SQL-backed catalog** (durable, queryable)
via `sqldol` — the SQL counterpart of [`from_s3()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_s3)’s object store.

The catalog row schema is deliberately minimal and **vendor-neutral**:
one `TEXT` column holds the record serialized exactly as
[`from_directory()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_directory) serializes it (`record.model_dump_json` out,
`record_type.model_validate_json` in), and one indexed `content_hash`
column carries the record’s blob hash so the GC reference count
([`count_refs()`](_autosummary/lacing.html.md#lacing.ArtifactStore.count_refs)) and the holder of pinned bytes whose key moved
([`resolve()`](_autosummary/lacing.html.md#lacing.ArtifactStore.resolve)) are each a single indexed query rather than a full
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
persistence; see [`from_aws()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_aws) for the common S3 + SQL pairing).

* **Parameters:**
  * **uri** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – SQLAlchemy connection URI (`sqlite:///…` or
    `postgresql://…`). The single knob that selects the vendor.
  * **blobs** ([`MutableMapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.MutableMapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Optional `content_hash -> bytes` blob store. `None` for a
    catalog-only store.
  * **record_type** ([`type`](https://docs.python.org/3/builtins/functions.html#type)[`BaseModel`]) – The pydantic model the catalog deserializes JSON into.
    Defaults to [`Artifact`](_autosummary/lacing.artifact.html.md#lacing.artifact.Artifact); callers with
    their own record schema pass their model here.
  * **collection_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The SQL table name for the catalog.
  * **content_hash_of** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – How to read a record’s blob hash for the indexed
    `content_hash` column. Defaults to `asset_id` (the canonical
    Artifact field), then `content_hash`. Pass a callable for a
    record whose hash lives elsewhere; records without a hash store
    an empty string. It becomes the store’s `content_hash_of` (see
    [`ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore)), so [`resolve()`](_autosummary/lacing.html.md#lacing.ArtifactStore.resolve), [`count_refs()`](_autosummary/lacing.html.md#lacing.ArtifactStore.count_refs)
    and [`keep_rights()`](_autosummary/lacing.html.md#lacing.keep_rights) read the same hash as the column.
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore)).
  * **create_content_hash_index** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Create the `content_hash` index on open
    (best-effort, `IF NOT EXISTS`). Pass `False` where the index
    is managed out of band, e.g. built `CONCURRENTLY` on a large
    Postgres table, which a plain build would lock for writes.
  * **\*\*db_kwargs** – Forwarded to `sqldol.SQLAlchemyStore` /
    SQLAlchemy’s `create_engine` (e.g. `connect_args`,
    `pool_size`).
* **Return type:**
  [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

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

On a filesystem-backed store this is exactly “would [`get_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.get_blob)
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
[`ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore)).

* **Return type:**
  [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

#### index()

Return the whole catalog as a plain dict (e.g. for UI hydration).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), `BaseModel`]

#### interrupted_writes()

The staging files of writes that never finished (lacing#104, #118).

[`put_blob_stream()`](_autosummary/lacing.html.md#lacing.ArtifactStore.put_blob_stream) (and so [`put_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.put_blob)) stages into a hidden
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

The streaming counterpart to [`get_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.get_blob) — what an HTTP response
body iterates over when serving a large blob without holding it all
in process memory. The default implementation reads the whole blob
via [`get_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.get_blob) and re-chunks it; a filesystem-backed store can
be swapped for a true streaming reader without changing this API.

* **Raises:**
  [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – no blob exists for `content_hash`.
* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes)]

#### iter_blobs()

Yield the content hash (key) of every blob in the blob store.

The contained counterpart of `iter(store.blobs)` (lacing#55). On a
filesystem-backed store it yields exactly the keys [`has_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.has_blob)
accepts — regular files inside `rootdir` — and never descends into
a symlinked directory (`dol.Files` does, so its listing can yield
files that live outside the root, or loop on a symlink cycle).
Hidden entries are skipped, as `dol.Files` skips them, which also
keeps the in-flight staging files of [`put_blob_stream()`](_autosummary/lacing.html.md#lacing.ArtifactStore.put_blob_stream) (dol’s
hidden `.<name>.<hex>.tmp`, or an older version’s `.blob-*.part`)
out of the listing.

Yields nothing when no blob store is configured; other backends are
iterated as they are.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### on_write(previous, \*, content_hash=<function content_hash_of>)

`record`, carrying forward the `rights` of the record it replaces when
it states none for the same bytes (lacing#60; the choice is in lacing#94).

[`ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore)’s default `on_write` policy. Identical bytes carry
the same third-party obligations whoever records them again, and
`rights is None` reads as “we made this”, so a rights-less re-record must
not erase them. An explicit `rights` replaces the old one; other bytes
(another [`content_hash_of()`](_autosummary/lacing.html.md#lacing.content_hash_of)) do not inherit; to clear rights on
purpose, delete the record first.

`previous` is called only when a carry is possible: `record` is a
pydantic model with a `rights` field set to `None` and a content hash.
Anything else (a dict, a record without `rights`, a record filed before
its bytes exist) is returned as given, without reading the catalog. A
rights-less record *with* a content hash costs one catalog read. The
guarantee holds for one writer at a time: the read and the write are not
atomic. `content_hash` reads a record’s hash (as the default policy,
[`ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore) passes its own `content_hash_of`).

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
whose bytes went bad on disk; [`verify_blobs()`](_autosummary/lacing.html.md#lacing.ArtifactStore.verify_blobs) finds such a blob
and [`repair_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.repair_blob) rewrites it. Its file mode is kept too.
Delegates to [`put_blob_stream()`](_autosummary/lacing.html.md#lacing.ArtifactStore.put_blob_stream) so there is one write path for new
blobs, and therefore one atomicity story (lacing#25); [`repair_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.repair_blob), which
overwrites a bad one, goes through the same dol write path.

* **Raises:**
  [**RuntimeError**](https://docs.python.org/3/builtins/exceptions.html#RuntimeError) – no blob store is configured.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### put_blob_stream(chunks)

Stream `chunks` content-addressed; return their SHA-256 hash.

The streaming-friendly counterpart to [`put_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.put_blob) — callers hand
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
  went bad ([`repair_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.repair_blob) does) nor resets its file mode.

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
be held in memory, as for [`put_blob_stream()`](_autosummary/lacing.html.md#lacing.ArtifactStore.put_blob_stream)). It must hash to
`content_hash` (`ValueError` otherwise, nothing written; an iterable is only checked
when a write happens), so a repair can only ever put back the right bytes. Returns `False` when the stored blob already hashes
to its name (nothing written, a chunk iterable is not consumed), `True` when it
was missing or corrupt and has been rewritten. On a filesystem store the rewrite
goes through the one write path of [`put_blob_stream()`](_autosummary/lacing.html.md#lacing.ArtifactStore.put_blob_stream)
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

`ref` is an [`lacing.ArtifactRef`](_autosummary/lacing.html.md#lacing.ArtifactRef) or its text. Its `store` is not
consulted: this store is the one it names. References spanning a mall go
through [`resolve_in_mall()`](_autosummary/lacing.html.md#lacing.resolve_in_mall), which picks the store first.

Unpinned, it reads the record at `ref.key` and the bytes its content
hash names (the store’s `content_hash_of`). Pinned, it reads the pinned bytes
even when the key has since been saved with other content or removed. A
pin is the store’s content hash: the SHA-256 hex digest of the bytes, as
[`save()`](_autosummary/lacing.html.md#lacing.ArtifactStore.save) and [`put_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.put_blob) compute it. The record is the one at
the key if it still holds those bytes, else the first other record that
does, else `None`. That other record comes from one indexed lookup
when the catalog offers it (the SQL catalog of [`from_sql()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_sql)), else
from a scan of the catalog.

With `read=False` it only checks that the bytes exist
([`has_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.has_blob)) and leaves `data` as `None`, so a caller that
streams (a video, say) can use [`iter_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.iter_blob) or [`blob_path()`](_autosummary/lacing.html.md#lacing.ArtifactStore.blob_path)
on `content_hash`. That mode does **not** check the bytes against the
pin; with `read=True` a pinned read does.

* **Raises:**
  * [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – no record at the key (unpinned), a record with no content
        yet, no blob store (`blobs=None`), or no bytes for the content.
  * [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – `ref` text is not a reference, the record at the key
        is damaged (unpinned; pydantic’s error), or the bytes read do
        not hash to the pin.
* **Return type:**
  [`ResolvedArtifact`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ResolvedArtifact)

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
        [`from_directory()`](_autosummary/lacing.html.md#lacing.ArtifactStore.from_directory)’s does) is asked first, so a refused
        id or record leaves no blob (lacing#160). Catalogs without one
        (dict, SQL, S3) refuse nothing a dry run could predict. A
        write that fails for another reason (a read-only folder, a full
        disk) still leaves the blob, which is content-addressed and so
        harmless to keep.

#### verify_blobs()

Yield the name of every blob whose bytes do not hash to that name.

The check plain reads skip (lacing#232): [`get_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.get_blob) serves what is
on disk, and [`put_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.put_blob) keeps a same-size blob already there
rather than rewriting it, so a flipped byte or a zero-filled file after
a power loss would otherwise go unnoticed until a pinned
[`resolve()`](_autosummary/lacing.html.md#lacing.ArtifactStore.resolve). Re-hashes every entry listed by [`iter_blobs()`](_autosummary/lacing.html.md#lacing.ArtifactStore.iter_blobs),
streaming a filesystem blob in chunks. Repair one with
[`repair_blob()`](_autosummary/lacing.html.md#lacing.ArtifactStore.repair_blob).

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

An id refused by [`check_id_slug()`](_autosummary/lacing.html.md#lacing.check_id_slug).

`problem` is `"charset"` (wrong characters, or empty), `"length"` (the
characters are fine, it is too long) or `"type"` (not a string), so a
caller can phrase its own message; `suggestion` is [`slugify_id()`](_autosummary/lacing.html.md#lacing.slugify_id) of the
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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`OpLogEntry`](_autosummary/lacing.oplog.html.md#lacing.oplog.OpLogEntry)]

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
`MutableMapping` ABC; concrete backends like [`MemoryStore`](_autosummary/lacing.html.md#lacing.MemoryStore)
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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### at_tier(tier_name, query)

Annotations on `tier_name` that intersect `query`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### by_tier(tier_name)

All annotations on `tier_name`, regardless of interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### contains(query)

Annotations whose interval strictly contains `query` (Allen `di`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### during(query)

Annotations whose interval is strictly inside `query` (Allen `d`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### equals(query)

Allen `=`: identical interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### extend(annotations)

Add many; equivalent to repeated `.add` but adapters can optimize.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### find_by_parameters_digest(digest)

Every annotation whose `provenance.parameters_digest` is `digest`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### finishes(query)

Allen `f`: later start, same end.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### get_tier(name)

Return the tier with the given name, or `None`.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### intersects(query)

Annotations whose interval shares any time with `query`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### overlaps(query)

Strict Allen `o`: `a.start < q.start < a.end < q.end`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### relate(query, relations)

Annotations whose interval has any of the named `relations` to `query`.

Generic dispatch — useful when relations are computed at runtime.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### remove(annotation_id)

Remove and return the annotation with this id, or None if absent.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### starts(query)

Allen `s`: same start, earlier end.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### tiers()

Registered tiers. Annotations may reference tiers not yet registered;
callers decide whether that’s an error.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)]

#### update(annotation)

Replace the stored annotation that has `annotation.id`, atomically.

One commit: a concurrent reader sees the old annotation or the new one,
never neither (`remove(id)` then `add(...)` leaves a gap in
between). The replacement may move to a different interval or tier.
Raises `KeyError` when no annotation has that id — use [`add()`](_autosummary/lacing.html.md#lacing.IntervalAnnotationStore.add)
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

Bases: [`MemoryStore`](_autosummary/lacing.store.memory.html.md#lacing.store.memory.MemoryStore)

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
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove_tier(name)

Unregister an unused tier; return it, or `None` if absent.

Raises `lacing.tier.TierInUseError` while annotations or child tiers
refer to it.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### at_tier(tier_name, query)

Yield annotations of one tier that intersect the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### by_id(annotation_id)

The annotation with this id, or `None`.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### by_tier(tier_name)

Iterate over the annotations of one tier.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### contains(query)

Yield annotations that contain the query interval (Allen `contains`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### during(query)

Yield annotations lying strictly during the query interval (Allen `during`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### equals(query)

Yield annotations whose interval equals the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### extend(annotations)

Add several annotations at once.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### find_by_parameters_digest(digest)

Every annotation produced under `digest` (lacing#111).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### finishes(query)

Yield annotations that finish with the query interval but start later (Allen `finishes`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### get_tier(name)

Return the tier with the given name, or `None`.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### intersects(query)

Yield annotations whose interval intersects the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### lock(key)

Exclusive lock named `key` among the threads of this process.

* **Return type:**
  [`AbstractContextManager`](https://docs.python.org/3/library/contextlib.html#contextlib.AbstractContextManager)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

#### meets(query)

Yield annotations that end exactly where the query interval starts (Allen `meets`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### overlaps(query)

Yield annotations that overlap the start of the query interval (Allen `overlaps`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### relate(query, relations)

Yield annotations standing in the given Allen relation to the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### remove(annotation_id)

Remove the annotation with the given id; return it, or `None` if absent.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove_tier(name)

Unregister an unused tier; return it, or `None` if absent.

Raises `lacing.tier.TierInUseError` while annotations or child tiers
refer to it.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### starts(query)

Yield annotations that start with the query interval but end earlier (Allen `starts`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### tiers()

Return the registered tiers.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)]

#### update(annotation)

Replace the stored annotation that has the same id.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### update_many(annotations)

[`update()`](_autosummary/lacing.html.md#lacing.MemoryStore.update) several at once: all of them, or none.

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
[`append()`](_autosummary/lacing.html.md#lacing.OpLog.append) is strictly greater than every previously-returned
clock value across the lifetime of the log.

#### append(operation, `*`, target_id=None, payload=None, actor='anonymous')

Append an entry; return its assigned clock.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

#### entries(`*`, until_clock=None, from_clock=None)

Iterate entries, optionally bounded by clock range (inclusive).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`OpLogEntry`](_autosummary/lacing.oplog.html.md#lacing.oplog.OpLogEntry)]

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

Rebuild an entry from [`to_dict()`](_autosummary/lacing.html.md#lacing.OpLogEntry.to_dict) output.

* **Return type:**
  [`OpLogEntry`](_autosummary/lacing.oplog.html.md#lacing.oplog.OpLogEntry)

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
  [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)

#### *classmethod* from_seconds(seconds, rate=24000)

Build from seconds. Quantizes to `rate`; raises if lossy.

`seconds` may be a `str` like `"1.001"` to avoid float ingestion,
or any real number (see [`from_seconds_lossy()`](_autosummary/lacing.html.md#lacing.RationalTime.from_seconds_lossy)).

* **Return type:**
  [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)

#### *classmethod* from_seconds_lossy(seconds, `*`, rate=24000, mode='round')

Build from seconds, quantizing to the nearest sample at `rate`.

Unlike [`from_seconds()`](_autosummary/lacing.html.md#lacing.RationalTime.from_seconds) — which raises
[`LossyTimeConversionError`](_autosummary/lacing.html.md#lacing.LossyTimeConversionError) when the value cannot be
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
the common case for user-supplied durations. Use [`from_seconds()`](_autosummary/lacing.html.md#lacing.RationalTime.from_seconds)
when exactness matters and a lossy conversion should be an error.

### Examples

```pycon
>>> RationalTime.from_seconds_lossy("0.1", rate=3).value
0
>>> RationalTime.from_seconds_lossy("0.1", rate=3, mode="ceil").value
1
```

* **Return type:**
  [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)

#### *classmethod* from_wire(d)

Build from the wire form. Unknown keys are an error, not ignored.

`RATIONAL_TIME_JSON_SCHEMA` sets `additionalProperties: false` and
lacing-ui’s Zod mirror is `.strict()`; accepting extras here would
make Python the one lax end of a contract both other ends enforce, so
a `{"v": 0, "r": 1, "seconds": 0.0}` payload would round-trip through
Python and then be rejected by the frontend.

* **Return type:**
  [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)

#### *classmethod* now(rate=24000)

Wall-clock time as a [`RationalTime`](_autosummary/lacing.html.md#lacing.RationalTime), quantized to `rate`.

Uses `time.time_ns()` and builds the value directly, sidestepping
the float-quantization landmine of `from_seconds(float)`. Every
producer of an annotation or artifact needs this for
`Provenance.generated_at_time` — the only value that field reads
as a *known* time. Tick 0 there is the UNKNOWN sentinel
(`lacing.model.UNKNOWN_GENERATED_AT`), never the epoch.

* **Return type:**
  [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)

#### *property* rate *: [int](https://docs.python.org/3/builtins/functions.html#int)*

The tick rate (ticks per second).

#### to_fraction()

Return the time in seconds as an exact [`Fraction`](https://docs.python.org/3/library/fractions.html#fractions.Fraction).

* **Return type:**
  [`Fraction`](https://docs.python.org/3/library/fractions.html#fractions.Fraction)

#### to_rate(new_rate)

Re-express at `new_rate`. Raises `LossyTimeConversionError` on loss.

* **Return type:**
  [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)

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
the epoch. Producers stamp [`now()`](_autosummary/lacing.html.md#lacing.RationalTime.now) there.

* **Return type:**
  [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)

### *exception* lacing.RegistryConflictError

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

A registration would replace a *different* object already registered under
its key. Pass `force=True` to the register function to replace on purpose.

### *exception* lacing.RegistryConflictWarning

Bases: [`FutureWarning`](https://docs.python.org/3/builtins/exceptions.html#FutureWarning)

No longer emitted: a conflicting registration raises
[`RegistryConflictError`](_autosummary/lacing.html.md#lacing.RegistryConflictError) (lacing#121). Kept so a `-W` filter or a
`pytest.warns` naming it still imports.

### *class* lacing.ResolvedArtifact(key, record, content_hash, data)

Bases: [`NamedTuple`](https://docs.python.org/3/library/typing.html#typing.NamedTuple)

What [`ArtifactStore.resolve()`](_autosummary/lacing.html.md#lacing.ArtifactStore.resolve) found.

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
  [`Restriction`](_autosummary/lacing.html.md#lacing.Restriction); an output whose terms depend on the account’s plan tier
  > names the tier in `license`). `rights is None` then narrows to “we made it
  > and nothing is owed”. There is no separate field for the AI disclosure: it is
  > derived from `provenance.was_generated_by` by

  [`lacing.owes_ai_disclosure()`](_autosummary/lacing.html.md#lacing.owes_ai_disclosure) (fail-closed: only a generator known not
  : to be a model, `user:`, `adapter:`, `system:`, is left undisclosed),
    so the two cannot disagree, and a consumer
    that lists credits shows the disclosure from provenance and the terms from here.
- `restrictions` carries what a licence code cannot: a revenue cap, an
  excluded territory ([`Restriction`](_autosummary/lacing.html.md#lacing.Restriction)). Consumers classify by
  `license` and enforce every restriction on top.

`model_copy(update=...)` skips validation (pydantic’s rule); build a new
`Rights` to change a field.

`provider` is required, so an empty `Rights()` cannot exist: an
artifact either has no record (we made it) or says where it came from.
Text fields are `None` or non-blank; a blank string is refused.

An artifact catalog is often keyed by `asset_id` (the content hash), so
two records for the *same bytes* are one row. By default
[`lacing.ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore) keeps the existing `rights` when a record
with `rights=None` replaces one for the same bytes (its default
`on_write` policy, [`lacing.keep_rights()`](_autosummary/lacing.html.md#lacing.keep_rights); lacing#60): the bytes’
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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`OpLogEntry`](_autosummary/lacing.oplog.html.md#lacing.oplog.OpLogEntry)]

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
    [`lacing.store.migrations`](_autosummary/lacing.store.migrations.html.md#module-lacing.store.migrations). Off by default — silently
    rewriting someone’s file on open is worse than refusing.
    Every open-time schema failure — refusal *or* failed migration
    — raises [`SchemaMismatchError`](_autosummary/lacing.html.md#lacing.SchemaMismatchError); a failed migration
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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### at_tier(tier_name, query)

Yield annotations of one tier that intersect the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### by_id(annotation_id)

The annotation with this id, or `None`.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### by_tier(tier_name)

Iterate over the annotations of one tier.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### close()

Release the underlying resources.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### contains(query)

Yield annotations that contain the query interval (Allen `contains`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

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
  [`SqliteStore`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SqliteStore)

#### during(query)

Yield annotations lying strictly during the query interval (Allen `during`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### equals(query)

Yield annotations whose interval equals the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### extend(annotations)

Add several annotations at once.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### find_by_parameters_digest(digest)

Every annotation produced under `digest` (indexed; lacing#111).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### finishes(query)

Yield annotations that finish with the query interval but start later (Allen `finishes`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### get_meta(key)

Return the metadata value stored under `key`, or `None`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### get_tier(name)

Return the tier with the given name, or `None`.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### intersects(query)

Yield annotations whose interval intersects the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### overlaps(query)

Yield annotations that overlap the start of the query interval (Allen `overlaps`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### *property* path *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [PathLike](https://docs.python.org/3/library/os.html#os.PathLike)*

Filesystem path of the backing database file.

#### relate(query, relations)

Yield annotations standing in the given Allen relation to the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### remove(annotation_id)

Remove the annotation with the given id; return it, or `None` if absent.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove_tier(name)

Unregister an unused tier; return it, or `None` if absent.

Raises `lacing.tier.TierInUseError` while annotations or child tiers
refer to it.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### *property* schema_version *: [int](https://docs.python.org/3/builtins/functions.html#int)*

The schema version recorded in the store.

#### set_meta(key, value)

Store a metadata value under `key`.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### starts(query)

Yield annotations that start with the query interval but end earlier (Allen `starts`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### tiers()

Return the registered tiers.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)]

#### update(annotation)

Replace the row with this id (and its R\*Tree entry) in one transaction.

Readers take the same lock (`_fetchall()`), so on a connection
shared between threads — where a reader would otherwise see this
transaction’s uncommitted state — they get the old annotation or the
new one, never neither (lacing#66).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### update_many(annotations)

[`update()`](_autosummary/lacing.html.md#lacing.SqliteStore.update) several in one transaction: all of them, or none.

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

Rebuild from [`to_wire()`](_autosummary/lacing.html.md#lacing.Tier.to_wire) output.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)

#### *property* metadata *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

A copy of the tier’s metadata.

#### *property* name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The tier’s name.

#### *property* parent *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)*

Name of the parent tier, or `None`.

#### *property* stereotype *: [TierStereotype](_autosummary/lacing.tier.html.md#lacing.tier.TierStereotype)*

The tier’s [`TierStereotype`](_autosummary/lacing.html.md#lacing.TierStereotype).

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

#### *property* duration *: [RationalTime](_autosummary/lacing.time.html.md#lacing.time.RationalTime)*

`end - start` at the same rate as `start`.

#### *property* end *: [RationalTime](_autosummary/lacing.time.html.md#lacing.time.RationalTime)*

The (exclusive) end time.

#### *classmethod* from_seconds(start, end, rate=24000)

Build an interval from start and end given in seconds.

* **Return type:**
  [`TimeInterval`](_autosummary/lacing.time.html.md#lacing.time.TimeInterval)

#### *classmethod* from_seconds_lossy(start, end, `*`, rate=24000, mode='round')

Build from seconds, quantizing each end to a tick at `rate`.

The interval form of [`RationalTime.from_seconds_lossy()`](_autosummary/lacing.html.md#lacing.RationalTime.from_seconds_lossy), with
its exact rule (the float’s own value as a `Fraction`, then
`mode`: `"round"`, ties to even; `"floor"`; `"ceil"`), so
every caller holding computed float timings quantizes the same way
instead of each writing `round(x * rate)`, which rounds the float
product and disagrees on inputs such as `0.0005`. Both ends use
`mode`, which keeps `start <= end` and puts the shared edge of two
adjacent windows on one tick; a window shorter than a tick can collapse
to a point. Use [`from_seconds()`](_autosummary/lacing.html.md#lacing.TimeInterval.from_seconds) when a lossy conversion should be
an error.

### Examples

```pycon
>>> TimeInterval.from_seconds_lossy(3.48, 4.0, rate=1000)
TimeInterval(RationalTime(3480, 1000), RationalTime(4000, 1000))
>>> TimeInterval.from_seconds_lossy("0.1", "0.2", rate=3, mode="ceil").start.value
1
```

* **Return type:**
  [`TimeInterval`](_autosummary/lacing.time.html.md#lacing.time.TimeInterval)

#### *classmethod* from_wire(d)

Build from the wire form. See [`RationalTime.from_wire()`](_autosummary/lacing.html.md#lacing.RationalTime.from_wire) on extras.

* **Return type:**
  [`TimeInterval`](_autosummary/lacing.time.html.md#lacing.time.TimeInterval)

#### *property* is_point *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether the interval is a point (`start == end`).

#### *classmethod* point(t)

Build a point interval at `t`.

* **Return type:**
  [`TimeInterval`](_autosummary/lacing.time.html.md#lacing.time.TimeInterval)

#### shift(by)

Return the interval moved by `by`.

* **Return type:**
  [`TimeInterval`](_autosummary/lacing.time.html.md#lacing.time.TimeInterval)

#### *property* start *: [RationalTime](_autosummary/lacing.time.html.md#lacing.time.RationalTime)*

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
such as `"UK"`, or [`lacing.territory.WORLDWIDE`](_autosummary/lacing.territory.html.md#lacing.territory.WORLDWIDE)); `standalone`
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

Every digest [`value_digest_matches()`](_autosummary/lacing.html.md#lacing.value_digest_matches) accepts for `annotation`.

For a verifier that memoizes per annotation and scheme and checks many
recorded digests against one set; `value_digest_matches` stays the lazy
one-off check. `resolve_derived`, `max_mixed_fills` and `max_mixed_bytes`
are as in [`value_digest_matches()`](_autosummary/lacing.html.md#lacing.value_digest_matches).

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.annotation_body_digest(annotation)

Return the SHA-256 hex digest of `{body, body_schema_uri}` only.

The narrow sibling of [`annotation_value_digest()`](_autosummary/lacing.html.md#lacing.annotation_value_digest). It drops the
**entire** `reference` — *which asset* / *which node* / \*which
annotation\*, not merely *when* — plus `tier` and `confidence`. So the
same caption over two **different assets** digests identically here, as
does the same body asserted on two different tiers or at two different
confidences.

That is a correctness bug in any consumer that reads any of those. Reach
for it only when the consumer demonstrably depends on nothing but what the
annotation *says*; prefer [`annotation_value_digest()`](_autosummary/lacing.html.md#lacing.annotation_value_digest) otherwise.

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
body’s [`lacing.Derived`](_autosummary/lacing.html.md#lacing.Derived) fields (scheme `v2` onwards): a value
derivable from another field of the body does not change what a render reads.

A body with no derived fields (no marker, or a schema that is not
registered) digests exactly as under `v1`, so only marked schemas change
digest. To check a digest a trace recorded, call [`value_digest_matches()`](_autosummary/lacing.html.md#lacing.value_digest_matches).

`scheme` selects which computation to run, so a digest recorded under an
older scheme can be re-verified (see `VALUE_DIGEST_SCHEMES`).
`resolve_derived` maps a `body_schema_uri` to the paths to leave out; the
default reads the registered body schema ([`registered_prefills()`](_autosummary/lacing.html.md#lacing.registered_prefills)), and
a schema that is not registered excludes nothing. It may return a plain
collection of paths, or a `Mapping` of path to pre-fill value: the value
an unfilled field holds, which [`value_digest_matches()`](_autosummary/lacing.html.md#lacing.value_digest_matches) tries besides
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
(see [`lacing.locations`](_autosummary/lacing.locations.html.md#module-lacing.locations)): `{field spelling: "url" | "path"}`.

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

Return `value` if it is an id slug, else raise [`IdSlugError`](_autosummary/lacing.html.md#lacing.IdSlugError).

The refusal names `label` (the caller’s word for the thing: `"project
id"`, `"panel id"`) and suggests [`slugify_id()`](_autosummary/lacing.html.md#lacing.slugify_id)’s form. It refuses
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

Its `asset_id` (a [`lacing.Artifact`](_autosummary/lacing.html.md#lacing.Artifact)) when that is a string, else its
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
from silently redirecting every [`migrate_to_default()`](_autosummary/lacing.html.md#lacing.migrate_to_default) caller.

* **Raises:**
  [**UnknownBodySchemaError**](_autosummary/lacing.html.md#lacing.UnknownBodySchemaError) – the declared default’s schema is no longer
      registered (falling back to the highest would be the silent redirect
      the declaration exists to prevent).
* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.derived_paths(model)

The paths, from the root of a `model` body, of its [`Derived`](_autosummary/lacing.html.md#lacing.Derived) fields.

A step is an object key or `ANY_ITEM` (every list element / map value).
Keys are spelled as in `model`’s JSON Schema in both modes, so a field’s
name, `alias` and `serialization_alias` all count, as in
[`lacing.location_fields()`](_autosummary/lacing.html.md#lacing.location_fields). Cached per model class.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – a marker names a source that is not a non-derived sibling,
      or sits on a container item / union member instead of a whole field.
* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]]

### lacing.derived_prefills(model)

Every path of [`derived_paths()`](_autosummary/lacing.html.md#lacing.derived_paths), mapped to the value its field holds
before it is filled: its declared JSON default, or `None` when there is
none (see `derived_defaults()` for which paths have one).

A fresh deep copy on every call, so mutating it cannot reach the cache.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – as [`derived_paths()`](_autosummary/lacing.html.md#lacing.derived_paths).
* **Return type:**
  [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### lacing.distinct_id_slug(value, `*`, max_length=255, digest_chars=6, fallback='id')

`value` itself when it is already an id slug, else its slug plus a short
digest of `value`.

An input that is already a slug comes back unchanged, and any other input
gets its slug plus a short digest of itself. This is what an id *derived*
from a caller’s text needs (a panel id from a beat id), where
[`slugify_id()`](_autosummary/lacing.html.md#lacing.slugify_id) alone maps `"Opening scene"` and `"Opening/scene"` to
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
  [**EmptySchemaRegistryError**](_autosummary/lacing.html.md#lacing.EmptySchemaRegistryError) – Nothing is registered and `allow_empty`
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
[`owes_ai_disclosure()`](_autosummary/lacing.html.md#lacing.owes_ai_disclosure), which fails closed, not `if`. A caller that knows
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
  * **tracer_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name passed to [`get_tracer()`](_autosummary/lacing.html.md#lacing.get_tracer).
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

[`ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore)’s default `on_write` policy. Identical bytes carry
the same third-party obligations whoever records them again, and
`rights is None` reads as “we made this”, so a rights-less re-record must
not erase them. An explicit `rights` replaces the old one; other bytes
(another [`content_hash_of()`](_autosummary/lacing.html.md#lacing.content_hash_of)) do not inherit; to clear rights on
purpose, delete the record first.

`previous` is called only when a carry is possible: `record` is a
pydantic model with a `rights` field set to `None` and a content hash.
Anything else (a dict, a record without `rights`, a record filed before
its bytes exist) is returned as given, without reading the catalog. A
rights-less record *with* a content hash costs one catalog read. The
guarantee holds for one writer at a time: the read and the write are not
atomic. `content_hash` reads a record’s hash (as the default policy,
[`ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore) passes its own `content_hash_of`).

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

`{field spelling: kind}` for the [`Location`](_autosummary/lacing.html.md#lacing.Location)-marked fields of `model`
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

Composes single-step migrations. Raises [`MigrationError`](_autosummary/lacing.html.md#lacing.MigrationError) if any
step is missing.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### lacing.migrate_annot_file(path, `*`, to_version=None)

Migrate a `.annot` file in place, returning `(from, to)` versions.

`to_version` defaults to the current build’s
[`lacing.store.sqlite.SCHEMA_VERSION`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SCHEMA_VERSION). Already-current files are a
no-op (`from == to`). Each step runs in its own `BEGIN IMMEDIATE`
transaction with the version re-checked under the lock, so concurrent
migrators converge and an interrupted chain resumes from the last
version that completed (idempotent).

Raises [`StoreMigrationError`](_autosummary/lacing.html.md#lacing.StoreMigrationError) when the file does not exist, is
not a `.annot` file, a step is missing, fails, or breaks one of the
runner’s in-transaction guarantees.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`int`](https://docs.python.org/3/builtins/functions.html#int)]

### lacing.migrate_to_default(body, `*`, from_uri)

Migrate `body` to the [`default_version()`](_autosummary/lacing.html.md#lacing.default_version) of its schema.

Returns `(migrated_body, target_uri)`. A body already *above* a declared
default raises [`MigrationError`](_autosummary/lacing.html.md#lacing.MigrationError) (migrations run forward only), which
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
vocabulary of [`body_locations()`](_autosummary/lacing.html.md#lacing.body_locations) over every schema) and so must hear about
schemas registered after they first looked. With `replay` (default) the
listener is first called for every schema already registered, so subscribing
late loses nothing. Re-registering a URI notifies again. `clear_registry()`
does not notify and keeps the listeners.

A listener that raises does not stop the others from being told; the first
error is re-raised to the caller of [`register_body_schema()`](_autosummary/lacing.html.md#lacing.register_body_schema) (the schema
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

Fails closed: `True` unless [`generated_by_model()`](_autosummary/lacing.html.md#lacing.generated_by_model) can tell it was not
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
  [`GeneratorId`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.GeneratorId) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.register_body_schema(uri, model, `*`, force=False, default=False)

Register `model` as the validator for `uri`. Returns `model`.

`default=True` declares `uri`’s version the default of its schema name
(see [`default_version()`](_autosummary/lacing.html.md#lacing.default_version)). Re-registering the identical model is a
no-op (listeners are still told); a different model, or a different
declared default, raises ([`lacing.RegistryConflictError`](_autosummary/lacing.html.md#lacing.RegistryConflictError)) and
replaces nothing, unless `force`.

* **Return type:**
  [`type`](https://docs.python.org/3/builtins/functions.html#type)[`BaseModel`]

### lacing.register_migration(`*`, schema_name, from_version, to_version, force=False)

Register a forward migration from `v<from_version>` to `v<to_version>`.

Decorated function takes a body `dict` and returns a new body `dict`.
Migrations must be one major-version step at a time
(`to_version == from_version + 1`).

Re-registering the same function for the same step is a no-op; a
different one raises ([`lacing.RegistryConflictError`](_autosummary/lacing.html.md#lacing.RegistryConflictError)) and replaces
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

The [`lacing.Derived`](_autosummary/lacing.html.md#lacing.Derived) paths of the body schema registered at `uri`,
each mapped to its pre-fill value ([`lacing.derived_prefills()`](_autosummary/lacing.html.md#lacing.derived_prefills)): the
default `resolve_derived` of [`annotation_value_digest()`](_autosummary/lacing.html.md#lacing.annotation_value_digest) and
[`value_digest_matches()`](_autosummary/lacing.html.md#lacing.value_digest_matches) (lacing#109).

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
  * **edges** ([`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`ExhibitEdge`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.ExhibitEdge)]) – which links to draw, as `ExhibitEdge` strategies, in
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
  * **log** ([`OpLog`](_autosummary/lacing.oplog.html.md#lacing.oplog.OpLog)) – Source op-log.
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

What `ref` names in `mall` (store names -> [`ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore)).

The store is the one [`ArtifactRef.locate()`](_autosummary/lacing.html.md#lacing.ArtifactRef.locate) picks; the rest is that
store’s [`ArtifactStore.resolve()`](_autosummary/lacing.html.md#lacing.ArtifactStore.resolve).

* **Raises:**
  * [**LookupError**](https://docs.python.org/3/builtins/exceptions.html#LookupError) – the store is not in `mall` (the message names those
        that are); a plain `LookupError`, so `except KeyError` still
        tells “no such key” from “no such store”.
  * [**TypeError**](https://docs.python.org/3/builtins/exceptions.html#TypeError) – the store has no `resolve` method.
  * [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError)**,** [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – what [`ArtifactStore.resolve()`](_autosummary/lacing.html.md#lacing.ArtifactStore.resolve) raises.
* **Return type:**
  [`ResolvedArtifact`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ResolvedArtifact)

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
[`distinct_id_slug()`](_autosummary/lacing.html.md#lacing.distinct_id_slug) when the slug becomes an id that must not collide.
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
  * **tracer** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – From [`get_tracer()`](_autosummary/lacing.html.md#lacing.get_tracer).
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

Returns the parsed Pydantic instance. Raises [`BodySchemaError`](_autosummary/lacing.html.md#lacing.BodySchemaError)
on validation failure (wrapping the underlying `pydantic.ValidationError`)
or [`UnknownBodySchemaError`](_autosummary/lacing.html.md#lacing.UnknownBodySchemaError) if the URI isn’t registered.

* **Return type:**
  `BaseModel`

### lacing.value_digest_matches(annotation, recorded, `*`, scheme='lacing/annotation-value-digest/v2', resolve_derived=None, max_mixed_fills=1024, max_mixed_bytes=4000000)

Whether `recorded`, a value digest a trace stored under `scheme`, still
describes `annotation`’s value.

The check a freshness verifier makes, instead of comparing
[`annotation_value_digest()`](_autosummary/lacing.html.md#lacing.annotation_value_digest) with `recorded` by hand. Besides the
digest computed now, it accepts the ones a producer that did not know the
body’s [`lacing.Derived`](_autosummary/lacing.html.md#lacing.Derived) paths (no marker yet, or schema not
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
[`annotation_value_digest()`](_autosummary/lacing.html.md#lacing.annotation_value_digest).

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

Emit a [`GeneratorIdWarning`](_autosummary/lacing.html.md#lacing.GeneratorIdWarning), pointed at the caller outside lacing,
when `value` is not of the generator-id shape; return `value`.

The advisory check [`lacing.Provenance`](_autosummary/lacing.html.md#lacing.Provenance) runs on `was_generated_by`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### Modules

| [`adapters`](_autosummary/lacing.adapters.html.md#module-lacing.adapters)             | I/O adapter registry.                                                                                           |
|----------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------|
| [`align`](_autosummary/lacing.align.html.md#module-lacing.align)                   | The aligner registry: text plus audio-side evidence in, an aligned track out (lacing#178).                      |
| [`allen`](_autosummary/lacing.allen.html.md#module-lacing.allen)                   | Allen's 13 interval relations as pure predicates.                                                               |
| [`artifact`](_autosummary/lacing.artifact.html.md#module-lacing.artifact)             | Content-addressed artifact references.                                                                          |
| [`artifact_ref`](_autosummary/lacing.artifact_ref.html.md#module-lacing.artifact_ref)     | One spelling for a reference to an artifact: `artifact:[<store>/]<key>[@<sha256>]`.                             |
| [`artifact_store`](_autosummary/lacing.artifact_store.html.md#module-lacing.artifact_store) | Artifact store — a metadata catalog and a blob store behind one facade.                                         |
| [`bodies`](_autosummary/lacing.bodies.html.md#module-lacing.bodies)                 | Built-in body schemas.                                                                                          |
| [`cli`](_autosummary/lacing.cli.html.md#module-lacing.cli)                       | Command-line interface for lacing.                                                                              |
| [`derived`](_autosummary/lacing.derived.html.md#module-lacing.derived)               | Which body fields are *derived* from another field of the same object.                                          |
| [`digest`](_autosummary/lacing.digest.html.md#module-lacing.digest)                 | Content digests over an annotation's *value* — the freshness primitive.                                         |
| [`exhibit`](_autosummary/lacing.exhibit.html.md#module-lacing.exhibit)               | Artifact exhibit — render an annotation graph as a readable document.                                           |
| [`generator_id`](_autosummary/lacing.generator_id.html.md#module-lacing.generator_id)     | The grammar of `Provenance.was_generated_by`, and an advisory check of it.                                      |
| [`id_slug`](_autosummary/lacing.id_slug.html.md#module-lacing.id_slug)               | The federation's one **id-slug** rule: a traversal-safe path segment.                                           |
| [`locations`](_autosummary/lacing.locations.html.md#module-lacing.locations)           | Which body fields hold locations (urls, file paths).                                                            |
| [`model`](_autosummary/lacing.model.html.md#module-lacing.model)                   | Annotation envelope, references, and provenance.                                                                |
| [`oplog`](_autosummary/lacing.oplog.html.md#module-lacing.oplog)                   | Operation log for time-travel debug + audit.                                                                    |
| [`otel`](_autosummary/lacing.otel.html.md#module-lacing.otel)                     | Optional OpenTelemetry instrumentation for the lacing server.                                                   |
| [`processors`](_autosummary/lacing.processors.html.md#module-lacing.processors)         | Background processors — pluggable jobs that run against a store + op-log.                                       |
| [`quality`](_autosummary/lacing.quality.html.md#module-lacing.quality)               | Inter-annotator agreement and boundary metrics.                                                                 |
| [`registry`](_autosummary/lacing.registry.html.md#module-lacing.registry)             | The replacement rule shared by lacing's registries (lacing#19).                                                 |
| [`restrictions`](_autosummary/lacing.restrictions.html.md#module-lacing.restrictions)     | What a [`lacing.Restriction`](_autosummary/lacing.html.md#lacing.Restriction) means for one use (reeleehq/an#743). |
| [`schema`](_autosummary/lacing.schema.html.md#module-lacing.schema)                 | Body schema registry, JSON Schema export, and migrations.                                                       |
| [`store`](_autosummary/lacing.store.html.md#module-lacing.store)                   | Interval-keyed annotation stores.                                                                               |
| [`territory`](_autosummary/lacing.territory.html.md#module-lacing.territory)           | Territories: the vocabulary a `territory_excluded` restriction is written in.                                   |
| [`testing`](_autosummary/lacing.testing.html.md#module-lacing.testing)               | Test helpers that downstream packages can import (lacing#166).                                                  |
| [`tier`](_autosummary/lacing.tier.html.md#module-lacing.tier)                     | Tiers and the five ELAN stereotypes.                                                                            |
| [`time`](_autosummary/lacing.time.html.md#module-lacing.time)                     | Rational time and half-open intervals — the foundations.                                                        |
| [`tracks`](_autosummary/lacing.tracks.html.md#module-lacing.tracks)                 | High-level "track-shaped" facades on top of `lacing`.                                                           |
| [`worker`](_autosummary/lacing.worker.html.md#module-lacing.worker)                 | Optional Arq integration — queue processors through Redis.                                                      |


# _autosummary/lacing.adapters.html.md

# lacing.adapters

I/O adapter registry.

The core never imports a format module. Each adapter registers itself by
calling [`register_adapter()`](_autosummary/lacing.adapters.html.md#lacing.adapters.register_adapter) at import time. Users opt in by importing
the adapter module:

> from lacing.adapters import textgrid  # noqa: F401  — registers itself

Or by using the convenience top-level loaders that look up by extension or
`media_type`.

### Functions

| [`adapter_generator_id`](_autosummary/lacing.adapters.html.md#lacing.adapters.adapter_generator_id)(name[, version])         | The `was_generated_by` of what adapter `name` at `version` imports.                                         |
|------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------|
| [`dump`](_autosummary/lacing.adapters.html.md#lacing.adapters.dump)(store[, target])                         | Convenience: serialize `store` via the named adapter.                                                       |
| [`find_adapter`](_autosummary/lacing.adapters.html.md#lacing.adapters.find_adapter)(\*[, extension, media_type])     | Find an adapter by extension (case-insensitive) or media type.                                              |
| [`find_adapter_for_path`](_autosummary/lacing.adapters.html.md#lacing.adapters.find_adapter_for_path)(path)                   | Find an adapter by the extension of `path`, longest suffix first.                                           |
| [`get_adapter`](_autosummary/lacing.adapters.html.md#lacing.adapters.get_adapter)(name)                             | Look up an adapter by name.                                                                                 |
| [`load`](_autosummary/lacing.adapters.html.md#lacing.adapters.load)(source, \*[, format])                    | Convenience: dispatch `source` to the right adapter.                                                        |
| [`register_adapter`](_autosummary/lacing.adapters.html.md#lacing.adapters.register_adapter)(\*, name, load, dump[, ...]) | Register an adapter under `name`; returns its [`AdapterSpec`](_autosummary/lacing.adapters.html.md#lacing.adapters.AdapterSpec). |
| [`registered`](_autosummary/lacing.adapters.html.md#lacing.adapters.registered)()                                  | All currently registered adapters (in registration order).                                                  |

### Classes

| [`AdapterSpec`](_autosummary/lacing.adapters.html.md#lacing.adapters.AdapterSpec)(name, extensions, media_types, ...)   | Registered adapter for one format.   |
|----------------------------------------------------------------------------------------------------|--------------------------------------|

### *class* lacing.adapters.AdapterSpec(name, extensions, media_types, load, dump, body_schema_uris=tuple(), description='', version=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Registered adapter for one format.

`version` (semver) is the vintage of the adapter’s output shape: bump it
when what the adapter produces changes, so provenance can tell which
vintage produced an annotation.

#### *property* generator_id *: [GeneratorId](_autosummary/lacing.generator_id.html.md#lacing.generator_id.GeneratorId)*

`adapter:<name>[@<version>]`.

* **Type:**
  The provenance id of this adapter

### lacing.adapters.adapter_generator_id(name, version=None)

The `was_generated_by` of what adapter `name` at `version` imports.

```pycon
>>> str(adapter_generator_id("textgrid", "1.0.0"))
'adapter:textgrid@1.0.0'
>>> str(adapter_generator_id("textgrid"))
'adapter:textgrid'
```

* **Return type:**
  [`GeneratorId`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.GeneratorId)

### lacing.adapters.dump(store, target=None, `*`, format, \*\*kwargs)

Convenience: serialize `store` via the named adapter.

* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.find_adapter(`*`, extension=None, media_type=None)

Find an adapter by extension (case-insensitive) or media type.

* **Return type:**
  [`AdapterSpec`](_autosummary/lacing.adapters.html.md#lacing.adapters.AdapterSpec) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.find_adapter_for_path(path)

Find an adapter by the extension of `path`, longest suffix first.

A compound extension (`ep.chapters.json`, `task.labelstudio.json`)
is tried before its last part (`.json`), so a format registered under
`.chapters.json` wins over one registered under `.json`.

```pycon
>>> find_adapter_for_path("no_extension") is None
True
```

* **Return type:**
  [`AdapterSpec`](_autosummary/lacing.adapters.html.md#lacing.adapters.AdapterSpec) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.get_adapter(name)

Look up an adapter by name. Raises `KeyError` if missing.

* **Return type:**
  [`AdapterSpec`](_autosummary/lacing.adapters.html.md#lacing.adapters.AdapterSpec)

### lacing.adapters.load(source, `*`, format=None, \*\*kwargs)

Convenience: dispatch `source` to the right adapter.

If `format` is given, looks up by name. Otherwise, if `source` is a
path, infers from extension. Raises `ValueError` if it can’t pick.

* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)

### lacing.adapters.register_adapter(`*`, name, load, dump, extensions=(), media_types=(), body_schema_uris=(), description='', version=None, force=False)

Register an adapter under `name`; returns its [`AdapterSpec`](_autosummary/lacing.adapters.html.md#lacing.adapters.AdapterSpec).

Re-registering an equal spec is a no-op. A different spec under a taken
name raises ([`lacing.RegistryConflictError`](_autosummary/lacing.html.md#lacing.RegistryConflictError)) and replaces nothing, unless
`force` (see [`lacing.registry`](_autosummary/lacing.registry.html.md#module-lacing.registry)).

* **Return type:**
  [`AdapterSpec`](_autosummary/lacing.adapters.html.md#lacing.adapters.AdapterSpec)

### lacing.adapters.registered()

All currently registered adapters (in registration order).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`AdapterSpec`](_autosummary/lacing.adapters.html.md#lacing.adapters.AdapterSpec)]

### Modules

| [`annot`](_autosummary/lacing.adapters.annot.html.md#module-lacing.adapters.annot)                           | `.annot` portable file format adapter.                                       |
|---------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------|
| [`ass`](_autosummary/lacing.adapters.ass.html.md#module-lacing.adapters.ass)                               | ASS / SSA (Advanced SubStation Alpha) subtitle adapter, with karaoke timing. |
| [`eaf`](_autosummary/lacing.adapters.eaf.html.md#module-lacing.adapters.eaf)                               | ELAN EAF adapter (Max Planck Institute's annotation tool format).            |
| [`jams`](_autosummary/lacing.adapters.jams.html.md#module-lacing.adapters.jams)                             | JAMS (JSON Annotated Music Specification) adapter.                           |
| [`label_studio`](_autosummary/lacing.adapters.label_studio.html.md#module-lacing.adapters.label_studio)             | Label Studio JSON adapter.                                                   |
| [`lrc`](_autosummary/lacing.adapters.lrc.html.md#module-lacing.adapters.lrc)                               | LRC (`.lrc`) lyrics adapter: plain LRC and enhanced LRC with word timing.    |
| [`otio`](_autosummary/lacing.adapters.otio.html.md#module-lacing.adapters.otio)                             | OpenTimelineIO (OTIO) adapter — NLE / video editing interchange.             |
| [`podcast_chapters`](_autosummary/lacing.adapters.podcast_chapters.html.md#module-lacing.adapters.podcast_chapters)     | Podcasting 2.0 `podcast:chapters` JSON adapter.                              |
| [`podcast_transcript`](_autosummary/lacing.adapters.podcast_transcript.html.md#module-lacing.adapters.podcast_transcript) | Podcasting 2.0 `podcast:transcript` JSON adapter.                            |
| [`srt`](_autosummary/lacing.adapters.srt.html.md#module-lacing.adapters.srt)                               | SubRip (`.srt`) adapter.                                                     |
| [`textgrid`](_autosummary/lacing.adapters.textgrid.html.md#module-lacing.adapters.textgrid)                     | Praat TextGrid adapter.                                                      |
| [`web_annotation`](_autosummary/lacing.adapters.web_annotation.html.md#module-lacing.adapters.web_annotation)         | W3C Web Annotation Data Model adapter (JSON-LD).                             |
| [`webvtt`](_autosummary/lacing.adapters.webvtt.html.md#module-lacing.adapters.webvtt)                         | WebVTT (W3C TimedText) adapter.                                              |


# _autosummary/lacing.adapters.annot.html.md

# lacing.adapters.annot

`.annot` portable file format adapter.

The `.annot` file is a SQLite database with the schema defined in
`lacing.store.sqlite`. It’s the recommended portable handoff and archive
format (BACK-DOC §3.1: “SQLite-as-app-format” — Git-trackable,
email-attachable, single-file).

Unlike text-based adapters (TextGrid, WebVTT, JSON-LD), this one is
non-lossy: the full annotation envelope, references, body, body schema URI,
provenance, and confidence all round-trip exactly.

When loading, returns an in-memory `MemoryStore` for compatibility with
the rest of the adapter API. To open an `.annot` file as a *persistent*
store you can mutate, use `SqliteStore(path)` directly:

```pycon
>>> from lacing.store import SqliteStore
>>> store = SqliteStore("project.annot")
```

### Functions

| [`dump`](_autosummary/lacing.adapters.annot.html.md#lacing.adapters.annot.dump)(store[, target, overwrite])        | Write `store` as an `.annot` SQLite file.   |
|------------------------------------------------------------------------------------------|---------------------------------------------|
| [`load`](_autosummary/lacing.adapters.annot.html.md#lacing.adapters.annot.load)(source, \*[, persistent, migrate]) | Open an `.annot` file.                      |

### lacing.adapters.annot.dump(store, target=None, `*`, overwrite=True, \*\*\_kwargs)

Write `store` as an `.annot` SQLite file.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Source store. Can be any IntervalAnnotationStore.
  * **target** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Output path. None = return bytes.
  * **overwrite** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True (default), replace any existing file at `target`.
    If False and the file exists, raise `FileExistsError`. The file of
    `store` itself is never replaced: `ValueError`.
* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.annot.load(source, `*`, persistent=False, migrate=False, \*\*\_kwargs)

Open an `.annot` file.

* **Parameters:**
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike)) – Path to an `.annot` file. Bytes input is supported by
    writing to a temp file first.
  * **persistent** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, return an open `SqliteStore` (writes go to
    the file). If False (default), return a `MemoryStore` snapshot.
  * **migrate** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Opt-in to upgrading a file written at an older store
    `schema_version` on open (see [`lacing.store.migrations`](_autosummary/lacing.store.migrations.html.md#module-lacing.store.migrations)).
    A stale file otherwise refuses with
    [`SchemaMismatchError`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SchemaMismatchError) — same
    contract as `SqliteStore`. For **bytes** input the copy in
    the temp file is migrated regardless: it is not the caller’s
    file, and refusing to read bytes that cannot be re-pointed at
    the migration CLI would be a dead end.
* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)
* **Returns:**
  `MemoryStore` (default) or `SqliteStore` (if `persistent=True`).


# _autosummary/lacing.adapters.ass.html.md

# lacing.adapters.ass

ASS / SSA (Advanced SubStation Alpha) subtitle adapter, with karaoke timing.

An ASS file is a set of `[Section]` blocks; the timed text is in `[Events]`,
whose `Format:` line names the comma-separated fields of each event, the
text field last (so the text may hold commas):

```default
[Script Info]
ScriptType: v4.00+
PlayResX: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, ...
Style: Default,Arial,48,&H00FFFFFF,...

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:03.50,Default,,0,0,0,,Hello, {\i1}world{\i0}\Nline two
Dialogue: 0,0:00:04.00,0:00:06.00,Karaoke,,0,0,0,,{\k50}Ka{\kf40}ra{\ko60}o{\k50}ke
Comment: 0,0:00:07.00,0:00:08.00,Default,,0,0,0,,a note, not shown
```

Tiers and bodies (the `lines`/`words` names of lacing’s lyric tracks,
[`lacing.tracks.subtitle`](_autosummary/lacing.tracks.subtitle.html.md#module-lacing.tracks.subtitle), so ASS, LRC, SubRip and WebVTT convert into one
another out of the box):

- `lines` (stereotype `NONE`): one annotation per `Dialogue` event,
  body `annot://schema/ass-event/v1`:
  ```default
  {"text": str, "raw": str, "style": str, "fields": {name: str}, "index": int}
  ```

  `raw` is the text field verbatim, override tags and all; `text` is what
  it reads as: override blocks `{...}` removed, `\N` and `\n` as a
  newline, `\h` as a no-break space (U+00A0), and a vector drawing (the
  text between `{\p1}`, any `\p<n>` with `n > 0`, and `{\p0}`) as
  nothing, so a drawing-only event has an empty `text`. `style` is the
  `Style` field. `fields` holds every other field of the event (`Layer`, `Name`,
  `MarginL`, `MarginR`, `MarginV`, `Effect`, or `Marked` in SSA)
  verbatim, keyed by its name in the `Format:` line. `index` is the
  event’s position in `[Events]` (dialogues and comments counted together),
  which [`dump()`](_autosummary/lacing.adapters.ass.html.md#lacing.adapters.ass.dump) uses to write events back in file order, since a
  renderer resolves collisions in that order.
  **One tier for all styles, the style in the body**, rather than one tier per
  style: ASS styles are presentation, events of one style overlap freely, and
  one lines tier lets the words tier be `INCLUDED_IN` a single parent.
- `words` (stereotype `INCLUDED_IN` `lines`, only when some dialogue has
  karaoke tags): one annotation per karaoke syllable, body
  `annot://schema/ass-syllable/v1`
  `{"text": str, "karaoke": "k" | "K" | "kf" | "ko", "event": int,
  "ordinal": int}`.
  `text` is the syllable’s text (what follows its tag up to the next
  karaoke tag), stripped of blanks; `karaoke` the tag that timed it;
  `event` the `index` of its line; `ordinal` its place among that
  line’s syllables (from 0), which [`dump()`](_autosummary/lacing.adapters.ass.html.md#lacing.adapters.ass.dump) writes them back in, since
  times tie (`{\k0}`, syllables cut at the event’s end) and `\kt` can
  move a later syllable before an earlier one. A word body without
  `ordinal` (another source’s) is ordered by time. A syllable whose text
  is blank (a lead-in `{\k50}` pause, or 

  ```
  ``
  ```

  {k20} 

  ```
  ``
  ```

  ) is a gap, not a word.
- `comments` (stereotype `NONE`, only when the file has some): one
  annotation per `Comment` event, with the same body as a dialogue. Comment
  events are not shown by a renderer; they are kept (on their own tier, so
  that they are flagged and other formats’ writers can leave them out with
  `tier=`), and their karaoke tags are not read as syllables (Aegisub’s
  karaoke templater comments out the timed originals).
- `script` (stereotype `NONE`): **one** metadata annotation, a point at
  time 0, body `annot://schema/ass-script/v1`:
  ```default
  {"sections": [{"name": str | None, "lines": [str]}],
   "events": {"name": str, "position": int, "format": [str], "lines": [str]}}
  ```

  Every section but `[Events]` (`[Script Info]`, `[V4+ Styles]` or
  `[V4 Styles]`, `[Fonts]`, `[Graphics]`, `[Aegisub Project Garbage]`,
  anything else) with its non-blank lines verbatim, in file order (a `None`
  name holds lines before the first header); where `[Events]` stood among
  them; its `Format:` field names; and its other lines (`;` comments,
  `Picture:`, `Sound:`, `Movie:`, `Command:`) verbatim. [`dump()`](_autosummary/lacing.adapters.ass.html.md#lacing.adapters.ass.dump)
  writes all of this back. Inside `[Fonts]` and `[Graphics]` a bracketed
  line made only of uuencode characters is data, not a section header,
  unless it names a known section (`[EVENTS]`, `[Script Info]`, a styles
  section, `[Fonts]`, `[Graphics]`, in any case). `load(keep_sections=)`
  keeps only the named sections: `[Fonts]`/`[Graphics]` can be megabytes
  and `[Aegisub Project Garbage]` holds local file paths.

Karaoke:
: `{\k<cs>}`, `{\K<cs>}` (= `\kf`), `{\kf<cs>}` and `{\ko<cs>}`
  each start a syllable lasting `<cs>` centiseconds; syllables follow one
  another from the event start, so a syllable’s start is the event start
  plus the durations before it, exactly. `{\kt<cs>}` moves the start of
  the next syllable to `<cs>` after the event start (libass 0.17+). A
  decimal duration (`\k12.5`) is read exactly too. A tag with no value
  (`{\k}`) lasts 100 centiseconds (`\kt`: 0), as in libass; a
  negative or malformed one raises, naming the line. A syllable that runs
  past its event’s end is cut at the end (one that starts at or after it
  becomes a point there), so the words tier stays `INCLUDED_IN` the
  lines tier; its tag stays in `raw`.

Time discipline:
: Event times are strictly `H:MM:SS.cc`: exactly two centisecond digits,
  minutes and seconds below 60, so `0:00:01.5` and `0:60:00.00` raise
  (libass is laxer). They are integer centiseconds, read as integers and
  converted exactly to `RationalTime` at `rate` (default 1000; `rate`
  must hold the times exactly, a centisecond and any decimal karaoke
  duration, or loading raises `LossyTimeConversionError` naming the
  line). No float is
  involved. [`dump()`](_autosummary/lacing.adapters.ass.html.md#lacing.adapters.ass.dump) writes centiseconds: a finer time is **truncated**
  to the centisecond (the floor, for the non-negative times ASS holds), and
  karaoke durations are differences of truncated times, so truncation is
  monotone (every event keeps `start <= end`, syllables keep their order
  and never get a negative duration) and the times read back are exactly the
  truncated ones. A negative time raises `ValueError`.

dump:
: Writes `[Script Info]`, a styles section and `[Events]` from the
  script metadata when the store has it (`script_info=` when it has no
  `[Script Info]`, `default_style=`, Aegisub’s `Default`, when there
  are no styles, and `event_format=` when it has no `[Events]` format),
  then one `Dialogue:` per line and one `Comment:` per
  comment, ASS events in their `index` order, others after them by time.
  Any annotation with a time interval and a `text` body can be a line
  (by default the `lines` tier when it has text annotations, otherwise
  every top-level tier but the words and comments tiers, as the SubRip and
  WebVTT writers choose), so SubRip, WebVTT
  and LRC cues dump to ASS, their newlines written as `\N`. A line whose
  `raw` still reads as its `text` is written from `raw`, override tags
  kept; when the `text` was edited, the `text` wins and the tags are
  lost. Karaoke tags come from the word annotations inside a line (an ASS
  syllable goes back to its own event; any other word, an LRC word stamp
  for one, to the latest-starting line that holds it in time and in text,
  the rule LRC uses): when they are the syllables `raw` already encodes,
  `raw` is written as is; otherwise `raw`’s karaoke tags are replaced
  by `{\k..}` tags (the word’s own `karaoke` kind, `k` by default)
  placed before each word found in the text, in order, with an empty
  `{\k..}` filling a gap before a word and a word cut at the next one’s
  start. The text is never replaced by its words.

Lossy fields on dump:
: Provenance, confidence, schema URIs and tier metadata are dropped. Blank
  lines are not kept, and a `Format:` line is written with `", "`
  between names; `[Events]` lines other than events are written after its
  `Format:` line; an event field not in the target `Format:` is dropped
  (a missing one is written as Aegisub writes it empty: `0` for layer and
  margins, empty otherwise). A word no line holds, or one not found in its
  line’s text, is dropped; text between two words reads back as part of
  the earlier one. ASS has no escape: a `{...}` or a `\N`, `\n`,
  `\h` in a plain text (a SubRip `{\an8}`, say) is written through and
  reads back as an override block or a break. A comma or line break in a
  non-text field, or a line break in `raw`, cannot be written and raises
  `ValueError`.

Malformed input raises `ValueError` naming the line number: a line in
`[Events]` that is not `Key: value` or a `;` comment, a second or late
`Format:` line, a `Format:` without `Start`, `End` or `Text` last, an
event with too few fields, a bad time, an event ending before it starts, a
bad karaoke duration. Input with no `[Events]` section is not ASS and raises
too (an empty input included). `[Events]` without a `Format:` line uses
the default one (with `Layer`; with `Marked` under `[V4 Styles]`), as
libass does, and [`dump()`](_autosummary/lacing.adapters.ass.html.md#lacing.adapters.ass.dump) then writes it.

Sources: the format specification “Sub Station Alpha v4.00+ Script Format”
([http://www.tcax.org/docs/ass-specs.htm](http://www.tcax.org/docs/ass-specs.htm)), Aegisub’s override-tag reference
([https://aegisub.org/docs/latest/ass_tags/](https://aegisub.org/docs/latest/ass_tags/), for `\k`, `\K`, `\kf`,
`\ko`, `\N`, `\n`, `\h`), and libass’s reader
([https://github.com/libass/libass](https://github.com/libass/libass), `libass/ass.c` and
`libass/ass_parse.c`) for what real files do.

### Functions

| [`dump`](_autosummary/lacing.adapters.ass.html.md#lacing.adapters.ass.dump)(store[, target, tier, words_tier, ...])   | Write annotations as an ASS (v4.00+) script.                                                                                         |
|-------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------|
| [`load`](_autosummary/lacing.adapters.ass.html.md#lacing.adapters.ass.load)(source, \*[, rate, asset_id, ...])        | Parse an ASS/SSA file, or ASS bytes or text, into a `MemoryStore`.                                                                   |
| [`plain_text`](_autosummary/lacing.adapters.ass.html.md#lacing.adapters.ass.plain_text)(raw)                                | What an ASS text reads as: override blocks removed, `\N` and `\n` as a newline, `\h` as a no-break space, a `\p` drawing as nothing. |

### lacing.adapters.ass.dump(store, target=None, `*`, tier=None, words_tier='words', comments_tier='comments', script_info=('; Script generated by lacing', 'ScriptType: v4.00+'), default_style={'alignment': '2', 'backcolour': '&H00000000', 'borderstyle': '1', 'encoding': '1', 'fontname': 'Arial', 'fontsize': '20', 'marginl': '10', 'marginr': '10', 'marginv': '10', 'name': 'Default', 'outline': '2', 'outlinecolour': '&H00000000', 'primarycolour': '&H00FFFFFF', 'scalex': '100', 'scaley': '100', 'secondarycolour': '&H000000FF', 'shadow': '2', 'tertiarycolour': '&H00000000'}, event_format=('Layer', 'Start', 'End', 'Style', 'Name', 'MarginL', 'MarginR', 'MarginV', 'Effect', 'Text'), \*\*\_kwargs)

Write annotations as an ASS (v4.00+) script.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Source store. Lines are annotations with a time interval and a
    `text` body (an ASS dialogue, an LRC line, a SubRip or WebVTT
    cue, or any other); comments are those on `comments_tier`.
  * **target** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Output path. If None, returns bytes (UTF-8, no BOM, `\n`).
  * **tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The tier whose texts are the dialogue lines. None (the default)
    means the `lines` tier when the store has text annotations on
    it, and otherwise every top-level tier (one with no parent
    constraint, as the SubRip and WebVTT writers choose) but
    `words_tier` and `comments_tier`.
  * **words_tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Tier whose annotations are written as karaoke tags.
  * **comments_tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Tier whose annotations are written as `Comment:`.
  * **script_info** ([`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – The `[Script Info]` lines written when the store has
    no ASS script metadata, or it has no such section.
  * **default_style** ([`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – The style written when the styles section has no
    `Style:` line: field values keyed by lowercased `Format:`
    name (`"0"` for a missing field); its `name` is also the
    style of every non-ASS line. Aegisub’s `Default` by default.
  * **event_format** ([`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – The `[Events]` `Format:` field names written when
    the store has no ASS script metadata (`Start`, `End` and
    `Text` last required; raises `ValueError` otherwise).
* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.ass.load(source, `*`, rate=1000, asset_id='ass:unspecified', attribution='anonymous', tier='lines', words_tier='words', comments_tier='comments', script_tier='script', encoding=None, keep_sections=None, \*\*\_kwargs)

Parse an ASS/SSA file, or ASS bytes or text, into a `MemoryStore`.

Dialogue events go on `tier`, their karaoke syllables on `words_tier`,
comment events on `comments_tier`, the script’s other sections on one
annotation on `script_tier` (see the module docstring).

* **Parameters:**
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike)) – Bytes (see `encoding`), a path, or inline text. A
    `str` naming an existing file is read from it (even one named
    `"[Group] Show - 01.ass"`); any other `str` is inline text.
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Rate of every `RationalTime` produced; must hold a centisecond
    (and any decimal karaoke duration) exactly.
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The `MediaRef.asset_id` the events annotate.
  * **attribution** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `Provenance.was_attributed_to` of every annotation.
  * **tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the lines (dialogue) tier.
  * **words_tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the karaoke syllable tier (created only when
    there are syllables).
  * **comments_tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the comment-event tier (created only when
    there are comments).
  * **script_tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the script-metadata tier.
  * **encoding** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Text encoding of a file or of bytes. `None` sniffs a BOM
    (UTF-8, UTF-16, UTF-32) and otherwise reads UTF-8; name one
    (`"cp1252"`) for an older file without a BOM.
  * **keep_sections** ([`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Names of the non-`[Events]` sections the `script`
    annotation keeps verbatim (case-insensitive, e.g.
    `("Script Info", "V4+ Styles")`); `None` (the default) keeps
    them all. `[Fonts]` and `[Graphics]` can be megabytes of
    uuencoded data, and `[Aegisub Project Garbage]` holds local file
    paths, so name what you need before storing or sharing the result.
    [`dump()`](_autosummary/lacing.adapters.ass.html.md#lacing.adapters.ass.dump) writes defaults for a dropped `[Script Info]` or
    styles section.
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – On malformed input, naming the line number, and on input
      with no `[Events]` section. A `rate` that cannot hold a time
      or a karaoke duration raises `LossyTimeConversionError` (a
      `ValueError`) naming the line too.
* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)

### lacing.adapters.ass.plain_text(raw)

What an ASS text reads as: override blocks removed, `\N` and `\n`
as a newline, `\h` as a no-break space, a `\p` drawing as nothing.

```pycon
>>> plain_text(r"Hello, {\i1}world{\i0}\Nline\htwo")
'Hello, world\nline\xa0two'
>>> plain_text(r"{\p1}m 0 0 l 100 0 100 100{\p0}Sign")
'Sign'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/lacing.adapters.eaf.html.md

# lacing.adapters.eaf

ELAN EAF adapter (Max Planck Institute’s annotation tool format).

EAF is the canonical format for tier-hierarchy annotation. Every Phase 0
adapter modeled flat tiers; this is the first that exercises lacing’s
stereotype constraint model end-to-end (TIME_SUBDIVISION, INCLUDED_IN,
SYMBOLIC_SUBDIVISION, SYMBOLIC_ASSOCIATION). See ANN-DOC §B and OSS-DOC
tier-2.4.

## Mapping

EAF                                    ↔ lacing
`TIER_ID`                            ↔ `Tier.name`
`PARENT_REF`                         ↔ `Tier.parent`
`LINGUISTIC_TYPE_REF` + `CONSTRAINTS` ↔ `Tier.stereotype`
`ALIGNABLE_ANNOTATION`               ↔ `Annotation` with `MediaRef`
`ANNOTATION_VALUE`                   ↔ `body['text']`
`MEDIA_DESCRIPTOR / MEDIA_URL`       ↔ `MediaRef.asset_id` (when present)

## Time

EAF stores ALL times as integer milliseconds (the format requires it).
We map directly to `RationalTime(ms, rate=1000)` — exact, no floats.
Pass `rate=` to re-quantize to a different project rate (must be
exact; raises `LossyTimeConversionError` otherwise).

## Lossy on dump

- ELAN provenance is at the document level (`AUTHOR`, `DATE`); per-
  annotation provenance and confidence are dropped.
- `REF_ANNOTATION` (annotations referencing parent annotations rather
  than time slots) is **not yet supported**; the loader emits
  `ALIGNABLE_ANNOTATION` data only. Round-trip of REF annotations is
  Phase 2 work.
- `CV_REF` controlled vocabularies are not preserved.
- The ELAN `default` empty tier and `default-lt` linguistic type
  (auto-created by pympi) are filtered out on load if they have no
  annotations.

Spec: [https://www.mpi.nl/tools/elan/EAFv3.0.xsd](https://www.mpi.nl/tools/elan/EAFv3.0.xsd)

### Functions

| [`dump`](_autosummary/lacing.adapters.eaf.html.md#lacing.adapters.eaf.dump)(store[, target, pretty, media_url])   | Write annotations as an ELAN EAF file.      |
|---------------------------------------------------------------------------------------------|---------------------------------------------|
| [`load`](_autosummary/lacing.adapters.eaf.html.md#lacing.adapters.eaf.load)(source, \*[, rate, asset_id, ...])    | Load an ELAN EAF file into a `MemoryStore`. |

### lacing.adapters.eaf.dump(store, target=None, `*`, pretty=True, media_url=None, \*\*\_kwargs)

Write annotations as an ELAN EAF file.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Source store. Only annotations with `MediaRef` and a
    non-None interval are exported.
  * **target** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Output path. None = return bytes.
  * **pretty** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Pretty-print XML (default True).
  * **media_url** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Optional `MEDIA_URL` for `MEDIA_DESCRIPTOR`. If
    None and the store has annotations, use the first MediaRef’s
    `asset_id`.
* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.eaf.load(source, `*`, rate=24000, asset_id=None, attribution='anonymous', drop_default_tier=True, \*\*\_kwargs)

Load an ELAN EAF file into a `MemoryStore`.

* **Parameters:**
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike)) – Path or bytes containing EAF XML.
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Quantization rate (default `DEFAULT_RATE`). EAF times are
    milliseconds; conversions must be exact.
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Override media reference. None = use the first
    `MEDIA_DESCRIPTOR/MEDIA_URL` from the EAF, or the default.
  * **attribution** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `Provenance.was_attributed_to` value.
  * **drop_default_tier** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True (default), filter out the empty
    `default` tier auto-created by pympi.
* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)


# _autosummary/lacing.adapters.jams.html.md

# lacing.adapters.jams

JAMS (JSON Annotated Music Specification) adapter.

JAMS is the standard MIR (Music Information Retrieval) annotation format.
Each `Annotation` carries a *namespace* (`chord`, `beat`, `key`,
`segment_open`, `tag_open`, …) that defines the type of its
observations. We map JAMS namespaces to lacing **tiers**, observations to
`Annotation` rows, and each observation’s typed `value` into the lacing
body envelope.

## Mapping

JAMS                                ↔ lacing
`Annotation.namespace`            ↔ `Tier.name`
`Observation.time, .duration`     ↔ `MediaRef.interval` (half-open)
`Observation.value`               ↔ `body['value']` (namespace-typed)
`Observation.confidence`          ↔ `Annotation.confidence`
`annotation_metadata.annotator`   ↔ `Provenance.was_attributed_to`
`file_metadata.identifiers/title` ↔ `MediaRef.asset_id`

## Body schema

We use a single generic body schema URI:

> annot://schema/jams-observation/v1

with shape `{"value": <namespace-typed>, "namespace": <str>}`. Registering
namespace-specific Pydantic body schemas (one per JAMS namespace) is left to
downstream packages — JAMS namespaces are extensible and we don’t want the
adapter to impose a fixed catalog.

## Time

JAMS times are float seconds. We convert at the parse boundary via
`Fraction(repr(...))` to recover exact rational values. Default rate is
`DEFAULT_RATE` (24000); pass `rate=` to use a different project rate.
`LossyTimeConversionError` is raised if any observation can’t be exactly
represented.

## Lossy on dump

- Per-annotation provenance beyond `annotator` (`was_derived_from`,
  `was_generated_by`, `activity`) is dropped — JAMS has no
  corresponding fields.
- `body['note']` and other extra body fields are dropped: only
  `body['value']` round-trips.
- File-level `identifiers` and `title` are populated from the first
  annotation’s `MediaRef.asset_id` if available.

Spec: [https://jams.readthedocs.io/](https://jams.readthedocs.io/)

### Functions

| [`dump`](_autosummary/lacing.adapters.jams.html.md#lacing.adapters.jams.dump)(store[, target, title, artist, duration])   | Serialize `store` as a JAMS file.               |
|---------------------------------------------------------------------------------------------------|-------------------------------------------------|
| [`load`](_autosummary/lacing.adapters.jams.html.md#lacing.adapters.jams.load)(source, \*[, rate, asset_id, attribution])  | Load a JAMS file or bytes into a `MemoryStore`. |

### lacing.adapters.jams.dump(store, target=None, `*`, title='', artist='', duration=None, \*\*\_kwargs)

Serialize `store` as a JAMS file.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Source store. Only annotations with a `MediaRef` interval
    and a `body['value']` are exported.
  * **target** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Output path. None = return bytes.
  * **title** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `file_metadata.title` value.
  * **artist** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `file_metadata.artist` value.
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `file_metadata.duration` (seconds). If None, computed
    as the maximum end-time across all annotations.
* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.jams.load(source, `*`, rate=24000, asset_id=None, attribution=None, \*\*\_kwargs)

Load a JAMS file or bytes into a `MemoryStore`.

* **Parameters:**
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike)) – Path or bytes containing JAMS JSON.
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Quantization rate.
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Override media reference. None = derive from
    `file_metadata.identifiers` or `title`.
  * **attribution** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Override per-annotation attribution. None = use each
    annotation’s own annotator/curator.
* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)


# _autosummary/lacing.adapters.label_studio.html.md

# lacing.adapters.label_studio

Label Studio JSON adapter.

Label Studio is a popular labeling tool whose canonical export shape is
a JSON array of *tasks*, each with one or more *annotations* containing
typed *results*. We focus on time-interval results (the `Audio`,
`Video`, and `TimeSeries` labeling controls) since lacing is an
interval-annotation system.

## Mapping

Label Studio                                ↔ lacing
`data.audio` / `data.video` / `data.url` ↔ `MediaRef.asset_id`
`result.from_name`                        ↔ `Tier.name`
`result.value.{start, end}` (seconds)     ↔ `MediaRef.interval`
`result.value.labels` (list of strings)   ↔ `body['labels']`
`annotation.completed_by` (or `user`)   ↔ `Provenance.was_attributed_to`
`result.origin` (“prediction”/…)        → `confidence` heuristic
`result.id`                               → preserved in body
`result.type`                             → preserved in body

## Lossy on dump

- Per-result Label Studio metadata (`image_rotation`,
  `original_width`, etc.) is dropped — they’re irrelevant for time
  intervals.
- Predictions vs annotations distinction is collapsed: lacing tracks
  AI vs human via `confidence` and `provenance.was_generated_by`,
  and we set Label Studio’s `origin` to `manual` on dump.
- Multi-annotator support: only one annotation per task is emitted on
  dump (the first), since lacing’s per-annotation provenance fits
  Label Studio’s per-task `annotations` list awkwardly.

Spec: [https://labelstud.io/guide/export.html](https://labelstud.io/guide/export.html)

### Functions

| [`dump`](_autosummary/lacing.adapters.label_studio.html.md#lacing.adapters.label_studio.dump)(store[, target, pretty])                   | Serialize `store` as a Label Studio JSON export.      |
|--------------------------------------------------------------------------------------------------|-------------------------------------------------------|
| [`load`](_autosummary/lacing.adapters.label_studio.html.md#lacing.adapters.label_studio.load)(source, \*[, rate, asset_id, attribution]) | Load a Label Studio JSON export into a `MemoryStore`. |

### lacing.adapters.label_studio.dump(store, target=None, `*`, pretty=True, \*\*\_kwargs)

Serialize `store` as a Label Studio JSON export.

Annotations are grouped by `MediaRef.asset_id` — each asset becomes
one task with a single `annotations[0]` entry collecting every
region. `confidence < 0.5` flips the result into Label Studio’s
`predictions` slot rather than `annotations`.

* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.label_studio.load(source, `*`, rate=24000, asset_id=None, attribution=None, \*\*\_kwargs)

Load a Label Studio JSON export into a `MemoryStore`.

* **Parameters:**
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike)) – Path, bytes, or JSON string. Accepts both an array of
    tasks and a single task dict.
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Quantization rate.
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Override the resolved asset for every annotation.
  * **attribution** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Override per-annotation attribution.
* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)


# _autosummary/lacing.adapters.lrc.html.md

# lacing.adapters.lrc

LRC (`.lrc`) lyrics adapter: plain LRC and enhanced LRC with word timing.

An LRC file is a list of time-tagged lyric lines, plus ID tags:

```default
[ar:Some Artist]
[ti:Some Title]
[length: 3:20]
[offset:+250]
[00:12.00]I came down to the river
[00:15.30][01:02.00]chorus, sung twice
[00:18.75]<00:18.75>Word <00:19.10>by <00:19.40>word
```

Tiers and bodies (the names lacing’s lyric tracks already use,
[`lacing.tracks.subtitle`](_autosummary/lacing.tracks.subtitle.html.md#module-lacing.tracks.subtitle)):

- `lines` (stereotype `NONE`): one annotation per time tag, body
  `annot://schema/lyric-line/v1` `{"text": str}`. A line with several time
  tags (`[00:15.30][01:02.00]chorus`) becomes one annotation per tag, all
  with the same text. Leading and trailing blanks of the text are stripped; a
  tag with no text (`[01:30.00]`) is a line with text `""`, the usual LRC
  way to clear the display. Lines may overlap (see the end times below).
- `words` (stereotype `INCLUDED_IN` `lines`, only when the file has word
  stamps): one annotation per `<mm:ss.xx>word` segment, body
  `annot://schema/word/v1` `{"text": str}`. Text before a line’s first word
  stamp is a word starting at the line’s time; a stamp followed only by blanks
  ends the previous word without starting one. LRC has no escape, so a literal
  `<mm:ss.xx>` inside lyric text is read as a word stamp.
- `tags` (stereotype `NONE`, only when the file has ID tags): **one**
  metadata annotation, a point at time 0, body `annot://schema/lrc-tags/v1`
  `{"tags": [{"key": str, "value": str}, ...]}`, every ID tag in file order
  with its key and value exactly as written (`[length: 3:20]` keeps the value
  `" 3:20"`). [`dump()`](_autosummary/lacing.adapters.lrc.html.md#lacing.adapters.lrc.dump) writes these tags back verbatim, one per row. They
  live on one annotation rather than in every line body because they describe
  the file, not a line, and so that a store from another format (SubRip,
  WebVTT) dumps without inventing any.

End times (LRC has none):
: A line ends where the next *later* line starts (lines sharing a start, as
  in bilingual files, all end at the next later start). The last line ends
  at `[length:]` when the file gives one at or after its start, else it is
  a point (`start == end`); a `[length:]` before the last line is only a
  hint and is ignored. A word ends at the next word stamp of its line, or,
  for the last word, at its line’s end (a point when that end is before the
  word starts, as in a last line that is itself a point). When a line has
  several time tags, its word stamps (absolute times) are read once, against
  the latest of those tags at or before the first word stamp (the first tag
  if none). That line is then widened to hold its words, since the words
  tier is `INCLUDED_IN` the lines tier: it starts at its first word when
  that word is stamped before the line’s tag, and it ends at its last word
  when that word is sung past the next line’s start (karaoke files do both).
  A widened line overlaps its neighbours.

Offset:
: `[offset:+/-ms]` shifts every line and word time; `+` makes lyrics
  appear *sooner*, so a time is the tag minus the offset. The primary source
  is ffmpeg’s LRC demuxer (`libavformat/lrcdec.c`:
  `sub->pts = ts_start - lrc->ts_offset`); Wikipedia agrees
  ([https://en.wikipedia.org/wiki/LRC_(file_format](https://en.wikipedia.org/wiki/LRC_(file_format)): “with `+` causing
  lyrics to appear sooner”). It applies to the whole file wherever the tag
  stands; `[length:]` is a media duration and is not shifted; an empty
  `[offset:]` is 0. A time the offset makes negative (`[offset:+500]`
  with a `[00:00.00]Artist - Title` line, a common file) is clamped to 0
  where ffmpeg lets the negative time through; the clamped time is \*\*not
  exact\*\*, and it dumps as the offset itself (`[00:00.50]`). On dump the
  offset tag is written back and the times are shifted back by it, so a file
  with an offset round-trips.

Time discipline:
: Tags are `[mm:ss.xx]` or `[mm:ss.xxx]` (`.`, `,` or `:` before
  the fraction; one to three fraction digits are read as a decimal fraction
  of a second, and `[mm:ss]` is a whole second). Every time is parsed as
  integer milliseconds and converted exactly to `RationalTime` at `rate`
  (default 1000; it must hold a millisecond, or loading raises
  `LossyTimeConversionError`), via `lacing.adapters._cues`. No float
  is involved. [`dump()`](_autosummary/lacing.adapters.lrc.html.md#lacing.adapters.lrc.dump) writes centiseconds by default
  (`precision="cs"`, `[mm:ss.xx]`, what LRC players expect) or
  milliseconds (`precision="ms"`). Finer times are **truncated** (the
  floor, for the non-negative times LRC holds): truncation is monotone, so
  written lines and word stamps keep their order.

Lossy fields on dump:
: End times are not written (except that `[length:]` tags pass through,
  and a word’s end is stamped when it is not implied), so a line’s end
  becomes the next line’s start (or its last word’s end); gaps between lines
  are lost. Provenance, confidence, schema URIs and tier metadata are
  dropped. A line’s text, and a word’s, is written on one line: a multi-line
  text (a SubRip cue) has its lines joined by a space, blank ones dropped.
  By default (`tier=None`) the lines are the `lines` tier when the store
  has text annotations on it, and otherwise every annotation with a time
  interval and a `text` body on any tier but the words tier, so SubRip and
  WebVTT cues dump to LRC. Word annotations on the words tier become word
  stamps in the line that holds them (among the lines whose interval
  contains the word, the one starting latest); a word no line holds is
  dropped, and so is a word the line’s text does not contain (in order):
  the line’s text is always written as it is, never replaced by its words.
  Text between two words is read back as part of the earlier word, and text
  before the first word as a word of its own. A word overlapping the next
  one is cut at the next word’s start. A line text that itself starts with
  a `[mm:ss.xx]` clock reads back as another time tag.

Lenient input, as ffmpeg’s demuxer is: a line with no leading time tag or ID
tag (stray text, a bare `[Chorus]`) is skipped; after a line’s first time
tag, the first bracket that is not a clock (`[00:01.00][2x] la`) starts the
text; several ID tags may share a line (`[ar:A][ti:T]`). Malformed input
raises `ValueError` naming the line number: a line whose first bracket
claims to be a time (`[` digits `:`) but is not a valid clock; a bad word
stamp; a bad `[offset:]` or `[length:]` value, or either tag twice; text
after ID tags; word stamps going backwards.

### Functions

| [`dump`](_autosummary/lacing.adapters.lrc.html.md#lacing.adapters.lrc.dump)(store[, target, tier, words_tier, ...])   | Write annotations as LRC (enhanced LRC when there are words).   |
|-------------------------------------------------------------------------------------------------|-----------------------------------------------------------------|
| [`load`](_autosummary/lacing.adapters.lrc.html.md#lacing.adapters.lrc.load)(source, \*[, rate, asset_id, ...])        | Parse an LRC file, or LRC bytes or text, into a `MemoryStore`.  |

### lacing.adapters.lrc.dump(store, target=None, `*`, tier=None, words_tier='words', precision='cs', \*\*\_kwargs)

Write annotations as LRC (enhanced LRC when there are words).

ID tags (from `annot://schema/lrc-tags/v1` annotations) come first,
verbatim; then one `[mm:ss.xx]text` row per line, sorted by start then
end; word annotations on `words_tier` become `<mm:ss.xx>` stamps in
the line holding them. With an `[offset:]` tag, times are shifted back
by it, so that loading applies it again.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Source store. Lines are annotations with a time interval and a
    `text` body (an LRC line, a SubRip or WebVTT cue, or any other).
  * **target** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Output path. If None, returns bytes (UTF-8, no BOM, `\n`).
  * **tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The tier whose texts are the lines. None (the default) means the
    `lines` tier when the store has text annotations on it (so a
    phones or notes tier beside it is not written as lyrics), and
    otherwise every tier but `words_tier`.
  * **words_tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Tier whose annotations are written as word stamps.
  * **precision** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"cs"` (`[mm:ss.xx]`, default) or `"ms"`
    (`[mm:ss.xxx]`); finer times are truncated.
* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.lrc.load(source, `*`, rate=1000, asset_id='lrc:unspecified', attribution='anonymous', tier='lines', words_tier='words', tags_tier='tags', encoding=None, \*\*\_kwargs)

Parse an LRC file, or LRC bytes or text, into a `MemoryStore`.

Lines go on `tier`, word stamps on `words_tier`, ID tags on one
annotation on `tags_tier` (see the module docstring for end times and
the offset sign).

* **Parameters:**
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike)) – Bytes (UTF-8, BOM tolerated), a path, or inline text. A
    `str` naming an existing file is read from it (even one named
    `"[Group] Song.lrc"`); any other `str` is inline text.
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Rate of every `RationalTime` produced; must hold a millisecond.
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The `MediaRef.asset_id` the lyrics annotate.
  * **attribution** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `Provenance.was_attributed_to` of every annotation.
  * **tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the lines tier.
  * **words_tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the words tier (created only for enhanced LRC).
  * **tags_tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the ID-tag tier (created only when there are tags).
  * **encoding** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Text encoding of a file or of bytes. `None` sniffs a BOM
    (UTF-8, UTF-16, UTF-32) and otherwise reads UTF-8; name one
    (`"cp1252"`) for a file without a BOM.
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – On malformed input, naming the line number.
* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)


# _autosummary/lacing.adapters.otio.html.md

# lacing.adapters.otio

OpenTimelineIO (OTIO) adapter — NLE / video editing interchange.

OTIO is the Academy Software Foundation’s standard for video timeline
interchange. Per OSS-DOC, lacing’s `RationalTime` design is directly
inspired by OTIO’s — this adapter is the place where that parity pays
off.

## Mapping

OTIO                                     ↔ lacing
`Timeline`                             ↔ a project (one OTIO file = one store)
`Track`                                ↔ a tier (track `name` becomes tier name)
`Clip`                                 ↔ `Annotation` (interval = source_range

> offset onto the track timeline)

`Clip.media_reference.target_url`      ↔ `MediaRef.asset_id`
`Marker` (on Track or Clip)            ↔ point `Annotation`
`Clip.metadata` / `Marker.metadata`  ↔ `body['otio_metadata']`
`MarkerColor`                          ↔ `body['color']`

## Time

OTIO `RationalTime` has lacing’s `(value, rate)` shape but stores both
members as doubles. No time crosses this adapter as float seconds
(lacing#134):

- **dump** writes each lacing time with its own integers,
  `opentime.RationalTime(value=t.value, rate=t.rate)`. Gap and clip
  durations are computed exactly, at the least common multiple of the
  rates involved, so a 48 kHz or `30000`-rate NTSC timeline survives.
  Integers at or above 2\*\*53 are not exact as doubles and raise
  `LossyTimeConversionError`.
- **load** turns each OTIO double into an exact `Fraction` once, at the
  boundary (`_otio_double_to_fraction()`): an integral double is that
  integer; otherwise the rational closest to it with denominator at most
  `1001` whose nearest double *is* that double, which recovers values
  such as `1/3` and NTSC rates written as `24000/1001`
  (`23.976023976023978`); failing that, the double’s exact binary value.
  Track positions accumulate as `Fraction` seconds and are quantised once
  to the requested `rate` with `RationalTime.from_seconds`, which raises
  `LossyTimeConversionError` when a time is not exact at that rate (it
  never rounds).

## Lossy on dump

- Per-annotation provenance (`was_attributed_to`, `was_derived_from`)
  is dropped — OTIO carries no per-clip annotator field.
- Confidence is dropped — OTIO has no equivalent.
- Track effects + transitions are dropped — out of lacing’s scope.
- Clips are emitted with an `ExternalReference` whose `target_url`
  is the `MediaRef.asset_id`.

Spec: [https://opentimelineio.readthedocs.io/](https://opentimelineio.readthedocs.io/)

### Functions

| [`dump`](_autosummary/lacing.adapters.otio.html.md#lacing.adapters.otio.dump)(store[, target, name])                     | Serialize `store` as an OTIO file.           |
|--------------------------------------------------------------------------------------------------|----------------------------------------------|
| [`load`](_autosummary/lacing.adapters.otio.html.md#lacing.adapters.otio.load)(source, \*[, rate, asset_id, attribution]) | Load an OTIO file/JSON into a `MemoryStore`. |

### lacing.adapters.otio.dump(store, target=None, `*`, name='lacing', \*\*\_kwargs)

Serialize `store` as an OTIO file.

Each tier becomes one Track. Annotations whose body has
`kind=='marker'` are emitted as `Marker``s on the track at their
interval start. Annotations whose body has ``kind=='clip'` (or no
explicit kind) become Clips with `ExternalReference` to the
`asset_id` and `source_range` matching the lacing interval.

#### NOTE
lacing intervals are absolute positions; OTIO clips are
sequential within a track. We sort + place clips back-to-back per
tier; gaps between intervals become explicit `Gap` items.

* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.otio.load(source, `*`, rate=24000, asset_id=None, attribution='anonymous', \*\*\_kwargs)

Load an OTIO file/JSON into a `MemoryStore`.

Each track becomes a tier. Each clip becomes one `Annotation` with
`MediaRef` pointing at the clip’s media reference (or the
`asset_id` override). Markers on the timeline or on a clip become point
`Annotation``s on a ``markers` tier; markers on a track stay on that
track’s tier, which is where [`dump()`](_autosummary/lacing.adapters.otio.html.md#lacing.adapters.otio.dump) writes a tier’s points.

* **Parameters:**
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike)) – Path or bytes containing OTIO JSON.
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Rate of the loaded times. Every OTIO time must be exact at
    it; otherwise `LossyTimeConversionError` is raised.
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Override media reference for every clip. None = use
    each clip’s own `media_reference.target_url`.
  * **attribution** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `Provenance.was_attributed_to` value.
* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)


# _autosummary/lacing.adapters.podcast_chapters.html.md

# lacing.adapters.podcast_chapters

Podcasting 2.0 `podcast:chapters` JSON adapter.

The JSON chapters format of the Podcast Namespace (version 1.2): a version,
optional episode fields, and a list of chapters, each with a start time and
optional end time, title, image, link, table-of-contents flag and location:

```default
{
  "version": "1.2.0",
  "author": "John Doe",
  "title": "Episode 7 - Making Progress",
  "chapters": [
    {"startTime": 0, "title": "Intro"},
    {"startTime": 168, "title": "Hearing Aids", "img": "https://example.com/a.jpg"},
    {"startTime": 4826, "toc": false,
     "location": {"name": "Eiffel Tower, Paris", "geo": "geo:48.858093,2.294694"}}
  ]
}
```

Spec: “JSON Chapters Format”, version 1.2,
[https://github.com/Podcastindex-org/podcast-namespace/blob/main/docs/examples/chapters/jsonChapters.md](https://github.com/Podcastindex-org/podcast-namespace/blob/main/docs/examples/chapters/jsonChapters.md),
referenced by the `<podcast:chapters>` tag,
[https://github.com/Podcastindex-org/podcast-namespace/blob/main/docs/tags/chapters.md](https://github.com/Podcastindex-org/podcast-namespace/blob/main/docs/tags/chapters.md).

Tiers and bodies:

- `chapters` (stereotype `NONE`; override with `tier=`): one annotation
  per chapter, body `annot://schema/podcast-chapter/v1`: every field of the
  chapter object except `startTime` and `endTime`, with its value and in
  file order (`title`, `img`, `url`, `toc`, `location`, and any
  field the spec does not name, such as the `value` of the spec’s complex
  example), so a chapter round-trips to the same JSON value (see “Numbers”).
  A `null` `title`, `img`, `url`, `toc` or `location` is an
  absent one: it is left out on load, and the dump leaves it out too.
  `"end_inferred": true` is added when the chapter had no `endTime` (a
  chapter that already has a field of that name is refused).
- `episode` (stereotype `NONE`; override with `episode_tier=`):
  **one** metadata annotation, a point at time 0, body
  `annot://schema/podcast-chapters-episode/v1`
  `{"version": str | None, "fields": {...}}`, where `fields` holds every
  other top-level field (`author`, `title`, `podcastName`,
  `description`, `fileName`, `waypoints`, and any unnamed one) with
  its value and in file order. These describe the file, not a chapter, so they live on
  one annotation rather than in every chapter body, the way the LRC adapter
  keeps its ID tags; a store from another format dumps without inventing any.

End times:
: `endTime` is optional, and `null` is the same as absent. A chapter
  without one ends where the next *later*
  chapter starts (chapters sharing a start all end at the next later
  start), whatever the order of the file (the spec assumes ascending
  `startTime`); the last chapter is a point (`start == end`).
  [`dump()`](_autosummary/lacing.adapters.podcast_chapters.html.md#lacing.adapters.podcast_chapters.dump) leaves `endTime` out again for a chapter whose end was
  inferred and is still the one a reader would infer, and writes it
  otherwise, so a file round-trips and an edited end is kept.

Time discipline:
: Times are JSON numbers of seconds (“float precision” in the spec). They
  are read as exact `Decimal` values (`json.loads(...,
  parse_float=Decimal)`, never `float`), then converted exactly to
  `RationalTime`. With `rate=None` (the default) the rate is the
  smallest power of ten, at least 1000, that holds every time in the file
  exactly: `1.001` is `RationalTime(1001, 1000)`, and `0.0000625` or
  `0.30000000000000004` raise the rate rather than lose precision. An
  explicit `rate` that cannot hold a time raises
  `LossyTimeConversionError` naming the chapter and the rate that would
  hold every time. On dump a time is written as an exact decimal when it
  has a terminating expansion, else truncated to the millisecond, which
  keeps the order of times (see
  `lacing.adapters._podcast.seconds_number()`).

Numbers:
: A number that is not a time is kept as the nearest `float` and written
  back as that value (`1.50` is written `1.5`; a PHP-style
  `48.858092999999997` becomes `48.858093`, as any JSON reader reads it).
  `NaN`, `Infinity` and `1e400` (not finite) are refused on load,
  naming the chapter and the field. Bodies stay plain JSON, which a SQLite store
  or the server needs.

Lossy fields on dump:
: Provenance, confidence, schema URIs and tier metadata are dropped. The
  `version` is the episode annotation’s, else `1.2.0`. Without `tier=`,
  the annotations written as chapters are those with the chapter body
  schema; with `tier=`, every annotation of that tier with a time interval
  and an object body, its `title` taken from a string `title` field, else
  from a string `text` field (a WebVTT chapters track, a SubRip cue).
  Chapters are written in start, then end, order. Top-level fields are
  written before `chapters`.

Media type and extension:
: The spec says a chapters file “should be served with a Content-type of
  ‘application/json+chapters’”, which this adapter registers. It does not
  register the generic `application/json`. Its extension is the compound
  `.chapters.json`; a bare `.json` stays with the W3C Web Annotation
  adapter.

Malformed input raises `ValueError` naming the chapter index
(`chapters[3]`): a document that is not a JSON object, `chapters` missing
or not a list, a chapter that is not an object, a `startTime` or
`endTime` that is not a number, negative or not finite, an `endTime`
before its `startTime`, a `title`, `img` or `url` that is not a
string, a `toc` that is not a boolean, a `location` that is not an
object, a number a float cannot hold exactly, or a non-string `version`.

### Functions

| [`dump`](_autosummary/lacing.adapters.podcast_chapters.html.md#lacing.adapters.podcast_chapters.dump)(store[, target, tier])                       | Write annotations as podcast chapters JSON.                             |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| [`load`](_autosummary/lacing.adapters.podcast_chapters.html.md#lacing.adapters.podcast_chapters.load)(source, \*[, rate, rounding, asset_id, ...]) | Parse a podcast chapters JSON file, bytes or text into a `MemoryStore`. |

### lacing.adapters.podcast_chapters.dump(store, target=None, `*`, tier=None, \*\*\_kwargs)

Write annotations as podcast chapters JSON.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Source store. Chapters are its annotations with a time
    interval and the chapter body schema (or, with `tier`, every
    annotation of that tier with a time interval and an object body),
    sorted by start then end. The episode metadata annotation, if
    any, gives the version and top-level fields.
  * **target** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Output path. If None, returns bytes (UTF-8 JSON).
  * **tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Write the annotations of this tier as chapters (see above).
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – For a negative time, or for more than one episode
      metadata annotation.
* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.podcast_chapters.load(source, `*`, rate=None, rounding=None, asset_id='podcast-chapters:unspecified', attribution='anonymous', tier='chapters', episode_tier='episode', \*\*\_kwargs)

Parse a podcast chapters JSON file, bytes or text into a `MemoryStore`.

* **Parameters:**
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike)) – Bytes (UTF-8), a path, or inline JSON text.
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Rate of every `RationalTime` produced. `None` (the default)
    picks the smallest power of ten, at least 1000, at which every
    time in the file is exact, up to `10**9` (a store’s limit); an
    explicit rate must hold every time exactly, unless `rounding`.
  * **rounding** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `None` (exact or raise), or a
    [`from_seconds_lossy()`](_autosummary/lacing.time.html.md#lacing.time.RationalTime.from_seconds_lossy) mode
    (`"round"`, `"floor"`, `"ceil"`) to quantise times instead,
    for files with float noise (`12.300000000000001`).
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The `MediaRef.asset_id` the chapters annotate.
  * **attribution** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `Provenance.was_attributed_to` of every annotation.
  * **tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the tier the chapters go in.
  * **episode_tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the tier of the episode metadata annotation.
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – On malformed input, naming the chapter index.
* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)


# _autosummary/lacing.adapters.podcast_transcript.html.md

# lacing.adapters.podcast_transcript

Podcasting 2.0 `podcast:transcript` JSON adapter.

The JSON transcript format of the Podcast Namespace: a version and a list of
timed dialogue segments, at any granularity from whole turns down to single
words:

```default
{
  "version": "1.0.0",
  "segments": [
    {"speaker": "Darth Vader", "startTime": 0.5, "endTime": 0.75, "body": "I"},
    {"speaker": "Darth Vader", "startTime": 1, "endTime": 1.25, "body": "am"}
  ]
}
```

Spec: the `<podcast:transcript>` tag,
[https://github.com/Podcastindex-org/podcast-namespace/blob/main/docs/tags/transcript.md](https://github.com/Podcastindex-org/podcast-namespace/blob/main/docs/tags/transcript.md),
and its JSON section in
[https://github.com/Podcastindex-org/podcast-namespace/blob/main/docs/examples/transcripts/transcripts.md#json](https://github.com/Podcastindex-org/podcast-namespace/blob/main/docs/examples/transcripts/transcripts.md#json)
(elements `version`, `segments`, `speaker`, `startTime`, `endTime`
“if available”, `body`).

We map segments to a single tier named `segments` (override with
`tier=`), stereotype `NONE` (the format has no hierarchy). Each segment
becomes one `Annotation` whose body (`annot://schema/podcast-transcript-segment/v1`)
holds:

```default
{"text": str, "speaker": str | None}
```

plus `"end_inferred": True` when the segment had no `endTime`, and
`"extra": {...}` holding any other fields of the segment with their values
(numbers that are not times as plain JSON numbers of the same value; see
“Numbers” below).

End times:
: `endTime` is optional in the spec. A segment without one (or with
  `"endTime": null`) ends where the next *later* segment starts (segments
  sharing a start all end at the next later start); the last one is a
  point (`start == end`). The body records that the end was inferred,
  and [`dump()`](_autosummary/lacing.adapters.podcast_transcript.html.md#lacing.adapters.podcast_transcript.dump) leaves `endTime` out again while the end is still the
  inferred one, so such files round-trip. A `null` `speaker` is an
  absent one, and the dump leaves it out.

Time discipline:
: Times are JSON numbers of seconds. They are read as exact `Decimal`
  values (`json.loads(..., parse_float=Decimal)`, never `float`), then
  converted exactly to `RationalTime`. With `rate=None` (the default)
  the rate is the smallest power of ten, at least 1000, that holds every
  time in the file exactly: `1.001` is `RationalTime(1001, 1000)`, a
  file with `0.0000625` (a sample at 16 kHz) is read at rate `10**7`,
  and JavaScript float noise such as `0.30000000000000004` at
  `10**17`, so every file is read without loss. An explicit `rate`
  that cannot hold a time (`0.0005` at rate 1000) raises
  `LossyTimeConversionError` naming the segment and the rate that would
  hold every time. On dump a time is written as an exact decimal when it
  has a terminating expansion, else truncated to the millisecond, which
  keeps the order of times (see
  `lacing.adapters._podcast.seconds_number()`).

Numbers:
: A number that is not a time is kept as the nearest `float` and written
  back as that value (`1.50` is written `1.5`; a PHP-style
  `48.858092999999997` becomes `48.858093`, as any JSON reader reads it).
  `NaN`, `Infinity` and `1e400` (not finite) are refused on load,
  naming the segment and the field. Bodies stay plain JSON, which a SQLite store
  or the server needs.

Lossy fields on dump:
: Provenance, confidence, schema URIs and tier metadata are dropped. The
  `version` is always written as `1.0.0`; other top-level fields of a
  loaded file are not kept. Any annotation with a time interval (any
  reference kind) and a string `text` body is written as a segment, with
  its `speaker` when the body has a string one, so SubRip, WebVTT and LRC
  cues dump to a transcript too (losing their own body fields). Segments
  are written in start, then end, order.

Media type and extension:
: The spec serves transcripts as plain `application/json`, which says
  nothing about the format, so this adapter registers no media type (a
  `find_adapter(media_type="application/json")` finds no adapter). It
  registers the compound extension `.transcript.json`; a bare `.json`
  stays with the W3C Web Annotation adapter. Pass `format=` otherwise.

Malformed input raises `ValueError` naming the segment index
(`segments[3]`): a document that is not a JSON object, `segments` missing
or not a list, a segment that is not an object, a missing or non-string
`body`, a non-string `speaker`, a `startTime` that is missing, an
`endTime` or `startTime` that is not a number, negative or not finite, an
`endTime` before its `startTime`, a number in another field that a float
cannot hold exactly, or a non-string `version`.

### Functions

| [`dump`](_autosummary/lacing.adapters.podcast_transcript.html.md#lacing.adapters.podcast_transcript.dump)(store[, target, tier])                       | Write annotations as podcast transcript JSON.                             |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------|
| [`load`](_autosummary/lacing.adapters.podcast_transcript.html.md#lacing.adapters.podcast_transcript.load)(source, \*[, rate, rounding, asset_id, ...]) | Parse a podcast transcript JSON file, bytes or text into a `MemoryStore`. |

### lacing.adapters.podcast_transcript.dump(store, target=None, `*`, tier=None, \*\*\_kwargs)

Write annotations as podcast transcript JSON.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Source store. Every annotation with a time interval (any
    reference kind) and a string `text` body is written as a
    segment, sorted by start then end.
  * **target** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Output path. If None, returns bytes (UTF-8 JSON).
  * **tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Restrict export to this tier. None = export all tiers.
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – For a negative time, which the format cannot hold.
* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.podcast_transcript.load(source, `*`, rate=None, rounding=None, asset_id='podcast-transcript:unspecified', attribution='anonymous', tier='segments', \*\*\_kwargs)

Parse a podcast transcript JSON file, bytes or text into a `MemoryStore`.

* **Parameters:**
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike)) – Bytes (UTF-8), a path, or inline JSON text.
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Rate of every `RationalTime` produced. `None` (the default)
    picks the smallest power of ten, at least 1000, at which every
    time in the file is exact, up to `10**9` (a store’s limit); an
    explicit rate must hold every time exactly, unless `rounding`.
  * **rounding** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `None` (exact or raise), or a
    [`from_seconds_lossy()`](_autosummary/lacing.time.html.md#lacing.time.RationalTime.from_seconds_lossy) mode
    (`"round"`, `"floor"`, `"ceil"`) to quantise times instead,
    for files with float noise (`12.300000000000001`).
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The `MediaRef.asset_id` the segments annotate.
  * **attribution** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `Provenance.was_attributed_to` of every segment.
  * **tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the tier the segments go in.
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – On malformed input, naming the segment index.
* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)


# _autosummary/lacing.adapters.srt.html.md

# lacing.adapters.srt

SubRip (`.srt`) adapter.

SubRip is the plainest caption format: a flat sequence of cues, each one an
index line, a timing line, and one or more text lines, separated by blank
lines:

```default
1
00:00:01,000 --> 00:00:02,500
Hello world

2
00:00:02,500 --> 00:00:04,000 X1:100 X2:500 Y1:40 Y2:80
Second cue
on two lines
```

We map cues to a single tier named `cues` (override with `tier=`), tier
stereotype `NONE` (SubRip has no hierarchy). Each cue becomes one
`Annotation` whose body (`annot://schema/srt-cue/v1`) holds:

> {“text”: str, “index”: int | None}

`index` is the cue number as written in the source (`None` when a cue has
no index line); it is informational only, since SubRip indices are positional.

Parsing is tolerant of what real files do: UTF-8 with or without a BOM, CRLF
or CR line endings, extra or whitespace-only blank lines between cues, a
missing final blank line, `.` instead of `,` before the milliseconds, a
missing index line, a missing blank line between cues (an index line directly
followed by a timing line starts a new cue), and the trailing `X1:… X2:…
Y1:… Y2:…` position coordinates of some writers, which are ignored. A timing
line that does not parse raises `ValueError` naming its line number.

Lossy fields on dump:
: Provenance, confidence, schema URIs, and tier metadata are dropped, as are
  the source indices (cues are renumbered 1..N in start, then end, order)
  and position coordinates (never kept on load). Any annotation with a
  time interval (any reference kind) and a `text` body is emitted, so WebVTT cues dump to
  SubRip too, losing their WebVTT `id` and `settings`. Blank lines inside
  a cue’s text cannot be represented (a blank line ends a cue) and are
  dropped. Negative times cannot be written and raise `ValueError`.

Time discipline:
: SubRip timestamps are integer milliseconds, `HH:MM:SS,mmm`. They are
  parsed as integers and converted exactly to `RationalTime` at `rate`
  (default 1000; `rate` must hold a millisecond exactly, or loading raises
  `LossyTimeConversionError`). No float is ever involved. On dump, a time
  finer than a millisecond is **truncated** to the millisecond (the floor,
  for non-negative times): truncation is monotone, so every dumped cue keeps
  `start <= end`; a sub-millisecond cue may become zero-length. WebVTT
  uses the same rule (`lacing.adapters._cues`).

There is no formal SubRip specification; the de facto description is
[https://en.wikipedia.org/wiki/SubRip#Format](https://en.wikipedia.org/wiki/SubRip#Format).

### Functions

| [`dump`](_autosummary/lacing.adapters.srt.html.md#lacing.adapters.srt.dump)(store[, target, tier, lines_tier])   | Write annotations as SubRip.                                        |
|--------------------------------------------------------------------------------------------|---------------------------------------------------------------------|
| [`load`](_autosummary/lacing.adapters.srt.html.md#lacing.adapters.srt.load)(source, \*[, rate, asset_id, ...])   | Parse a SubRip file, or SubRip bytes or text, into a `MemoryStore`. |

### lacing.adapters.srt.dump(store, target=None, `*`, tier=None, lines_tier='lines', \*\*\_kwargs)

Write annotations as SubRip.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Source store. Every annotation with a time interval (any reference kind) and a
    readable text (`lacing.adapters._common.display_text()`:
    `text`, else `title`) is emitted,
    sorted by start then end, and numbered 1..N in that order.
  * **target** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Output path. If None, returns bytes (UTF-8, no BOM, `\n`).
  * **tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Write only this tier. None (the default) writes the `lines`
    tier when the store has one, else every top-level tier
    (`lacing.adapters._cues.select_cue_annotations()`); only
    annotations with a readable text count.
  * **lines_tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the tier that holds the lines (for a store whose
    lines tier was loaded under another name).
* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.srt.load(source, `*`, rate=1000, asset_id='srt:unspecified', attribution='anonymous', tier='cues', encoding=None, \*\*\_kwargs)

Parse a SubRip file, or SubRip bytes or text, into a `MemoryStore`.

* **Parameters:**
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike)) – Bytes (see `encoding`), a path, or inline text. A
    `str` naming an existing file is read from it; any other
    `str` is inline text.
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Rate of every `RationalTime` produced; must hold a millisecond.
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The `MediaRef.asset_id` the cues annotate.
  * **attribution** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `Provenance.was_attributed_to` of every cue.
  * **tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the tier the cues go in.
  * **encoding** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Text encoding of a file or of bytes. `None` sniffs a BOM
    (UTF-8, UTF-16, UTF-32) and otherwise reads UTF-8; name one
    (`"cp1252"`) for a file without a BOM.
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – On a malformed cue, naming the line number.
* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)


# _autosummary/lacing.adapters.textgrid.html.md

# lacing.adapters.textgrid

Praat TextGrid adapter.

Praat TextGrids have two tier types: `IntervalTier` (ranges) and
`PointTier` (instants — Praat’s own `TextTier`). lacing maps both to a
single `Annotation` envelope; point annotations use a zero-length
`TimeInterval` (`start == end`). See ANN-DOC §B and the
`lacing-adapter-authoring` skill.

Lossy fields:
: Praat has no provenance, no schema URIs, and no confidence. On load we
  synthesize provenance with `was_generated_by="adapter:textgrid@<version>"`.
  On dump we drop everything but `tier`, `interval` (or point), and
  `body['text']` (or the raw `body` repr if no `text` key).

Time discipline:
: Praat stores times as ASCII decimal strings — these can be exact at
  common rates. We convert through `Fraction(str)` to avoid float
  ingestion. Default rate is `DEFAULT_RATE` (24000); pass `rate=` to
  override.

Tier stereotype mapping:
: ELAN tier stereotypes have no Praat equivalent. Every loaded tier gets
  stereotype `NONE`. On dump, only the `tier` *name* is preserved.

### Functions

| [`dump`](_autosummary/lacing.adapters.textgrid.html.md#lacing.adapters.textgrid.dump)(store[, target, format, include_empty])   | Write a `IntervalAnnotationStore` as a Praat TextGrid.   |
|-------------------------------------------------------------------------------------------------|----------------------------------------------------------|
| [`load`](_autosummary/lacing.adapters.textgrid.html.md#lacing.adapters.textgrid.load)(source, \*[, rate, asset_id, ...])        | Load a TextGrid file or bytes into a `MemoryStore`.      |

### lacing.adapters.textgrid.dump(store, target=None, `*`, format='long_textgrid', include_empty=True, \*\*\_kwargs)

Write a `IntervalAnnotationStore` as a Praat TextGrid.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Source store. Only annotations with a `MediaRef` interval
    are exported; timeless (`AnnotationRef` without sub-interval)
    annotations are silently dropped.
  * **target** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Output path. If None, returns bytes.
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – One of praatio’s formats: `"long_textgrid"`,
    `"short_textgrid"`, `"json"`.
  * **include_empty** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to emit empty-label intervals on point tiers.
* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.textgrid.load(source, `*`, rate=24000, asset_id='textgrid:unspecified', attribution='anonymous', include_empty=True, encoding=None, \*\*\_kwargs)

Load a TextGrid file or bytes into a `MemoryStore`.

* **Parameters:**
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike)) – Path or bytes containing TextGrid content.
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Quantization rate for converted times.
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `MediaRef.asset_id` to attach to every annotation.
  * **attribution** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `Provenance.was_attributed_to` value.
  * **include_empty** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If False, drop intervals/points with empty labels.
  * **encoding** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Text encoding of the file or bytes. `None` sniffs a BOM
    (UTF-8, UTF-16, UTF-32) and otherwise reads UTF-8; name one
    (`"latin-1"`) for a Praat file written without a BOM.
* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)


# _autosummary/lacing.adapters.web_annotation.html.md

# lacing.adapters.web_annotation

W3C Web Annotation Data Model adapter (JSON-LD).

W3C Web Annotation is the closest thing to a universal annotation standard
[ANN-DOC §A]. Each annotation is a JSON-LD object with `body`, `target`,
`creator`, `created`, and a `motivation`.

We map W3C annotations onto lacing’s envelope as follows:

> target.source                   -> MediaRef.asset_id
> target.selector (FragmentSelector with t=…) -> MediaRef.interval (or point)
> body                            -> Annotation.body[‘body’] (passthrough)
> motivation                      -> Annotation.body[‘motivation’]
> creator (string or dict)        -> Provenance.was_attributed_to
> created (xsd:dateTime ISO 8601) -> preserved in body[‘created’] as string

> > (cannot be exact in RationalTime)

> Annotation.tier                 -> body[‘tier’] OR mapped from motivation

We support the **Media Fragment URI** time selector `#t=<start>,<end>` per
W3C Media Fragments spec ([https://www.w3.org/TR/media-frags/](https://www.w3.org/TR/media-frags/)). Times are
parsed as decimal seconds via `Fraction(str)`.

Lossy fields:

> - W3C `created` is xsd:dateTime — kept as a string in the body, not
>   mapped to `Provenance.generated_at_time`.
> - Multi-target annotations: only the first target is honored.
> - Selectors other than FragmentSelector with `t=` and TextQuoteSelector
>   are preserved verbatim in body[‘selector’] but not interpreted.

Spec: [https://www.w3.org/TR/annotation-model/](https://www.w3.org/TR/annotation-model/)

### Functions

| [`dump`](_autosummary/lacing.adapters.web_annotation.html.md#lacing.adapters.web_annotation.dump)(store[, target, as_collection, pretty])   | Serialize `store` as W3C Web Annotation JSON-LD.         |
|-------------------------------------------------------------------------------------------------|----------------------------------------------------------|
| [`load`](_autosummary/lacing.adapters.web_annotation.html.md#lacing.adapters.web_annotation.load)(source, \*[, rate, asset_id, tier])       | Load a W3C Web Annotation document into a `MemoryStore`. |

### lacing.adapters.web_annotation.dump(store, target=None, `*`, as_collection=True, pretty=True, \*\*\_kwargs)

Serialize `store` as W3C Web Annotation JSON-LD.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Source store. Only annotations with a `MediaRef` interval
    are exported.
  * **target** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Output path. None = return bytes.
  * **as_collection** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, wrap output as an `AnnotationCollection`
    with an `items` array. If False and the store has a single
    annotation, emit it bare.
  * **pretty** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Pretty-print with 2-space indent.
* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.web_annotation.load(source, `*`, rate=1000, asset_id=None, tier='annotations', \*\*\_kwargs)

Load a W3C Web Annotation document into a `MemoryStore`.

Accepts a single annotation, an AnnotationCollection/AnnotationPage
(`items`), or a JSON list at the top level.

* **Parameters:**
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike)) – Path, bytes, or JSON string.
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Quantization rate.
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Override target source for all annotations. None = use
    each annotation’s own `target.source`.
  * **tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Tier name to assign annotations that have no explicit
    `body['tier']` value.
* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)


# _autosummary/lacing.adapters.webvtt.html.md

# lacing.adapters.webvtt

WebVTT (W3C TimedText) adapter.

WebVTT is a flat caption format: one stream of cues, no tier hierarchy.
Cues have a start time, an end time, optional id and settings, and a payload
(text with limited inline markup).

We map cues to a single tier named `cues` (override with `tier=`).
Each cue becomes one `Annotation` whose body holds:

> {“text”: str, “id”: str | None, “settings”: dict[str, str]}

Lossy fields on dump:
: Provenance, confidence, schema URIs, and tier metadata are dropped.
  Only the text, id (if present), and settings are emitted. Blank lines
  inside a cue’s text are dropped (a blank line ends a cue), and a negative
  time raises `ValueError` (WebVTT has none). A cue payload may not contain
  `-->` (a player would read it as a new cue’s timing line), so it is
  written `--&gt;`, which renders as `-->`; payloads are kept raw on load,
  so it reads back as `--&gt;` (lacing#129). A cue id with `-->` or a
  line break cannot be written at all and raises `ValueError`.

Time discipline:
: WebVTT timestamps are `HH:MM:SS.mmm` or `MM:SS.mmm` (with milliseconds).
  Parsing goes through integer milliseconds to avoid float ingestion. Default
  rate is 1000 (millisecond precision); override with `rate=` if your
  project uses a different canonical rate. On dump, sub-millisecond times
  are truncated to the millisecond (shared with SubRip, see
  `lacing.adapters._cues`).

Spec: [https://www.w3.org/TR/webvtt1/](https://www.w3.org/TR/webvtt1/)

### Functions

| [`dump`](_autosummary/lacing.adapters.webvtt.html.md#lacing.adapters.webvtt.dump)(store[, target, tier, lines_tier])   | Write annotations as WebVTT.                              |
|--------------------------------------------------------------------------------------------|-----------------------------------------------------------|
| [`load`](_autosummary/lacing.adapters.webvtt.html.md#lacing.adapters.webvtt.load)(source, \*[, rate, asset_id, ...])   | Parse a WebVTT file or string/bytes into a `MemoryStore`. |

### lacing.adapters.webvtt.dump(store, target=None, `*`, tier=None, lines_tier='lines', \*\*\_kwargs)

Write annotations as WebVTT.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Source store. Only annotations from `tier` (from the tiers
    `tier` chooses) with a time interval (any reference kind) and readable
    text (`lacing.adapters._common.display_text()`: `text`,
    else `title`) are emitted, sorted by start then
    end.
  * **target** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Output path. If None, returns bytes (UTF-8).
  * **tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Write only this tier. None (the default) writes the `lines`
    tier when the store has one, else every top-level tier
    (`lacing.adapters._cues.select_cue_annotations()`); only
    annotations with a readable text count.
  * **lines_tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the tier that holds the lines (for a store whose
    lines tier was loaded under another name).
* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.adapters.webvtt.load(source, `*`, rate=1000, asset_id='webvtt:unspecified', attribution='anonymous', tier='cues', encoding=None, \*\*\_kwargs)

Parse a WebVTT file or string/bytes into a `MemoryStore`.

`encoding`: text encoding of a file or of bytes; `None` sniffs a BOM
(UTF-8, UTF-16, UTF-32) and otherwise reads UTF-8 (`"cp1252"` for a
file without a BOM).

* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)


# _autosummary/lacing.align.html.md

# lacing.align

The aligner registry: text plus audio-side evidence in, an aligned track out (lacing#178).

A dependency-free home for the *seam* every lyric or transcript aligner plugs into, and
for the one aligner that needs nothing: a token match of a known text against
a word-timestamped transcript. Heavy backends (faster-whisper words, WhisperX, forced
alignment by subprocess or by a paid service) stay in the packages that own their
dependencies and register themselves here, so `align_lyrics(text, aligner="mine")`
is one call whatever sits behind it.

An aligner is a function `(text, *, asset_id, **evidence) -> AlignedTrackV1`. What the
evidence is (a transcript’s words, an audio path, a service’s response) is the aligner’s
business; the registry only names it, checks that its `requires` import, and calls it.

```pycon
>>> words = [
...     {"text": "hello", "start": 0.0, "end": 0.4},
...     {"text": "big", "start": 0.5, "end": 0.7},
...     {"text": "world", "start": 0.8, "end": 1.2},
... ]
>>> track = align_lyrics("hello big world\nbye", asset_id="a.mp3", words=words)
>>> [(s.level, track.text[slice(*s.chars)], s.start_ms, s.end_ms) for s in track.spans
...  if s.level == "line"]
[('line', 'hello big world', 0, 1200), ('line', 'bye', 1200, 1200)]
>>> track.spans[-1].time.kind  # nothing in the transcript matched "bye"
'interpolated'
>>> "token-match" in list_aligners()
True
```

Forced-alignment services return the whitespace between words as entries of their own
(`{"text": " "}`, `{"text": "\n"}`); counting words per line over such a list shifts
every line, so [`drop_blank_words()`](_autosummary/lacing.align.html.md#lacing.align.drop_blank_words) removes them first.

### Module Attributes

| [`Aligner`](_autosummary/lacing.align.html.md#lacing.align.Aligner)   | text in, a track out.   |
|------------------------------------------------------------|-------------------------|

### Functions

| [`align_lyrics`](_autosummary/lacing.align.html.md#lacing.align.align_lyrics)(text, \*, asset_id[, aligner])        | Align `text` to the media `asset_id` with the named aligner.         |
|-----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------|
| [`aligner_info`](_autosummary/lacing.align.html.md#lacing.align.aligner_info)(name)                                 | The registry row for `name`; `KeyError` names what is registered.    |
| [`drop_blank_words`](_autosummary/lacing.align.html.md#lacing.align.drop_blank_words)(words)                            | The words of a service response without its whitespace-only entries. |
| [`token_match`](_autosummary/lacing.align.html.md#lacing.align.token_match)(text, \*, asset_id, words[, ...])      | Token match of `text` against transcript `words`.                    |
| [`list_aligners`](_autosummary/lacing.align.html.md#lacing.align.list_aligners)()                                    | The registered aligner names, sorted.                                |
| [`register_aligner`](_autosummary/lacing.align.html.md#lacing.align.register_aligner)(name, fn, \*, description[, ...]) | Register `fn` under `name`.                                          |

### Classes

| [`AlignerSpec`](_autosummary/lacing.align.html.md#lacing.align.AlignerSpec)(\*, name, description, fn[, requires])   | One row of the registry.   |
|-------------------------------------------------------------------------------------------------------|----------------------------|

### lacing.align.Aligner

text in, a track out. Evidence arrives as keyword arguments.

* **Type:**
  An aligner

alias of [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[…], [`AlignedTrackV1`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedTrackV1)]

### *class* lacing.align.AlignerSpec(`*`, name, description, fn, requires=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One row of the registry.

### lacing.align.align_lyrics(text, `*`, asset_id, aligner='token-match', \*\*evidence)

Align `text` to the media `asset_id` with the named aligner.

`evidence` is passed through to the aligner (the built-in one takes `words`).
A missing `requires` import is reported with what to install.

* **Return type:**
  [`AlignedTrackV1`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedTrackV1)

### lacing.align.aligner_info(name)

The registry row for `name`; `KeyError` names what is registered.

* **Return type:**
  [`AlignerSpec`](_autosummary/lacing.align.html.md#lacing.align.AlignerSpec)

### lacing.align.drop_blank_words(words)

The words of a service response without its whitespace-only entries.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### lacing.align.list_aligners()

The registered aligner names, sorted.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.align.register_aligner(name, fn, `*`, description, requires=(), force=False)

Register `fn` under `name`.

Registering an identical row again is a no-op (a module imported twice); a different
one under a taken name raises [`lacing.registry.RegistryConflictError`](_autosummary/lacing.registry.html.md#lacing.registry.RegistryConflictError) unless
`force=True`, so two packages never silently shadow each other’s aligner.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.align.token_match(text, `*`, asset_id, words, duration_s=None, lookahead=6, max_words_per_s=8.0, max_word_s=1.0, source='aligner:token-match')

Token match of `text` against transcript `words`.

`words` are `{"text", "start", "end"}` with times in seconds (an entry with a
missing or non-finite time is ignored). The lyric words are matched to the transcript
tokens exactly and in order, globally (`difflib`: an extra or a missing transcript
word cannot drag a later word onto the wrong one; case, accents composed or not, and
punctuation are ignored); then, inside the gaps between those matches, a lyric word
takes a transcript word within `lookahead` that is one letter off. A match that goes
back in time is refused. With a `duration_s` (`None` or 0: unknown), a matched
word is also refused when the lyric after it cannot be sung in the time left at
`max_words_per_s` (`None` turns that off): the match is wrong, however good the
token.

Matched words are `measured`; the others are spread between their matched
neighbours, at most `max_word_s` each (a long intro or outro is not divided
among the first words), and marked `interpolated`. A line is `measured` only
when both its first and last word are. Lines are the non-blank lines of `text`
(stripped); word spans cover the word without its punctuation.

* **Return type:**
  [`AlignedTrackV1`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedTrackV1)


# _autosummary/lacing.allen.html.md

# lacing.allen

Allen’s 13 interval relations as pure predicates.

Public predicate API — never write ad-hoc overlap checks elsewhere in lacing.
See ANN-DOC §A and `.claude/skills/lacing-time-and-intervals/SKILL.md`.

Convention: intervals are half-open `[start, end)`. Boundary cases for
`meets`/`met_by` use exact equality on rational time. Half-open
intervals share zero measure at a boundary, so `meets` is NOT an
intersection — see [`intersects()`](_autosummary/lacing.allen.html.md#lacing.allen.intersects).

Relation table (a R b means: a’s relation to b is R):

| Relation      | Sym.   | Predicate (with intervals a, b)       |
|---------------|--------|---------------------------------------|
| before        | <      | a.end < b.start                       |
| after         | >      | a.start > b.end                       |
| meets         | m      | a.end == b.start                      |
| met_by        | mi     | a.start == b.end                      |
| overlaps      | o      | a.start < b.start < a.end < b.end     |
| overlapped_by | oi     | b.start < a.start < b.end < a.end     |
| starts        | s      | a.start == b.start and a.end < b.end  |
| started_by    | si     | a.start == b.start and a.end > b.end  |
| during        | d      | a.start > b.start and a.end < b.end   |
| contains      | di     | a.start < b.start and a.end > b.end   |
| finishes      | f      | a.start > b.start and a.end == b.end  |
| finished_by   | fi     | a.start < b.start and a.end == b.end  |
| equals        | =      | a.start == b.start and a.end == b.end |

### Module Attributes

| [`PREDICATE_BY_RELATION`](_autosummary/lacing.allen.html.md#lacing.allen.PREDICATE_BY_RELATION)   | Lookup table — used by `IntervalAnnotationStore` to dispatch by relation.   |
|--------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| [`RELATION_BY_NAME`](_autosummary/lacing.allen.html.md#lacing.allen.RELATION_BY_NAME)        | The thirteen relations by their wire name (`met_by`, `during`, ...).        |
| [`RELATION_NAMES`](_autosummary/lacing.allen.html.md#lacing.allen.RELATION_NAMES)          | Allen's thirteen, and `intersects`, their union over any shared time.       |

### Functions

| [`after`](_autosummary/lacing.allen.html.md#lacing.allen.after)(a, b)         | Allen relation `after`: true when `a` after `b`.                    |
|----------------------------------------------------------------------|---------------------------------------------------------------------|
| [`before`](_autosummary/lacing.allen.html.md#lacing.allen.before)(a, b)        | Allen relation `before`: true when `a` before `b`.                  |
| [`compose`](_autosummary/lacing.allen.html.md#lacing.allen.compose)(r1, r2)     | Allen's composition.                                                |
| [`contains`](_autosummary/lacing.allen.html.md#lacing.allen.contains)(a, b)      | Allen relation `contains`: true when `a` contains `b`.              |
| [`during`](_autosummary/lacing.allen.html.md#lacing.allen.during)(a, b)        | Allen relation `during`: true when `a` during `b`.                  |
| [`equals`](_autosummary/lacing.allen.html.md#lacing.allen.equals)(a, b)        | Allen relation `equals`: true when `a` equals `b`.                  |
| [`finished_by`](_autosummary/lacing.allen.html.md#lacing.allen.finished_by)(a, b)   | Allen relation `finished_by`: true when `a` finished by `b`.        |
| [`finishes`](_autosummary/lacing.allen.html.md#lacing.allen.finishes)(a, b)      | Allen relation `finishes`: true when `a` finishes `b`.              |
| [`intersects`](_autosummary/lacing.allen.html.md#lacing.allen.intersects)(a, b)    | True iff `a` and `b` share any positive measure of time.            |
| [`meets`](_autosummary/lacing.allen.html.md#lacing.allen.meets)(a, b)         | Allen relation `meets`: true when `a` meets `b`.                    |
| [`met_by`](_autosummary/lacing.allen.html.md#lacing.allen.met_by)(a, b)        | Allen relation `met_by`: true when `a` met by `b`.                  |
| [`overlapped_by`](_autosummary/lacing.allen.html.md#lacing.allen.overlapped_by)(a, b) | Allen relation `overlapped_by`: true when `a` overlapped by `b`.    |
| [`overlaps`](_autosummary/lacing.allen.html.md#lacing.allen.overlaps)(a, b)      | Allen relation `overlaps`: true when `a` overlaps `b`.              |
| [`relate`](_autosummary/lacing.allen.html.md#lacing.allen.relate)(a, b)        | Return the unique Allen relation between two well-formed intervals. |
| [`started_by`](_autosummary/lacing.allen.html.md#lacing.allen.started_by)(a, b)    | Allen relation `started_by`: true when `a` started by `b`.          |
| [`starts`](_autosummary/lacing.allen.html.md#lacing.allen.starts)(a, b)        | Allen relation `starts`: true when `a` starts `b`.                  |

### Classes

| [`AllenRelation`](_autosummary/lacing.allen.html.md#lacing.allen.AllenRelation)(\*values)   | The thirteen Allen relations.   |
|----------------------------------------------------------------------------|---------------------------------|

### *class* lacing.allen.AllenRelation(\*values)

Bases: [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Enum`](https://docs.python.org/3/library/enum.html#enum.Enum)

The thirteen Allen relations.

Symbols match Allen (1983); inverse pairs end in `i`.

#### inverse()

The inverse relation.

* **Return type:**
  [`AllenRelation`](_autosummary/lacing.allen.html.md#lacing.allen.AllenRelation)

### lacing.allen.PREDICATE_BY_RELATION *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[AllenRelation](_autosummary/lacing.allen.html.md#lacing.allen.AllenRelation), [Callable](https://docs.python.org/3/library/typing.html#typing.Callable)[[[TimeInterval](_autosummary/lacing.time.html.md#lacing.time.TimeInterval), [TimeInterval](_autosummary/lacing.time.html.md#lacing.time.TimeInterval)], [bool](https://docs.python.org/3/builtins/functions.html#bool)]]* *= {AllenRelation.BEFORE: <function before>, AllenRelation.EQUALS: <function equals>, AllenRelation.AFTER: <function after>, AllenRelation.DURING: <function during>, AllenRelation.CONTAINS: <function contains>, AllenRelation.FINISHES: <function finishes>, AllenRelation.FINISHED_BY: <function finished_by>, AllenRelation.MEETS: <function meets>, AllenRelation.MET_BY: <function met_by>, AllenRelation.OVERLAPS: <function overlaps>, AllenRelation.OVERLAPPED_BY: <function overlapped_by>, AllenRelation.STARTS: <function starts>, AllenRelation.STARTED_BY: <function started_by>}*

Lookup table — used by `IntervalAnnotationStore` to dispatch by relation.

### lacing.allen.RELATION_BY_NAME *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [AllenRelation](_autosummary/lacing.allen.html.md#lacing.allen.AllenRelation)]* *= {'after': AllenRelation.AFTER, 'before': AllenRelation.BEFORE, 'contains': AllenRelation.CONTAINS, 'during': AllenRelation.DURING, 'equals': AllenRelation.EQUALS, 'finished_by': AllenRelation.FINISHED_BY, 'finishes': AllenRelation.FINISHES, 'meets': AllenRelation.MEETS, 'met_by': AllenRelation.MET_BY, 'overlapped_by': AllenRelation.OVERLAPPED_BY, 'overlaps': AllenRelation.OVERLAPS, 'started_by': AllenRelation.STARTED_BY, 'starts': AllenRelation.STARTS}*

The thirteen relations by their wire name (`met_by`, `during`, …).

### lacing.allen.RELATION_NAMES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('intersects', 'before', 'after', 'meets', 'met_by', 'overlaps', 'overlapped_by', 'starts', 'started_by', 'during', 'contains', 'finishes', 'finished_by', 'equals')*

Allen’s
thirteen, and `intersects`, their union over any shared time. Look a name up with
[`lacing.store.base.related()`](_autosummary/lacing.store.base.html.md#lacing.store.base.related).

* **Type:**
  Every relation a query may name, on every surface (HTTP, MCP, CLI)

### lacing.allen.after(a, b)

Allen relation `after`: true when `a` after `b`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.allen.before(a, b)

Allen relation `before`: true when `a` before `b`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.allen.compose(r1, r2)

Allen’s composition. See module docstring.

Phase 0 returns the universal set (all 13 relations) for any pair where
a unique answer is not encoded — correct but uninformative. The full
table lands in Phase 5; this function is a stable surface for callers
written against it now.

* **Return type:**
  [`set`](https://docs.python.org/3/builtins/stdtypes.html#set)[[`AllenRelation`](_autosummary/lacing.allen.html.md#lacing.allen.AllenRelation)]

### lacing.allen.contains(a, b)

Allen relation `contains`: true when `a` contains `b`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.allen.during(a, b)

Allen relation `during`: true when `a` during `b`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.allen.equals(a, b)

Allen relation `equals`: true when `a` equals `b`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.allen.finished_by(a, b)

Allen relation `finished_by`: true when `a` finished by `b`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.allen.finishes(a, b)

Allen relation `finishes`: true when `a` finishes `b`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.allen.intersects(a, b)

True iff `a` and `b` share any positive measure of time.

`meets`/`met_by` are NOT intersections (half-open boundaries share
zero measure). Two zero-length point intervals at the same instant DO
intersect (they’re equal).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.allen.meets(a, b)

Allen relation `meets`: true when `a` meets `b`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.allen.met_by(a, b)

Allen relation `met_by`: true when `a` met by `b`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.allen.overlapped_by(a, b)

Allen relation `overlapped_by`: true when `a` overlapped by `b`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.allen.overlaps(a, b)

Allen relation `overlaps`: true when `a` overlaps `b`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.allen.relate(a, b)

Return the unique Allen relation between two well-formed intervals.

Exactly one of the 13 relations holds for any pair of well-formed
(`start <= end`) intervals.

Caveat: when both `a` and `b` are point intervals (zero-length),
`meets` and `met_by` would both technically apply alongside `equals`.
We resolve that by preferring `equals` for identical intervals; the
`meets`/`met_by` predicates exclude `a == b` accordingly.

* **Return type:**
  [`AllenRelation`](_autosummary/lacing.allen.html.md#lacing.allen.AllenRelation)

### lacing.allen.started_by(a, b)

Allen relation `started_by`: true when `a` started by `b`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.allen.starts(a, b)

Allen relation `starts`: true when `a` starts `b`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)


# _autosummary/lacing.artifact.html.md

# lacing.artifact

Content-addressed artifact references.

An [`Artifact`](_autosummary/lacing.artifact.html.md#lacing.artifact.Artifact) is a generated file (or remote URL) with provenance.
Anything that *produces* media — a fal.ai call, a `ffmpeg` compose, a
storyboard PDF render, an audio synthesis — returns an `Artifact`.
Anything that *references* an artifact temporally does so via
`MediaRef(asset_id=artifact.asset_id, interval=…)`.

This type lives in lacing (not in falaw or any single producer) because:

- It reuses [`lacing.Provenance`](_autosummary/lacing.html.md#lacing.Provenance) and [`lacing.MediaRef`](_autosummary/lacing.html.md#lacing.MediaRef). The
  `asset_id` *is* the content hash that `MediaRef` already documents.
- Multiple producers (falaw, an, nw, artful, mixing) need to express
  “I produced a file.” Putting `Artifact` in any one of them forces a
  wrong-direction dependency from the others.
- The provenance chain (`was_derived_from`, `was_generated_by`) is the
  same shape for an annotation and an artifact. Reusing it unifies lineage.

## Hashing

`asset_id` is the SHA-256 hex digest of the artifact’s bytes. SHA-256 is
in the stdlib, deterministic, and compatible with the
`MediaRef.asset_id` documentation (“BLAKE3 / SHA-256”). Producers may use
BLAKE3 if they prefer; the consumer treats `asset_id` opaquely.

### Examples

```pycon
>>> from pathlib import Path
>>> from lacing.artifact import Artifact, hash_file
>>> # Create one from a path:
>>> import tempfile
>>> with tempfile.NamedTemporaryFile("wb", suffix=".bin", delete=False) as f:
...     _ = f.write(b"hello world")
...     p = Path(f.name)
>>> a = Artifact.from_path(p, kind="text", was_generated_by="test:doctest",
...                        was_attributed_to="user:thor")
>>> a.kind
'text'
>>> a.bytes_size
11
>>> len(a.asset_id) == 64  # SHA-256 hex
True
>>> a.path == p
True
```

An artifact that was *acquired* rather than made carries a [`Rights`](_autosummary/lacing.artifact.html.md#lacing.artifact.Rights)
record (`None` means “we made this”, not “unknown”):

```pycon
>>> from lacing.artifact import Rights
>>> a = Artifact.from_bytes(b"png", kind="image", was_generated_by="fetch:openverse",
...     was_attributed_to="user:thor",
...     rights=Rights(provider="openverse", license="by-sa", author="Ada"))
>>> a.rights.license
'by-sa'
>>> Artifact.from_bytes(b"x", kind="text", was_generated_by="user:t",
...     was_attributed_to="u").rights is None
True
```

Round-trip through JSON:

```pycon
>>> import json
>>> data = a.model_dump_json()
>>> b = Artifact.model_validate_json(data)
>>> b.asset_id == a.asset_id
True
```

### Module Attributes

| [`ArtifactKind`](_autosummary/lacing.artifact.html.md#lacing.artifact.ArtifactKind)                 | Coarse mime-class.                                                                                                                                              |
|-------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`REVENUE_CAP`](_autosummary/lacing.artifact.html.md#lacing.artifact.REVENUE_CAP)                  | use is allowed only below an annual revenue, given as `usd` (a positive int), e.g. a model licence's USD 1,000,000 cap.                                         |
| [`TERRITORY_EXCLUDED`](_autosummary/lacing.artifact.html.md#lacing.artifact.TERRITORY_EXCLUDED)           | use is not allowed in the territories listed in `codes` (non-empty; ISO 3166-1 alpha-2 country codes, or a region code such as `"EU"`, recorded verbatim).      |
| [`NO_STANDALONE_REDISTRIBUTION`](_autosummary/lacing.artifact.html.md#lacing.artifact.NO_STANDALONE_REDISTRIBUTION) | the asset may not be redistributed on its own (only inside a larger work), e.g. a model licence that bars standalone redistribution of its output (lacing#177). |

### Functions

| [`hash_bytes`](_autosummary/lacing.artifact.html.md#lacing.artifact.hash_bytes)(data)                  | Return the canonical `asset_id` (SHA-256 hex) for `data`.             |
|------------------------------------------------------------------------------------|-----------------------------------------------------------------------|
| [`hash_file`](_autosummary/lacing.artifact.html.md#lacing.artifact.hash_file)(path, \*[, chunk_size]) | Return the canonical `asset_id` (SHA-256 hex) for the file at `path`. |

### Classes

| [`Artifact`](_autosummary/lacing.artifact.html.md#lacing.artifact.Artifact)(\*, asset_id, kind[, path, url, ...])   | A content-addressed generated file with provenance.                    |
|---------------------------------------------------------------------------------------------------|------------------------------------------------------------------------|
| [`Restriction`](_autosummary/lacing.artifact.html.md#lacing.artifact.Restriction)(\*, kind[, terms])                   | One usage restriction that a licence code does not imply (lacing#106). |
| [`Rights`](_autosummary/lacing.artifact.html.md#lacing.artifact.Rights)(\*, provider[, id, title, license, ...])  | Who owns the bytes of an *acquired* artifact, and on what terms.       |

### *class* lacing.artifact.Artifact(`*`, asset_id, kind, path=None, url=None, bytes_size, duration_s=None, mime=None, provenance, cost_usd=None, producer_call_id=None, rights=None)

Bases: `BaseModel`

A content-addressed generated file with provenance.

`asset_id` is the SHA-256 hex digest of the artifact’s bytes. Two
artifacts with the same `asset_id` are byte-identical regardless of
where they live — so caches keyed on `asset_id` are safe across
machines and re-runs.

`provenance` reuses [`lacing.Provenance`](_autosummary/lacing.html.md#lacing.Provenance) so the lineage chain
(`was_derived_from`, `was_generated_by`) is the same for artifacts
and annotations. An annotation referencing an artifact does so via
`MediaRef(asset_id=artifact.asset_id, …)`.

#### *classmethod* from_bytes(data, `*`, kind, was_generated_by, was_attributed_to, path=None, url=None, was_derived_from=(), activity='create', generated_at_time=None, duration_s=None, mime=None, cost_usd=None, producer_call_id=None, rights=None)

Create an Artifact from in-memory bytes.

* **Return type:**
  [`Artifact`](_autosummary/lacing.artifact.html.md#lacing.artifact.Artifact)

#### *classmethod* from_path(path, `*`, kind, was_generated_by, was_attributed_to, was_derived_from=(), activity='create', generated_at_time=None, duration_s=None, mime=None, cost_usd=None, producer_call_id=None, rights=None)

Create an Artifact from a local file. Hashes the file’s bytes.

* **Return type:**
  [`Artifact`](_autosummary/lacing.artifact.html.md#lacing.artifact.Artifact)

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

#### to_media_ref(interval)

Return a [`lacing.MediaRef`](_autosummary/lacing.html.md#lacing.MediaRef) pointing at this artifact.

Use this to attach an annotation to a region of the artifact:
`MediaRef(asset_id=artifact.asset_id, interval=…)`.

* **Return type:**
  MediaRef

### lacing.artifact.ArtifactKind

Coarse mime-class. Producers should pick the closest match; consumers
should switch on this *before* falling back to `mime`/`path.suffix`.

alias of [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[‘image’, ‘video’, ‘audio’, ‘json’, ‘text’, ‘binary’]

### lacing.artifact.NO_STANDALONE_REDISTRIBUTION *= 'no_standalone_redistribution'*

the asset may not be
redistributed on its own (only inside a larger work), e.g. a model licence that
bars standalone redistribution of its output (lacing#177).

* **Type:**
  A [`Restriction`](_autosummary/lacing.artifact.html.md#lacing.artifact.Restriction) kind with no parameters

### lacing.artifact.REVENUE_CAP *= 'revenue_cap'*

use is allowed only below an annual revenue,
given as `usd` (a positive int), e.g. a model licence’s USD 1,000,000 cap.

* **Type:**
  A [`Restriction`](_autosummary/lacing.artifact.html.md#lacing.artifact.Restriction) kind

### *class* lacing.artifact.Restriction(`*`, kind, terms=None, \*\*extra_data)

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
([`REVENUE_CAP`](_autosummary/lacing.artifact.html.md#lacing.artifact.REVENUE_CAP), [`TERRITORY_EXCLUDED`](_autosummary/lacing.artifact.html.md#lacing.artifact.TERRITORY_EXCLUDED), and the parameterless
[`NO_STANDALONE_REDISTRIBUTION`](_autosummary/lacing.artifact.html.md#lacing.artifact.NO_STANDALONE_REDISTRIBUTION)) have their parameters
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

### *class* lacing.artifact.Rights(`*`, provider, id=None, title=None, license=None, license_url=None, attribution=None, source_page_url=None, author=None, author_url=None, cacheable=None, restrictions=())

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
  [`Restriction`](_autosummary/lacing.artifact.html.md#lacing.artifact.Restriction); an output whose terms depend on the account’s plan tier
  > names the tier in `license`). `rights is None` then narrows to “we made it
  > and nothing is owed”. There is no separate field for the AI disclosure: it is
  > derived from `provenance.was_generated_by` by

  [`lacing.owes_ai_disclosure()`](_autosummary/lacing.html.md#lacing.owes_ai_disclosure) (fail-closed: only a generator known not
  : to be a model, `user:`, `adapter:`, `system:`, is left undisclosed),
    so the two cannot disagree, and a consumer
    that lists credits shows the disclosure from provenance and the terms from here.
- `restrictions` carries what a licence code cannot: a revenue cap, an
  excluded territory ([`Restriction`](_autosummary/lacing.artifact.html.md#lacing.artifact.Restriction)). Consumers classify by
  `license` and enforce every restriction on top.

`model_copy(update=...)` skips validation (pydantic’s rule); build a new
`Rights` to change a field.

`provider` is required, so an empty `Rights()` cannot exist: an
artifact either has no record (we made it) or says where it came from.
Text fields are `None` or non-blank; a blank string is refused.

An artifact catalog is often keyed by `asset_id` (the content hash), so
two records for the *same bytes* are one row. By default
[`lacing.ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore) keeps the existing `rights` when a record
with `rights=None` replaces one for the same bytes (its default
`on_write` policy, [`lacing.keep_rights()`](_autosummary/lacing.html.md#lacing.keep_rights); lacing#60): the bytes’
obligations do not lapse because someone recorded them again. An explicit
`rights` replaces the old one; to clear rights, delete the record first.
`on_write=None` restores last-write-wins, and a policy that refuses such
a write instead is a small function passed as `on_write`.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### lacing.artifact.TERRITORY_EXCLUDED *= 'territory_excluded'*

use is not allowed in the territories listed in
`codes` (non-empty; ISO 3166-1 alpha-2 country codes, or a region code such
as `"EU"`, recorded verbatim).

* **Type:**
  A [`Restriction`](_autosummary/lacing.artifact.html.md#lacing.artifact.Restriction) kind

### lacing.artifact.hash_bytes(data)

Return the canonical `asset_id` (SHA-256 hex) for `data`.

```pycon
>>> hash_bytes(b"hello world")[:8]
'b94d27b9'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.artifact.hash_file(path, `*`, chunk_size=1048576)

Return the canonical `asset_id` (SHA-256 hex) for the file at `path`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/lacing.artifact_ref.html.md

# lacing.artifact_ref

One spelling for a reference to an artifact: `artifact:[<store>/]<key>[@<sha256>]`.

Consumers of [`lacing.ArtifactStore`](_autosummary/lacing.html.md#lacing.ArtifactStore) hand references to artifacts across
process and tool boundaries (an records them in a take’s provenance; reelee’s
MCP tools return them). [`ArtifactRef`](_autosummary/lacing.artifact_ref.html.md#lacing.artifact_ref.ArtifactRef) is the one parser and formatter for
that text, so the spelling cannot drift between them (lacing#90):

- `<key>` is the id the artifact is filed under in its store’s catalog.
- `<store>/`, optional, names the store within a *mall* (a mapping of store
  names to stores). The text alone cannot tell `takes/a` (key `a` of store
  `takes`) from a key `takes/a`, so [`ArtifactRef.parse()`](_autosummary/lacing.artifact_ref.html.md#lacing.artifact_ref.ArtifactRef.parse) keeps the
  whole name as the key and [`ArtifactRef.locate()`](_autosummary/lacing.artifact_ref.html.md#lacing.artifact_ref.ArtifactRef.locate) splits it against a mall.
- `@<sha256>`, optional, pins the content: a pinned reference names those
  bytes, even after the key is re-saved with other content.

[`lacing.ArtifactStore.resolve()`](_autosummary/lacing.html.md#lacing.ArtifactStore.resolve) reads what a reference names in one store;
[`lacing.resolve_in_mall()`](_autosummary/lacing.html.md#lacing.resolve_in_mall) locates its store in a mall first.

The syntax has one ambiguity no parser can remove: an unlocated
`artifact:takes/a` names key `a` of store `takes` today, but key
`takes/a` of the default store once that store gains such a key.

Differences from an’s `parse_artifact_ref` (for its adoption):

- `artifact:takes/` (an empty rest) and `artifact:takes//a` (a rest that is
  not a key) go to the default store with the whole name as key.
- Text without the `artifact:` prefix raises `ValueError`; an sliced the
  prefix’s length off whatever it was given.
- `artifact: x` (a space after the prefix) is refused; reelee’s lenient strip
  of such text stays in reelee.

```pycon
>>> ref = ArtifactRef.parse("artifact:takes/a@" + "0" * 64)
>>> ref.key, ref.store, ref.pin == "0" * 64
('takes/a', None, True)
>>> ref.format() == "artifact:takes/a@" + "0" * 64
True
>>> ArtifactRef("a", store="takes").format()
'artifact:takes/a'
>>> mall = {"transcripts": {"takes/a": 1}, "takes": {}}
>>> ArtifactRef.parse("artifact:takes/a").locate(mall, default_store="transcripts")
ArtifactRef(key='takes/a', store='transcripts', pin=None)
```

### Functions

| [`is_artifact_ref`](_autosummary/lacing.artifact_ref.html.md#lacing.artifact_ref.is_artifact_ref)(text)   | Whether [`ArtifactRef.parse()`](_autosummary/lacing.artifact_ref.html.md#lacing.artifact_ref.ArtifactRef.parse) accepts `text` (surrounding space ignored); `False` for anything that is not a `str`.   |
|--------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------|

### Classes

| [`ArtifactRef`](_autosummary/lacing.artifact_ref.html.md#lacing.artifact_ref.ArtifactRef)(key[, store, pin])   | A reference to an artifact: its `key`, the `store` that files it when known, and the content `pin` when it names one: the store's content hash, 64 hex digits of SHA-256 (an `Artifact.asset_id`), kept lowercase.   |
|-----------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|

### *class* lacing.artifact_ref.ArtifactRef(key, store=None, pin=None)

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
  [`ArtifactRef`](_autosummary/lacing.artifact_ref.html.md#lacing.artifact_ref.ArtifactRef)

#### *classmethod* parse(text, `*`, require_prefix=True)

The reference `text` spells, with the whole name as `key`
(`store` is `None`; see [`locate()`](_autosummary/lacing.artifact_ref.html.md#lacing.artifact_ref.ArtifactRef.locate)).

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
  [`ArtifactRef`](_autosummary/lacing.artifact_ref.html.md#lacing.artifact_ref.ArtifactRef)

### lacing.artifact_ref.is_artifact_ref(text)

Whether [`ArtifactRef.parse()`](_autosummary/lacing.artifact_ref.html.md#lacing.artifact_ref.ArtifactRef.parse) accepts `text` (surrounding space
ignored); `False` for anything that is not a `str`.

```pycon
>>> is_artifact_ref("artifact:transcripts/t"), is_artifact_ref("take.srt")
(True, False)
>>> is_artifact_ref("artifact: Hello there.")
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)


# _autosummary/lacing.artifact_store.html.md

# lacing.artifact_store

Artifact store — a metadata catalog and a blob store behind one facade.

An [`Artifact`](_autosummary/lacing.artifact.html.md#lacing.artifact.Artifact) describes a generated file; this module
*persists* artifacts. It is the storage layer that `reelee` (and any other
producer) builds on so artifacts survive a process restart and are reachable
from another machine — not just from the browser tab that generated them.

## Design

The store keeps **three concerns separate** (see
`misc/docs/Artifact Store Architecture — design notes.md`):

- **Data organization** — artifacts are *physically flat*: a **catalog**
  (`id -> record`) holds metadata, a **blob store** (`content_hash ->
  bytes`) holds the heavy bytes. Neither key encodes ownership or grouping.
- **Infrastructure mapping** — [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore) is a thin *facade* that
  composes two **injected** key-value stores. The backing stores are ordinary
  `MutableMapping` objects, so the backend swaps (in-memory -> filesystem ->
  object store) by dependency injection, with no change to callers.
- **Access calculus** — deliberately *absent here*. [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore) is
  an unprivileged primitive that checks nothing; a caller that needs access
  control wraps it in a permission-enforcing facade of its own.

Identity is an **explicit string key**, not assumed to be the content hash:
artifacts often get a stable id *before* their bytes exist (and hence before
they can be hashed). The catalog is therefore generic over the record type and
keyed by whatever id the caller chooses; the content hash, when known, is just
a field on the record and the key of the blob store.

Consistency: there is no transaction spanning the two stores, so `save()`
writes the **blob first, then the catalog row**. Because blobs are
content-addressed the blob write is idempotent; a crash in between leaves at
worst an unreferenced (orphan) blob — never a catalog row pointing at missing
bytes.

### Examples

```pycon
>>> from lacing import Artifact
>>> store = ArtifactStore.in_memory()
>>> art = Artifact.from_bytes(
...     b"fake-png-bytes", kind="image",
...     was_generated_by="agent:flux", was_attributed_to="user:thor",
... )
>>> _ = store.save(art.asset_id, art)
>>> store[art.asset_id].kind
'image'
>>> art.asset_id in store
True
>>> len(store)
1
```

### Functions

| [`content_hash_of`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.content_hash_of)(record)                           | The content hash naming `record`'s bytes in the blob store, if it has one.                                                                        |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------|
| [`keep_rights`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.keep_rights)(record, previous, \*[, content_hash]) | `record`, carrying forward the `rights` of the record it replaces when it states none for the same bytes (lacing#60; the choice is in lacing#94). |
| [`resolve_in_mall`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.resolve_in_mall)(ref, mall, \*, default_store)     | What `ref` names in `mall` (store names -> [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)).                                       |

### Classes

| [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)(catalog[, blobs, on_write, ...])    | Facade over an artifact `catalog` and an optional `blobs` store.                     |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------|
| [`ResolvedArtifact`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ResolvedArtifact)(key, record, content_hash, data) | What [`ArtifactStore.resolve()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.resolve) found. |

### *class* lacing.artifact_store.ArtifactStore(catalog, blobs=None, \*, on_write=<function keep_rights>, content_hash_of=<function content_hash_of>)

Bases: [`MutableMapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.MutableMapping)

Facade over an artifact `catalog` and an optional `blobs` store.

The object *is* a `MutableMapping[str, record]` over the catalog —
`store[artifact_id]`, iteration, `len`, `get`, `clear` and the
rest of the mapping surface all act on artifact **metadata records**. The
heavier byte operations ([`put_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.put_blob), [`get_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.get_blob),
[`has_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.has_blob)) are rich methods that are deliberately *not* squeezed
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
    containment check, so go through [`delete_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.delete_blob) and
    [`iter_blobs()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.iter_blobs) (and the read methods) rather than touching
    `store.blobs` directly (lacing#55).
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Keyword-only. `on_write(record, previous) -> record`, the
    policy every catalog write through the facade (`store[k] = r`,
    [`save()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.save), `update`) passes through. `previous()` reads the
    record being replaced: `None` for a new key; it raises
    `ValueError` when that record cannot be read (it may hold rights,
    so delete it to write over it). The default,
    [`keep_rights()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.keep_rights), keeps the `rights` of a record replaced by a
    rights-less one for the same bytes (lacing#60); `None` writes
    records as given (last write wins). The default policy matches
    records by the store’s `content_hash_of`; a policy that wraps
    [`keep_rights()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.keep_rights) passes it on itself (`content_hash=`). Writes straight to
    `catalog` bypass it.
  * **content_hash_of** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – Keyword-only. `content_hash_of(record) -> str | None`, how
    the store reads the blob hash a record names. [`resolve()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.resolve),
    [`count_refs()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.count_refs) and the default `on_write` ([`keep_rights()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.keep_rights))
    all use it. Defaults to [`content_hash_of()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.content_hash_of); [`from_sql()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_sql)
    sets it from its `content_hash_of` argument, so the store and
    its `content_hash` column agree.

Construct one with [`in_memory()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.in_memory) or [`from_directory()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_directory) rather than
wiring the backing stores by hand, unless you are injecting a custom
backend.

#### blob_location(content_hash)

Resolve the cheapest *servable* location for a blob — without
reading its bytes. The capability the HTTP layer probes to serve a
blob the most efficient way, generalizing [`blob_path()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.blob_path) so
filesystem / S3 / R2 backends all answer one probe:

- **object-store** backends (S3/R2) that expose a presigned-URL
  capability — a `url_for(content_hash)` callable — return a \*\*URL
  string\*\*, so the caller can 302-redirect and let the object store
  serve the bytes (and HTTP `Range`) directly, off the app process;
- **filesystem** backends return a local **Path** (see
  [`blob_path()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.blob_path)) so the caller hands the OS the file (Range free);
- everything else (plain `dict`, or a missing blob) returns
  `None` — the cue to fall back to [`iter_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.iter_blob) streaming.

Callers treat `None` as “stream it”, not as an error.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### blob_path(content_hash)

Return the local filesystem path of the blob, or `None`.

The store’s blob backend is opaque (any `MutableMapping`), but some
backends — notably the filesystem-backed `dol.Files` produced by
[`from_directory()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_directory) — store each blob as one file under a known
root directory. This method exposes that path *when available*, so a
caller (e.g. a FastAPI route serving video) can hand the OS the file
descriptor and let it answer HTTP `Range` requests directly. It
returns `None` for:

- blob stores without a `rootdir` attribute (e.g. plain `dict`,
  object-store backends — callers should fall back to
  [`iter_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.iter_blob));
- blobs that are not present.
- a `content_hash` that does not resolve to a path *inside*
  `rootdir` (path traversal, e.g. `"../../etc/passwd"` or an
  absolute path, or a same-named symlink pointing outside the
  store) — refused rather than served (lacing#50).

Callers must treat `None` as the cue to use the streaming read
path, not as an error. Deleting and listing blobs have contained
counterparts too ([`delete_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.delete_blob), [`iter_blobs()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.iter_blobs)), and the
[`from_directory()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_directory) catalog confines artifact ids the same way
(lacing#55).

The containment check is *point-in-time*: the returned path is the
fully resolved, symlink-free location of a regular file that was
inside `rootdir` when checked. The caller opens it later, by name,
so if untrusted parties can write into `rootdir` itself, open it
with `O_NOFOLLOW` — or serve via [`iter_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.iter_blob), which reads
through a descriptor and has no such window.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### content_hash_of()

The content hash naming `record`’s bytes in the blob store, if it has one.

Its `asset_id` (a [`lacing.Artifact`](_autosummary/lacing.html.md#lacing.Artifact)) when that is a string, else its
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
[`blob_location()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.blob_location) probing a blob store for `url_for`): a catalog
backend that can answer the count cheaply — the SQL catalog from
[`from_sql()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_sql), via an indexed `content_hash` column — exposes a
`refcount_by_content_hash` callable, and this method uses it so the
count is **one indexed query, not a full catalog scan**. Any other
catalog (dict, `Files`) falls back to scanning every record. The
facade is unchanged either way; only the speed differs. The scan reads
each record’s hash with the store’s `content_hash_of`, the accessor
[`from_sql()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_sql) also fills its column with, so both agree.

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
a key is deleted only if [`has_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.has_blob) would say it exists — a
regular file that resolves inside `rootdir` (see
`_ContainedDirStore`, the same gate the catalog of
[`from_directory()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_directory) uses). A key that escapes (`..`, an absolute path, a
NUL, a symlink pointing outside) raises `KeyError` exactly like a
missing blob, as does any key with a `..` segment, and nothing
outside the root is touched. The deletion itself is delegated to the
backend’s own `__delitem__` on the key as given (normalised), so the
backend’s delete policy (e.g. `dol.Files` moving files to the
trash) is unchanged, and deleting an in-root symlink removes the
link, never the blob it points at.

The check is point-in-time, like [`blob_path()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.blob_path): a party that can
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

A thin convenience over [`from_s3()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_s3) (blobs) and [`from_sql()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_sql)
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
  * **s3_kwargs** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Extra kwargs forwarded to [`from_s3()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_s3) (credentials,
    `endpoint_url` for R2/MinIO/Supabase, `region_name`, …).
  * **sql_kwargs** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Extra kwargs forwarded to [`from_sql()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_sql)
    (`content_hash_of`, SQLAlchemy engine kwargs, …).
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)).
* **Return type:**
  [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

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
    Defaults to [`Artifact`](_autosummary/lacing.artifact.html.md#lacing.artifact.Artifact); callers with
    their own record schema pass their model here.
  * **blob_delete_func** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – How the blob store deletes a file, given its
    path. `None` keeps `dol.Files`’ default (move to the OS
    trash); pass `os.remove` when blobs are derived data and a
    delete should free the disk.
  * **catalog_delete_func** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The same for the catalog’s record files.
    `None` keeps `dol.Files`’ default (move to the OS trash,
    a sensible default for records); pass `os.remove` for a
    delete that is final.
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)).
  * **create** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Lay out `catalog/` and `blobs/` now (the default).
    `False` makes nothing until the first write, so a host that
    opens stores over many roots leaves no empty folders behind
    (lacing#155): a missing folder reads as empty, each write
    makes the folder it needs, and a failed write removes it
    again. `store.blobs` is then a `dol.mk_dirs_if_missing`
    store, so a raw nested key (`store.blobs["a/b"]`) makes
    `blobs/a/`; keys leaving `blobs/` are still refused.
* **Return type:**
  [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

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
immutable, dedup-friendly, forever-cacheable keys. [`blob_location()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.blob_location)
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
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)).
  * **\*\*s3_kwargs** – Forwarded to `s3dol.s3_store` — `endpoint_url`
    (set for R2 / MinIO / Supabase), `region_name`, `profile`,
    `credentials`, `preset`, `anon`, `on_missing_bucket`.
    The pre-v1 spellings (`aws_access_key_id` /
    `aws_secret_access_key` / `aws_session_token` /
    `profile_name` / `make_bucket`) are still accepted and
    translated, with a `DeprecationWarning`.
* **Return type:**
  [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

Requires `s3dol>=1` (and `boto3`) — imported lazily so the
dependency is only needed when this constructor is used.

#### *classmethod* from_sql(uri, \*, blobs=None, record_type=<class 'lacing.artifact.Artifact'>, collection_name='artifact_catalog', content_hash_of=None, on_write=<function keep_rights>, create_content_hash_index=True, \*\*db_kwargs)

An ArtifactStore with a **SQL-backed catalog** (durable, queryable)
via `sqldol` — the SQL counterpart of [`from_s3()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_s3)’s object store.

The catalog row schema is deliberately minimal and **vendor-neutral**:
one `TEXT` column holds the record serialized exactly as
[`from_directory()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_directory) serializes it (`record.model_dump_json` out,
`record_type.model_validate_json` in), and one indexed `content_hash`
column carries the record’s blob hash so the GC reference count
([`count_refs()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.count_refs)) and the holder of pinned bytes whose key moved
([`resolve()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.resolve)) are each a single indexed query rather than a full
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
persistence; see [`from_aws()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_aws) for the common S3 + SQL pairing).

* **Parameters:**
  * **uri** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – SQLAlchemy connection URI (`sqlite:///…` or
    `postgresql://…`). The single knob that selects the vendor.
  * **blobs** ([`MutableMapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.MutableMapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Optional `content_hash -> bytes` blob store. `None` for a
    catalog-only store.
  * **record_type** ([`type`](https://docs.python.org/3/builtins/functions.html#type)[`BaseModel`]) – The pydantic model the catalog deserializes JSON into.
    Defaults to [`Artifact`](_autosummary/lacing.artifact.html.md#lacing.artifact.Artifact); callers with
    their own record schema pass their model here.
  * **collection_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The SQL table name for the catalog.
  * **content_hash_of** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – How to read a record’s blob hash for the indexed
    `content_hash` column. Defaults to `asset_id` (the canonical
    Artifact field), then `content_hash`. Pass a callable for a
    record whose hash lives elsewhere; records without a hash store
    an empty string. It becomes the store’s `content_hash_of` (see
    [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)), so [`resolve()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.resolve), [`count_refs()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.count_refs)
    and [`keep_rights()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.keep_rights) read the same hash as the column.
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)).
  * **create_content_hash_index** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Create the `content_hash` index on open
    (best-effort, `IF NOT EXISTS`). Pass `False` where the index
    is managed out of band, e.g. built `CONCURRENTLY` on a large
    Postgres table, which a plain build would lock for writes.
  * **\*\*db_kwargs** – Forwarded to `sqldol.SQLAlchemyStore` /
    SQLAlchemy’s `create_engine` (e.g. `connect_args`,
    `pool_size`).
* **Return type:**
  [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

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

On a filesystem-backed store this is exactly “would [`get_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.get_blob)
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
[`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)).

* **Return type:**
  [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)

#### index()

Return the whole catalog as a plain dict (e.g. for UI hydration).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), `BaseModel`]

#### interrupted_writes()

The staging files of writes that never finished (lacing#104, #118).

[`put_blob_stream()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.put_blob_stream) (and so [`put_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.put_blob)) stages into a hidden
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

The streaming counterpart to [`get_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.get_blob) — what an HTTP response
body iterates over when serving a large blob without holding it all
in process memory. The default implementation reads the whole blob
via [`get_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.get_blob) and re-chunks it; a filesystem-backed store can
be swapped for a true streaming reader without changing this API.

* **Raises:**
  [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – no blob exists for `content_hash`.
* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes)]

#### iter_blobs()

Yield the content hash (key) of every blob in the blob store.

The contained counterpart of `iter(store.blobs)` (lacing#55). On a
filesystem-backed store it yields exactly the keys [`has_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.has_blob)
accepts — regular files inside `rootdir` — and never descends into
a symlinked directory (`dol.Files` does, so its listing can yield
files that live outside the root, or loop on a symlink cycle).
Hidden entries are skipped, as `dol.Files` skips them, which also
keeps the in-flight staging files of [`put_blob_stream()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.put_blob_stream) (dol’s
hidden `.<name>.<hex>.tmp`, or an older version’s `.blob-*.part`)
out of the listing.

Yields nothing when no blob store is configured; other backends are
iterated as they are.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### on_write(previous, \*, content_hash=<function content_hash_of>)

`record`, carrying forward the `rights` of the record it replaces when
it states none for the same bytes (lacing#60; the choice is in lacing#94).

[`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)’s default `on_write` policy. Identical bytes carry
the same third-party obligations whoever records them again, and
`rights is None` reads as “we made this”, so a rights-less re-record must
not erase them. An explicit `rights` replaces the old one; other bytes
(another [`content_hash_of()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.content_hash_of)) do not inherit; to clear rights on
purpose, delete the record first.

`previous` is called only when a carry is possible: `record` is a
pydantic model with a `rights` field set to `None` and a content hash.
Anything else (a dict, a record without `rights`, a record filed before
its bytes exist) is returned as given, without reading the catalog. A
rights-less record *with* a content hash costs one catalog read. The
guarantee holds for one writer at a time: the read and the write are not
atomic. `content_hash` reads a record’s hash (as the default policy,
[`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore) passes its own `content_hash_of`).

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
whose bytes went bad on disk; [`verify_blobs()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.verify_blobs) finds such a blob
and [`repair_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.repair_blob) rewrites it. Its file mode is kept too.
Delegates to [`put_blob_stream()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.put_blob_stream) so there is one write path for new
blobs, and therefore one atomicity story (lacing#25); [`repair_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.repair_blob), which
overwrites a bad one, goes through the same dol write path.

* **Raises:**
  [**RuntimeError**](https://docs.python.org/3/builtins/exceptions.html#RuntimeError) – no blob store is configured.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### put_blob_stream(chunks)

Stream `chunks` content-addressed; return their SHA-256 hash.

The streaming-friendly counterpart to [`put_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.put_blob) — callers hand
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
  went bad ([`repair_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.repair_blob) does) nor resets its file mode.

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
be held in memory, as for [`put_blob_stream()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.put_blob_stream)). It must hash to
`content_hash` (`ValueError` otherwise, nothing written; an iterable is only checked
when a write happens), so a repair can only ever put back the right bytes. Returns `False` when the stored blob already hashes
to its name (nothing written, a chunk iterable is not consumed), `True` when it
was missing or corrupt and has been rewritten. On a filesystem store the rewrite
goes through the one write path of [`put_blob_stream()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.put_blob_stream)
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

`ref` is an [`lacing.ArtifactRef`](_autosummary/lacing.html.md#lacing.ArtifactRef) or its text. Its `store` is not
consulted: this store is the one it names. References spanning a mall go
through [`resolve_in_mall()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.resolve_in_mall), which picks the store first.

Unpinned, it reads the record at `ref.key` and the bytes its content
hash names (the store’s `content_hash_of`). Pinned, it reads the pinned bytes
even when the key has since been saved with other content or removed. A
pin is the store’s content hash: the SHA-256 hex digest of the bytes, as
[`save()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.save) and [`put_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.put_blob) compute it. The record is the one at
the key if it still holds those bytes, else the first other record that
does, else `None`. That other record comes from one indexed lookup
when the catalog offers it (the SQL catalog of [`from_sql()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_sql)), else
from a scan of the catalog.

With `read=False` it only checks that the bytes exist
([`has_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.has_blob)) and leaves `data` as `None`, so a caller that
streams (a video, say) can use [`iter_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.iter_blob) or [`blob_path()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.blob_path)
on `content_hash`. That mode does **not** check the bytes against the
pin; with `read=True` a pinned read does.

* **Raises:**
  * [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – no record at the key (unpinned), a record with no content
        yet, no blob store (`blobs=None`), or no bytes for the content.
  * [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – `ref` text is not a reference, the record at the key
        is damaged (unpinned; pydantic’s error), or the bytes read do
        not hash to the pin.
* **Return type:**
  [`ResolvedArtifact`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ResolvedArtifact)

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
        [`from_directory()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.from_directory)’s does) is asked first, so a refused
        id or record leaves no blob (lacing#160). Catalogs without one
        (dict, SQL, S3) refuse nothing a dry run could predict. A
        write that fails for another reason (a read-only folder, a full
        disk) still leaves the blob, which is content-addressed and so
        harmless to keep.

#### verify_blobs()

Yield the name of every blob whose bytes do not hash to that name.

The check plain reads skip (lacing#232): [`get_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.get_blob) serves what is
on disk, and [`put_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.put_blob) keeps a same-size blob already there
rather than rewriting it, so a flipped byte or a zero-filled file after
a power loss would otherwise go unnoticed until a pinned
[`resolve()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.resolve). Re-hashes every entry listed by [`iter_blobs()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.iter_blobs),
streaming a filesystem blob in chunks. Repair one with
[`repair_blob()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.repair_blob).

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

### *class* lacing.artifact_store.ResolvedArtifact(key, record, content_hash, data)

Bases: [`NamedTuple`](https://docs.python.org/3/library/typing.html#typing.NamedTuple)

What [`ArtifactStore.resolve()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.resolve) found.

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

### lacing.artifact_store.content_hash_of(record)

The content hash naming `record`’s bytes in the blob store, if it has one.

Its `asset_id` (a [`lacing.Artifact`](_autosummary/lacing.html.md#lacing.Artifact)) when that is a string, else its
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

### lacing.artifact_store.keep_rights(record, previous, \*, content_hash=<function content_hash_of>)

`record`, carrying forward the `rights` of the record it replaces when
it states none for the same bytes (lacing#60; the choice is in lacing#94).

[`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)’s default `on_write` policy. Identical bytes carry
the same third-party obligations whoever records them again, and
`rights is None` reads as “we made this”, so a rights-less re-record must
not erase them. An explicit `rights` replaces the old one; other bytes
(another [`content_hash_of()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.content_hash_of)) do not inherit; to clear rights on
purpose, delete the record first.

`previous` is called only when a carry is possible: `record` is a
pydantic model with a `rights` field set to `None` and a content hash.
Anything else (a dict, a record without `rights`, a record filed before
its bytes exist) is returned as given, without reading the catalog. A
rights-less record *with* a content hash costs one catalog read. The
guarantee holds for one writer at a time: the read and the write are not
atomic. `content_hash` reads a record’s hash (as the default policy,
[`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore) passes its own `content_hash_of`).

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

### lacing.artifact_store.resolve_in_mall(ref, mall, `*`, default_store, read=True)

What `ref` names in `mall` (store names -> [`ArtifactStore`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore)).

The store is the one `ArtifactRef.locate()` picks; the rest is that
store’s [`ArtifactStore.resolve()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.resolve).

* **Raises:**
  * [**LookupError**](https://docs.python.org/3/builtins/exceptions.html#LookupError) – the store is not in `mall` (the message names those
        that are); a plain `LookupError`, so `except KeyError` still
        tells “no such key” from “no such store”.
  * [**TypeError**](https://docs.python.org/3/builtins/exceptions.html#TypeError) – the store has no `resolve` method.
  * [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError)**,** [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – what [`ArtifactStore.resolve()`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ArtifactStore.resolve) raises.
* **Return type:**
  [`ResolvedArtifact`](_autosummary/lacing.artifact_store.html.md#lacing.artifact_store.ResolvedArtifact)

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


# _autosummary/lacing.bodies.html.md

# lacing.bodies

Built-in body schemas.

Each module in this package defines one body schema (Pydantic v2 model)
and registers it under an `annot://schema/<name>/v<major>` URI.

These are the seed schemas users can reach for; they’re not authoritative
beyond demonstrating the pattern. Custom packages should register their
own under their own names.

Importing this package registers every built-in body schema.

### Modules

| [`aligned_track`](_autosummary/lacing.bodies.aligned_track.html.md#module-lacing.bodies.aligned_track)               | The aligned-track wire model and its store body (lacing#107).                   |
|-----------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`character_voice`](_autosummary/lacing.bodies.character_voice.html.md#module-lacing.bodies.character_voice)           | Body schema for per-character voice profiles — the shared voice vocabulary.     |
| [`continuity_violation`](_autosummary/lacing.bodies.continuity_violation.html.md#module-lacing.bodies.continuity_violation) | Body schema for continuity violations — generic, cross-media.                   |
| [`lyric_line`](_autosummary/lacing.bodies.lyric_line.html.md#module-lacing.bodies.lyric_line)                     | Body schema for one line of lyrics or subtitles on a lines tier.                |
| [`named_entity`](_autosummary/lacing.bodies.named_entity.html.md#module-lacing.bodies.named_entity)                 | Body schemas for named-entity (NER) annotations.                                |
| [`reference_lock`](_autosummary/lacing.bodies.reference_lock.html.md#module-lacing.bodies.reference_lock)             | Body schema for a *locked reference* — a first-class “this is canonical”.       |
| [`review`](_autosummary/lacing.bodies.review.html.md#module-lacing.bodies.review)                             | Body schema for review notes — the edit-loop's communication channel.           |
| [`review_candidate`](_autosummary/lacing.bodies.review_candidate.html.md#module-lacing.bodies.review_candidate)         | Body schema for review *candidates* — "this needs a human's eyes".              |
| [`song_section`](_autosummary/lacing.bodies.song_section.html.md#module-lacing.bodies.song_section)                 | Body schema for a section of a song (intro, verse, chorus) on a sections tier.  |
| [`subject_placement`](_autosummary/lacing.bodies.subject_placement.html.md#module-lacing.bodies.subject_placement)       | Body schema for *subject placement* — who is in a shot, and where.              |
| [`word`](_autosummary/lacing.bodies.word.html.md#module-lacing.bodies.word)                                 | Body schema for word-level annotations (e.g., transcription, forced alignment). |


# _autosummary/lacing.bodies.aligned_track.html.md

# lacing.bodies.aligned_track

The aligned-track wire model and its store body (lacing#107).

Timed text at every granularity — sections, lines, words, syllables, phones —
as **one** document that a TypeScript player (or any non-Python consumer)
reads through the exported JSON Schema (`lacing/schema/aligned-track/v1.json`,
then Zod, under a version pin, the way lacing-ui consumes the other schemas).

Three schemas, one set of span fields:

- `annot://schema/aligned-track/v1` ([`AlignedTrackV1`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedTrackV1)): the \*\*wire
  document\*\*. The text is stored once (`text`); each span points into it with
  `chars` offsets instead of repeating it, says how its times were obtained
  ([`SpanTime`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.SpanTime): `measured`, `interpolated` or `imported`, with
  confidence and source), and names its `parent` span. Times are \*\*integer
  milliseconds\*\*; `RationalTime` stays the persisted form
  ([`lacing.tracks.aligned`](_autosummary/lacing.tracks.aligned.html.md#module-lacing.tracks.aligned) converts, exactly, both ways).
- `annot://schema/aligned-span/v1` ([`AlignedSpanBodyV1`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedSpanBodyV1)): the body of
  one span’s annotation in a store (the interval is the annotation’s), which
  keeps the surface `text` beside the span fields so generic consumers
  (`display_text`, the cue writers) read it, and the `chars` and
  `parent_id` that make an export exact.
- `annot://schema/aligned-text/v1` ([`AlignedTextBodyV1`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedTextBodyV1)): the track’s
  text, stored once in a store as well, on one annotation spanning the asset.

Levels run from coarse to fine ([`LEVELS`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.LEVELS)); a span’s parent is of a coarser
level and comes earlier in `spans` (a pre-order listing: a parent, then
what it holds, siblings by start). A child may stray a few milliseconds
outside its parent in time (an aligner’s word against an imported line), so
containment in time is not required; containment in `chars` is.

The document is **open**: readers ignore fields they do not know (the models
use `extra="ignore"`, so the exported schema does not forbid additional
properties and a pinned Zod mirror stays lenient). `level` and `kind` are
closed enums: a new value is a new major version (`v2`), not a field a v1
reader would mis-handle. `chars` count Unicode code points, **not** JavaScript
string indices: in TypeScript, index `Array.from(text)`.

### Module Attributes

| [`LEVELS`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.LEVELS)   | the order of the levels in a track.   |
|-----------------------------------------------------------|---------------------------------------|

### Classes

| [`AlignedSpan`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedSpan)(\*, level[, chars, label, parent])    | One span of the wire document.                                          |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| [`AlignedSpanBodyV1`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedSpanBodyV1)(\*, level[, chars, label, ...]) | The body of one span's annotation (its interval is the annotation's).   |
| [`AlignedTextBodyV1`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedTextBodyV1)(\*, text[, language])           | The text of a track, stored once, on one annotation spanning the asset. |
| [`AlignedTrackV1`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedTrackV1)(\*, asset_id, text[, ...])         | An aligned text: the text once, and its spans at every level.           |
| [`SpanTime`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.SpanTime)(\*, kind[, confidence, source])          | How a span's times were obtained.                                       |

### *class* lacing.bodies.aligned_track.AlignedSpan(`*`, level, chars=None, label=None, time, start_ms, end_ms, parent=None)

Bases: `_SpanFields`, `SchemaModel`

One span of the wire document.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.bodies.aligned_track.AlignedSpanBodyV1(`*`, level, chars=None, label=None, time, text=None, parent_id=None)

Bases: `_SpanFields`, `SchemaModel`

The body of one span’s annotation (its interval is the annotation’s).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.bodies.aligned_track.AlignedTextBodyV1(`*`, text, language=None)

Bases: `SchemaModel`

The text of a track, stored once, on one annotation spanning the asset.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.bodies.aligned_track.AlignedTrackV1(\*, asset_id, text, language=None, spans=<factory>)

Bases: `SchemaModel`

An aligned text: the text once, and its spans at every level.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### lacing.bodies.aligned_track.LEVELS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('section', 'line', 'word', 'syllable', 'phone')*

the order of the levels in a track.

* **Type:**
  Coarse to fine

### *class* lacing.bodies.aligned_track.SpanTime(`*`, kind, confidence=None, source=None)

Bases: `SchemaModel`

How a span’s times were obtained.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/lacing.bodies.character_voice.html.md

# lacing.bodies.character_voice

Body schema for per-character voice profiles — the shared voice vocabulary.

URI: `annot://schema/character-voice/v1`

A character should sound the same in every line, with a chosen accent and
default emotional register — and “the way voice usually fails isn’t the
voice itself, it’s its delivery of the lines”. This body is where a
production pins that: one profile per character, read by whichever package
synthesizes a line.

Promoted here from reelee (lacing#10): the schema first shipped inside the
application layer, which meant nw and an — the packages the profile exists
to keep consistent ACROSS — could not read it without a dependency cycle.
lacing is the federation’s shared vocabulary layer; this module is the
issue’s own “Where it lives” section, finally honoured. The promotion is a
strict SUPERSET of the shipped shape: every field reelee wrote keeps its
name, type and default, so every stored body validates unchanged (no
migration), and reelee’s module becomes a re-export of this one.

What the promotion adds (the three groups the shipped subset dropped):

- `provider_voice_ids` — the per-provider map (“elevenlabs” → one id,
  “minimax” → another), so a profile survives a provider switch instead of
  being one provider’s id wearing a generic field name. `voice_id` stays
  as the primary/default id (and what every stored body already has).
- `default_emotion` — the register a character speaks in unless a line
  overrides it.
- `reference_sample_artifact_id` — a content-addressed clone sample
  (64-hex lacing `AssetId`; representable since lacing#14), for
  voice-cloning providers.

The ElevenLabs-flavoured knobs (`stability` / `similarity_boost` /
`style` / `speed` / `delivery`) stay — they are what the shipped
bodies carry and what braidio’s synthesis path reads — documented as
provider-generic 0-1 intents that a provider adapter maps or ignores.

### Classes

| [`CharacterVoiceBodyV1`](_autosummary/lacing.bodies.character_voice.html.md#lacing.bodies.character_voice.CharacterVoiceBodyV1)(\*, character_ref, voice_id)   | Body of a character-voice annotation — one character's voice profile.   |
|------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|

### *class* lacing.bodies.character_voice.CharacterVoiceBodyV1(\*, character_ref, voice_id, provider_voice_ids=<factory>, model_id=None, delivery=None, default_emotion='', stability=None, similarity_boost=None, style=None, speed=None, accent=None, reference_sample_artifact_id=None, display_name=None, notes='')

Bases: `SchemaModel`

Body of a character-voice annotation — one character’s voice profile.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/lacing.bodies.continuity_violation.html.md

# lacing.bodies.continuity_violation

Body schema for continuity violations — generic, cross-media.

URI: `annot://schema/continuity-violation/v1`

A *continuity violation* is a typed claim about a relationship between
two or more annotations: “panels 5 and 6 cross the 180° axis”, “the
character drift between panel 3 and panel 4 exceeds the embed-distance
threshold”, “object detection finds a prop in panel 7 absent from
panel 8.”

The schema is intentionally generic. Specific rule families live in
their producing packages — reelee defines axis_180, character_drift,
prop_hallucination, etc. via dedicated Transforms — but the *envelope*
that carries the result is generic enough to live in lacing.

Violations attach as `review/v1` annotations whose `review_kind ==
"continuity"` (see [`lacing.bodies.review`](_autosummary/lacing.bodies.review.html.md#module-lacing.bodies.review)).

Reference: `reelee/docs/Narrative to Storyboard.md` §6.5, §8.1.

### Module Attributes

| [`SuggestedAction`](_autosummary/lacing.bodies.continuity_violation.html.md#lacing.bodies.continuity_violation.SuggestedAction)   | Coarse action the edit-loop UI offers in response.   |
|--------------------------------------------------------------------|------------------------------------------------------|

### Classes

| [`ContinuityViolationBodyV1`](_autosummary/lacing.bodies.continuity_violation.html.md#lacing.bodies.continuity_violation.ContinuityViolationBodyV1)(\*, rule, ...[, ...])   | Body of a continuity-violation annotation.   |
|----------------------------------------------------------------------------------------------------|----------------------------------------------|

### *class* lacing.bodies.continuity_violation.ContinuityViolationBodyV1(\*, rule, annotation_ids, severity='warn', detection_method='', detection_value=None, threshold=None, suggested_fix='', suggested_action='manual_edit', evidence=<factory>)

Bases: `SchemaModel`

Body of a continuity-violation annotation.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### lacing.bodies.continuity_violation.SuggestedAction

Coarse action the edit-loop UI offers in response. Producing
Transforms pick one; the FE wires each to a button + acture command.

alias of [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[‘regen_panel’, ‘regen_with_ref’, ‘manual_edit’, ‘accept’]


# _autosummary/lacing.bodies.lyric_line.html.md

# lacing.bodies.lyric_line

Body schema for one line of lyrics or subtitles on a lines tier.

URI: `annot://schema/lyric-line/v1`. Written by
[`lacing.tracks.subtitle.SubtitleBuilder`](_autosummary/lacing.tracks.subtitle.html.md#lacing.tracks.subtitle.SubtitleBuilder) and the LRC adapter. Permissive:
a caller’s own fields (`extra=`) are kept.

### Classes

| [`LyricLineBodyV1`](_autosummary/lacing.bodies.lyric_line.html.md#lacing.bodies.lyric_line.LyricLineBodyV1)(\*, text[, line_index, section])   | A line of text, with its position in the song.   |
|-----------------------------------------------------------------------------------------------------|--------------------------------------------------|

### *class* lacing.bodies.lyric_line.LyricLineBodyV1(`*`, text, line_index=None, section=None, \*\*extra_data)

Bases: `SchemaModel`

A line of text, with its position in the song.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'allow', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/lacing.bodies.named_entity.html.md

# lacing.bodies.named_entity

Body schemas for named-entity (NER) annotations.

URIs:

```default
annot://schema/named-entity/v1   -- type + text
annot://schema/named-entity/v2   -- entity_type + text + optional confidence (additive)
```

A v1 -> v2 migration is registered to demonstrate the pattern.

### Classes

| [`NamedEntityBodyV1`](_autosummary/lacing.bodies.named_entity.html.md#lacing.bodies.named_entity.NamedEntityBodyV1)(\*, type, text)               | Original NER body.                                                 |
|--------------------------------------------------------------------------------------------------|--------------------------------------------------------------------|
| [`NamedEntityBodyV2`](_autosummary/lacing.bodies.named_entity.html.md#lacing.bodies.named_entity.NamedEntityBodyV2)(\*, entity_type, text[, ...]) | v2 renames `type` -> `entity_type` and adds optional `confidence`. |

### *class* lacing.bodies.named_entity.NamedEntityBodyV1(`*`, type, text)

Bases: `SchemaModel`

Original NER body. `type` is the entity tag (PER, ORG, LOC, …).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.bodies.named_entity.NamedEntityBodyV2(`*`, entity_type, text, confidence=None)

Bases: `SchemaModel`

v2 renames `type` -> `entity_type` and adds optional `confidence`.

The rename makes v2 incompatible with v1, so we register a migration.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/lacing.bodies.reference_lock.html.md

# lacing.bodies.reference_lock

Body schema for a *locked reference* — a first-class “this is canonical”.

URI: `annot://schema/reference-lock/v1`

A **reference lock** records the decision that one or more reference
artifacts *are* the canonical anchor for some subject — a character’s
face, a location’s architecture, a style, a prop. Once a subject is
locked, a *supervisor* can check every later generation against the
locked anchor and flag drift (the consumer in reelee runs the
identity/likeness comparison and emits `continuity-violation/v1`
annotations; this schema only carries the *decision*, not the result).

The shape is deliberately general so it fits several real workflows
without a schema bump:

- **One image or a set.** `locked_artifact_ids` holds 1..N artifacts.
  Lock a single canonical headshot, or a set (front / three-quarter /
  full-body / expression sheet). `primary_artifact_id` names the one
  to show by default.
- **Project- or scene-scoped.** `scope` is `"project"` by default
  (the character is locked for the whole piece) or `"scene"` (a
  re-lock for a flashback / costume change), in which case
  `scope_ref` names the scene/segment it applies to. Re-locks chain
  via `supersedes` (the prior lock’s annotation id).
- **Per-aspect checklist with advisory-by-default gating.**
  `checklist` is the set of aspects the supervisor compares
  (`"face"`, `"architecture"`, `"props"`, `"lighting"`,
  `"costume"`, `"palette"`, …). `hard_gates` is the subset that
  *blocks* on mismatch; it defaults to empty, so every aspect is
  **advisory** (flag, never auto-reject) — honouring the field
  observation that over-strict likeness filters waste the user’s time
  rejecting perfectly good images.

The lock is itself an annotation; *who* locked it and *when* live in
the annotation’s PROV-O provenance, not in this body.

Reference: `reelee/docs/Narrative to Storyboard.md` (reference
consistency); reelee-web epic #151, lacing #9.

### Module Attributes

| [`SubjectKind`](_autosummary/lacing.bodies.reference_lock.html.md#lacing.bodies.reference_lock.SubjectKind)   | What the lock anchors.                                |
|----------------------------------------------------------------|-------------------------------------------------------|
| [`Scope`](_autosummary/lacing.bodies.reference_lock.html.md#lacing.bodies.reference_lock.Scope)         | `project` — locked for the whole piece (the default). |

### Classes

| [`ReferenceLockBodyV1`](_autosummary/lacing.bodies.reference_lock.html.md#lacing.bodies.reference_lock.ReferenceLockBodyV1)(\*, subject_kind, ...[, ...])   | Body of a reference-lock annotation.   |
|------------------------------------------------------------------------------------------------------|----------------------------------------|

### *class* lacing.bodies.reference_lock.ReferenceLockBodyV1(\*, subject_kind, subject_id, locked_artifact_ids, primary_artifact_id=None, scope='project', scope_ref=None, checklist=('face', ), hard_gates=(), min_similarity=None, supersedes=None, notes='', params=<factory>)

Bases: `SchemaModel`

Body of a reference-lock annotation.

Records that `locked_artifact_ids` are the canonical anchor for
`subject_id` (a `subject_kind`), the aspects a supervisor should
compare (`checklist`), which of those block vs merely warn
(`hard_gates`), and the advisory identity threshold
(`min_similarity`).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

#### *property* primary *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The artifact id to display — `primary_artifact_id` or the first locked one.

### lacing.bodies.reference_lock.Scope

`project` — locked for the whole piece (the default). `scene` —
re-locked for one scene/segment (flashback, costume change); requires
`scope_ref`.

alias of [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[‘project’, ‘scene’]

### lacing.bodies.reference_lock.SubjectKind

What the lock anchors. `character` (a face/identity), `location`
(architecture / set), `style` (look anchor), `prop` (a recurring
object), or `other` for anything not yet enumerated.

alias of [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[‘character’, ‘location’, ‘style’, ‘prop’, ‘other’]


# _autosummary/lacing.bodies.review.html.md

# lacing.bodies.review

Body schema for review notes — the edit-loop’s communication channel.

URI: `annot://schema/review/v1`

A *review* annotation is a structured note attached to one or more
artifacts (a panel, a beat, a segmentation alternate, a render result),
optionally pointing at a typed payload like a
`ContinuityViolationBodyV1`. Reviews are produced by:

- automated checkers (continuity, grammar, timing, segmentation rules)
- the edit-loop (“this caption needs a revision”)
- the orchestrator (“the user declined the cost gate at panel 12”)
- the user (“approve” / “needs revision” notes)

The body is intentionally minimal. The kind (`review_kind`) routes
the FE renderer; the payload is opaque to lacing.

An `approval` review carries a `decision` — this is the record
`lacing.server.operations.accept_ai_suggestion()` writes when a human
accepts or rejects an AI suggestion, so that the human’s edit is
attributed to the human without overwriting the agent’s provenance on the
annotation being judged (lacing#18).

#### NOTE
`decision` is **additive and optional**, so stored bodies validate
unchanged and lacing owes no migration. Downstream mirrors of this
schema are a different matter: reelee-web’s generated Zod type is
`.strict()` and its JSON Schema is `additionalProperties: false`,
so an additive field here is a *breaking* change there until the
mirror is regenerated — tracked as reeleehq/reelee-web#234.

### References

- `reelee/docs/Narrative to Storyboard.md` §6.5–6.6.
- `reelee/docs/reelee 03 -- Human-AI Collaboration UX Patterns…` §10
  (annotation overlays).

### Module Attributes

| [`ReviewKind`](_autosummary/lacing.bodies.review.html.md#lacing.bodies.review.ReviewKind)     | What flavor of review this is.                                      |
|-----------------------------------------------------------------|---------------------------------------------------------------------|
| [`ReviewStatus`](_autosummary/lacing.bodies.review.html.md#lacing.bodies.review.ReviewStatus)   | Open is the initial state; the others are user / agent resolutions. |
| [`Author`](_autosummary/lacing.bodies.review.html.md#lacing.bodies.review.Author)         | Coarse author classification.                                       |
| [`ReviewDecision`](_autosummary/lacing.bodies.review.html.md#lacing.bodies.review.ReviewDecision) | The verdict an `approval` review carries.                           |

### Classes

| [`ReviewBodyV1`](_autosummary/lacing.bodies.review.html.md#lacing.bodies.review.ReviewBodyV1)(\*, review_kind[, ...])   | Body of a review annotation.   |
|-----------------------------------------------------------------------------------------|--------------------------------|

### lacing.bodies.review.Author

Coarse author classification. The annotation envelope’s
`was_attributed_to` carries the specific identity; this field is the
quick chip for the FE.

alias of [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[‘human’, ‘agent’, ‘system’]

### *class* lacing.bodies.review.ReviewBodyV1(\*, review_kind, target_annotation_ids=<factory>, message='', status='open', author='human', decision=None, violation_ref=None, suggested_action_slug='')

Bases: `SchemaModel`

Body of a review annotation.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### lacing.bodies.review.ReviewDecision

The verdict an `approval` review carries. Only `review_kind =
"approval"` reviews have one — a continuity or grammar note is an
observation, not a ruling, so `decision` stays `None` there.

Why this is a field rather than something to read off the reviewed
annotation’s `confidence`: the verdict is a fact about \*the review
event\*, and `confidence` is a mutable field on a different record that
the next write can move. Recovering “was this accepted?” by dereferencing
a live value is exactly the coupling that made lacing#18 possible.

alias of [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[‘accepted’, ‘rejected’]

### lacing.bodies.review.ReviewKind

What flavor of review this is. Drives the FE’s renderer choice and
the producing-Transform’s routing logic.

alias of [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[‘continuity’, ‘segmentation’, ‘prompt’, ‘grammar’, ‘timing’, ‘iconic_moment’, ‘manual’, ‘approval’]

### lacing.bodies.review.ReviewStatus

Open is the initial state; the others are user / agent resolutions.

alias of [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[‘open’, ‘addressed’, ‘wont_fix’, ‘deferred’]


# _autosummary/lacing.bodies.review_candidate.html.md

# lacing.bodies.review_candidate

Body schema for review *candidates* — “this needs a human’s eyes”.

URI: `annot://schema/review-candidate/v1`

A review-candidate is what an automated processor emits when it flags an
annotation as worth a human look — today,
[`lacing.processors.low_confidence_review()`](_autosummary/lacing.processors.html.md#lacing.processors.low_confidence_review) flagging low-confidence
rows. It is deliberately NOT a [`ReviewBodyV1`](_autosummary/lacing.bodies.review.html.md#lacing.bodies.review.ReviewBodyV1):

- a review is a structured **note or verdict** (a continuity observation,
  an approval carrying a `decision`) written *about* work;
- a candidate is a **pointer into a queue** — “look at this one, and here
  is why it was flagged” — with no message, no status lifecycle, and no
  verdict. Reviewing a candidate *produces* a review; the candidate is the
  input, not an early draft of the output.

The two lived under one URI for a while, and the processor’s rows failed
validation against the model registered for that URI in five ways at once
(lacing#37). One URI per body shape is the contract `body_schema_uri`
exists to keep; giving the candidate its own name is the whole fix — no
stored `review/v1` body changes shape, so no migration.

The tier split mirrors the body split, stated here because it is easy to
read as an accident: candidates land on `"for-review"` (the processor’s
default) while human/agent reviews land on `"review"`
(`operations.DFLT_REVIEW_TIER`). Candidates queue; reviews record.

### Classes

| [`ReviewCandidateBodyV1`](_autosummary/lacing.bodies.review_candidate.html.md#lacing.bodies.review_candidate.ReviewCandidateBodyV1)(\*, reason, source_id)   | Body of a review-candidate annotation.   |
|-------------------------------------------------------------------------------------------------|------------------------------------------|

### *class* lacing.bodies.review_candidate.ReviewCandidateBodyV1(`*`, reason, source_id, source_confidence=None, source_tier='')

Bases: `SchemaModel`

Body of a review-candidate annotation.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/lacing.bodies.song_section.html.md

# lacing.bodies.song_section

Body schema for a section of a song (intro, verse, chorus) on a sections tier.

URI: `annot://schema/song-section/v1`. Written by
[`lacing.tracks.subtitle.SubtitleBuilder`](_autosummary/lacing.tracks.subtitle.html.md#lacing.tracks.subtitle.SubtitleBuilder). Permissive: a caller’s own
descriptors (`extra=`) are kept, so a body this schema accepts today stays
accepted.

### Classes

| [`SongSectionBodyV1`](_autosummary/lacing.bodies.song_section.html.md#lacing.bodies.song_section.SongSectionBodyV1)(\*, label[, title, energy, ...])   | A labelled section of a song, with optional descriptors.   |
|-------------------------------------------------------------------------------------------------------|------------------------------------------------------------|

### *class* lacing.bodies.song_section.SongSectionBodyV1(`*`, label, title=None, energy=None, mood=None, \*\*extra_data)

Bases: `SchemaModel`

A labelled section of a song, with optional descriptors.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'allow', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/lacing.bodies.subject_placement.html.md

# lacing.bodies.subject_placement

Body schema for *subject placement* — who is in a shot, and where.

URI: `annot://schema/subject-placement/v1`

A shot with two locked characters in frame has two independent
`reference-lock/v1` annotations and nothing that says which reference
conditions which figure, or where each figure is. A **subject placement** is
that relation, one per shot (or panel):

- `shot_ref` names the annotation (the shot / panel) the subjects are placed in;
- `placements` has one entry per subject: its `subject_kind` and `subject_id`
  (as in the lock), optionally the `lock_id` of the reference-lock annotation
  that anchors it in this shot, optionally a `region` (a box in normalised
  frame coordinates, 0..1, origin top left), a `depth_order` (0 is nearest the
  camera) and a free `role` (`"speaker"`, `"foreground"`, …).

A placement without a region still says “this subject is in this shot”, which
is what a reference-capable image model needs to pick the right references;
a region lets a model that takes per-region conditioning (masks, boxes) use it.

The lock stays single-subject and unchanged (no migration): the lock answers
“what is canonical for X”, the placement “who is where in this shot”, which
changes per shot while the lock does not. This is a wire contract with no
consumer in this repository yet; the first is reelee’s verifier
(reeleehq/reelee#173).

Reference: lacing #193; sibling of [`lacing.bodies.reference_lock`](_autosummary/lacing.bodies.reference_lock.html.md#module-lacing.bodies.reference_lock).

```pycon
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
```

### Classes

| [`PlacementV1`](_autosummary/lacing.bodies.subject_placement.html.md#lacing.bodies.subject_placement.PlacementV1)(\*, subject_kind, subject_id[, ...])   | One subject in the shot.                                                                                                                                                                                                                              |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`RegionV1`](_autosummary/lacing.bodies.subject_placement.html.md#lacing.bodies.subject_placement.RegionV1)(\*, x, y, w, h)                           | A box in normalised frame coordinates: `x`, `y` the top left corner, `w`, `h` its size, all in 0..1 of the frame, inside the frame (`x + w` and `y + h` at most 1, a rule JSON Schema cannot express: a mirror in another language checks it itself). |
| [`SubjectPlacementBodyV1`](_autosummary/lacing.bodies.subject_placement.html.md#lacing.bodies.subject_placement.SubjectPlacementBodyV1)(\*, shot_ref, placements)   | Body of a subject-placement annotation: the subjects of `shot_ref` and where they are.                                                                                                                                                                |

### *class* lacing.bodies.subject_placement.PlacementV1(`*`, subject_kind, subject_id, lock_id=None, region=None, depth_order=None, role=None)

Bases: `SchemaModel`

One subject in the shot.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.bodies.subject_placement.RegionV1(`*`, x, y, w, h)

Bases: `SchemaModel`

A box in normalised frame coordinates: `x`, `y` the top left corner, `w`,
`h` its size, all in 0..1 of the frame, inside the frame (`x + w` and `y + h` at
most 1, a rule JSON Schema cannot express: a mirror in another language checks it itself).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.bodies.subject_placement.SubjectPlacementBodyV1(`*`, shot_ref, placements)

Bases: `SchemaModel`

Body of a subject-placement annotation: the subjects of `shot_ref` and where they are.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

#### placement_of(subject_id, `*`, subject_kind=None)

The placement of `subject_id` (of `subject_kind`, when given), or `None`
when it is not in the shot; `ValueError` when the id is placed under more than
one kind and no `subject_kind` says which.

```pycon
>>> b = SubjectPlacementBodyV1(shot_ref="s", placements=(
...     PlacementV1(subject_kind="character", subject_id="x"),
...     PlacementV1(subject_kind="prop", subject_id="x")))
>>> b.placement_of("x", subject_kind="prop").subject_kind
'prop'
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`PlacementV1`](_autosummary/lacing.bodies.subject_placement.html.md#lacing.bodies.subject_placement.PlacementV1)]


# _autosummary/lacing.bodies.word.html.md

# lacing.bodies.word

Body schema for word-level annotations (e.g., transcription, forced alignment).

URI: `annot://schema/word/v1`

### Classes

| [`WordBodyV1`](_autosummary/lacing.bodies.word.html.md#lacing.bodies.word.WordBodyV1)(\*, text[, speaker, line_index, ...])   | A single word annotation.   |
|-----------------------------------------------------------------------------------------------------|-----------------------------|

### *class* lacing.bodies.word.WordBodyV1(`*`, text, speaker=None, line_index=None, confidence=None)

Bases: `SchemaModel`

A single word annotation.

The `text` is the surface form as it appears in the source media.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/lacing.cli.html.md

# lacing.cli

Command-line interface for lacing.

Built with `cw` (argparse + signature-driven argument inference).
The entry point is `lacing` — see `project.scripts` in pyproject.toml.

Subcommands:

> lacing convert <src> <dst> [–src-format] [–dst-format] [–rate]
> : Convert between any two registered formats. Inferred from
>   extension; override with `--src-format` / `--dst-format`.

> lacing query <path> [–tier] [–start] [–end] [–relation]
> : Print annotations matching a tier and/or interval query.
>   Output is JSON-lines on stdout.

> lacing validate <path> [–rate]
> : Load + re-dump round-trip; print a summary. Useful for sanity
>   checking files before adopting them.

> lacing migrate <path> [–to-version N]
> : Upgrade a `.annot` file to the current store schema, in place,
>   via the registered store-migration ladder. Explicit by design:
>   opening a stale file never rewrites it.

> lacing list-formats
> : Print every registered format adapter.

The CLI imports each Phase 0/1 adapter at startup so they self-register.
Add new adapters by editing `_ENABLED_ADAPTERS` in this module.

## Type annotations are load-bearing here

This module has `from __future__ import annotations`, so every annotation
below is a *string* at runtime. `argh`, which this CLI used to be built with,
reads `__annotations__` raw and is therefore blind to PEP 563: under it,
`--start`, `--end` and `--to-version` all arrived as `str` no matter what
their annotations said, and the only defence was hand-written coercion in the
command body (which `migrate` had and `query` did not — so
`lacing query f.vtt --start abc --end 2.0` used to get all the way into
`RationalTime` before failing).

`_CONVENTION` turns that off. `resolve_hints=True` makes `cw` resolve
annotations with [`typing.get_type_hints()`](https://docs.python.org/3/library/typing.html#typing.get_type_hints) instead of reading them raw, so
`start: float | None` becomes `type=float` at argparse’s `type=` site —
where a bad value is a clean `usage:` + exit 2 rather than a traceback from
somewhere in the call stack. Which means: \*\*annotate the parameters, and do not
coerce in the body.\*\*

### Functions

| [`convert`](_autosummary/lacing.cli.html.md#lacing.cli.convert)(src, dst, \*[, src_format, ...])           | Convert between annotation file formats.                                                                                                  |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------|
| [`list_formats`](_autosummary/lacing.cli.html.md#lacing.cli.list_formats)()                                     | Print every registered format adapter.                                                                                                    |
| [`main`](_autosummary/lacing.cli.html.md#lacing.cli.main)([argv])                                       | Entry point for the `lacing` console script.                                                                                              |
| [`migrate`](_autosummary/lacing.cli.html.md#lacing.cli.migrate)(path, \*[, to_version])                    | Upgrade PATH (a `.annot` file) to the current store schema, in place.                                                                     |
| [`mk_parser`](_autosummary/lacing.cli.html.md#lacing.cli.mk_parser)()                                        | Build the `lacing` parser — a plain [`argparse.ArgumentParser`](https://docs.python.org/3/library/argparse.html#argparse.ArgumentParser). |
| [`query`](_autosummary/lacing.cli.html.md#lacing.cli.query)(path, \*[, tier, start, end, relation, ...]) | Print annotations from PATH matching a tier and/or time-interval query.                                                                   |
| [`validate`](_autosummary/lacing.cli.html.md#lacing.cli.validate)(path, \*[, src_format, rate, encoding])   | Round-trip PATH through load + dump and report a summary.                                                                                 |

### lacing.cli.convert(src, dst, `*`, src_format=None, dst_format=None, rate=24000, encoding=None, tier=None, lines_tier=None)

Convert between annotation file formats.

SRC is a path to a recognized file (or `-` for stdin bytes — not yet).
DST is the output path. Formats are inferred from extensions; override
with –src-format / –dst-format. A text file that is not UTF-8 (and has
no byte-order mark) needs –encoding, e.g. cp1252. SubRip and WebVTT
given no –tier write the `lines` tier when the store has one, else every
top-level tier. –tier writes only that tier (SubRip, WebVTT, LRC, ASS and
the podcast formats; LRC and ASS need a tier of lines, not of words), and
–lines-tier names the lines tier when the source called it something else
(SubRip, WebVTT). A tier the source does not have is an error.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.cli.list_formats()

Print every registered format adapter.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.cli.main(argv=None)

Entry point for the `lacing` console script.

`cw.run` *returns* the exit code where argh’s `dispatch` exited by
itself, so the `SystemExit` here is what makes `lacing no-such-command`
exit 2 rather than 0.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.cli.migrate(path, `*`, to_version=None)

Upgrade PATH (a `.annot` file) to the current store schema, in place.

Migration is explicit — opening a stale file never rewrites it — so this
verb is the ladder’s front door. Already-current files are a no-op.
`--to-version` upgrades part-way (mainly useful in tests).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.cli.mk_parser()

Build the `lacing` parser — a plain [`argparse.ArgumentParser`](https://docs.python.org/3/library/argparse.html#argparse.ArgumentParser).

* **Return type:**
  [`ArgumentParser`](https://docs.python.org/3/library/argparse.html#argparse.ArgumentParser)

### lacing.cli.query(path, `*`, tier=None, start=None, end=None, relation='intersects', src_format=None, rate=24000, encoding=None, limit=100)

Print annotations from PATH matching a tier and/or time-interval query.

Output is JSON-lines on stdout. `--start` and `--end` are seconds.
`--relation` is one of: intersects, before, after, meets, met_by,
overlaps, overlapped_by, starts, started_by, during, contains, finishes,
finished_by, equals.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.cli.validate(path, `*`, src_format=None, rate=24000, encoding=None)

Round-trip PATH through load + dump and report a summary.

Useful for confirming an external file is well-formed and that the
adapter understands it.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/lacing.derived.html.md

# lacing.derived

Which body fields are *derived* from another field of the same object.

A body schema marks a field whose value can be recomputed from a sibling field
by annotating it with [`Derived`](_autosummary/lacing.derived.html.md#lacing.derived.Derived), naming that sibling:

```default
from typing import Annotated
from pydantic import BaseModel
from lacing import Derived, derived_paths

class PanelImage(BaseModel):
    artifact_id: str = ""
    asset_id: Annotated[str, Derived("artifact_id")] = ""   # hash of the bytes

class Body(BaseModel):
    images: list[PanelImage] = []

derived_paths(Body)  # {('images', None, 'asset_id')}   (None = any list item / map value)
```

The reason to mark one: a host sometimes learns the value *after* the annotation
was saved (a content hash known only once an upload is ingested). Writing it
changes nothing a render reads, so [`lacing.annotation_value_digest()`](_autosummary/lacing.html.md#lacing.annotation_value_digest) leaves
derived fields out and the write does not make downstream results look stale.

The marker is carried into the exported JSON Schema as `x-derived` (the raw
schema only: json-schema-to-zod drops `x-*` keys), and [`derived_paths()`](_autosummary/lacing.derived.html.md#lacing.derived.derived_paths)
reads that same schema, so the export and the digest cannot disagree.

Two rules keep the exclusion honest, since leaving out a field that is *not*
derivable would make two different values digest alike (a wrong cache hit):

- the marker names a **source** field that exists in the same object and is
  itself not derived (a schema error otherwise, raised by [`derived_paths()`](_autosummary/lacing.derived.html.md#lacing.derived.derived_paths));
- it sits on a field as a whole, not inside a container (`list[Annotated[...]]`
  is refused, since “the sibling” would then be undefined).

Paths are exact: only the marked field of the marked model is excluded, not
every key of that name elsewhere in the body. Where a path is ambiguous it is
dropped, never guessed: in a union (`A | B`) a field is excluded only if every
object alternative marks it, tuple positions must agree, and the values of a map
that also declares properties are not walked. A recursive model is walked one
level only. Each of these costs at most a spurious cache miss, never a wrong hit.
Field names and aliases are both read as spellings of a field, as in
[`lacing.location_fields()`](_autosummary/lacing.html.md#lacing.location_fields).

### Module Attributes

| [`DerivedPath`](_autosummary/lacing.derived.html.md#lacing.derived.DerivedPath)   | an object key, or [`ANY_ITEM`](_autosummary/lacing.derived.html.md#lacing.derived.ANY_ITEM).   |
|----------------------------------------------------------------|--------------------------------------------------------------------------------|
| [`ANY_ITEM`](_autosummary/lacing.derived.html.md#lacing.derived.ANY_ITEM)      | Path step standing for "every element of a list / every value of a map".       |

### Functions

| [`derived_paths`](_autosummary/lacing.derived.html.md#lacing.derived.derived_paths)(model)     | The paths, from the root of a `model` body, of its [`Derived`](_autosummary/lacing.derived.html.md#lacing.derived.Derived) fields.                                                                                                                                                                                  |
|---------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`derived_prefills`](_autosummary/lacing.derived.html.md#lacing.derived.derived_prefills)(model)  | Every path of [`derived_paths()`](_autosummary/lacing.derived.html.md#lacing.derived.derived_paths), mapped to the value its field holds before it is filled: its declared JSON default, or `None` when there is none (see [`derived_defaults()`](_autosummary/lacing.derived.html.md#lacing.derived.derived_defaults) for which paths have one). |
| [`derived_defaults`](_autosummary/lacing.derived.html.md#lacing.derived.derived_defaults)(model)  | The JSON default each of `model`'s [`Derived`](_autosummary/lacing.derived.html.md#lacing.derived.Derived) fields declares, by path.                                                                                                                                                                                |
| [`drop_paths`](_autosummary/lacing.derived.html.md#lacing.derived.drop_paths)(value, paths) | Delete, in place, the entries of the JSON-like `value` named by `paths`; return whether any was there to delete.                                                                                                                                                                                     |
| [`fill_paths`](_autosummary/lacing.derived.html.md#lacing.derived.fill_paths)(value, fills) | Set, in place, each entry of the JSON-like `value` named by a path of `fills` to that path's value (keys that are absent stay absent); return whether any changed.                                                                                                                                   |
| [`null_paths`](_autosummary/lacing.derived.html.md#lacing.derived.null_paths)(value, paths) | Set, in place, the entries of the JSON-like `value` named by `paths` to `None` (keys that are absent stay absent); return whether any changed.                                                                                                                                                       |
| [`occurrences`](_autosummary/lacing.derived.html.md#lacing.derived.occurrences)(value, path) | The addresses (key and list-index steps) of every existing entry `path` names in the JSON-like `value`, in document order: the entries [`drop_paths()`](_autosummary/lacing.derived.html.md#lacing.derived.drop_paths) and [`fill_paths()`](_autosummary/lacing.derived.html.md#lacing.derived.fill_paths) would edit.                   |
| [`same_json`](_autosummary/lacing.derived.html.md#lacing.derived.same_json)(a, b)          | Whether two values are equal as JSON (see `_json_key()`): `0` is not `False`; values that are not JSON (a `datetime`) compare by `==` instead of raising.                                                                                                                                            |

### Classes

| [`Derived`](_autosummary/lacing.derived.html.md#lacing.derived.Derived)(source)   | Field marker: this body field is derivable from the sibling field `source`.   |
|--------------------------------------------------------------------|-------------------------------------------------------------------------------|

### lacing.derived.ANY_ITEM *= None*

Path step standing for “every element of a list / every value of a map”.

### *class* lacing.derived.Derived(source)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Field marker: this body field is derivable from the sibling field `source`.

### lacing.derived.DerivedPath

an object key, or [`ANY_ITEM`](_autosummary/lacing.derived.html.md#lacing.derived.ANY_ITEM).

* **Type:**
  One step of a path through a body

alias of [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[str | None, …]

### lacing.derived.derived_defaults(model)

The JSON default each of `model`’s [`Derived`](_autosummary/lacing.derived.html.md#lacing.derived.Derived) fields declares,
by path. For a plain default (`= ""`) that is what a `model_dump()`
stores before the field is filled; a `field_serializer` may store
something else.

Only paths with one unambiguous default: a required field has none, nor has
a `default_factory` one (pydantic writes no JSON default for it), nor a
path whose union members or schema modes disagree. A fresh deep copy on
every call, so mutating it cannot reach the cache.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – as [`derived_paths()`](_autosummary/lacing.derived.html.md#lacing.derived.derived_paths).
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### lacing.derived.derived_paths(model)

The paths, from the root of a `model` body, of its [`Derived`](_autosummary/lacing.derived.html.md#lacing.derived.Derived) fields.

A step is an object key or [`ANY_ITEM`](_autosummary/lacing.derived.html.md#lacing.derived.ANY_ITEM) (every list element / map value).
Keys are spelled as in `model`’s JSON Schema in both modes, so a field’s
name, `alias` and `serialization_alias` all count, as in
[`lacing.location_fields()`](_autosummary/lacing.html.md#lacing.location_fields). Cached per model class.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – a marker names a source that is not a non-derived sibling,
      or sits on a container item / union member instead of a whole field.
* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]]

### lacing.derived.derived_prefills(model)

Every path of [`derived_paths()`](_autosummary/lacing.derived.html.md#lacing.derived.derived_paths), mapped to the value its field holds
before it is filled: its declared JSON default, or `None` when there is
none (see [`derived_defaults()`](_autosummary/lacing.derived.html.md#lacing.derived.derived_defaults) for which paths have one).

A fresh deep copy on every call, so mutating it cannot reach the cache.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – as [`derived_paths()`](_autosummary/lacing.derived.html.md#lacing.derived.derived_paths).
* **Return type:**
  [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### lacing.derived.drop_paths(value, paths)

Delete, in place, the entries of the JSON-like `value` named by `paths`;
return whether any was there to delete.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.derived.fill_paths(value, fills)

Set, in place, each entry of the JSON-like `value` named by a path of
`fills` to that path’s value (keys that are absent stay absent); return
whether any changed. Each entry gets its own deep copy of the value.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.derived.null_paths(value, paths)

Set, in place, the entries of the JSON-like `value` named by `paths` to
`None` (keys that are absent stay absent); return whether any changed.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.derived.occurrences(value, path)

The addresses (key and list-index steps) of every existing entry `path`
names in the JSON-like `value`, in document order: the entries
[`drop_paths()`](_autosummary/lacing.derived.html.md#lacing.derived.drop_paths) and [`fill_paths()`](_autosummary/lacing.derived.html.md#lacing.derived.fill_paths) would edit.

```pycon
>>> occurrences({"images": [{"id": "h"}, {}, {"id": None}]}, ("images", ANY_ITEM, "id"))
[('images', 0, 'id'), ('images', 2, 'id')]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)]

### lacing.derived.same_json(a, b)

Whether two values are equal as JSON (see `_json_key()`): `0` is
not `False`; values that are not JSON (a `datetime`) compare by `==`
instead of raising. Shared with [`lacing.digest`](_autosummary/lacing.digest.html.md#module-lacing.digest).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)


# _autosummary/lacing.digest.html.md

# lacing.digest

Content digests over an annotation’s *value* — the freshness primitive.

lacing has **three** digests and they answer **three different questions**.
Collapsing any two of them is a silent correctness bug, so the boundary is
spelled out here and cross-referenced from the other two:

- [`lacing.hash_bytes()`](_autosummary/lacing.html.md#lacing.hash_bytes) / [`lacing.hash_file()`](_autosummary/lacing.html.md#lacing.hash_file) — SHA-256 over an
  **artifact’s bytes**. Answers  *“are these two files the same file?”*. This
  is the `Artifact.asset_id` contract ([`lacing.artifact`](_autosummary/lacing.artifact.html.md#module-lacing.artifact)).
- `lacing.server.etag.annotation_etag()` — BLAKE2b-128 over the \*\*whole
  annotation\*\*, `id` and `provenance` included. Answers  *“has this record
  been touched since I read it?”*. This is the `If-Match` / HTTP 412
  optimistic-concurrency primitive, and it is *deliberately* unstable across
  regenerations.
- [`annotation_value_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_value_digest) (this module) — SHA-256 over an annotation’s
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
beyond the standard library\*\* — the [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) import
is type-checking only.

## The inclusion boundary — and why each call was made

Getting this boundary wrong is a silent wrong-cache-**hit**, not a miss, so
each field is justified rather than assumed.

**Included** ([`VALUE_FIELDS`](_autosummary/lacing.digest.html.md#lacing.digest.VALUE_FIELDS)):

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
  [`annotation_body_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_body_digest), so the consumer chooses rather than guesses.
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
consumer-dependent. A [`MediaRef`](_autosummary/lacing.model.html.md#lacing.model.MediaRef) carries an
`interval`, so re-timing busts every downstream digest — **correct** when
downstream consumes the timing (an animatic, a cut list), **wasteful** when
it consumes only the body (a caption translation). Rather than a boolean flag
or a wrong guess that needs migrating later, this module ships both:

- [`annotation_value_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_value_digest) — the full value, `reference` included.
  **The default.** Use it unless you can state why the rest is irrelevant.
- [`annotation_body_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_body_digest) — `{body, body_schema_uri}` only.

\*\*Be precise about what the narrow one drops, because “re-timing” undersells
it.\*\* `annotation_body_digest` drops the *entire* `reference` — the asset
identity as well as the interval — plus `tier` and `confidence`. Two
annotations carrying the same body over **different assets** digest alike
under it. Reach for it only when the consumer depends on nothing but what the
annotation *says*.

They are domain-separated (see [`VALUE_DIGEST_SCHEME`](_autosummary/lacing.digest.html.md#lacing.digest.VALUE_DIGEST_SCHEME)), so the two can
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

1. \*\*Non-`str` mapping keys raise\*\* [`NonStringBodyKeyError`](_autosummary/lacing.digest.html.md#lacing.digest.NonStringBodyKeyError).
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
   [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime) serialises as `{"v": …, "r": …}`, so
   > `RationalTime(1, 24)` and `RationalTime(2, 48)` compare **equal** but
   > digest differently — a rate change moves the digest even when the instant
   > is unchanged. This is a spurious *miss*. (`annotation_etag` has the same
   > property.)

Changing [`VALUE_FIELDS`](_autosummary/lacing.digest.html.md#lacing.digest.VALUE_FIELDS) or the canonicalisation is a \*\*breaking cache
invalidation event\*\* for every consumer: every digest changes at once. Bump
the scheme string when you do it, so the change is legible in a trace.

## Verifying a recorded digest: use [`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches)

Which body fields `v2` leaves out depends on the [`lacing.Derived`](_autosummary/lacing.html.md#lacing.Derived)
markers registered when the digest is computed, so a recorded digest is checked
with [`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches), whose docstring says what it accepts and why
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

| [`VALUE_FIELDS`](_autosummary/lacing.digest.html.md#lacing.digest.VALUE_FIELDS)             | Annotation fields that constitute its *value*.                                                                                                                                                                                                                                                                                                                                                           |
|---------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`BODY_FIELDS`](_autosummary/lacing.digest.html.md#lacing.digest.BODY_FIELDS)              | The narrower payload for [`annotation_body_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_body_digest).                                                                                                                                                                                                                                                                                                      |
| [`VALUE_DIGEST_SCHEME`](_autosummary/lacing.digest.html.md#lacing.digest.VALUE_DIGEST_SCHEME)      | Domain-separation tag mixed into [`annotation_value_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_value_digest) by default.                                                                                                                                                                                                                                                                                  |
| [`VALUE_DIGEST_SCHEMES`](_autosummary/lacing.digest.html.md#lacing.digest.VALUE_DIGEST_SCHEMES)     | Every scheme [`annotation_value_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_value_digest) can compute, oldest first.                                                                                                                                                                                                                                                                                       |
| [`MAX_MIXED_BYTES`](_autosummary/lacing.digest.html.md#lacing.digest.MAX_MIXED_BYTES)          | Default budget of canonical JSON bytes [`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches) hashes over mixed-state bodies (lacing#161, lacing#181), beside [`MAX_MIXED_FILLS`](_autosummary/lacing.digest.html.md#lacing.digest.MAX_MIXED_FILLS): a miss stops once the candidates it hashed add up to this (at least one is tried), so a small body gets the whole count and a large one a bounded cost. |
| [`MAX_MIXED_FILLS`](_autosummary/lacing.digest.html.md#lacing.digest.MAX_MIXED_FILLS)          | Default budget of mixed-state bodies [`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches) tries (lacing#152, lacing#157): a body whose derived fields were filled one occurrence at a time was recorded with each occurrence in its own state (as now, absent, `null`, at its pre-fill value), and every combination is a candidate.                                                  |
| [`BODY_DIGEST_SCHEME`](_autosummary/lacing.digest.html.md#lacing.digest.BODY_DIGEST_SCHEME)       | Domain-separation tag mixed into [`annotation_body_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_body_digest).                                                                                                                                                                                                                                                                                              |
| [`PARAMETERS_DIGEST_SCHEME`](_autosummary/lacing.digest.html.md#lacing.digest.PARAMETERS_DIGEST_SCHEME) | Domain-separation tag of [`parameters_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.parameters_digest).                                                                                                                                                                                                                                                                                                           |

### Functions

| [`parameters_digest`](_autosummary/lacing.digest.html.md#lacing.digest.parameters_digest)(params)                      | The 64-hex SHA-256 identifying one parameter set (lacing#111).                                                                                                                                                                                                                                                                                                                                                                                                                 |
|-------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`annotation_value_digest`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_value_digest)(annotation, \*[, ...]) | Return the SHA-256 hex digest of `annotation`'s value.                                                                                                                                                                                                                                                                                                                                                                                                                         |
| [`annotation_body_digest`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_body_digest)(annotation)             | Return the SHA-256 hex digest of `{body, body_schema_uri}` only.                                                                                                                                                                                                                                                                                                                                                                                                               |
| [`value_digest_matches`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches)(annotation, recorded, \*) | Whether `recorded`, a value digest a trace stored under `scheme`, still describes `annotation`'s value.                                                                                                                                                                                                                                                                                                                                                                        |
| [`accepted_value_digests`](_autosummary/lacing.digest.html.md#lacing.digest.accepted_value_digests)(annotation, \*[, ...])  | Every digest [`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches) accepts for `annotation`.                                                                                                                                                                                                                                                                                                                                                                 |
| [`registered_prefills`](_autosummary/lacing.digest.html.md#lacing.digest.registered_prefills)(uri)                       | The [`lacing.Derived`](_autosummary/lacing.html.md#lacing.Derived) paths of the body schema registered at `uri`, each mapped to its pre-fill value ([`lacing.derived_prefills()`](_autosummary/lacing.html.md#lacing.derived_prefills)): the default `resolve_derived` of [`annotation_value_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_value_digest) and [`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches) (lacing#109). |
| [`registered_derived_paths`](_autosummary/lacing.digest.html.md#lacing.digest.registered_derived_paths)(uri)                  | The [`lacing.Derived`](_autosummary/lacing.html.md#lacing.Derived) paths of the body schema registered at `uri`: the paths-only form of [`registered_prefills()`](_autosummary/lacing.digest.html.md#lacing.digest.registered_prefills).                                                                                                                                                                                                                                                |

### Exceptions

| [`NonStringBodyKeyError`](_autosummary/lacing.digest.html.md#lacing.digest.NonStringBodyKeyError)   | An annotation `body` contains a mapping key that is not a `str`.   |
|--------------------------------------------------------------------------|--------------------------------------------------------------------|

### lacing.digest.BODY_DIGEST_SCHEME *= 'lacing/annotation-body-digest/v1'*

Domain-separation tag mixed into [`annotation_body_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_body_digest).

### lacing.digest.BODY_FIELDS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('body', 'body_schema_uri')*

The narrower payload for [`annotation_body_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_body_digest).

Note what this drops, which is more than timing: the **entire** `reference`
(*which asset* / *which node* / *which annotation*, not just *when*), plus
`tier` and `confidence`. Two annotations over different assets digest
alike here.

### lacing.digest.MAX_MIXED_BYTES *= 4000000*

Default budget of canonical JSON bytes [`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches) hashes over
mixed-state bodies (lacing#161, lacing#181), beside [`MAX_MIXED_FILLS`](_autosummary/lacing.digest.html.md#lacing.digest.MAX_MIXED_FILLS): a miss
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

Default budget of mixed-state bodies [`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches) tries
(lacing#152, lacing#157): a body whose derived fields were filled one
occurrence at a time was recorded with each occurrence in its own state (as
now, absent, `null`, at its pre-fill value), and every combination is a
candidate. There are `3**n` of them or more, so they are tried likeliest
first (see [`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches)), and at most this many.

What it reaches, by enumeration, for a body small enough that the count is
the limit ([`MAX_MIXED_BYTES`](_autosummary/lacing.digest.html.md#lacing.digest.MAX_MIXED_BYTES) // body size is at least this: bodies up to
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
so at most [`MAX_MIXED_BYTES`](_autosummary/lacing.digest.html.md#lacing.digest.MAX_MIXED_BYTES) of body bytes (lacing#161): about 0.36 s at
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

Domain-separation tag of [`parameters_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.parameters_digest).

### lacing.digest.VALUE_DIGEST_SCHEME *= 'lacing/annotation-value-digest/v2'*

Domain-separation tag mixed into [`annotation_value_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_value_digest) by default.

`v2` leaves the body’s [`lacing.Derived`](_autosummary/lacing.html.md#lacing.Derived) fields out (see
[`lacing.derived`](_autosummary/lacing.derived.html.md#module-lacing.derived)); `v1` digested the whole body. A trace that recorded a
`v1` digest is still verifiable: pass `scheme="lacing/annotation-value-digest/v1"`.
Verify a recorded digest with [`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches), not by recomputing it.

### lacing.digest.VALUE_DIGEST_SCHEMES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('lacing/annotation-value-digest/v1', 'lacing/annotation-value-digest/v2')*

Every scheme [`annotation_value_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_value_digest) can compute, oldest first. Only
the latest excludes derived fields.

### lacing.digest.VALUE_FIELDS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('body', 'body_schema_uri', 'confidence', 'reference', 'tier')*

Annotation fields that constitute its *value*. See the module docstring for
why each is in, and why `id` and `provenance` are out.

### lacing.digest.accepted_value_digests(annotation, `*`, scheme='lacing/annotation-value-digest/v2', resolve_derived=None, max_mixed_fills=1024, max_mixed_bytes=4000000)

Every digest [`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches) accepts for `annotation`.

For a verifier that memoizes per annotation and scheme and checks many
recorded digests against one set; `value_digest_matches` stays the lazy
one-off check. `resolve_derived`, `max_mixed_fills` and `max_mixed_bytes`
are as in [`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches).

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.digest.annotation_body_digest(annotation)

Return the SHA-256 hex digest of `{body, body_schema_uri}` only.

The narrow sibling of [`annotation_value_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_value_digest). It drops the
**entire** `reference` — *which asset* / *which node* / \*which
annotation\*, not merely *when* — plus `tier` and `confidence`. So the
same caption over two **different assets** digests identically here, as
does the same body asserted on two different tiers or at two different
confidences.

That is a correctness bug in any consumer that reads any of those. Reach
for it only when the consumer demonstrably depends on nothing but what the
annotation *says*; prefer [`annotation_value_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_value_digest) otherwise.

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
body’s [`lacing.Derived`](_autosummary/lacing.html.md#lacing.Derived) fields (scheme `v2` onwards): a value
derivable from another field of the body does not change what a render reads.

A body with no derived fields (no marker, or a schema that is not
registered) digests exactly as under `v1`, so only marked schemas change
digest. To check a digest a trace recorded, call [`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches).

`scheme` selects which computation to run, so a digest recorded under an
older scheme can be re-verified (see [`VALUE_DIGEST_SCHEMES`](_autosummary/lacing.digest.html.md#lacing.digest.VALUE_DIGEST_SCHEMES)).
`resolve_derived` maps a `body_schema_uri` to the paths to leave out; the
default reads the registered body schema ([`registered_prefills()`](_autosummary/lacing.digest.html.md#lacing.digest.registered_prefills)), and
a schema that is not registered excludes nothing. It may return a plain
collection of paths, or a `Mapping` of path to pre-fill value: the value
an unfilled field holds, which [`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches) tries besides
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
by [`PARAMETERS_DIGEST_SCHEME`](_autosummary/lacing.digest.html.md#lacing.digest.PARAMETERS_DIGEST_SCHEME). Record it as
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

The [`lacing.Derived`](_autosummary/lacing.html.md#lacing.Derived) paths of the body schema registered at `uri`:
the paths-only form of [`registered_prefills()`](_autosummary/lacing.digest.html.md#lacing.digest.registered_prefills).

Empty for an unregistered `uri`: excluding less can only cost a spurious
miss, never a wrong hit. Imports [`lacing.schema`](_autosummary/lacing.schema.html.md#module-lacing.schema) on first use, so this
module stays stdlib-only at import time.

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]]

### lacing.digest.registered_prefills(uri)

The [`lacing.Derived`](_autosummary/lacing.html.md#lacing.Derived) paths of the body schema registered at `uri`,
each mapped to its pre-fill value ([`lacing.derived_prefills()`](_autosummary/lacing.html.md#lacing.derived_prefills)): the
default `resolve_derived` of [`annotation_value_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_value_digest) and
[`value_digest_matches()`](_autosummary/lacing.digest.html.md#lacing.digest.value_digest_matches) (lacing#109).

Empty for an unregistered `uri`, as [`registered_derived_paths()`](_autosummary/lacing.digest.html.md#lacing.digest.registered_derived_paths).

* **Return type:**
  [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### lacing.digest.value_digest_matches(annotation, recorded, `*`, scheme='lacing/annotation-value-digest/v2', resolve_derived=None, max_mixed_fills=1024, max_mixed_bytes=4000000)

Whether `recorded`, a value digest a trace stored under `scheme`, still
describes `annotation`’s value.

The check a freshness verifier makes, instead of comparing
[`annotation_value_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_value_digest) with `recorded` by hand. Besides the
digest computed now, it accepts the ones a producer that did not know the
body’s [`lacing.Derived`](_autosummary/lacing.html.md#lacing.Derived) paths (no marker yet, or schema not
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
[`annotation_value_digest()`](_autosummary/lacing.digest.html.md#lacing.digest.annotation_value_digest).

Derived fields filled one occurrence at a time (each image of a panel)
leave bodies recorded in **mixed** states: one occurrence filled, another
`null`, a third absent. Those are accepted too, each occurrence in any of
its states (lacing#152), and for the same reason: every mix agrees with the
current body outside `D`. They are tried last, likeliest first
(lacing#157): moving only the occurrences filled now before moving those
still `null` or at their pre-fill, fewest occurrences moved first, each
at its pre-fill value before `null` before absent; and at most
`max_mixed_fills` of them ([`MAX_MIXED_FILLS`](_autosummary/lacing.digest.html.md#lacing.digest.MAX_MIXED_FILLS)), and no more than
`max_mixed_bytes` of canonical JSON in all ([`MAX_MIXED_BYTES`](_autosummary/lacing.digest.html.md#lacing.digest.MAX_MIXED_BYTES), so a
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


# _autosummary/lacing.exhibit.html.md

# lacing.exhibit

Artifact exhibit — render an annotation graph as a readable document.

Walks a set of [`Annotation`](_autosummary/lacing.html.md#lacing.Annotation)s and lays them out as a
document: each artifact is a card with its body, any generated images,
and **in-document hyperlinks** to the artifacts it was derived from and
the ones it feeds into.

Images are written once as content-addressed sibling files under an
`images/` directory and referenced relatively, so the HTML and
Markdown stay small. The PDF is still self-contained — weasyprint
resolves the relative paths (via `base_url`) and embeds the bytes.

The annotation graph — annotations + `provenance.was_derived_from` +
image references — *is* the “artifacts and links” model (`edges=`
adds other links, such as `AnnotationRef` targets; `label=` sets card
titles), so this runs on **any** lacing graph: a project, a test run’s
artifacts, anything. The renderer is pure (graph → document) and has no knowledge of where the
graph came from.

HTML is the authored format; the PDF and Markdown derive from it so the
three never drift:

- **PDF** via `weasyprint` — chosen over wkhtmltopdf because it is the
  HTML→PDF engine that carries the in-document anchor links through to
  **clickable PDF links** (wkhtmltopdf renders them as broken external
  URIs).
- **Markdown** via `dn.html_to_markdown`.

Both derivations are optional — `pip install lacing[exhibit]`. A
missing converter raises an informative error naming the install
command, rather than silently dropping the format.

Images are resolved through an injected `image_resolver` callback
(image-reference → local file path) so this module needs no knowledge
of how media is stored or downloaded — the caller wires that in.

### Module Attributes

| [`DEFAULT_LABEL_FIELDS`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.DEFAULT_LABEL_FIELDS)   | The body fields [`default_label`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.default_label) tries, in order.                                                                            |
|-------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`default_label`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.default_label)(ann)     | The default `label=`: the first of [`DEFAULT_LABEL_FIELDS`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.DEFAULT_LABEL_FIELDS) set.                                                              |
| [`DERIVED_FROM`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.DERIVED_FROM)           | `provenance.was_derived_from` (the default `edges=`).                                                                                                                      |
| [`ANNOTATES`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.ANNOTATES)              | the annotation an `AnnotationRef` points at (a note on a line, a referent annotating an entity), found as the reference's `target_id` (any reference that has one counts). |

### Functions

| [`default_label`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.default_label)(ann)                                | The default `label=`: the first of [`DEFAULT_LABEL_FIELDS`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.DEFAULT_LABEL_FIELDS) set.                                                                                              |
|----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`label_from_fields`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.label_from_fields)(\*fields)                       | A `label=` for [`render_artifact_exhibit()`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.render_artifact_exhibit): the first of the body `fields` holding a non-blank string, else `None` (the card is then labelled by its kind). |
| [`render_artifact_exhibit`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.render_artifact_exhibit)(annotations, \*, out_dir) | Render an annotation graph as a human-readable artifact exhibit.                                                                                                                                           |

### Classes

| [`ExhibitEdge`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.ExhibitEdge)(targets, forward, backward)   | One kind of link between exhibit cards (an `edges=` strategy).   |
|--------------------------------------------------------------------------------------------|------------------------------------------------------------------|

### lacing.exhibit.ANNOTATES *= ExhibitEdge(targets=<function \_annotation_ref_targets>, forward='annotates', backward='annotated by')*

the annotation an `AnnotationRef` points at (a note on a line,
a referent annotating an entity), found as the reference’s `target_id`
(any reference that has one counts). `edges=(DERIVED_FROM, ANNOTATES)` shows
both, each under its own name, without touching provenance.

* **Type:**
  [*Reference*](_autosummary/lacing.model.html.md#lacing.model.Reference)

### lacing.exhibit.DEFAULT_LABEL_FIELDS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('caption', 'logline', 'description', 'name', 'panel_id', 'beat_id', 'label', 'kind')*

The body fields [`default_label`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.default_label) tries, in order.

### lacing.exhibit.DERIVED_FROM *= ExhibitEdge(targets=<function \_derived_from_targets>, forward='derived from', backward='feeds into')*

`provenance.was_derived_from` (the default `edges=`).

* **Type:**
  [*Provenance*](_autosummary/lacing.html.md#lacing.Provenance)

### *class* lacing.exhibit.ExhibitEdge(targets, forward, backward)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One kind of link between exhibit cards (an `edges=` strategy).

`targets(ann)` gives the ids `ann` links to. Its card lists them
under `↑ <forward>`, and each target’s card lists `ann` under
`↓ <backward>`. An id that is not among the exhibited annotations is
shown as a short id, not a link.

### lacing.exhibit.default_label(ann)

The default `label=`: the first of [`DEFAULT_LABEL_FIELDS`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.DEFAULT_LABEL_FIELDS) set.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.exhibit.label_from_fields(\*fields)

A `label=` for [`render_artifact_exhibit()`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.render_artifact_exhibit): the first of the body
`fields` holding a non-blank string, else `None` (the card is then
labelled by its kind).

```pycon
>>> from types import SimpleNamespace
>>> label = label_from_fields("title", "text")
>>> label(SimpleNamespace(body={"text": "a line", "title": " "}))
'a line'
>>> label(SimpleNamespace(body={})) is None
True
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any)], [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### lacing.exhibit.render_artifact_exhibit(annotations, \*, out_dir, formats=('html', 'pdf', 'md'), title='Artifact exhibit', image_resolver=None, label=<function label_from_fields.<locals>.label>, edges=(ExhibitEdge(targets=<function \_derived_from_targets>, forward='derived from', backward='feeds into'), ))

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
    of [`DEFAULT_LABEL_FIELDS`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.DEFAULT_LABEL_FIELDS) in the body; a graph whose text
    lives elsewhere passes `label_from_fields("title", "text")` or
    any function.
  * **edges** ([`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`ExhibitEdge`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.ExhibitEdge)]) – which links to draw, as [`ExhibitEdge`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.ExhibitEdge) strategies, in
    order. Defaults to provenance ([`DERIVED_FROM`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.DERIVED_FROM)); add
    [`ANNOTATES`](_autosummary/lacing.exhibit.html.md#lacing.exhibit.ANNOTATES) for `AnnotationRef` links, or define your own.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]
* **Returns:**
  The written file paths.
* **Raises:**
  [**RuntimeError**](https://docs.python.org/3/builtins/exceptions.html#RuntimeError) – when `pdf` / `md` is requested but its optional
      converter (`weasyprint` / `dn`) is not installed — the
      message names the install command.


# _autosummary/lacing.generator_id.html.md

# lacing.generator_id

The grammar of `Provenance.was_generated_by`, and an advisory check of it.

A generator identifier names the activity that produced an annotation or
artifact:

```default
<prefix>:<name>[@<version>]
```

`prefix` is lower-case kebab (`user`, `agent`, `adapter` …), `name`
is anything without whitespace or `@` (model names carry `/` and `.`), and
`version`, after the one `@`, is what pins the generator: a weights or
version digest, a dated snapshot, or a probe digest. For `agent:` it is the
slot a model-drift defence depends on (lacing#17), so the convention asks for it.

`@` is reserved: it is the version separator under every prefix, so a name
never contains one. `user:a@b.com` parses as name `a`, version `b.com`;
a handle that is an e-mail address has to be written without its `@`.

The check is **advisory** (lacing#17): writers already in production disagree
with the documented convention (`agent:` with no `@`, an application slug in
the `@` slot, prefixes nobody documented), and real data has to show the
census before anything starts rejecting. So:

- a value that is not of the `<prefix>:<name>[@<version>]` shape at all makes
  [`lacing.Provenance`](_autosummary/lacing.html.md#lacing.Provenance) emit a [`GeneratorIdWarning`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.GeneratorIdWarning) at construction.

  Escalate it to an error with the warnings filter
  (`-W error::lacing.GeneratorIdWarning`), silence it the same way. Escalating
  also rejects *reads* of legacy rows, since the stores rebuild a `Provenance`
  on every read: it is a census tool, not a write gate;
- the convention-level findings (an undocumented prefix, an `agent:` without a
  version) are only reported by [`generator_id_findings()`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.generator_id_findings), for a census:
  ```default
  Counter(f for a in annotations
          for f in generator_id_findings(a.provenance.was_generated_by))
  ```

Whether the `@` slot holds a digest or a slug cannot be told from the string
(a dated snapshot is neither hex nor a slug), so it is not checked here.

### Module Attributes

| [`GENERATOR_ID_SHAPE`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.GENERATOR_ID_SHAPE)   | The shape every `was_generated_by` is checked against.                                          |
|-----------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| [`GENERATOR_PREFIXES`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.GENERATOR_PREFIXES)   | The documented prefixes, each with what follows it.                                             |
| [`VERSIONED_PREFIXES`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.VERSIONED_PREFIXES)   | Prefixes whose convention asks for an `@<version>`.                                             |
| [`MODEL_PREFIXES`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.MODEL_PREFIXES)       | Prefixes whose generator is a model or service, so the output is AI-generated for a disclosure. |
| [`NON_MODEL_PREFIXES`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.NON_MODEL_PREFIXES)   | a person, a format converter, the application's bookkeeping.                                    |

### Functions

| [`parse_generator_id`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.parse_generator_id)(value)                         | Parse `value`, or return `None` when it is not of the generator-id shape.                                                                                                        |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`generated_by_model`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.generated_by_model)(was_generated_by, \*[, ...])   | Whether `was_generated_by` names a model or service, or `None` when it cannot be told.                                                                                           |
| [`generator_id_findings`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.generator_id_findings)(value, \*[, prefixes, ...]) | What `value` does differently from the documented convention; empty if nothing.                                                                                                  |
| [`owes_ai_disclosure`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.owes_ai_disclosure)(was_generated_by, \*[, ...])   | Whether an artifact with this provenance must be disclosed as AI-made.                                                                                                           |
| [`warn_if_malformed`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.warn_if_malformed)(value)                          | Emit a [`GeneratorIdWarning`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.GeneratorIdWarning), pointed at the caller outside lacing, when `value` is not of the generator-id shape; return `value`. |

### Classes

| [`GeneratorId`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.GeneratorId)(prefix, name[, version])   | A parsed `was_generated_by`: `<prefix>:<name>[@<version>]`.   |
|-----------------------------------------------------------------------------------------|---------------------------------------------------------------|

### Exceptions

| [`GeneratorIdWarning`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.GeneratorIdWarning)   | A `was_generated_by` that is not of the `<prefix>:<name>[@<version>]` shape.   |
|-----------------------------------------------------------------------|--------------------------------------------------------------------------------|

### lacing.generator_id.GENERATOR_ID_SHAPE *= '<prefix>:<name>[@<version>]'*

The shape every `was_generated_by` is checked against.

### lacing.generator_id.GENERATOR_PREFIXES *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= {'adapter': 'an import/export format adapter: \`\`adapter:<format>@<version>\`\`', 'agent': 'a model or service: \`\`agent:<model>@<version digest or snapshot>\`\`', 'fetch': 'a retrieval from an external source: \`\`fetch:<source>\`\`', 'processor': 'a lacing processor: \`\`processor:<name>\`\`', 'server': 'a server-side operation: \`\`server:<service>\`\`', 'system': "the application's own bookkeeping (project init, seeds, migrations): \`\`system:<operation>\`\`", 'transform': 'a pipeline transform: \`\`transform:<name>@<version>\`\`', 'user': 'a person acting through a UI or API: \`\`user:<handle>\`\`'}*

The documented prefixes, each with what follows it. `transform`, `server`,
`fetch` and `system` were in production before they were documented
(lacing#17).

### *class* lacing.generator_id.GeneratorId(prefix, name, version=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A parsed `was_generated_by`: `<prefix>:<name>[@<version>]`.

### *exception* lacing.generator_id.GeneratorIdWarning

Bases: [`UserWarning`](https://docs.python.org/3/builtins/exceptions.html#UserWarning)

A `was_generated_by` that is not of the `<prefix>:<name>[@<version>]` shape.

### lacing.generator_id.MODEL_PREFIXES *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= frozenset({'agent'})*

Prefixes whose generator is a model or service, so the output is AI-generated
for a disclosure.

### lacing.generator_id.NON_MODEL_PREFIXES *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= frozenset({'adapter', 'system', 'user'})*

a person, a format
converter, the application’s bookkeeping. Every other prefix (`transform:`,
`server:`, `fetch:`, `processor:` and undocumented ones) can name a model
call or not, so the string cannot tell (lacing#231).

* **Type:**
  Prefixes whose generator is known not to be a model

### lacing.generator_id.VERSIONED_PREFIXES *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= frozenset({'agent'})*

Prefixes whose convention asks for an `@<version>`.

### lacing.generator_id.generated_by_model(was_generated_by, `*`, prefixes=frozenset({'agent'}), non_model=frozenset({'adapter', 'system', 'user'}))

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
[`owes_ai_disclosure()`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.owes_ai_disclosure), which fails closed, not `if`. A caller that knows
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

### lacing.generator_id.generator_id_findings(value, `*`, prefixes={'adapter': 'an import/export format adapter: \`\`adapter:<format>@<version>\`\`', 'agent': 'a model or service: \`\`agent:<model>@<version digest or snapshot>\`\`', 'fetch': 'a retrieval from an external source: \`\`fetch:<source>\`\`', 'processor': 'a lacing processor: \`\`processor:<name>\`\`', 'server': 'a server-side operation: \`\`server:<service>\`\`', 'system': "the application's own bookkeeping (project init, seeds, migrations): \`\`system:<operation>\`\`", 'transform': 'a pipeline transform: \`\`transform:<name>@<version>\`\`', 'user': 'a person acting through a UI or API: \`\`user:<handle>\`\`'}, versioned=frozenset({'agent'}))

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

### lacing.generator_id.owes_ai_disclosure(was_generated_by, `*`, prefixes=frozenset({'agent'}), non_model=frozenset({'adapter', 'system', 'user'}))

Whether an artifact with this provenance must be disclosed as AI-made.

Fails closed: `True` unless [`generated_by_model()`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.generated_by_model) can tell it was not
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

### lacing.generator_id.parse_generator_id(value)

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
  [`GeneratorId`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.GeneratorId) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.generator_id.warn_if_malformed(value)

Emit a [`GeneratorIdWarning`](_autosummary/lacing.generator_id.html.md#lacing.generator_id.GeneratorIdWarning), pointed at the caller outside lacing,
when `value` is not of the generator-id shape; return `value`.

The advisory check [`lacing.Provenance`](_autosummary/lacing.html.md#lacing.Provenance) runs on `was_generated_by`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/lacing.id_slug.html.md

# lacing.id_slug

The federation’s one **id-slug** rule: a traversal-safe path segment.

Many reeleehq packages name things with an id that later becomes a URL path
segment (`/panels/{panel_id}`), a file or folder name (a project’s folder is
its id), or an HTTP header value (`X-Reelee-Project`). All of them need the
same guarantee, and before this module each wrote it out again (lacing#165):

```default
[A-Za-z0-9][A-Za-z0-9._-]*      at most 255 characters
```

That is: ASCII letters, digits, `.`, `_` and `-`, starting with a letter or
digit. The leading-alphanumeric rule excludes `.`, `..` and dotfiles without
a special case; the charset excludes `/`, `\`, `%`, whitespace, control
characters and anything non-ASCII (which an HTTP header cannot carry). 255 is the
per-component limit of ext4, APFS and NTFS, and an ASCII id is one byte per
character, so it is the OS bound rather than a product choice; pass
`max_length` for a tighter one.

```pycon
>>> is_id_slug("b03"), is_id_slug("we_ll.see-2")
(True, True)
>>> is_id_slug("../etc"), is_id_slug("a/b"), is_id_slug("Café"), is_id_slug("ok\n")
(False, False, False, False)
>>> check_id_slug("Café Noir", label="project id")
Traceback (most recent call last):
    ...
lacing.id_slug.IdSlugError: invalid project id 'Café Noir': ...Try 'Cafe-Noir'.
>>> slugify_id("Café Noir"), slugify_id("我的项目"), slugify_id("  ...my/story...  ")
('Cafe-Noir', 'id', 'my-story')
```

Match with [`re.fullmatch()`](https://docs.python.org/3/library/re.html#re.fullmatch) (as [`is_id_slug()`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.is_id_slug) does), never with an
`^...$` pattern and [`re.match()`](https://docs.python.org/3/library/re.html#re.match): Python’s `$` also matches just before a
trailing newline, so `"abc\n"` passes that check and reaches the filesystem.
[`ID_SLUG_JSON_PATTERN`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.ID_SLUG_JSON_PATTERN) is the anchored form for JSON Schema and pydantic’s
`pattern=`, whose `$` is the end of the input.

**What the rule does not cover**, stated so nobody assumes it does: it is
case-sensitive, so `Foo` and `foo` are two ids that are one folder on a
case-insensitive filesystem (macOS, Windows); and it admits names Windows
treats specially (`CON`, `NUL`, a trailing `.`). A package that stores ids
as folders on such a filesystem and needs those cases refused adds that check on
top. The shared rule is the one every existing copy already enforced, with two
differences a caller that delegates should know about: a trailing newline is
refused (see above), and so is an id over 255 characters where the old copy had
no length cap (pass a larger `max_length` to keep accepting those).

Each package keeps its own vocabulary (`is_valid_project_id`,
`check_panel_id`) as a one-line delegation, passing its own `label` so the
refusal names the thing the caller tried to create. [`IdSlugError`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.IdSlugError) carries
the parts (`problem`, `suggestion`) for a package that phrases its own
message.

Stdlib only, with no import from the rest of [`lacing`](_autosummary/lacing.html.md#module-lacing). Importing it as
`lacing.id_slug` still runs `lacing/__init__` (pydantic, dol: about a second
on a cold start), so a caller that promises a light import surface imports it
inside the delegating function, where only the first call pays:

```default
def is_valid_project_id(value) -> bool:
    from lacing.id_slug import is_id_slug

    return is_id_slug(value)
```

### Module Attributes

| [`ID_SLUG_PATTERN`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.ID_SLUG_PATTERN)      | The rule, unanchored.                                                                                                 |
|-----------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------|
| [`ID_SLUG_RE`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.ID_SLUG_RE)           | The compiled rule; call `ID_SLUG_RE.fullmatch(value)`.                                                                |
| [`ID_SLUG_JSON_PATTERN`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.ID_SLUG_JSON_PATTERN) | The anchored form, for JSON Schema `pattern` and pydantic `Field(pattern=)` (both treat `$` as end of input).         |
| [`MAX_ID_SLUG_LENGTH`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.MAX_ID_SLUG_LENGTH)   | The filesystem's per-path-component limit (255 bytes on ext4, APFS and NTFS; one byte per character for an ASCII id). |
| [`FALLBACK_ID_SLUG`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.FALLBACK_ID_SLUG)     | What [`slugify_id()`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.slugify_id) returns when nothing usable survives, by default.  |

### Functions

| [`check_id_slug`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.check_id_slug)(value, \*[, label, max_length, ...])   | Return `value` if it is an id slug, else raise [`IdSlugError`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.IdSlugError).   |
|-------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------|
| [`distinct_id_slug`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.distinct_id_slug)(value, \*[, max_length, ...])       | `value` itself when it is already an id slug, else its slug plus a short digest of `value`.                    |
| [`is_id_slug`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.is_id_slug)(value, \*[, max_length])                  | Whether `value` is a string that satisfies the id-slug rule.                                                   |
| [`slugify_id`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.slugify_id)(value, \*[, max_length, fallback])        | A best-effort id slug for `value`: the *suggestion* in a refusal.                                              |

### Exceptions

| [`IdSlugError`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.IdSlugError)(message, \*, value, label, ...)   | An id refused by [`check_id_slug()`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.check_id_slug).   |
|------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------|

### lacing.id_slug.FALLBACK_ID_SLUG *= 'id'*

What [`slugify_id()`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.slugify_id) returns when nothing usable survives, by default.

### lacing.id_slug.ID_SLUG_JSON_PATTERN *= '^[A-Za-z0-9][A-Za-z0-9._-]\*$'*

The anchored form, for JSON Schema `pattern` and pydantic `Field(pattern=)`
(both treat `$` as end of input). Not for Python’s [`re.match()`](https://docs.python.org/3/library/re.html#re.match).

### lacing.id_slug.ID_SLUG_PATTERN *= '[A-Za-z0-9][A-Za-z0-9._-]\*'*

The rule, unanchored. Use it with [`re.fullmatch()`](https://docs.python.org/3/library/re.html#re.fullmatch) (or [`ID_SLUG_RE`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.ID_SLUG_RE)).

### lacing.id_slug.ID_SLUG_RE *= re.compile('[A-Za-z0-9][A-Za-z0-9._-]\*')*

The compiled rule; call `ID_SLUG_RE.fullmatch(value)`.

### *exception* lacing.id_slug.IdSlugError(message, `*`, value, label, problem, suggestion)

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

An id refused by [`check_id_slug()`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.check_id_slug).

`problem` is `"charset"` (wrong characters, or empty), `"length"` (the
characters are fine, it is too long) or `"type"` (not a string), so a
caller can phrase its own message; `suggestion` is [`slugify_id()`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.slugify_id) of the
value (`None` for `"type"`).

### lacing.id_slug.MAX_ID_SLUG_LENGTH *= 255*

The filesystem’s per-path-component limit (255 bytes on ext4, APFS and NTFS;
one byte per character for an ASCII id).

### lacing.id_slug.check_id_slug(value, `*`, label='id', max_length=255, reason='', hint='', fallback='id')

Return `value` if it is an id slug, else raise [`IdSlugError`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.IdSlugError).

The refusal names `label` (the caller’s word for the thing: `"project
id"`, `"panel id"`) and suggests [`slugify_id()`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.slugify_id)’s form. It refuses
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

### lacing.id_slug.distinct_id_slug(value, `*`, max_length=255, digest_chars=6, fallback='id')

`value` itself when it is already an id slug, else its slug plus a short
digest of `value`.

An input that is already a slug comes back unchanged, and any other input
gets its slug plus a short digest of itself. This is what an id *derived*
from a caller’s text needs (a panel id from a beat id), where
[`slugify_id()`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.slugify_id) alone maps `"Opening scene"` and `"Opening/scene"` to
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

### lacing.id_slug.is_id_slug(value, `*`, max_length=255)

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

### lacing.id_slug.slugify_id(value, `*`, max_length=255, fallback='id')

A best-effort id slug for `value`: the *suggestion* in a refusal.

Transliterates through NFKD (`é` becomes `e`), drops what will not
transliterate, turns every other run of characters into one `-`, trims
separators from both ends and truncates to `max_length`. Never raises;
returns `fallback` when nothing usable survives (or `value` is not a
string).

Two different inputs can give the same slug (`"a b"` and `"a/b"`); use
[`distinct_id_slug()`](_autosummary/lacing.id_slug.html.md#lacing.id_slug.distinct_id_slug) when the slug becomes an id that must not collide.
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


# _autosummary/lacing.locations.html.md

# lacing.locations

Which body fields hold locations (urls, file paths).

A body schema marks a field whose value is a location by annotating it with
[`Location`](_autosummary/lacing.locations.html.md#lacing.locations.Location); consumers that must treat locations specially (redaction,
write gates, edit guards) ask the schema instead of guessing from key names:

```default
from typing import Annotated
from pydantic import BaseModel
from lacing import Location, location_fields

class Body(BaseModel):
    before_image: Annotated[str, Location("path")] = ""
    label: str = ""

location_fields(Body)  # {'before_image': 'path'}
Body.model_json_schema()["properties"]["before_image"]["x-location"]  # 'path'
```

The marker is carried into the exported JSON Schema as `x-location` (the raw
schema only: json-schema-to-zod drops `x-*` keys), and
[`lacing.schema.body_locations()`](_autosummary/lacing.schema.html.md#lacing.schema.body_locations) answers for a registered
`body_schema_uri`. A marker may sit on the field as a whole
(`Annotated[str | None, Location("url")]`, `Annotated[dict[str, str], ...]`)
or inside a container (`list[Annotated[str, Location("path")]]`), and on
fields of nested models: [`location_fields()`](_autosummary/lacing.locations.html.md#lacing.locations.location_fields) reads the same JSON Schema the
export writes, so the two cannot disagree. For a marked map, the *values* are
the locations, not the keys.

### Functions

| [`location_fields`](_autosummary/lacing.locations.html.md#lacing.locations.location_fields)(model)   | `{field spelling: kind}` for the [`Location`](_autosummary/lacing.locations.html.md#lacing.locations.Location)-marked fields of `model` and of the models nested in it.   |
|---------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------|

### Classes

| [`Location`](_autosummary/lacing.locations.html.md#lacing.locations.Location)(kind)   | Field marker: this body field holds a location of `kind`.   |
|-------------------------------------------------------------------|-------------------------------------------------------------|

### *class* lacing.locations.Location(kind)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Field marker: this body field holds a location of `kind`.

### lacing.locations.location_fields(model)

`{field spelling: kind}` for the [`Location`](_autosummary/lacing.locations.html.md#lacing.locations.Location)-marked fields of `model`
and of the models nested in it.

Spellings are the property names of `model`’s JSON Schema in both modes,
so a field’s name (`populate_by_name`), `alias`, `validation_alias` and `serialization_alias`
all count. A name marked with two kinds is an error.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[`'url'`, `'path'`]]


# _autosummary/lacing.model.html.md

# lacing.model

Annotation envelope, references, and provenance.

One envelope, typed body. The `body: dict` is validated by the schema at
`body_schema_uri` (semver). No polymorphic class hierarchy. See BACK-DOC §2.1
and `.claude/skills/lacing-schema-codegen/SKILL.md`.

### Module Attributes

| [`Reference`](_autosummary/lacing.model.html.md#lacing.model.Reference)             | Discriminated union on `kind`.                                                                                                                                                                   |
|------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`AssetId`](_autosummary/lacing.model.html.md#lacing.model.AssetId)               | A content-addressed artifact identity — the SHA-256 of the artifact's bytes, as [`lacing.Artifact`](_autosummary/lacing.html.md#lacing.Artifact) enforces: **bare 64-hex only**. |
| [`ProvenanceRef`](_autosummary/lacing.model.html.md#lacing.model.ProvenanceRef)         | an annotation `id` (UUID) or an artifact `asset_id` (64-hex SHA-256).                                                                                                                            |
| [`UNKNOWN_GENERATED_AT`](_autosummary/lacing.model.html.md#lacing.model.UNKNOWN_GENERATED_AT)  | The `generated_at_time` an annotation carries when its generation time is **unknown** — tick 0, at any rate.                                                                                     |
| [`PROVENANCE_ACTIVITIES`](_autosummary/lacing.model.html.md#lacing.model.PROVENANCE_ACTIVITIES) | The documented values of `Provenance.activity`, each with its meaning.                                                                                                                           |

### Functions

| [`import_provenance`](_autosummary/lacing.model.html.md#lacing.model.import_provenance)(generated_by, attributed_to, \*)   | The provenance a loader stamps on what it brings in (lacing#176, #189): who generated it (`generated_by`, the loader's generator id), who is responsible (`attributed_to`), when (`generated_at`; now by default) and as which activity (`import`; `infer` for what is derived).   |
|-------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`partition_provenance_refs`](_autosummary/lacing.model.html.md#lacing.model.partition_provenance_refs)(refs)                      | Split `was_derived_from` into `(annotation_ids, asset_ids)`.                                                                                                                                                                                                                       |

### Classes

| [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)(\*, id, tier, reference, body, ...)   | The single annotation envelope.                                                |
|---------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------|
| [`AnnotationRef`](_autosummary/lacing.model.html.md#lacing.model.AnnotationRef)(\*[, kind, interval])              | Reference to another annotation (for discussion threads, review, derivations). |
| [`MediaRef`](_autosummary/lacing.model.html.md#lacing.model.MediaRef)(\*[, kind])                             | Reference to a region of a content-addressed media asset.                      |
| [`NodeRef`](_autosummary/lacing.model.html.md#lacing.model.NodeRef)(\*[, kind])                              | Reference to a node in a structured scene/document graph.                      |
| [`Provenance`](_autosummary/lacing.model.html.md#lacing.model.Provenance)(\*, was_generated_by, ...[, ...])     | W3C PROV-O subset, embedded inline on every annotation.                        |

### *class* lacing.model.Annotation(`*`, id, tier, reference, body, body_schema_uri, provenance, confidence=None)

Bases: `SchemaModel`

The single annotation envelope. `body` is typed by `body_schema_uri`.

#### *property* interval *: [TimeInterval](_autosummary/lacing.time.html.md#lacing.time.TimeInterval) | [None](https://docs.python.org/3/builtins/constants.html#None)*

the reference’s interval, if any.

* **Type:**
  Convenience

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.model.AnnotationRef(`*`, kind='annotation', target_id, interval=None)

Bases: `SchemaModel`

Reference to another annotation (for discussion threads, review, derivations).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### lacing.model.AssetId

A content-addressed artifact identity — the SHA-256 of the artifact’s
bytes, as [`lacing.Artifact`](_autosummary/lacing.html.md#lacing.Artifact) enforces: **bare 64-hex only**.
`MediaRef.asset_id`-style prefixed identifiers (`blake3:…`,
`sha256:…`) are a different, free-form vocabulary and are NOT
provenance refs — copying one in here is a loud `ValidationError`, by
design. Format-disjoint from a UUID string (36 hyphenated chars), so the
[`ProvenanceRef`](_autosummary/lacing.model.html.md#lacing.model.ProvenanceRef) union is unambiguous.

alias of `Annotated`[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), FieldInfo(annotation=NoneType, required=True, metadata=[MinLen(min_length=64), MaxLen(max_length=64), \_PydanticGeneralMetadata(pattern=’^[0-9a-f]{64}$’)])]

### *class* lacing.model.MediaRef(`*`, kind='media', asset_id, interval)

Bases: `SchemaModel`

Reference to a region of a content-addressed media asset.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.model.NodeRef(`*`, kind='node', scene_path, interval)

Bases: `SchemaModel`

Reference to a node in a structured scene/document graph.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### lacing.model.PROVENANCE_ACTIVITIES *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= {'cache-hit': 'answered from a cache: no generation ran and nothing was billed; \`\`was_derived_from\`\` names the cached result', 'create': 'authored or generated fresh', 'derive': 'computed from other annotations or artifacts', 'import': 'read from an external format by an adapter', 'infer': 'predicted by a model', 'migrate': 'rewritten by a schema or store migration'}*

The documented values of `Provenance.activity`, each with its meaning.

Not enforced: `activity` stays a plain `str`, since tightening it to a
`Literal` would reject persisted data nobody has surveyed (lacing#17).

### *class* lacing.model.Provenance(\*, was_generated_by, was_attributed_to, was_derived_from=<factory>, generated_at_time, activity='create', parameters_digest=None, was_derived_from_roles=None, made_at_time=None)

Bases: `SchemaModel`

W3C PROV-O subset, embedded inline on every annotation.

#### *property* generated_at_is_known *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

`False` when `generated_at_time` is the [`UNKNOWN_GENERATED_AT`](_autosummary/lacing.model.html.md#lacing.model.UNKNOWN_GENERATED_AT) sentinel.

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

### lacing.model.ProvenanceRef

an annotation `id`
(UUID) or an artifact `asset_id` (64-hex SHA-256). Widened from bare
`list[UUID]` by lacing#14 (defect D5) so artifact-to-artifact lineage —
the tier where the expensive things live — is representable at all.
Consumers that walk lineage discriminate with
[`partition_provenance_refs()`](_autosummary/lacing.model.html.md#lacing.model.partition_provenance_refs). Derivation *roles* (lacing#17) will
arrive as a separate additive qualification field, PROV-O-style — this
list stays the simple edge walk.

* **Type:**
  One upstream reference in `was_derived_from`

alias of [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID) | `Annotated`[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), FieldInfo(annotation=NoneType, required=True, metadata=[MinLen(min_length=64), MaxLen(max_length=64), \_PydanticGeneralMetadata(pattern=’^[0-9a-f]{64}$’)])]

### lacing.model.Reference

Discriminated union on `kind`.

alias of `Annotated`[[`MediaRef`](_autosummary/lacing.model.html.md#lacing.model.MediaRef) | [`NodeRef`](_autosummary/lacing.model.html.md#lacing.model.NodeRef) | [`AnnotationRef`](_autosummary/lacing.model.html.md#lacing.model.AnnotationRef), FieldInfo(annotation=NoneType, required=True, discriminator=’kind’)]

### lacing.model.UNKNOWN_GENERATED_AT *: [RationalTime](_autosummary/lacing.time.html.md#lacing.time.RationalTime)* *= RationalTime(0, 24000)*

The `generated_at_time` an annotation carries when its generation time is
**unknown** — tick 0, at any rate.

This is a sentinel, never a timestamp. `RationalTime` is wall-clock time
in the provenance role (`RationalTime.now()`), and tick 0 is *not* “the
epoch, 1970-01-01”: no annotation was generated then. It is what a writer
stamps when it has nothing better (the REST path did so until lacing#35),
and what every row written that way still carries, since lacing does no
backfill (lacing#44). `RationalTime(0, r) == RationalTime(0, s)` for any
rates, so comparing against this constant is rate-independent.

Consumers must read it as *unknown*, and unknown resolves the safe way:
an annotation whose own generation time — or whose upstream parent’s — is
unknown is **unverifiable**, hence stale, never “the oldest thing in the
project”. Test with [`Provenance.generated_at_is_known`](_autosummary/lacing.model.html.md#lacing.model.Provenance.generated_at_is_known); never order
a tick-0 annotation against a real timestamp.

### lacing.model.import_provenance(generated_by, attributed_to, `*`, generated_at=None, activity='import')

The provenance a loader stamps on what it brings in (lacing#176, #189): who
generated it (`generated_by`, the loader’s generator id), who is
responsible (`attributed_to`), when (`generated_at`; now by default)
and as which activity (`import`; `infer` for what is derived).

```pycon
>>> p = import_provenance("adapter:srt@1.0.0", "thor")
>>> p.activity, p.was_generated_by, p.was_attributed_to
('import', 'adapter:srt@1.0.0', 'thor')
```

* **Return type:**
  [`Provenance`](_autosummary/lacing.model.html.md#lacing.model.Provenance)

### lacing.model.partition_provenance_refs(refs)

Split `was_derived_from` into `(annotation_ids, asset_ids)`.

The one discriminator every lineage walker needs, provided centrally so
no consumer re-derives (or half-derives) the union rule.

`refs` must come from a **validated** [`Provenance`](_autosummary/lacing.model.html.md#lacing.model.Provenance) — the split
is by runtime type (`UUID` vs `str`), so a raw wire list that never
passed validation would land every UUID *string* in the asset bucket.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)], [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]


# _autosummary/lacing.oplog.html.md

# lacing.oplog

Operation log for time-travel debug + audit.

The op-log is an append-only sequence of mutations applied to a store.
Each entry carries a monotonically increasing **Lamport clock**, the
operation name (`add_annotation`, `remove_annotation`, `add_tier`,
…), the target id, a JSON payload sufficient to **replay** the
operation against a fresh store, plus actor / timestamp metadata.

Together with a fresh empty store, the op-log is enough to reconstruct
the state of the system at any past clock value — the “killer debug
feature” called out in BACK-DOC §4.7.

Two implementations ship with Phase 2:

- [`InMemoryOpLog`](_autosummary/lacing.oplog.html.md#lacing.oplog.InMemoryOpLog) — for tests, dev, ephemeral runs.
- [`SqliteOpLog`](_autosummary/lacing.oplog.html.md#lacing.oplog.SqliteOpLog) — persistent table on top of any SQLite database
  (intended to live in the same `.annot` file as the store).

Use [`replay()`](_autosummary/lacing.oplog.html.md#lacing.oplog.replay) to rebuild a store at a given clock.

### Functions

| [`has_entries`](_autosummary/lacing.oplog.html.md#lacing.oplog.has_entries)(log)                               | Return whether the log holds any entries.                               |
|-------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| [`replay`](_autosummary/lacing.oplog.html.md#lacing.oplog.replay)(log, \*[, until_clock, target_factory]) | Rebuild a store by replaying `log` up to (and including) `until_clock`. |

### Classes

| [`InMemoryOpLog`](_autosummary/lacing.oplog.html.md#lacing.oplog.InMemoryOpLog)()                                  | Simple list-backed op-log.       |
|---------------------------------------------------------------------------------------------------|----------------------------------|
| [`OpLog`](_autosummary/lacing.oplog.html.md#lacing.oplog.OpLog)(\*args, \*\*kwargs)                        | Append-only log of mutations.    |
| [`OpLogEntry`](_autosummary/lacing.oplog.html.md#lacing.oplog.OpLogEntry)(clock, operation, target_id, payload) | One row of the op-log.           |
| [`SqliteOpLog`](_autosummary/lacing.oplog.html.md#lacing.oplog.SqliteOpLog)(path, \*[, check_same_thread])       | Op-log backed by a SQLite table. |

### *class* lacing.oplog.InMemoryOpLog

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Simple list-backed op-log. Thread-safe via an RLock.

#### append(operation, `*`, target_id=None, payload=None, actor='anonymous')

Append an entry to the log.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

#### entries(`*`, until_clock=None, from_clock=None)

Iterate over the logged entries.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`OpLogEntry`](_autosummary/lacing.oplog.html.md#lacing.oplog.OpLogEntry)]

#### latest_clock()

Return the highest logical clock in the log.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### *class* lacing.oplog.OpLog(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

Append-only log of mutations.

Implementations must guarantee that the clock returned by
[`append()`](_autosummary/lacing.oplog.html.md#lacing.oplog.OpLog.append) is strictly greater than every previously-returned
clock value across the lifetime of the log.

#### append(operation, `*`, target_id=None, payload=None, actor='anonymous')

Append an entry; return its assigned clock.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

#### entries(`*`, until_clock=None, from_clock=None)

Iterate entries, optionally bounded by clock range (inclusive).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`OpLogEntry`](_autosummary/lacing.oplog.html.md#lacing.oplog.OpLogEntry)]

#### latest_clock()

Highest clock currently in the log; 0 if empty.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### *class* lacing.oplog.OpLogEntry(clock, operation, target_id, payload, actor='anonymous', received_at=<factory>)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One row of the op-log.

#### actor *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

A generator identifier, `<prefix>:<name>[@<version>]`; see `lacing.generator_id`.

#### clock *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Monotonic Lamport clock starting at 1. Strictly increasing per log.

#### *classmethod* from_dict(d)

Rebuild an entry from [`to_dict()`](_autosummary/lacing.oplog.html.md#lacing.oplog.OpLogEntry.to_dict) output.

* **Return type:**
  [`OpLogEntry`](_autosummary/lacing.oplog.html.md#lacing.oplog.OpLogEntry)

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

### *class* lacing.oplog.SqliteOpLog(path, `*`, check_same_thread=True)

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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`OpLogEntry`](_autosummary/lacing.oplog.html.md#lacing.oplog.OpLogEntry)]

#### latest_clock()

Return the highest logical clock in the log.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### lacing.oplog.has_entries(log)

Return whether the log holds any entries.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.oplog.replay(log, `*`, until_clock=None, target_factory=None)

Rebuild a store by replaying `log` up to (and including) `until_clock`.

* **Parameters:**
  * **log** ([`OpLog`](_autosummary/lacing.oplog.html.md#lacing.oplog.OpLog)) – Source op-log.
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


# _autosummary/lacing.otel.html.md

# lacing.otel

Optional OpenTelemetry instrumentation for the lacing server.

OTel is the “cherry on top” of the op-log architecture (BACK-DOC §4.7).
The op-log captures *what* happened; OTel publishes spans so downstream
distributed-tracing infra (Jaeger, Tempo, Honeycomb, …) can correlate
those mutations with calls from upstream services.

Design rules:

- **Optional.** `opentelemetry-*` packages are heavy. This module
  imports cleanly without them — every helper falls back to a no-op
  when OTel isn’t installed.
- **Auto-detect.** If `opentelemetry.api` is importable AND a
  `TracerProvider` has been configured (via the standard env vars
  `OTEL_EXPORTER_*` or programmatic setup), spans are emitted.
  Otherwise everything is a no-op and there’s no perf cost.
- **No globals.** Callers pass tracers around explicitly.

Usage:

```default
from lacing.otel import get_tracer, traced

tracer = get_tracer("lacing.server")

@traced(tracer, "my_operation", record_args=True)
def my_op(x, y):
    return x + y
```

In Phase 2.0+, the FastAPI middleware (`lacing.server.otel_middleware`,
opt-in) wraps every request in a span and tags it with the Lamport clock
returned by the op-log. The ASGI middleware is added to the app via
[`instrument_app()`](_autosummary/lacing.otel.html.md#lacing.otel.instrument_app) only when explicitly called — we don’t auto-mount
it because that would change behavior depending on whether opentelemetry
happened to be installed.

### Functions

| [`get_tracer`](_autosummary/lacing.otel.html.md#lacing.otel.get_tracer)([name, version])              | Return a tracer or a no-op fallback.                            |
|-------------------------------------------------------------------------------------------|-----------------------------------------------------------------|
| [`instrument_app`](_autosummary/lacing.otel.html.md#lacing.otel.instrument_app)(app, \*[, tracer_name])   | Add OpenTelemetry instrumentation to a FastAPI app.             |
| [`is_otel_active`](_autosummary/lacing.otel.html.md#lacing.otel.is_otel_active)()                         | Quick check: is OTel installed AND a TracerProvider configured? |
| [`maybe_span`](_autosummary/lacing.otel.html.md#lacing.otel.maybe_span)(tracer, name, \*\*attributes) | Open a span on `tracer`, attaching `attributes` if supported.   |
| [`traced`](_autosummary/lacing.otel.html.md#lacing.otel.traced)(tracer[, span_name, record_args]) | Decorator: wrap a function in a span on `tracer`.               |

### lacing.otel.get_tracer(name='lacing', version=None)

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

### lacing.otel.instrument_app(app, `*`, tracer_name='lacing.server')

Add OpenTelemetry instrumentation to a FastAPI app.

Wraps every request in a span; tags the span with the response’s
`X-Lacing-Clock` header value (when present) as `lacing.clock`.

No-op when OTel isn’t installed — the app is returned unchanged.

* **Parameters:**
  * **app** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – The FastAPI app (from `lacing.server.create_app()`).
  * **tracer_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name passed to [`get_tracer()`](_autosummary/lacing.otel.html.md#lacing.otel.get_tracer).
* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)
* **Returns:**
  The same app, with middleware installed if OTel is available.

### lacing.otel.is_otel_active()

Quick check: is OTel installed AND a TracerProvider configured?

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.otel.maybe_span(tracer, name, \*\*attributes)

Open a span on `tracer`, attaching `attributes` if supported.

Works with both real OTel tracers and the no-op fallback.

### lacing.otel.traced(tracer, span_name=None, `*`, record_args=False)

Decorator: wrap a function in a span on `tracer`.

* **Parameters:**
  * **tracer** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – From [`get_tracer()`](_autosummary/lacing.otel.html.md#lacing.otel.get_tracer).
  * **span_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Override the span name. Default: `func.__qualname__`.
  * **record_args** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, attach (str-coerced) positional + keyword
    args as span attributes `arg.<n>` / `kwarg.<name>`. Off
    by default — args may contain large or sensitive data.


# _autosummary/lacing.processors.html.md

# lacing.processors

Background processors — pluggable jobs that run against a store + op-log.

A *processor* is a registered async function that:

1. Takes an `IntervalAnnotationStore`, an `OpLog`, and processor-specific
   keyword arguments.
2. Either mutates the store (recording op-log entries) or returns a result
   (or both).

Two execution modes ship:

- **Synchronous** via [`run_sync()`](_autosummary/lacing.processors.html.md#lacing.processors.run_sync) — runs in the current event loop.
  Always available; no Redis or other infra. Use this from tests, CLIs,
  and scripts.
- **Async via Arq** — see `lacing.worker` (optional). The same
  processor can be queued through Redis when scale demands it.

Per BACK-DOC §6: Arq is preferred over Celery (lighter, async-native).
But the *processor pattern itself* is independent of Arq — most users
will never need Redis.

Example built-ins:

- [`low_confidence_review()`](_autosummary/lacing.processors.html.md#lacing.processors.low_confidence_review) — flag annotations whose confidence is
  below a threshold by adding a parallel `for-review` tier annotation.
- [`detect_density_change_points()`](_autosummary/lacing.processors.html.md#lacing.processors.detect_density_change_points) — emit point markers wherever the
  annotation density changes more than `min_delta` over a sliding
  window.

Register your own with [`register_processor()`](_autosummary/lacing.processors.html.md#lacing.processors.register_processor).

**Writing.** The built-ins hold the store’s write lock
([`lacing.store.locking.writing()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.writing)) for their whole run, scans included, so
they never interleave with the server, the MCP tools or another process
(lacing#226). A processor of your own that writes should do the same. The wait
for that lock blocks the thread: under Arq, while another thread or process holds it,
the worker’s event loop stalls with it (other jobs, `job_timeout`), so keep
writers’ critical sections short.

### Functions

| [`clear_processors`](_autosummary/lacing.processors.html.md#lacing.processors.clear_processors)()                             | Drop every registered processor.                                      |
|-------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------|
| [`detect_density_change_points`](_autosummary/lacing.processors.html.md#lacing.processors.detect_density_change_points)(\*, store, oplog) | Emit point markers wherever annotation density changes sharply.       |
| [`get_processor`](_autosummary/lacing.processors.html.md#lacing.processors.get_processor)(name)                            | Return the registered processor called `name`.                        |
| [`low_confidence_review`](_autosummary/lacing.processors.html.md#lacing.processors.low_confidence_review)(\*, store, oplog[, ...]) | Flag low-confidence annotations by mirroring them onto a review tier. |
| [`register_processor`](_autosummary/lacing.processors.html.md#lacing.processors.register_processor)([func, name])               | Register a processor under `name` (defaults to the function name).    |
| [`registered_processors`](_autosummary/lacing.processors.html.md#lacing.processors.registered_processors)()                        | Names of every registered processor, sorted.                          |
| [`run_async`](_autosummary/lacing.processors.html.md#lacing.processors.run_async)(name, \*, store, oplog, \*\*kwargs)  | Run a processor in the current event loop.                            |
| [`run_sync`](_autosummary/lacing.processors.html.md#lacing.processors.run_sync)(name, \*, store, oplog, \*\*kwargs)   | Run a processor synchronously and return its result.                  |

### Exceptions

| [`ProcessorError`](_autosummary/lacing.processors.html.md#lacing.processors.ProcessorError)   | Raised when a registered processor's invocation fails.   |
|-------------------------------------------------------------------|----------------------------------------------------------|

### *exception* lacing.processors.ProcessorError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised when a registered processor’s invocation fails.

### lacing.processors.clear_processors()

Drop every registered processor. For tests.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *async* lacing.processors.detect_density_change_points(`*`, store, oplog, asset_id=None, bucket_seconds=1.0, min_delta=3, rate=1000, target_tier='density-change-points', actor='processor:detect_density_change_points')

Emit point markers wherever annotation density changes sharply.

Buckets all annotations by `floor(start_seconds / bucket_seconds)`
and emits a point marker on `target_tier` for each bucket boundary
where the count differs from the previous bucket by at least
`min_delta`. Lightweight stand-in for a real CPD algorithm — the
architecture is what matters.

* **Parameters:**
  * **store** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – Source store.
  * **oplog** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – Where to record emitted markers.
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – If set, only consider annotations on this asset.
    `None` = consider all media-referenced annotations.
  * **bucket_seconds** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Bucket width.
  * **min_delta** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Minimum 

    ```
    |Δ count|
    ```

     to emit a marker.
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Quantization rate for the new point intervals.
  * **target_tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Output tier; created if missing.
  * **actor** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Provenance attribution.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]
* **Returns:**
  `{"markers": <count>, "target_tier": <name>}`.

### lacing.processors.get_processor(name)

Return the registered processor called `name`.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`Awaitable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Awaitable)[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### *async* lacing.processors.low_confidence_review(`*`, store, oplog, threshold=0.5, review_tier='for-review', actor='processor:low_confidence_review')

Flag low-confidence annotations by mirroring them onto a review tier.

* **Parameters:**
  * **store** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – The annotation store to scan + mutate.
  * **oplog** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – Where to record the new annotations.
  * **threshold** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Confidence below this triggers a review entry. `None`
    confidences are skipped (treated as full-confidence, since the
    user didn’t supply one).
  * **review_tier** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the tier to write review entries onto. Created
    if missing.
  * **actor** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Provenance `was_attributed_to` for review entries.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]
* **Returns:**
  `{"flagged": <count>, "review_tier": <name>}`.

### lacing.processors.register_processor(func=None, `*`, name=None)

Register a processor under `name` (defaults to the function name).

The function may be sync or async; we wrap sync funcs to a coroutine.

### lacing.processors.registered_processors()

Names of every registered processor, sorted.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### *async* lacing.processors.run_async(name, `*`, store, oplog, \*\*kwargs)

Run a processor in the current event loop. For async callers.

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

### lacing.processors.run_sync(name, `*`, store, oplog, \*\*kwargs)

Run a processor synchronously and return its result.

If the processor is async, we call it via `asyncio.run` (when no
loop is running) or schedule and wait on it (when a loop is already
active). Most callers from sync code want the former.

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)


# _autosummary/lacing.quality.html.md

# lacing.quality

Inter-annotator agreement and boundary metrics.

Phase 0 ships four metrics from ANN-DOC §D, all as pure functions:

- [`cohen_kappa()`](_autosummary/lacing.quality.html.md#lacing.quality.cohen_kappa) — agreement between two annotators on a categorical label.
- [`is_missing()`](_autosummary/lacing.quality.html.md#lacing.quality.is_missing) — the missing-rating rule [`krippendorff_alpha()`](_autosummary/lacing.quality.html.md#lacing.quality.krippendorff_alpha) applies.
- [`krippendorff_alpha()`](_autosummary/lacing.quality.html.md#lacing.quality.krippendorff_alpha) — agreement across any number of annotators
  (handles missing data, multiple distance metrics).
- [`interval_iou()`](_autosummary/lacing.quality.html.md#lacing.quality.interval_iou) — Intersection-over-Union for two time intervals.
- [`boundary_iou()`](_autosummary/lacing.quality.html.md#lacing.quality.boundary_iou) — Average IoU between two sets of intervals (greedy match).

The doc cites Krippendorff thresholds: α > 0.8 reliable, 0.67–0.8 tentative,
< 0.67 discard. Kappa traditionally: >0.8 almost perfect, 0.6–0.8 substantial,
0.4–0.6 moderate.

Pure functions — no numpy dependency in Phase 0.

### Functions

| [`boundary_iou`](_autosummary/lacing.quality.html.md#lacing.quality.boundary_iou)(a, b)                              | Mean IoU between two sets of intervals via greedy best-match.            |
|--------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|
| [`cohen_kappa`](_autosummary/lacing.quality.html.md#lacing.quality.cohen_kappa)(a, b)                               | Cohen's kappa for two annotators on a categorical label.                 |
| [`interval_iou`](_autosummary/lacing.quality.html.md#lacing.quality.interval_iou)(a, b)                              | Intersection-over-Union for two time intervals.                          |
| [`is_missing`](_autosummary/lacing.quality.html.md#lacing.quality.is_missing)(x)                                   | `None` or a NaN of any numeric type (how pandas marks a missing rating). |
| [`krippendorff_alpha`](_autosummary/lacing.quality.html.md#lacing.quality.krippendorff_alpha)(annotations, \*[, distance]) | Krippendorff's α across any number of annotators.                        |

### lacing.quality.boundary_iou(a, b)

Mean IoU between two sets of intervals via greedy best-match.

For each interval in `a`, finds its highest-IoU match in `b` (without
replacement — once a `b` interval is matched it’s removed from the pool).
Unmatched intervals in either set contribute 0.0 to the mean.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)
* **Returns:**
  Mean IoU ∈ [0, 1]. Returns 0.0 if both sets are empty (defensible
  as a “no agreement to measure” baseline).

### lacing.quality.cohen_kappa(a, b)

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

### lacing.quality.interval_iou(a, b)

Intersection-over-Union for two time intervals.

Returns 1.0 if both are equal point intervals at the same instant; 0.0
if they don’t intersect (including when only one is a point).

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### lacing.quality.is_missing(x)

`None` or a NaN of any numeric type (how pandas marks a missing rating).

A NaN is the only value unequal to itself, which also catches numpy’s `float32`
and `float16` NaN (not `float` instances), so they are never read as a label.

This is the rule [`krippendorff_alpha()`](_autosummary/lacing.quality.html.md#lacing.quality.krippendorff_alpha) applies, and part of its contract:
adapters that need the same convention import it rather than copying it.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.quality.krippendorff_alpha(annotations, `*`, distance='nominal')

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


# _autosummary/lacing.registry.html.md

# lacing.registry

The replacement rule shared by lacing’s registries (lacing#19).

lacing keys three registries by a published identity: I/O adapters by name
([`lacing.adapters.register_adapter()`](_autosummary/lacing.adapters.html.md#lacing.adapters.register_adapter)), body schemas by URI
([`lacing.schema.register_body_schema()`](_autosummary/lacing.schema.html.md#lacing.schema.register_body_schema), including a schema name’s declared
default version) and body migrations by `(schema_name, from_version)`
([`lacing.schema.register_migration()`](_autosummary/lacing.schema.html.md#lacing.schema.register_migration)). Each calls
[`warn_if_replacing()`](_autosummary/lacing.registry.html.md#lacing.registry.warn_if_replacing) before it writes, so all three follow one rule:

- registering the identical object again is a silent no-op;
- registering a *different* object under a key already taken raises
  [`RegistryConflictError`](_autosummary/lacing.registry.html.md#lacing.registry.RegistryConflictError) and leaves the registry as it was (lacing#121;
  > it warned, then replaced, while downstream code still collided);
- `force=True` replaces silently, for tests and hot-reload.

Silent replacement is how two modules registering the same key end up with
import order deciding the winner, and nothing saying so.

### Module Attributes

| [`warn_if_replacing`](_autosummary/lacing.registry.html.md#lacing.registry.warn_if_replacing)(registry, key, new, \*, what)   | The name the register functions used while a conflict only warned (lacing#19).   |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|

### Functions

| [`refuse_replacing`](_autosummary/lacing.registry.html.md#lacing.registry.refuse_replacing)(registry, key, new, \*, what)   | Raise [`RegistryConflictError`](_autosummary/lacing.registry.html.md#lacing.registry.RegistryConflictError) when writing `new` under `key` would replace a different object.   |
|---------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------|
| [`warn_if_replacing`](_autosummary/lacing.registry.html.md#lacing.registry.warn_if_replacing)(registry, key, new, \*, what)  | The name the register functions used while a conflict only warned (lacing#19).                                                                  |

### Exceptions

| [`RegistryConflictError`](_autosummary/lacing.registry.html.md#lacing.registry.RegistryConflictError)   | A registration would replace a *different* object already registered under its key.                                                       |
|--------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------|
| [`RegistryConflictWarning`](_autosummary/lacing.registry.html.md#lacing.registry.RegistryConflictWarning) | No longer emitted: a conflicting registration raises [`RegistryConflictError`](_autosummary/lacing.registry.html.md#lacing.registry.RegistryConflictError) (lacing#121). |

### *exception* lacing.registry.RegistryConflictError

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

A registration would replace a *different* object already registered under
its key. Pass `force=True` to the register function to replace on purpose.

### *exception* lacing.registry.RegistryConflictWarning

Bases: [`FutureWarning`](https://docs.python.org/3/builtins/exceptions.html#FutureWarning)

No longer emitted: a conflicting registration raises
[`RegistryConflictError`](_autosummary/lacing.registry.html.md#lacing.registry.RegistryConflictError) (lacing#121). Kept so a `-W` filter or a
`pytest.warns` naming it still imports.

### lacing.registry.refuse_replacing(registry, key, new, `*`, what, force=False)

Raise [`RegistryConflictError`](_autosummary/lacing.registry.html.md#lacing.registry.RegistryConflictError) when writing `new` under `key`
would replace a different object.

Call it just before the write. `what` names the registry in the message
(`"body schema"`). Identical means `is` or `==`: a model class compares
by identity, a migration’s `(to_version, func)` and a frozen
`AdapterSpec` compare field by field, their functions by identity.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.registry.warn_if_replacing(registry, key, new, `*`, what, force=False)

The name the register functions used while a conflict only warned (lacing#19).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/lacing.restrictions.html.md

# lacing.restrictions

What a [`lacing.Restriction`](_autosummary/lacing.html.md#lacing.Restriction) means for one use (reeleehq/an#743).

lacing records a restriction and never classifies the licence it sits on top
of; this module answers the one question every consumer otherwise answers on
its own: *does this use break it?* [`restriction_breach()`](_autosummary/lacing.restrictions.html.md#lacing.restrictions.restriction_breach) returns why, or
`None`. Each well-known kind has a check in [`RESTRICTION_CHECKS`](_autosummary/lacing.restrictions.html.md#lacing.restrictions.RESTRICTION_CHECKS); a kind
with no check is not cleared, as [`lacing.Restriction`](_autosummary/lacing.html.md#lacing.Restriction) documents.

A use is a [`Use`](_autosummary/lacing.restrictions.html.md#lacing.restrictions.Use): its annual revenue (`revenue_usd`) and its
territory (`territory`, normalised by
[`lacing.territory.normalize_territory()`](_autosummary/lacing.territory.html.md#lacing.territory.normalize_territory) when the `Use` is made, so a
territory nobody can place is refused there, once). An unstated one fails
closed against any restriction that asks about it.

```pycon
>>> from lacing import Restriction
>>> cap = Restriction(kind="revenue_cap", usd=1_000_000, terms="stability-community")
>>> restriction_breach(cap, Use(revenue_usd=20_000)) is None
True
>>> restriction_breach(cap, Use(revenue_usd=2_000_000))
'stability-community: allowed only below $1,000,000 of revenue (the use: $2,000,000)'
>>> eu = Restriction(kind="territory_excluded", codes=["EU", "GB"])
>>> restriction_breach(eu, Use(territory="US")) is None, restriction_breach(eu, Use(territory="fr"))
(True, 'not allowed in EU, GB (the use: FR)')
>>> restriction_breach(Restriction(kind="no_broadcast"))
"an unknown restriction 'no_broadcast': not cleared"
```

### Module Attributes

| [`RestrictionCheck`](_autosummary/lacing.restrictions.html.md#lacing.restrictions.RestrictionCheck)   | `(restriction, use)` -> why the use breaks it, or `None`.   |
|---------------------------------------------------------------------|-------------------------------------------------------------|
| [`RESTRICTION_CHECKS`](_autosummary/lacing.restrictions.html.md#lacing.restrictions.RESTRICTION_CHECKS) | The check of each well-known kind.                          |

### Functions

| [`restriction_breach`](_autosummary/lacing.restrictions.html.md#lacing.restrictions.restriction_breach)(restriction[, use, checks])   | Why `use` breaks `restriction`, or `None` (an unstated use by default).   |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------|

### Classes

| [`Use`](_autosummary/lacing.restrictions.html.md#lacing.restrictions.Use)(\*[, revenue_usd, territory, standalone])   | One use of an asset, as the restrictions on it ask about it.   |
|--------------------------------------------------------------------------------------------------|----------------------------------------------------------------|

### lacing.restrictions.RESTRICTION_CHECKS *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Callable](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[Restriction](_autosummary/lacing.artifact.html.md#lacing.artifact.Restriction), [Use](_autosummary/lacing.restrictions.html.md#lacing.restrictions.Use)], [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)]]* *= {'no_standalone_redistribution': <function \_no_standalone_redistribution>, 'revenue_cap': <function \_revenue_cap>, 'territory_excluded': <function \_territory_excluded>}*

The check of each well-known kind. A consumer that knows another kind passes
its own map (`checks=`); a kind missing from the map is not cleared.

### lacing.restrictions.RestrictionCheck

`(restriction, use)` -> why the use breaks it, or
`None`. The restriction’s parameters are already validated.

* **Type:**
  A kind’s check

alias of [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Restriction`](_autosummary/lacing.artifact.html.md#lacing.artifact.Restriction), [`Use`](_autosummary/lacing.restrictions.html.md#lacing.restrictions.Use)], str | None]

### *class* lacing.restrictions.Use(`*`, revenue_usd=None, territory=None, standalone=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One use of an asset, as the restrictions on it ask about it.

`revenue_usd` is the user’s annual revenue in whole US dollars and
`territory` where the use happens (an ISO 3166-1 alpha-2 code, an alias
such as `"UK"`, or [`lacing.territory.WORLDWIDE`](_autosummary/lacing.territory.html.md#lacing.territory.WORLDWIDE)); `standalone`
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

### lacing.restrictions.restriction_breach(restriction, use=Use(revenue_usd=None, territory=None, standalone=None), \*, checks={'no_standalone_redistribution': <function \_no_standalone_redistribution>, 'revenue_cap': <function \_revenue_cap>, 'territory_excluded': <function \_territory_excluded>})

Why `use` breaks `restriction`, or `None` (an unstated use by default).

The reason leads with the restriction’s `terms` when it names them. A kind
with no entry in `checks` is never cleared (lacing#106’s consumer rule).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/lacing.schema.html.md

# lacing.schema

Body schema registry, JSON Schema export, and migrations.

Every annotation’s `body` is validated against the schema named by its
`body_schema_uri` (semver: `annot://schema/<name>/v<major>`). This
module implements:

- [`register_body_schema()`](_autosummary/lacing.schema.html.md#lacing.schema.register_body_schema) — register a Pydantic v2 model for a schema URI,
  optionally declaring its version the default for its schema name.
- [`validate()`](_autosummary/lacing.schema.html.md#lacing.schema.validate) — validate an annotation’s body dict against its schema.
- [`body_locations()`](_autosummary/lacing.schema.html.md#lacing.schema.body_locations) — which body fields hold urls/paths (`Location` marker).
- [`body_derived()`](_autosummary/lacing.schema.html.md#lacing.schema.body_derived) — which body fields are derived from a sibling (`Derived` marker).
- [`json_schema()`](_autosummary/lacing.schema.html.md#lacing.schema.json_schema) — get the JSON Schema for a registered URI.
- [`export_json_schemas()`](_autosummary/lacing.schema.html.md#lacing.schema.export_json_schemas) — write all JSON Schema artifacts to disk
  (under `lacing/schema/<name>/v<N>.json` by default), the upstream
  for `json-schema-to-zod` codegen.
- [`register_migration()`](_autosummary/lacing.schema.html.md#lacing.schema.register_migration) — register a forward migration from version
  N to N+1 of a body schema.
- [`migrate()`](_autosummary/lacing.schema.html.md#lacing.schema.migrate) — upgrade a body dict (or whole annotation) through
  registered migrations.
- [`default_version()`](_autosummary/lacing.schema.html.md#lacing.schema.default_version) / [`migrate_to_default()`](_autosummary/lacing.schema.html.md#lacing.schema.migrate_to_default) — the version a schema
  name resolves to (declared, else the highest), and migrating a body to it.

Every register function follows [`lacing.registry`](_autosummary/lacing.registry.html.md#module-lacing.registry)’s rule: the identical
object again is a no-op, a different one under a taken key raises
([`lacing.RegistryConflictError`](_autosummary/lacing.html.md#lacing.RegistryConflictError), the registry unchanged), `force=True`
replaces silently.

See the `lacing-schema-codegen` skill and BACK-DOC §4.5.

Usage example:

```default
from pydantic import BaseModel, Field
from lacing.schema import register_body_schema, register_migration

class WordBodyV1(BaseModel):
    model_config = {"frozen": True, "extra": "forbid"}
    text: str = Field(..., description="The word's surface form.")

register_body_schema("annot://schema/word/v1", WordBodyV1)

class WordBodyV2(BaseModel):
    model_config = {"frozen": True, "extra": "forbid"}
    text: str = Field(..., description="The word's surface form.")
    normalized: str | None = Field(None, description="Normalized form.")

register_body_schema("annot://schema/word/v2", WordBodyV2)

@register_migration(schema_name="word", from_version=1, to_version=2)
def v1_to_v2(body: dict) -> dict:
    return {**body, "normalized": None}
```

### Functions

| [`body_derived`](_autosummary/lacing.schema.html.md#lacing.schema.body_derived)(uri)                                  | The `Derived`-marked field paths of the body schema for `uri` (see [`lacing.derived`](_autosummary/lacing.derived.html.md#module-lacing.derived)).                                   |
|-----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`body_locations`](_autosummary/lacing.schema.html.md#lacing.schema.body_locations)(uri)                                | The location-marked fields of the body schema for `uri` (see [`lacing.locations`](_autosummary/lacing.locations.html.md#module-lacing.locations)): `{field spelling: "url" | "path"}`. |
| [`clear_registry`](_autosummary/lacing.schema.html.md#lacing.schema.clear_registry)()                                   | Drop every registered body schema, declared default and migration.                                                                                                                           |
| [`default_version`](_autosummary/lacing.schema.html.md#lacing.schema.default_version)(schema_name)                       | The major version `schema_name` resolves to, or None if none is registered.                                                                                                                  |
| [`export_json_schemas`](_autosummary/lacing.schema.html.md#lacing.schema.export_json_schemas)(target_dir, \*[, ...])         | Write every registered schema as JSON files under `target_dir`.                                                                                                                              |
| [`get_body_schema`](_autosummary/lacing.schema.html.md#lacing.schema.get_body_schema)(uri)                               | Look up the registered Pydantic model for `uri`.                                                                                                                                             |
| [`is_registered`](_autosummary/lacing.schema.html.md#lacing.schema.is_registered)(uri)                                 | Return whether `name` is a registered body type.                                                                                                                                             |
| [`json_schema`](_autosummary/lacing.schema.html.md#lacing.schema.json_schema)(uri)                                   | Return the JSON Schema for the body model registered at `uri`.                                                                                                                               |
| [`latest_version`](_autosummary/lacing.schema.html.md#lacing.schema.latest_version)(schema_name)                        | Highest registered major version for `schema_name`, or None.                                                                                                                                 |
| [`make_uri`](_autosummary/lacing.schema.html.md#lacing.schema.make_uri)(name, version)                            | Build a `body_schema_uri` from a name and major version.                                                                                                                                     |
| [`migrate`](_autosummary/lacing.schema.html.md#lacing.schema.migrate)(body, \*, from_uri, to_uri)                | Migrate `body` from `from_uri` to `to_uri` via registered steps.                                                                                                                             |
| [`migrate_to_default`](_autosummary/lacing.schema.html.md#lacing.schema.migrate_to_default)(body, \*, from_uri)             | Migrate `body` to the [`default_version()`](_autosummary/lacing.schema.html.md#lacing.schema.default_version) of its schema.                                                                                      |
| [`migrate_to_latest`](_autosummary/lacing.schema.html.md#lacing.schema.migrate_to_latest)(body, \*, from_uri)              | Alias of [`migrate_to_default()`](_autosummary/lacing.schema.html.md#lacing.schema.migrate_to_default): migrates to the *default* version.                                                                           |
| [`on_register`](_autosummary/lacing.schema.html.md#lacing.schema.on_register)(listener, \*[, replay])                | Call `listener(uri, model)` whenever a body schema is registered.                                                                                                                            |
| [`parse_uri`](_autosummary/lacing.schema.html.md#lacing.schema.parse_uri)(uri)                                     | Split `annot://schema/<name>/v<major>` into `(name, major)`.                                                                                                                                 |
| [`register_body_schema`](_autosummary/lacing.schema.html.md#lacing.schema.register_body_schema)(uri, model, \*[, force, ...]) | Register `model` as the validator for `uri`.                                                                                                                                                 |
| [`register_migration`](_autosummary/lacing.schema.html.md#lacing.schema.register_migration)(\*, schema_name, ...[, force])  | Register a forward migration from `v<from_version>` to `v<to_version>`.                                                                                                                      |
| [`registered_uris`](_autosummary/lacing.schema.html.md#lacing.schema.registered_uris)()                                  | All currently registered `body_schema_uri` values, sorted.                                                                                                                                   |
| [`validate`](_autosummary/lacing.schema.html.md#lacing.schema.validate)(body, uri)                                | Validate `body` against the schema registered for `uri`.                                                                                                                                     |

### Exceptions

| [`BodySchemaError`](_autosummary/lacing.schema.html.md#lacing.schema.BodySchemaError)          | Raised when a body fails validation against its registered schema.       |
|---------------------------------------------------------------------------|--------------------------------------------------------------------------|
| [`EmptySchemaRegistryError`](_autosummary/lacing.schema.html.md#lacing.schema.EmptySchemaRegistryError) | Raised when an export would write an empty registry over real artifacts. |
| [`MigrationError`](_autosummary/lacing.schema.html.md#lacing.schema.MigrationError)           | Raised when a migration step is missing or fails.                        |
| [`UnknownBodySchemaError`](_autosummary/lacing.schema.html.md#lacing.schema.UnknownBodySchemaError)   | Raised when an annotation's body_schema_uri has no registered model.     |

### *exception* lacing.schema.BodySchemaError

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

Raised when a body fails validation against its registered schema.

### *exception* lacing.schema.EmptySchemaRegistryError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised when an export would write an empty registry over real artifacts.

Almost always means the caller forgot `import lacing.bodies`: the
registry is populated by importing the body modules, so exporting without
that import silently truncates `index.json` to `{}` and leaves the
committed `v<N>.json` files orphaned.

### *exception* lacing.schema.MigrationError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised when a migration step is missing or fails.

### *exception* lacing.schema.UnknownBodySchemaError

Bases: [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError)

Raised when an annotation’s body_schema_uri has no registered model.

### lacing.schema.body_derived(uri)

The `Derived`-marked field paths of the body schema for `uri`
(see [`lacing.derived`](_autosummary/lacing.derived.html.md#module-lacing.derived)).

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]]

### lacing.schema.body_locations(uri)

The location-marked fields of the body schema for `uri`
(see [`lacing.locations`](_autosummary/lacing.locations.html.md#module-lacing.locations)): `{field spelling: "url" | "path"}`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[`'url'`, `'path'`]]

### lacing.schema.clear_registry()

Drop every registered body schema, declared default and migration.
For tests / repls.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.schema.default_version(schema_name)

The major version `schema_name` resolves to, or None if none is registered.

The version declared with `register_body_schema(..., default=True)`, else
[`latest_version()`](_autosummary/lacing.schema.html.md#lacing.schema.latest_version). Declaring it is what keeps publishing a new version
from silently redirecting every [`migrate_to_default()`](_autosummary/lacing.schema.html.md#lacing.schema.migrate_to_default) caller.

* **Raises:**
  [**UnknownBodySchemaError**](_autosummary/lacing.schema.html.md#lacing.schema.UnknownBodySchemaError) – the declared default’s schema is no longer
      registered (falling back to the highest would be the silent redirect
      the declaration exists to prevent).
* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.schema.export_json_schemas(target_dir, `*`, overwrite=True, include_meta=True, allow_empty=False)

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
  [**EmptySchemaRegistryError**](_autosummary/lacing.schema.html.md#lacing.schema.EmptySchemaRegistryError) – Nothing is registered and `allow_empty`
      is False.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### lacing.schema.get_body_schema(uri)

Look up the registered Pydantic model for `uri`.

* **Return type:**
  [`type`](https://docs.python.org/3/builtins/functions.html#type)[`BaseModel`]

### lacing.schema.is_registered(uri)

Return whether `name` is a registered body type.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.schema.json_schema(uri)

Return the JSON Schema for the body model registered at `uri`.

Pydantic’s `model_json_schema()` output, plus a `default` for every
zero-argument `default_factory` field (see
`lacing.json_schema.DefaultFactoryJsonSchema`), whatever base class
the registered model has.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### lacing.schema.latest_version(schema_name)

Highest registered major version for `schema_name`, or None.

Not the default: publishing a new version changes this, and must not
change where bodies migrate. That is [`default_version()`](_autosummary/lacing.schema.html.md#lacing.schema.default_version).

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.schema.make_uri(name, version)

Build a `body_schema_uri` from a name and major version.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.schema.migrate(body, `*`, from_uri, to_uri)

Migrate `body` from `from_uri` to `to_uri` via registered steps.

Composes single-step migrations. Raises [`MigrationError`](_autosummary/lacing.schema.html.md#lacing.schema.MigrationError) if any
step is missing.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### lacing.schema.migrate_to_default(body, `*`, from_uri)

Migrate `body` to the [`default_version()`](_autosummary/lacing.schema.html.md#lacing.schema.default_version) of its schema.

Returns `(migrated_body, target_uri)`. A body already *above* a declared
default raises [`MigrationError`](_autosummary/lacing.schema.html.md#lacing.schema.MigrationError) (migrations run forward only), which
could not happen while the target was always the highest version.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.schema.migrate_to_latest(body, `*`, from_uri)

Alias of [`migrate_to_default()`](_autosummary/lacing.schema.html.md#lacing.schema.migrate_to_default): migrates to the *default* version.

The name is historical, from when the default was always the highest
version; it is the highest only while no default is declared.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.schema.on_register(listener, `*`, replay=True)

Call `listener(uri, model)` whenever a body schema is registered.

For consumers that keep a process-wide view derived from the registry (e.g. one
vocabulary of [`body_locations()`](_autosummary/lacing.schema.html.md#lacing.schema.body_locations) over every schema) and so must hear about
schemas registered after they first looked. With `replay` (default) the
listener is first called for every schema already registered, so subscribing
late loses nothing. Re-registering a URI notifies again. [`clear_registry()`](_autosummary/lacing.schema.html.md#lacing.schema.clear_registry)
does not notify and keeps the listeners.

A listener that raises does not stop the others from being told; the first
error is re-raised to the caller of [`register_body_schema()`](_autosummary/lacing.schema.html.md#lacing.schema.register_body_schema) (the schema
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

### lacing.schema.parse_uri(uri)

Split `annot://schema/<name>/v<major>` into `(name, major)`.

Raises `ValueError` on malformed input.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`int`](https://docs.python.org/3/builtins/functions.html#int)]

### lacing.schema.register_body_schema(uri, model, `*`, force=False, default=False)

Register `model` as the validator for `uri`. Returns `model`.

`default=True` declares `uri`’s version the default of its schema name
(see [`default_version()`](_autosummary/lacing.schema.html.md#lacing.schema.default_version)). Re-registering the identical model is a
no-op (listeners are still told); a different model, or a different
declared default, raises ([`lacing.RegistryConflictError`](_autosummary/lacing.html.md#lacing.RegistryConflictError)) and
replaces nothing, unless `force`.

* **Return type:**
  [`type`](https://docs.python.org/3/builtins/functions.html#type)[`BaseModel`]

### lacing.schema.register_migration(`*`, schema_name, from_version, to_version, force=False)

Register a forward migration from `v<from_version>` to `v<to_version>`.

Decorated function takes a body `dict` and returns a new body `dict`.
Migrations must be one major-version step at a time
(`to_version == from_version + 1`).

Re-registering the same function for the same step is a no-op; a
different one raises ([`lacing.RegistryConflictError`](_autosummary/lacing.html.md#lacing.RegistryConflictError)) and replaces
nothing, unless `force` (tests, hot-reload).

### lacing.schema.registered_uris()

All currently registered `body_schema_uri` values, sorted.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.schema.validate(body, uri)

Validate `body` against the schema registered for `uri`.

Returns the parsed Pydantic instance. Raises [`BodySchemaError`](_autosummary/lacing.schema.html.md#lacing.schema.BodySchemaError)
on validation failure (wrapping the underlying `pydantic.ValidationError`)
or [`UnknownBodySchemaError`](_autosummary/lacing.schema.html.md#lacing.schema.UnknownBodySchemaError) if the URI isn’t registered.

* **Return type:**
  `BaseModel`


# _autosummary/lacing.store.html.md

# lacing.store

Interval-keyed annotation stores.

Public surface: `IntervalAnnotationStore` (the facade), `MemoryStore`,
`MappingStore` (persisted to any injected `MutableMapping`),
`SqliteStore` (the `.annot` on-disk format), the optional
`PostgresStore`, and the store-schema migration ladder
([`lacing.store.migrations`](_autosummary/lacing.store.migrations.html.md#module-lacing.store.migrations)).

### Functions

| [`register_store_migration`](_autosummary/lacing.store.html.md#lacing.store.register_store_migration)(\*, store_kind, ...)   | Register a forward store migration from `from_version` to `to_version`.   |
|--------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------|
| [`migrate_annot_file`](_autosummary/lacing.store.html.md#lacing.store.migrate_annot_file)(path, \*[, to_version])      | Migrate a `.annot` file in place, returning `(from, to)` versions.        |
| [`reachable_versions`](_autosummary/lacing.store.html.md#lacing.store.reachable_versions)(store_kind, from_version)    | Versions reachable from `from_version` by chaining registered steps.      |
| [`rebuild_annotations_rtree`](_autosummary/lacing.store.html.md#lacing.store.rebuild_annotations_rtree)(conn)                 | Rebuild the interval index from the `annotations` table, in place.        |
| [`get_pool`](_autosummary/lacing.store.html.md#lacing.store.get_pool)(connection_string, \*\*pool_kwargs)    | Return a process-wide `psycopg_pool.ConnectionPool` for a conninfo.       |
| [`close_all_pools`](_autosummary/lacing.store.html.md#lacing.store.close_all_pools)()                               | Close every registered connection pool (test teardown / shutdown).        |

### Classes

| [`IntervalAnnotationStore`](_autosummary/lacing.store.html.md#lacing.store.IntervalAnnotationStore)(\*args, \*\*kwargs)       | Protocol for any interval-keyed annotation store.                         |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------|
| [`MemoryStore`](_autosummary/lacing.store.html.md#lacing.store.MemoryStore)()                                     | `IntervalAnnotationStore` implementation over `intervaltree`.             |
| [`MappingStore`](_autosummary/lacing.store.html.md#lacing.store.MappingStore)(mapping, \*[, codec, tiers_key])     | An `IntervalAnnotationStore` persisted to an injected `MutableMapping`.   |
| [`MappingCodec`](_autosummary/lacing.store.html.md#lacing.store.MappingCodec)(encode, decode)                      | How a JSON-ready `dict` is turned into what the mapping stores, and back. |
| [`SqliteStore`](_autosummary/lacing.store.html.md#lacing.store.SqliteStore)(path, \*[, check_same_thread, ...])   | SQLite-backed `IntervalAnnotationStore`.                                  |
| [`PostgresStore`](_autosummary/lacing.store.html.md#lacing.store.PostgresStore)(connection_string, \*[, rate, ...]) | PostgreSQL-backed `IntervalAnnotationStore`, scoped to one tenant.        |

### Exceptions

| [`StoreRefusedError`](_autosummary/lacing.store.html.md#lacing.store.StoreRefusedError)     | A write the store's integrity rules refuse (lacing#240): an annotation on a tier it lacks, a tier whose parent it lacks, an id it already holds.   |
|------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------|
| [`SchemaMismatchError`](_autosummary/lacing.store.html.md#lacing.store.SchemaMismatchError)   | Raised when opening a `.annot` file with an incompatible schema.                                                                                   |
| [`StoreMigrationError`](_autosummary/lacing.store.html.md#lacing.store.StoreMigrationError)   | Raised when a store migration step is missing or fails.                                                                                            |
| [`PgSchemaMismatchError`](_autosummary/lacing.store.html.md#lacing.store.PgSchemaMismatchError) | Raised on opening a database whose schema_version differs.                                                                                         |
| [`TierOverlapError`](_autosummary/lacing.store.html.md#lacing.store.TierOverlapError)      | Raised when an insert would violate a per-tier no-overlap constraint.                                                                              |
| [`RateMismatchError`](_autosummary/lacing.store.html.md#lacing.store.RateMismatchError)     | Raised when an annotation's interval cannot be represented at the project rate.                                                                    |

### *class* lacing.store.IntervalAnnotationStore(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

Protocol for any interval-keyed annotation store.

Conceptually a `MutableMapping[TimeInterval, list[Annotation]]`: keys
are `TimeInterval`; values are lists because multiple annotations can
share an interval (different tiers, multiple annotators, soft labels).

We use `Protocol` rather than inheriting from `MutableMapping` so
backends (in-memory, SQLite, Postgres) can structurally conform without
forcing a single class hierarchy. The mapping methods below match the
`MutableMapping` ABC; concrete backends like [`MemoryStore`](_autosummary/lacing.store.html.md#lacing.store.MemoryStore)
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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### at_tier(tier_name, query)

Annotations on `tier_name` that intersect `query`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### by_tier(tier_name)

All annotations on `tier_name`, regardless of interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### contains(query)

Annotations whose interval strictly contains `query` (Allen `di`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### during(query)

Annotations whose interval is strictly inside `query` (Allen `d`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### equals(query)

Allen `=`: identical interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### extend(annotations)

Add many; equivalent to repeated `.add` but adapters can optimize.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### find_by_parameters_digest(digest)

Every annotation whose `provenance.parameters_digest` is `digest`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### finishes(query)

Allen `f`: later start, same end.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### get_tier(name)

Return the tier with the given name, or `None`.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### intersects(query)

Annotations whose interval shares any time with `query`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### overlaps(query)

Strict Allen `o`: `a.start < q.start < a.end < q.end`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### relate(query, relations)

Annotations whose interval has any of the named `relations` to `query`.

Generic dispatch — useful when relations are computed at runtime.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### remove(annotation_id)

Remove and return the annotation with this id, or None if absent.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### starts(query)

Allen `s`: same start, earlier end.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### tiers()

Registered tiers. Annotations may reference tiers not yet registered;
callers decide whether that’s an error.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)]

#### update(annotation)

Replace the stored annotation that has `annotation.id`, atomically.

One commit: a concurrent reader sees the old annotation or the new one,
never neither (`remove(id)` then `add(...)` leaves a gap in
between). The replacement may move to a different interval or tier.
Raises `KeyError` when no annotation has that id — use [`add()`](_autosummary/lacing.store.html.md#lacing.store.IntervalAnnotationStore.add)
for a new one.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *class* lacing.store.MappingCodec(encode, decode)

Bases: [`NamedTuple`](https://docs.python.org/3/library/typing.html#typing.NamedTuple)

How a JSON-ready `dict` is turned into what the mapping stores, and back.

#### decode *: [Callable](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[Any](https://docs.python.org/3/library/typing.html#typing.Any)], [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)]*

Alias for field number 1

#### encode *: [Callable](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[dict](https://docs.python.org/3/builtins/stdtypes.html#dict)], [Any](https://docs.python.org/3/library/typing.html#typing.Any)]*

Alias for field number 0

### *class* lacing.store.MappingStore(mapping, \*, codec=(<function <lambda>>, <function <lambda>>), tiers_key='_\_lacing_tiers_\_')

Bases: [`MemoryStore`](_autosummary/lacing.store.memory.html.md#lacing.store.memory.MemoryStore)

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

[`StoreRefusedError`](_autosummary/lacing.store.html.md#lacing.store.StoreRefusedError) for a parent cycle.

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
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove_tier(name)

Unregister an unused tier; return it, or `None` if absent.

Raises `lacing.tier.TierInUseError` while annotations or child tiers
refer to it.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### update(annotation)

Replace the stored annotation that has the same id.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *class* lacing.store.MemoryStore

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

[`StoreRefusedError`](_autosummary/lacing.store.html.md#lacing.store.StoreRefusedError) for a parent cycle.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### all()

Iterate over every annotation in the store.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### at_tier(tier_name, query)

Yield annotations of one tier that intersect the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### by_id(annotation_id)

The annotation with this id, or `None`.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### by_tier(tier_name)

Iterate over the annotations of one tier.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### contains(query)

Yield annotations that contain the query interval (Allen `contains`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### during(query)

Yield annotations lying strictly during the query interval (Allen `during`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### equals(query)

Yield annotations whose interval equals the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### extend(annotations)

Add several annotations at once.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### find_by_parameters_digest(digest)

Every annotation produced under `digest` (lacing#111).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### finishes(query)

Yield annotations that finish with the query interval but start later (Allen `finishes`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### get_tier(name)

Return the tier with the given name, or `None`.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### intersects(query)

Yield annotations whose interval intersects the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### lock(key)

Exclusive lock named `key` among the threads of this process.

* **Return type:**
  [`AbstractContextManager`](https://docs.python.org/3/library/contextlib.html#contextlib.AbstractContextManager)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

#### meets(query)

Yield annotations that end exactly where the query interval starts (Allen `meets`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### overlaps(query)

Yield annotations that overlap the start of the query interval (Allen `overlaps`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### relate(query, relations)

Yield annotations standing in the given Allen relation to the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### remove(annotation_id)

Remove the annotation with the given id; return it, or `None` if absent.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove_tier(name)

Unregister an unused tier; return it, or `None` if absent.

Raises `lacing.tier.TierInUseError` while annotations or child tiers
refer to it.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### starts(query)

Yield annotations that start with the query interval but end earlier (Allen `starts`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### tiers()

Return the registered tiers.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)]

#### update(annotation)

Replace the stored annotation that has the same id.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### update_many(annotations)

[`update()`](_autosummary/lacing.store.html.md#lacing.store.MemoryStore.update) several at once: all of them, or none.

Raises `KeyError` before writing anything if an id is not in the store. A
failed write is rolled back, which a crash of the process cannot be.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *exception* lacing.store.PgSchemaMismatchError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised on opening a database whose schema_version differs.

### *class* lacing.store.PostgresStore(connection_string, `*`, rate=24000, owner_id='default', project_id='default', autocommit=True, use_pool=True, migrate=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

PostgreSQL-backed `IntervalAnnotationStore`, scoped to one tenant.

A store instance is bound to one `(owner_id, project_id)` pair; multiple
instances over the same database (different project ids) coexist without
seeing each other’s annotations or tiers (see the module docstring on
multi-tenancy). The mapping/Allen/tier surface is unchanged — the tenant
scoping is transparent.

* **Parameters:**
  * **connection_string** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)) – A psycopg-compatible conninfo URL, or a kwargs dict
    (`host`/`port`/`user`/`password`/`dbname`).
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Project-wide rate for *this* `(owner, project)`. Set on first
    init for the pair; re-opening the same pair with a different rate
    raises [`PgSchemaMismatchError`](_autosummary/lacing.store.html.md#lacing.store.PgSchemaMismatchError). Different projects in the
    same DB may have different rates.
  * **owner_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Tenant owner. Defaults to `DEFAULT_OWNER_ID` — the
    forward seam for the access layer (reelee#174); enforcement deferred.
  * **project_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Logical project key. Defaults to `DEFAULT_PROJECT_ID`.
    `nw` passes the project’s `project_asset_id` here.
  * **autocommit** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True (default), statements run in their own transaction.
  * **use_pool** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True (default) and the connection is given as a string,
    borrow a connection from a process-wide pool keyed by the conninfo
    (amortizes per-op connect cost; see [`get_pool()`](_autosummary/lacing.store.html.md#lacing.store.get_pool)). Falls back to
    a dedicated connection when `psycopg_pool` is unavailable, when the
    connection is given as a dict, or when `use_pool=False`.
  * **migrate** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Opt in to running registered store migrations (v3 -> v4) when
    the database is older than this build; otherwise an older database
    is refused with [`PgSchemaMismatchError`](_autosummary/lacing.store.html.md#lacing.store.PgSchemaMismatchError). Migrating is
    irreversible: older builds then refuse the database.

#### add(annotation)

Add an annotation to the store.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### add_tier(tier, `*`, enforce_no_overlap=False)

Add or update a tier.

Replaces a tier of the same name. [`StoreRefusedError`](_autosummary/lacing.store.html.md#lacing.store.StoreRefusedError) for a
parent it lacks, a parent cycle, or `enforce_no_overlap` on a tier
whose annotations already overlap (nothing is written then).

* **Parameters:**
  * **tier** ([`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)) – Tier definition.
  * **enforce_no_overlap** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, install a per-tier `EXCLUDE USING
    GIST` constraint forbidding overlapping annotations within
    this tier. Required for proper TIME_SUBDIVISION enforcement.
    Cannot be toggled after the tier has annotations.
* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### all()

Iterate over every annotation in the store.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### at_tier(tier_name, query)

Yield annotations of one tier that intersect the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### by_id(annotation_id)

The annotation with this id in this `(owner, project)`, or `None`.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### by_tier(tier_name)

Iterate over the annotations of one tier.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### close()

Release the underlying resources.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### contains(query)

Yield annotations that contain the query interval (Allen `contains`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### during(query)

Yield annotations lying strictly during the query interval (Allen `during`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### equals(query)

Yield annotations whose interval equals the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### extend(annotations)

Add several annotations at once.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### find_by_parameters_digest(digest)

Every annotation of this project produced under `digest` (lacing#111).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### finishes(query)

Yield annotations that finish with the query interval but start later (Allen `finishes`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### get_meta(key)

Return the metadata value stored under `key`, or `None`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### get_tier(name)

Return the tier with the given name, or `None`.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### intersects(query)

Yield annotations whose interval intersects the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### is_no_overlap_enforced(tier_name)

Whether the database enforces no overlap within a tier.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### lock(key)

Exclusive lock named `key` for this `(owner, project)`, across hosts.

A session-level `pg_advisory_lock` keyed on a 64-bit hash of
`owner_id` + `project_id` + `key`, taken on a dedicated connection
(never the store’s own, which other threads and transactions share; borrowed
from the pool the store uses, else opened for the call) and released in
`finally`. If the holder crashes, Postgres drops the lock
when its connection dies, so nothing can go stale. Blocks until
available; not re-entrant.

Every write through the server or the worker holds one
([`lacing.store.locking.writing()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.writing)), so on a store without a pool a write
costs a connection set-up. Needs a direct connection or a *session*-mode pooler: behind a
transaction-mode pooler (pgbouncer, Supabase’s port 6543) the lock and
the unlock can reach different backends and the lock is never freed.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

#### meets(query)

Yield annotations that end exactly where the query interval starts (Allen `meets`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### overlaps(query)

Yield annotations that overlap the start of the query interval (Allen `overlaps`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### *property* owner_id *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Identifier of the owner this store is scoped to.

#### *property* project_id *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Identifier of the project this store is scoped to.

#### *property* rate *: [int](https://docs.python.org/3/builtins/functions.html#int)*

The tick rate (ticks per second) of this store.

#### relate(query, relations)

Yield annotations standing in the given Allen relation to the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### remove(annotation_id)

Remove the annotation with the given id; return it, or `None` if absent.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove_tier(name)

Unregister an unused tier; return it, or `None` if absent.

Raises `lacing.tier.TierInUseError` while annotations or child tiers
refer to it.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### *property* schema_version *: [int](https://docs.python.org/3/builtins/functions.html#int)*

The schema version recorded in the store.

#### set_meta(key, value)

Store a metadata value under `key`.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### starts(query)

Yield annotations that start with the query interval but end earlier (Allen `starts`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### tiers()

Return the registered tiers.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)]

#### update(annotation)

Replace the row with this id in ONE `UPDATE` statement (lacing#66).

A single statement is atomic in any isolation mode, so a concurrent
reader sees the old row or the new one — unlike `remove` then `add`,
which commit twice. Raises `KeyError` if the id is not in this
`(owner, project)` and `TierOverlapError` like [`add()`](_autosummary/lacing.store.html.md#lacing.store.PostgresStore.add).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### update_many(annotations)

[`update()`](_autosummary/lacing.store.html.md#lacing.store.PostgresStore.update) several in one transaction: all of them, or none.

Rows are written in the order given, so on a tier with no-overlap
enforcement a move must not overlap an annotation not yet moved.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *exception* lacing.store.RateMismatchError

Bases: [`LossyTimeConversionError`](_autosummary/lacing.time.html.md#lacing.time.LossyTimeConversionError)

Raised when an annotation’s interval cannot be represented at the project rate.

### *exception* lacing.store.SchemaMismatchError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised when opening a `.annot` file with an incompatible schema.

### *class* lacing.store.SqliteStore(path, `*`, check_same_thread=True, migrate=False)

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
    [`lacing.store.migrations`](_autosummary/lacing.store.migrations.html.md#module-lacing.store.migrations). Off by default — silently
    rewriting someone’s file on open is worse than refusing.
    Every open-time schema failure — refusal *or* failed migration
    — raises [`SchemaMismatchError`](_autosummary/lacing.store.html.md#lacing.store.SchemaMismatchError); a failed migration
    chains the ladder’s `StoreMigrationError` as its cause.

#### add(annotation)

Add an annotation to the store.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### add_tier(tier)

Register a tier, replacing one of the same name;
[`StoreRefusedError`](_autosummary/lacing.store.html.md#lacing.store.StoreRefusedError) for a parent it lacks or a parent cycle.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### all()

Iterate over every annotation in the store.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### at_tier(tier_name, query)

Yield annotations of one tier that intersect the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### by_id(annotation_id)

The annotation with this id, or `None`.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### by_tier(tier_name)

Iterate over the annotations of one tier.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### close()

Release the underlying resources.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### contains(query)

Yield annotations that contain the query interval (Allen `contains`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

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
  [`SqliteStore`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SqliteStore)

#### during(query)

Yield annotations lying strictly during the query interval (Allen `during`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### equals(query)

Yield annotations whose interval equals the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### extend(annotations)

Add several annotations at once.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### find_by_parameters_digest(digest)

Every annotation produced under `digest` (indexed; lacing#111).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### finishes(query)

Yield annotations that finish with the query interval but start later (Allen `finishes`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### get_meta(key)

Return the metadata value stored under `key`, or `None`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### get_tier(name)

Return the tier with the given name, or `None`.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### intersects(query)

Yield annotations whose interval intersects the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### overlaps(query)

Yield annotations that overlap the start of the query interval (Allen `overlaps`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### *property* path *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [PathLike](https://docs.python.org/3/library/os.html#os.PathLike)*

Filesystem path of the backing database file.

#### relate(query, relations)

Yield annotations standing in the given Allen relation to the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### remove(annotation_id)

Remove the annotation with the given id; return it, or `None` if absent.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove_tier(name)

Unregister an unused tier; return it, or `None` if absent.

Raises `lacing.tier.TierInUseError` while annotations or child tiers
refer to it.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### *property* schema_version *: [int](https://docs.python.org/3/builtins/functions.html#int)*

The schema version recorded in the store.

#### set_meta(key, value)

Store a metadata value under `key`.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### starts(query)

Yield annotations that start with the query interval but end earlier (Allen `starts`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### tiers()

Return the registered tiers.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)]

#### update(annotation)

Replace the row with this id (and its R\*Tree entry) in one transaction.

Readers take the same lock (`_fetchall()`), so on a connection
shared between threads — where a reader would otherwise see this
transaction’s uncommitted state — they get the old annotation or the
new one, never neither (lacing#66).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### update_many(annotations)

[`update()`](_autosummary/lacing.store.html.md#lacing.store.SqliteStore.update) several in one transaction: all of them, or none.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *exception* lacing.store.StoreMigrationError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised when a store migration step is missing or fails.

### *exception* lacing.store.StoreRefusedError

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

A write the store’s integrity rules refuse (lacing#240): an annotation on
a tier it lacks, a tier whose parent it lacks, an id it already holds.

Every backend raises this one type for it, whatever its own error is
(`sqlite3.IntegrityError`, psycopg’s `IntegrityError`), so a caller (the
server maps it to 422) never imports a backend’s driver to tell a refused
request from a failure.

### *exception* lacing.store.TierOverlapError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised when an insert would violate a per-tier no-overlap constraint.

### lacing.store.close_all_pools()

Close every registered connection pool (test teardown / shutdown).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.store.get_pool(connection_string, \*\*pool_kwargs)

Return a process-wide `psycopg_pool.ConnectionPool` for a conninfo.

One pool per distinct `connection_string` (the keying happens here, not at
the call-site), created lazily on first request. Raises [`ImportError`](https://docs.python.org/3/builtins/exceptions.html#ImportError)
if `psycopg_pool` is not installed — callers that want a graceful fallback
catch it (see [`PostgresStore`](_autosummary/lacing.store.html.md#lacing.store.PostgresStore)).

* **Parameters:**
  * **connection_string** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – psycopg conninfo URL (the registry key).
  * **\*\*pool_kwargs** – forwarded to `ConnectionPool` on
    first creation (e.g. `min_size`, `max_size`); ignored on reuse.
* **Returns:**
  The shared pool for this conninfo.

### lacing.store.migrate_annot_file(path, `*`, to_version=None)

Migrate a `.annot` file in place, returning `(from, to)` versions.

`to_version` defaults to the current build’s
[`lacing.store.sqlite.SCHEMA_VERSION`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SCHEMA_VERSION). Already-current files are a
no-op (`from == to`). Each step runs in its own `BEGIN IMMEDIATE`
transaction with the version re-checked under the lock, so concurrent
migrators converge and an interrupted chain resumes from the last
version that completed (idempotent).

Raises [`StoreMigrationError`](_autosummary/lacing.store.html.md#lacing.store.StoreMigrationError) when the file does not exist, is
not a `.annot` file, a step is missing, fails, or breaks one of the
runner’s in-transaction guarantees.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`int`](https://docs.python.org/3/builtins/functions.html#int)]

### lacing.store.reachable_versions(store_kind, from_version)

Versions reachable from `from_version` by chaining registered steps.

Ascending, excluding `from_version` itself. Empty when no step leaves
`from_version` — which is what a refusal message should say out loud
instead of the bare “run a migration” it used to say.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### lacing.store.rebuild_annotations_rtree(conn)

Rebuild the interval index from the `annotations` table, in place.

For use *inside* a migration step after a table rebuild. Reproduces the
store’s ULP-widening contract (bounds widened by one float ULP so
float→exact-bound comparisons never drop hits — see
[`lacing.store.sqlite`](_autosummary/lacing.store.sqlite.html.md#module-lacing.store.sqlite)). Returns the number of rows indexed.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### lacing.store.register_store_migration(`*`, store_kind, from_version, to_version)

Register a forward store migration from `from_version` to `to_version`.

The decorated function takes the backend’s open connection and must
perform every change of the step — DDL, row rewrites, and the
`meta.schema_version` write. Steps must be one version at a time
(`to_version == from_version + 1`); the runner chains them.

Step authors: read the module docstring’s rules — no `executescript`
/ `COMMIT` / `ROLLBACK` inside a step, preserve rowids on table
rebuilds, and rebuild the interval index with
[`rebuild_annotations_rtree()`](_autosummary/lacing.store.html.md#lacing.store.rebuild_annotations_rtree) if the `annotations` table was
rebuilt.

Re-registering the same `(store_kind, from_version)` pair replaces the
previous entry.

### Modules

| [`base`](_autosummary/lacing.store.base.html.md#module-lacing.store.base)             | `IntervalAnnotationStore` — the headline Pythonic API.                           |
|--------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| [`locking`](_autosummary/lacing.store.locking.html.md#module-lacing.store.locking)       | Named exclusive locks for stores: the mechanisms behind `store.lock(key)`.       |
| [`mapping`](_autosummary/lacing.store.mapping.html.md#module-lacing.store.mapping)       | `MappingStore` — an `IntervalAnnotationStore` persisted to any `MutableMapping`. |
| [`memory`](_autosummary/lacing.store.memory.html.md#module-lacing.store.memory)         | In-memory annotation store backed by an interval tree.                           |
| [`migrations`](_autosummary/lacing.store.migrations.html.md#module-lacing.store.migrations) | Store-level schema migrations — the on-disk counterpart of the body ladder.      |
| [`postgres`](_autosummary/lacing.store.postgres.html.md#module-lacing.store.postgres)     | PostgreSQL-backed annotation store using `int8range` + GiST.                     |
| [`sqlite`](_autosummary/lacing.store.sqlite.html.md#module-lacing.store.sqlite)         | SQLite-backed annotation store and the `.annot` portable file format.            |


# _autosummary/lacing.store.base.html.md

# lacing.store.base

`IntervalAnnotationStore` — the headline Pythonic API.

A `MutableMapping[TimeInterval, list[Annotation]]` facade with methods
named after Allen’s relations. See ANN-DOC §C (“a natural design target”)
and BACK-DOC §4.1.

The facade hides the index. Phase 0 ships `MemoryStore` over
`intervaltree`. Phase 1 adds SQLite + R\*Tree (`.annot`) and PostgreSQL

+ `tstzrange` GiST. The mapping interface is the same in all three.

### Module Attributes

| [`STORE_WRITTEN_META_KEYS`](_autosummary/lacing.store.base.html.md#lacing.store.base.STORE_WRITTEN_META_KEYS)   | The metadata keys a store writes itself (its format, its creation, its tick rate).   |
|----------------------------------------------------------------------------|--------------------------------------------------------------------------------------|

### Functions

| [`related`](_autosummary/lacing.store.base.html.md#lacing.store.base.related)(store, query[, relation])      | The annotations of `store` whose interval has the *named* `relation` to `query`: how a surface that gets the name from its client asks a store.                                                                                                        |
|-----------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`require_acyclic_parent`](_autosummary/lacing.store.base.html.md#lacing.store.base.require_acyclic_parent)(tier, get_tier) | Raise [`StoreRefusedError`](_autosummary/lacing.store.base.html.md#lacing.store.base.StoreRefusedError) if registering `tier` would close a parent cycle (lacing#244): walking up from its parent, through the tiers `get_tier` (name -> `Tier` or `None`) knows, must never meet it. |

### Classes

| [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)(\*args, \*\*kwargs)   | Protocol for any interval-keyed annotation store.   |
|------------------------------------------------------------------------------------------------|-----------------------------------------------------|

### Exceptions

| [`StoreRefusedError`](_autosummary/lacing.store.base.html.md#lacing.store.base.StoreRefusedError)   | A write the store's integrity rules refuse (lacing#240): an annotation on a tier it lacks, a tier whose parent it lacks, an id it already holds.   |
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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### at_tier(tier_name, query)

Annotations on `tier_name` that intersect `query`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### by_tier(tier_name)

All annotations on `tier_name`, regardless of interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### contains(query)

Annotations whose interval strictly contains `query` (Allen `di`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### during(query)

Annotations whose interval is strictly inside `query` (Allen `d`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### equals(query)

Allen `=`: identical interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### extend(annotations)

Add many; equivalent to repeated `.add` but adapters can optimize.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### find_by_parameters_digest(digest)

Every annotation whose `provenance.parameters_digest` is `digest`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### finishes(query)

Allen `f`: later start, same end.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### get_tier(name)

Return the tier with the given name, or `None`.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### intersects(query)

Annotations whose interval shares any time with `query`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### overlaps(query)

Strict Allen `o`: `a.start < q.start < a.end < q.end`.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### relate(query, relations)

Annotations whose interval has any of the named `relations` to `query`.

Generic dispatch — useful when relations are computed at runtime.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### remove(annotation_id)

Remove and return the annotation with this id, or None if absent.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### starts(query)

Allen `s`: same start, earlier end.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### tiers()

Registered tiers. Annotations may reference tiers not yet registered;
callers decide whether that’s an error.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)]

#### update(annotation)

Replace the stored annotation that has `annotation.id`, atomically.

One commit: a concurrent reader sees the old annotation or the new one,
never neither (`remove(id)` then `add(...)` leaves a gap in
between). The replacement may move to a different interval or tier.
Raises `KeyError` when no annotation has that id — use [`add()`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore.add)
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

`relation` is one of [`lacing.allen.RELATION_NAMES`](_autosummary/lacing.allen.html.md#lacing.allen.RELATION_NAMES), spelled exactly so;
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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

### lacing.store.base.require_acyclic_parent(tier, get_tier)

Raise [`StoreRefusedError`](_autosummary/lacing.store.base.html.md#lacing.store.base.StoreRefusedError) if registering `tier` would close a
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


# _autosummary/lacing.store.locking.html.md

# lacing.store.locking

Named exclusive locks for stores: the mechanisms behind `store.lock(key)`.

`IntervalAnnotationStore.lock(key)` is an exclusive context manager scoped to
one store (for `PostgresStore`: one `(owner, project)`). Each backend picks
the narrowest mechanism that excludes every holder that can reach the same
data: a process-local lock for `MemoryStore`, a file lock beside the database
for `SqliteStore` (excludes other processes on the host too), a Postgres
advisory lock for `PostgresStore` (excludes other hosts).

Locks are *not* re-entrant: taking a lock you already hold blocks forever.

[`KeyedTurn`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.KeyedTurn) is the same exclusion as a *turn* a caller takes and gives
back: a per-key turn across threads and processes, with a blocking acquire for
worker threads, a non-blocking one, and an `async` acquire an event loop polls
without holding a thread (lacing#194).

### Module Attributes

| [`KEY_DIGEST_BYTES`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.KEY_DIGEST_BYTES)   | Bytes of the blake2b digest used to name a key (file name / advisory id).                                                 |
|---------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------|
| [`DFLT_TURN_POLL_S`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.DFLT_TURN_POLL_S)   | Seconds between tries of another process's hold on a turn.                                                                |
| [`WRITE_LOCK_KEY`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.WRITE_LOCK_KEY)     | Name of the store lock every writer of a store's data holds ([`writing()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.writing)). |
| [`write_lock`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.write_lock)         | The in-process lock of stores that cannot be told apart (an in-memory store, any other object): one for all of them.      |

### Functions

| [`advisory_lock_id`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.advisory_lock_id)(\*parts)                 | A signed 64-bit integer for `parts`: the argument of `pg_advisory_lock`.                                                                                                                                                                           |
|--------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`file_lock`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.file_lock)(path)                           | Exclusive lock on `path` (created if missing), held for the `with` block.                                                                                                                                                                          |
| [`key_digest`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.key_digest)(\*parts)                       | Stable digest of `parts` (length-prefixed, so `("a", "bc") != ("ab", "c")`).                                                                                                                                                                       |
| [`keyed_turn`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.keyed_turn)(directory, key, \*[, name_of]) | The one [`KeyedTurn`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.KeyedTurn) per `(directory, key)` in this process: every caller that takes a key's turn must share one, or their thread locks would not order them.                                        |
| [`sidecar_lock_path`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.sidecar_lock_path)(db_path, key)           | Lock file for `key` beside the database at `db_path`: beside the real file, so two paths to one database (a symlink, `..`) share the lock (lacing#235).                                                                                            |
| [`store_identity`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.store_identity)(store)                     | What two store objects over the same data share, when it can be told: the real path of the file of a file-backed store, or the connection and `(owner, project)` of a Postgres one; `None` for a store that is only itself (in memory, any other). |
| [`turn_file_name`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.turn_file_name)(key)                       | The lock file a [`KeyedTurn`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.KeyedTurn) of `key` holds: its digest, so a key may hold any character (an email, a path) and never names a file itself.                                                           |
| [`write_lock_for`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.write_lock_for)(store)                     | The in-process write lock of `store`'s data: one per [`store_identity()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.store_identity), so a slow writer of one project does not stall the writers of another (lacing#235).                                        |
| [`writing`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.writing)(store)                            | Hold `store`'s write lock across a read, check, write and op-log append.                                                                                                                                                                           |

### Classes

| [`KeyedTurn`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.KeyedTurn)(directory, key, \*[, name_of, poll_s])   | One key's turn, ordered across this process's threads and every process that shares `directory`.   |
|-----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------|
| [`NamedLocks`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.NamedLocks)()                                       | Process-local named exclusive locks (a registry of `threading.Lock`).                              |

### lacing.store.locking.DFLT_TURN_POLL_S *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 0.05*

Seconds between tries of another process’s hold on a turn.

### lacing.store.locking.KEY_DIGEST_BYTES *= 8*

Bytes of the blake2b digest used to name a key (file name / advisory id).

### *class* lacing.store.locking.KeyedTurn(directory, key, \*, name_of=<function turn_file_name>, poll_s=0.05)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One key’s turn, ordered across this process’s threads and every process
that shares `directory`.

A thread lock orders this process’s callers; an exclusive `flock` on
`directory/<name_of(key)>` orders them against other processes. The kernel
releases an `flock` when its holder dies, so a crashed process never leaves a
turn held. Without `fcntl` (not POSIX) the turn is the thread lock alone.

**It fails closed**: when the lock file cannot be made (an unwritable
directory), taking the turn raises `OSError` rather than running unordered.

Three ways to take it: [`acquire()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.KeyedTurn.acquire) (blocking, with a `timeout`),
[`try_acquire()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.KeyedTurn.try_acquire) (never blocks) and [`acquire_async()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.KeyedTurn.acquire_async) (polls
[`try_acquire()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.KeyedTurn.try_acquire) from an event loop, so a cancelled waiter holds nothing).
Not re-entrant; [`release()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.KeyedTurn.release) gives it back. As a context manager it is the
blocking acquire.

```pycon
>>> import tempfile
>>> turn = KeyedTurn(tempfile.mkdtemp(), "alice@example.com")
>>> turn.try_acquire(), turn.try_acquire()
(True, False)
>>> turn.release(); turn.try_acquire()
True
>>> turn.release()
```

#### acquire(timeout=-1)

Take the turn within `timeout` seconds (negative, infinite or `None`:
as long as it takes); `False` when it is still held.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### *async* acquire_async(`*`, poll_s=None, deadline_s=None)

Take the turn from an event loop: [`try_acquire()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.KeyedTurn.try_acquire) every `poll_s`
(default the turn’s), for at most `deadline_s` seconds (`None`: until
taken). Nothing is held across an `await`, so a cancelled waiter holds
nothing.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### *property* path *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The lock file this turn holds.

#### release()

Give the turn back, to this process’s next caller and to other processes.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### try_acquire()

Take the turn now, or `False` when it is held; never blocks.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### *class* lacing.store.locking.NamedLocks

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Process-local named exclusive locks (a registry of `threading.Lock`).

### lacing.store.locking.WRITE_LOCK_KEY *= 'lacing-writes'*

Name of the store lock every writer of a store’s data holds ([`writing()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.writing)).

### lacing.store.locking.advisory_lock_id(\*parts)

A signed 64-bit integer for `parts`: the argument of `pg_advisory_lock`.

```pycon
>>> advisory_lock_id("o", "p", "k") == advisory_lock_id("o", "p", "k")
True
>>> advisory_lock_id("o", "p", "k") != advisory_lock_id("o", "p", "other")
True
>>> -2**63 <= advisory_lock_id("o", "p", "k") < 2**63
True
```

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### lacing.store.locking.file_lock(path)

Exclusive lock on `path` (created if missing), held for the `with` block.

A fresh file descriptor per call, so threads of one process exclude each
other as well as other processes. The kernel drops the lock if the holder
dies. The lock file is left in place (removing it would race a waiter).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

### lacing.store.locking.key_digest(\*parts)

Stable digest of `parts` (length-prefixed, so `("a", "bc") != ("ab", "c")`).

* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes)

### lacing.store.locking.keyed_turn(directory, key, \*, name_of=<function turn_file_name>)

The one [`KeyedTurn`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.KeyedTurn) per `(directory, key)` in this process: every
caller that takes a key’s turn must share one, or their thread locks would not
order them. Kept for the process’s life, so the map is bounded by the number
of distinct keys.

* **Return type:**
  [`KeyedTurn`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.KeyedTurn)

### lacing.store.locking.sidecar_lock_path(db_path, key)

Lock file for `key` beside the database at `db_path`: beside the real file, so
two paths to one database (a symlink, `..`) share the lock (lacing#235).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.store.locking.store_identity(store)

What two store objects over the same data share, when it can be told: the real path
of the file of a file-backed store, or the connection and `(owner, project)` of a
Postgres one; `None` for a store that is only itself (in memory, any other).

* **Return type:**
  [`Hashable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Hashable) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.store.locking.turn_file_name(key)

The lock file a [`KeyedTurn`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.KeyedTurn) of `key` holds: its digest, so a key may
hold any character (an email, a path) and never names a file itself.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.store.locking.write_lock *= <unlocked \_thread.RLock object owner=0 count=0>*

The in-process lock of stores that cannot be told apart (an in-memory store, any other
object): one for all of them. Stores with an identity have their own ([`write_lock_for()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.write_lock_for)).

### lacing.store.locking.write_lock_for(store)

The in-process write lock of `store`’s data: one per [`store_identity()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.store_identity), so a
slow writer of one project does not stall the writers of another (lacing#235). A store
with no identity shares [`write_lock`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.write_lock). Kept for the process’s life: the map is
bounded by the number of distinct files and projects.

* **Return type:**
  [`RLock`](https://docs.python.org/3/library/threading.html#threading.RLock)

### lacing.store.locking.writing(store)

Hold `store`’s write lock across a read, check, write and op-log append.

Every writer of a store’s data holds it: the server’s mutating routes, its
MCP tools, the worker’s processors (lacing#226), so an `If-Match` check
cannot be overtaken and the op-log keeps the order of the writes. Two locks,
taken in this order: the in-process one of the store’s data ([`write_lock_for()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.write_lock_for):
per file or per project, so other projects of the process are not held up) for the
threads of this process, then `store.lock(WRITE_LOCK_KEY)` for other processes on the
same data (its reach is the backend’s: other processes on the host for a
`SqliteStore` file, every client of the database for `PostgresStore`). Re-entrant
within a thread, and across store objects over the same data (two `SqliteStore` on one
file nested in one thread take the file lock once), though `store.lock` is not.
A store without `lock` gets the in-process half alone. Do not nest `writing` of two
different stores in opposite orders from two threads: each would wait on the other.

Hold it in a coroutine only around code with no `await`: the thread’s lock
would let another coroutine of the same loop in. The wait itself blocks the
thread, so on an event loop’s thread it stalls the loop while another thread
or process holds the lock.

```pycon
>>> from lacing.store import MemoryStore
>>> store = MemoryStore()
>>> with writing(store):
...     with writing(store):  # nested: no deadlock
...         pass
```

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]


# _autosummary/lacing.store.mapping.html.md

# lacing.store.mapping

`MappingStore` — an `IntervalAnnotationStore` persisted to any `MutableMapping`.

Where [`SqliteStore`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SqliteStore) owns a file, `MappingStore`
owns nothing: the caller injects the persistence as a `MutableMapping` (a
plain `dict`, a `dol` `JsonFiles` / `Files` store, an application’s
“mall” entry, an S3-backed mapping, …). An app that already keeps its data
in mappings can hand one to lacing as its annotation graph, so there is no
second persistence path beside the one it already has.

## Layout inside the mapping

* **One key per annotation**: `str(annotation.id)` (a UUID string) ->
  `annotation.model_dump(mode="json")`, the same JSON shape every other
  lacing surface (server, MCP, op-log) uses for an `Annotation`.
* **Tiers under one reserved key** (`tiers_key`, default
  `"__lacing_tiers__"`): `{"tiers": [<Tier.to_wire()>, ...]}`. The key
  can never collide with an annotation key because a UUID string is exactly
  36 characters of hex and hyphens.

The mapping holds **JSON-ready dicts** by default. That is what a plain
`dict` and `dol`’s `JsonFiles` both want (`JsonFiles` does the
`json.dumps` itself). For a mapping that stores `bytes` or `str` (a raw
`Files` store, a blob bucket), pass `codec=JSON_BYTES_CODEC` or
`JSON_STR_CODEC`, or your own [`MappingCodec`](_autosummary/lacing.store.mapping.html.md#lacing.store.mapping.MappingCodec).

The interval index is [`MemoryStore`](_autosummary/lacing.store.memory.html.md#lacing.store.memory.MemoryStore)’s: the whole
mapping is loaded into it on construction and every mutation is written
through to the mapping *first* and applied to the index only if that write
succeeded. All Allen-relation queries are the in-memory ones; there is no
re-implementation here.

## Lifecycle

`close()` is a harmless no-op that leaves the store usable (write-through
means there is nothing to flush, and the mapping is not ours to close).

## Concurrency

**Single writer.** `store.lock(key)` excludes the threads of this process
over the same mapping *object*: every `MappingStore` built over it shares its
named locks (two wrappers over one folder or table are different objects and do
not; nor does it reach other processes). Unlike `SqliteStore` there is no cross-process
lock: the index is a snapshot taken at construction, so a second
`MappingStore` over the same mapping (in this or another process) does not
see the first one’s later writes, and two writers can overwrite each other’s
tier registry. Serialise writers yourself, or open one store per process
lifetime. Keys foreign to the layout (anything that is neither a UUID string
nor `tiers_key`) make construction raise rather than be silently skipped, so
point the store at a mapping (or a sub-mapping) dedicated to it.

### Module Attributes

| [`DICT_CODEC`](_autosummary/lacing.store.mapping.html.md#lacing.store.mapping.DICT_CODEC)       | Store the JSON-ready dict itself (`dict`, dol `JsonFiles`).        |
|-------------------------------------------------------------------|--------------------------------------------------------------------|
| [`JSON_BYTES_CODEC`](_autosummary/lacing.store.mapping.html.md#lacing.store.mapping.JSON_BYTES_CODEC) | Store UTF-8 JSON `bytes` (a raw dol `Files` store, a blob bucket). |
| [`JSON_STR_CODEC`](_autosummary/lacing.store.mapping.html.md#lacing.store.mapping.JSON_STR_CODEC)   | Store JSON `str`.                                                  |

### Classes

| [`MappingCodec`](_autosummary/lacing.store.mapping.html.md#lacing.store.mapping.MappingCodec)(encode, decode)                  | How a JSON-ready `dict` is turned into what the mapping stores, and back.   |
|------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| [`MappingStore`](_autosummary/lacing.store.mapping.html.md#lacing.store.mapping.MappingStore)(mapping, \*[, codec, tiers_key]) | An `IntervalAnnotationStore` persisted to an injected `MutableMapping`.     |

### lacing.store.mapping.DICT_CODEC *= (<function <lambda>>, <function <lambda>>)*

Store the JSON-ready dict itself (`dict`, dol `JsonFiles`). The default.

### lacing.store.mapping.JSON_BYTES_CODEC *= (<function <lambda>>, <function <lambda>>)*

Store UTF-8 JSON `bytes` (a raw dol `Files` store, a blob bucket).

### lacing.store.mapping.JSON_STR_CODEC *= (<function dumps>, <function <lambda>>)*

Store JSON `str`.

### *class* lacing.store.mapping.MappingCodec(encode, decode)

Bases: [`NamedTuple`](https://docs.python.org/3/library/typing.html#typing.NamedTuple)

How a JSON-ready `dict` is turned into what the mapping stores, and back.

#### decode *: [Callable](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[Any](https://docs.python.org/3/library/typing.html#typing.Any)], [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)]*

Alias for field number 1

#### encode *: [Callable](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[dict](https://docs.python.org/3/builtins/stdtypes.html#dict)], [Any](https://docs.python.org/3/library/typing.html#typing.Any)]*

Alias for field number 0

### *class* lacing.store.mapping.MappingStore(mapping, \*, codec=(<function <lambda>>, <function <lambda>>), tiers_key='_\_lacing_tiers_\_')

Bases: [`MemoryStore`](_autosummary/lacing.store.memory.html.md#lacing.store.memory.MemoryStore)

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
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove_tier(name)

Unregister an unused tier; return it, or `None` if absent.

Raises `lacing.tier.TierInUseError` while annotations or child tiers
refer to it.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### update(annotation)

Replace the stored annotation that has the same id.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/lacing.store.memory.html.md

# lacing.store.memory

In-memory annotation store backed by an interval tree.

Uses `intervaltree` (Apache-2.0). Annotations whose reference is not a
`MediaRef` (i.e., they have no time interval) are kept in a separate
list — they can still be enumerated via `all()` / `by_tier` but
won’t appear in interval queries.

### Classes

| [`MemoryStore`](_autosummary/lacing.store.memory.html.md#lacing.store.memory.MemoryStore)()   | `IntervalAnnotationStore` implementation over `intervaltree`.   |
|------------------------------------------------------------------|-----------------------------------------------------------------|

### *class* lacing.store.memory.MemoryStore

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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### at_tier(tier_name, query)

Yield annotations of one tier that intersect the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### by_id(annotation_id)

The annotation with this id, or `None`.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### by_tier(tier_name)

Iterate over the annotations of one tier.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### contains(query)

Yield annotations that contain the query interval (Allen `contains`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### during(query)

Yield annotations lying strictly during the query interval (Allen `during`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### equals(query)

Yield annotations whose interval equals the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### extend(annotations)

Add several annotations at once.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### find_by_parameters_digest(digest)

Every annotation produced under `digest` (lacing#111).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### finishes(query)

Yield annotations that finish with the query interval but start later (Allen `finishes`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### get_tier(name)

Return the tier with the given name, or `None`.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### intersects(query)

Yield annotations whose interval intersects the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### lock(key)

Exclusive lock named `key` among the threads of this process.

* **Return type:**
  [`AbstractContextManager`](https://docs.python.org/3/library/contextlib.html#contextlib.AbstractContextManager)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

#### meets(query)

Yield annotations that end exactly where the query interval starts (Allen `meets`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### overlaps(query)

Yield annotations that overlap the start of the query interval (Allen `overlaps`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### relate(query, relations)

Yield annotations standing in the given Allen relation to the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### remove(annotation_id)

Remove the annotation with the given id; return it, or `None` if absent.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove_tier(name)

Unregister an unused tier; return it, or `None` if absent.

Raises `lacing.tier.TierInUseError` while annotations or child tiers
refer to it.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### starts(query)

Yield annotations that start with the query interval but end earlier (Allen `starts`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### tiers()

Return the registered tiers.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)]

#### update(annotation)

Replace the stored annotation that has the same id.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### update_many(annotations)

[`update()`](_autosummary/lacing.store.memory.html.md#lacing.store.memory.MemoryStore.update) several at once: all of them, or none.

Raises `KeyError` before writing anything if an id is not in the store. A
failed write is rolled back, which a crash of the process cannot be.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/lacing.store.migrations.html.md

# lacing.store.migrations

Store-level schema migrations — the on-disk counterpart of the body ladder.

[`lacing.schema`](_autosummary/lacing.schema.html.md#module-lacing.schema) migrates annotation *bodies* (`dict -> dict`, keyed
`(schema_name, from_version)`). This module is the same mental model one
level down: it migrates the *store* — table layout, column rewrites, the
`meta.schema_version` stamp — keyed `(store_kind, from_version)`.

The split matters because the two ladders move different things:

- a body migration rewrites one annotation’s payload and can run anywhere;
- a store migration receives an **open connection** and performs DDL, row
  rewrites, and the version stamp for a whole database, atomically.

Contract (mirrors [`lacing.schema.register_migration()`](_autosummary/lacing.schema.html.md#lacing.schema.register_migration)):

- steps are single-step only (`to_version == from_version + 1`); chains
  compose by repeated lookup;
- re-registering a `(store_kind, from_version)` pair replaces the previous
  entry — convenient in tests, intentional for hot-reload;
- an upgrade function receives the open connection and must leave the store
  readable at `to_version`, \*\*including writing the new version into the
  `meta` table\*\*.

What the runner guarantees around each step (all verified *inside* the
step’s transaction, so any breach rolls the whole step back):

- the version is re-read **under the write lock** before the step runs — a
  concurrent migrator that already applied the step is detected and the
  step skipped, never double-applied (multi-process servers open the same
  `.annot` file);
- the step stamped the version it claims to reach;
- `PRAGMA foreign_key_check` is clean, and the `annotations_rtree`
  index agrees with the `annotations` table (see
  [`rebuild_annotations_rtree()`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.rebuild_annotations_rtree)).

Rules for step authors (sqlite):

- \*\*Never call `conn.executescript`, `COMMIT` or `ROLLBACK``** inside a
  step — ``executescript` implicitly commits the wrapper’s transaction,
  destroying atomicity. The runner detects a step that ended its
  transaction and fails loudly.
- Foreign-key enforcement is pinned **OFF** during migration (sqlite cannot
  rebuild tables under FK enforcement); `PRAGMA foreign_key_check` before
  commit is the compensating guarantee.
- A table rebuild (`CREATE new` → copy → `DROP old` → `RENAME`) must
  **preserve rowids** — `INSERT INTO new (rowid, ...) SELECT rowid, ...
  FROM old` — because `annotations_rtree` keys on them; rebuild the
  index with [`rebuild_annotations_rtree()`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.rebuild_annotations_rtree) afterwards.

Backends own their runners (transaction idiom differs per driver):
[`migrate_annot_file()`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.migrate_annot_file) here for SQLite `.annot` files;
[`migrate_postgres_connection()`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.migrate_postgres_connection) for Postgres. Migration is
**opt-in** — `SqliteStore(path, migrate=True)` or `lacing migrate <path>`
— because silently rewriting a file on open is worse than refusing
(lacing#15).

### Module Attributes

| [`SQLITE_KIND`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.SQLITE_KIND)                      | `store_kind` of the SQLite / `.annot` backend.                  |
|-----------------------------------------------------------------------------------|-----------------------------------------------------------------|
| [`POSTGRES_KIND`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.POSTGRES_KIND)                    | `store_kind` of the Postgres backend.                           |
| [`SQLITE_MIGRATION_BUSY_TIMEOUT_MS`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.SQLITE_MIGRATION_BUSY_TIMEOUT_MS) | How long a migrating connection waits on another writer's lock. |

### Functions

| [`migrate_annot_file`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.migrate_annot_file)(path, \*[, to_version])        | Migrate a `.annot` file in place, returning `(from, to)` versions.                  |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------|
| [`migrate_postgres_connection`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.migrate_postgres_connection)(conn, \*, to_version) | Run the Postgres ladder on an open psycopg connection; returns the version reached. |
| [`migrate_sqlite_connection`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.migrate_sqlite_connection)(conn, \*, to_version)   | Run the SQLite ladder on an already-open connection.                                |
| [`reachable_versions`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.reachable_versions)(store_kind, from_version)      | Versions reachable from `from_version` by chaining registered steps.                |
| [`rebuild_annotations_rtree`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.rebuild_annotations_rtree)(conn)                   | Rebuild the interval index from the `annotations` table, in place.                  |
| [`register_store_migration`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.register_store_migration)(\*, store_kind, ...)     | Register a forward store migration from `from_version` to `to_version`.             |

### Exceptions

| [`StoreMigrationError`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.StoreMigrationError)   | Raised when a store migration step is missing or fails.   |
|------------------------------------------------------------------------|-----------------------------------------------------------|

### lacing.store.migrations.POSTGRES_KIND *= 'postgres'*

`store_kind` of the Postgres backend.

### lacing.store.migrations.SQLITE_KIND *= 'sqlite'*

`store_kind` of the SQLite / `.annot` backend.

### lacing.store.migrations.SQLITE_MIGRATION_BUSY_TIMEOUT_MS *= 30000*

How long a migrating connection waits on another writer’s lock.

Generous on purpose: when several workers race to open the same `.annot`
with `migrate=True`, the losers should wait for the winner and then skip
the already-applied steps, not fail at sqlite’s 5s default.

### *exception* lacing.store.migrations.StoreMigrationError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised when a store migration step is missing or fails.

### lacing.store.migrations.migrate_annot_file(path, `*`, to_version=None)

Migrate a `.annot` file in place, returning `(from, to)` versions.

`to_version` defaults to the current build’s
[`lacing.store.sqlite.SCHEMA_VERSION`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SCHEMA_VERSION). Already-current files are a
no-op (`from == to`). Each step runs in its own `BEGIN IMMEDIATE`
transaction with the version re-checked under the lock, so concurrent
migrators converge and an interrupted chain resumes from the last
version that completed (idempotent).

Raises [`StoreMigrationError`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.StoreMigrationError) when the file does not exist, is
not a `.annot` file, a step is missing, fails, or breaks one of the
runner’s in-transaction guarantees.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`int`](https://docs.python.org/3/builtins/functions.html#int)]

### lacing.store.migrations.migrate_postgres_connection(conn, `*`, to_version)

Run the Postgres ladder on an open psycopg connection; returns the version
reached. Each step is one transaction, serialised on the `meta` row.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### lacing.store.migrations.migrate_sqlite_connection(conn, `*`, to_version)

Run the SQLite ladder on an already-open connection.

The hook [`SqliteStore`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SqliteStore) uses for its
`migrate=True` opt-in; external callers with a file path want
[`migrate_annot_file()`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.migrate_annot_file).

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### lacing.store.migrations.reachable_versions(store_kind, from_version)

Versions reachable from `from_version` by chaining registered steps.

Ascending, excluding `from_version` itself. Empty when no step leaves
`from_version` — which is what a refusal message should say out loud
instead of the bare “run a migration” it used to say.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### lacing.store.migrations.rebuild_annotations_rtree(conn)

Rebuild the interval index from the `annotations` table, in place.

For use *inside* a migration step after a table rebuild. Reproduces the
store’s ULP-widening contract (bounds widened by one float ULP so
float→exact-bound comparisons never drop hits — see
[`lacing.store.sqlite`](_autosummary/lacing.store.sqlite.html.md#module-lacing.store.sqlite)). Returns the number of rows indexed.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### lacing.store.migrations.register_store_migration(`*`, store_kind, from_version, to_version)

Register a forward store migration from `from_version` to `to_version`.

The decorated function takes the backend’s open connection and must
perform every change of the step — DDL, row rewrites, and the
`meta.schema_version` write. Steps must be one version at a time
(`to_version == from_version + 1`); the runner chains them.

Step authors: read the module docstring’s rules — no `executescript`
/ `COMMIT` / `ROLLBACK` inside a step, preserve rowids on table
rebuilds, and rebuild the interval index with
[`rebuild_annotations_rtree()`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.rebuild_annotations_rtree) if the `annotations` table was
rebuilt.

Re-registering the same `(store_kind, from_version)` pair replaces the
previous entry.


# _autosummary/lacing.store.postgres.html.md

# lacing.store.postgres

PostgreSQL-backed annotation store using `int8range` + GiST.

Maps lacing’s interval model to Postgres native range types (BACK-DOC §4.2):

| Allen relation   | Postgres operator (int8range / tstzrange)                   |
|------------------|-------------------------------------------------------------|
| overlaps (any)   | `a && b`      — any kind of intersection                    |
| during           | `a <@ b`      — a contained in b (strict variant: see code) |
| contains         | `a @> b`      — a contains b (strict variant: see code)     |
| meets / met_by   | `a -|- b`     — adjacent (touching but not overlapping)     |
| equals           | `a = b`                                                     |
| before           | `a << b`                                                    |
| after            | `a >> b`                                                    |
| strict overlap   | `a && b AND lower(a) < lower(b) AND upper(a) < upper(b)`    |

We store intervals as `int8range(start_value, end_value, '[)')` — half-open,
matching lacing’s `TimeInterval` semantics — at a \*\*per-(owner, project)
rate\*\* recorded in the `projects` table. All inserts must be at that rate;
re-quantizing happens on insert if necessary.

GiST index on the range column gives sub-millisecond overlap queries at
million-row scale. Optional `EXCLUDE USING GIST` constraints are added
**per tier** for stereotypes like `TIME_SUBDIVISION` that forbid overlap.

## Multi-tenancy (Phase 4, reelee#177)

Multiple logical stores (one per nw/reelee project) coexist in a single
Postgres database via **tenant columns on shared tables** (the decision in
`reelee/docs/storage_migration_plan.md` §”Postgres tenancy”): every
`annotations` and `tiers` row carries an `owner_id` and a `project_id`,
and every query is scoped by `(owner_id, project_id)`. A `PostgresStore`
instance is bound to one `(owner_id, project_id)` at construction and behaves
exactly like a single-tenant store; two stores with different project ids over
the same database never see each other’s rows.

`owner_id` is a forward seam for the multi-tenant access layer (reelee#174):
the column is carried and scoped now, but its *enforcement* (the policy
decision point) is deferred — today every store defaults `owner_id="default"`.

The per-tier `EXCLUDE USING GIST` no-overlap constraint is likewise scoped by
`(owner_id, project_id, tier)` so one project’s non-overlap rule cannot block
another project’s annotations.

## Connection pooling (Phase 4)

`nw`’s `ProjectGraph` opens and closes the store per
operation. That is fine for a SQLite file but pathological for a network DB, so
this module keeps a process-wide `psycopg_pool.ConnectionPool` per
connection string (see [`get_pool()`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.get_pool)); a `PostgresStore` borrows a
connection from the pool for its lifetime and returns it on `close()` instead
of opening a fresh TCP/auth round-trip each time. When `psycopg_pool` is not
installed (or a caller passes `use_pool=False`) we fall back to a dedicated
long-lived connection.

Schema versioning lives in `meta`; mismatched versions raise on open.

Status: Phase 4. Tested via `pytest-postgresql` sandbox (no live server
needed for development).

### Module Attributes

| [`SCHEMA_VERSION`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.SCHEMA_VERSION)     | Current schema version stored in the `meta` table.                                                                                                 |
|---------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------|
| [`DEFAULT_OWNER_ID`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.DEFAULT_OWNER_ID)   | Owner placeholder until the multi-tenant access layer (reelee#174) lands.                                                                          |
| [`DEFAULT_PROJECT_ID`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.DEFAULT_PROJECT_ID) | Project placeholder for single-project / legacy use.                                                                                               |
| [`LOCK_POOL_WAIT_S`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.LOCK_POOL_WAIT_S)   | Seconds a [`PostgresStore.lock()`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.PostgresStore.lock) waits for the pool to lend it a connection before opening its own. |

### Functions

| [`close_all_pools`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.close_all_pools)()                                | Close every registered connection pool (test teardown / shutdown).   |
|---------------------------------------------------------------------------------------------------|----------------------------------------------------------------------|
| [`from_memory`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.from_memory)(memory_store, connection_string, \*) | Replicate an in-memory store into a Postgres database (one tenant).  |
| [`get_pool`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.get_pool)(connection_string, \*\*pool_kwargs)     | Return a process-wide `psycopg_pool.ConnectionPool` for a conninfo.  |
| [`to_memory`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.to_memory)(pg_store)                              | Snapshot a `PostgresStore` into a `MemoryStore`.                     |

### Classes

| [`PostgresStore`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.PostgresStore)(connection_string, \*[, rate, ...])   | PostgreSQL-backed `IntervalAnnotationStore`, scoped to one tenant.   |
|------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------|

### Exceptions

| [`PgSchemaMismatchError`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.PgSchemaMismatchError)   | Raised on opening a database whose schema_version differs.                      |
|--------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`RateMismatchError`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.RateMismatchError)       | Raised when an annotation's interval cannot be represented at the project rate. |
| [`TierOverlapError`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.TierOverlapError)        | Raised when an insert would violate a per-tier no-overlap constraint.           |

### lacing.store.postgres.DEFAULT_OWNER_ID *= 'default'*

Owner placeholder until the multi-tenant access layer (reelee#174) lands.

The `owner_id` column is carried and scoped now; its enforcement is deferred.

### lacing.store.postgres.DEFAULT_PROJECT_ID *= 'default'*

Project placeholder for single-project / legacy use.

### lacing.store.postgres.LOCK_POOL_WAIT_S *= 0.5*

Seconds a [`PostgresStore.lock()`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.PostgresStore.lock) waits for the pool to lend it a connection before
opening its own.

### *exception* lacing.store.postgres.PgSchemaMismatchError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised on opening a database whose schema_version differs.

### *class* lacing.store.postgres.PostgresStore(connection_string, `*`, rate=24000, owner_id='default', project_id='default', autocommit=True, use_pool=True, migrate=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

PostgreSQL-backed `IntervalAnnotationStore`, scoped to one tenant.

A store instance is bound to one `(owner_id, project_id)` pair; multiple
instances over the same database (different project ids) coexist without
seeing each other’s annotations or tiers (see the module docstring on
multi-tenancy). The mapping/Allen/tier surface is unchanged — the tenant
scoping is transparent.

* **Parameters:**
  * **connection_string** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)) – A psycopg-compatible conninfo URL, or a kwargs dict
    (`host`/`port`/`user`/`password`/`dbname`).
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Project-wide rate for *this* `(owner, project)`. Set on first
    init for the pair; re-opening the same pair with a different rate
    raises [`PgSchemaMismatchError`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.PgSchemaMismatchError). Different projects in the
    same DB may have different rates.
  * **owner_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Tenant owner. Defaults to [`DEFAULT_OWNER_ID`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.DEFAULT_OWNER_ID) — the
    forward seam for the access layer (reelee#174); enforcement deferred.
  * **project_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Logical project key. Defaults to [`DEFAULT_PROJECT_ID`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.DEFAULT_PROJECT_ID).
    `nw` passes the project’s `project_asset_id` here.
  * **autocommit** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True (default), statements run in their own transaction.
  * **use_pool** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True (default) and the connection is given as a string,
    borrow a connection from a process-wide pool keyed by the conninfo
    (amortizes per-op connect cost; see [`get_pool()`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.get_pool)). Falls back to
    a dedicated connection when `psycopg_pool` is unavailable, when the
    connection is given as a dict, or when `use_pool=False`.
  * **migrate** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Opt in to running registered store migrations (v3 -> v4) when
    the database is older than this build; otherwise an older database
    is refused with [`PgSchemaMismatchError`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.PgSchemaMismatchError). Migrating is
    irreversible: older builds then refuse the database.

#### add(annotation)

Add an annotation to the store.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### add_tier(tier, `*`, enforce_no_overlap=False)

Add or update a tier.

Replaces a tier of the same name. `StoreRefusedError` for a
parent it lacks, a parent cycle, or `enforce_no_overlap` on a tier
whose annotations already overlap (nothing is written then).

* **Parameters:**
  * **tier** ([`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)) – Tier definition.
  * **enforce_no_overlap** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, install a per-tier `EXCLUDE USING
    GIST` constraint forbidding overlapping annotations within
    this tier. Required for proper TIME_SUBDIVISION enforcement.
    Cannot be toggled after the tier has annotations.
* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### all()

Iterate over every annotation in the store.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### at_tier(tier_name, query)

Yield annotations of one tier that intersect the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### by_id(annotation_id)

The annotation with this id in this `(owner, project)`, or `None`.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### by_tier(tier_name)

Iterate over the annotations of one tier.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### close()

Release the underlying resources.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### contains(query)

Yield annotations that contain the query interval (Allen `contains`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### during(query)

Yield annotations lying strictly during the query interval (Allen `during`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### equals(query)

Yield annotations whose interval equals the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### extend(annotations)

Add several annotations at once.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### find_by_parameters_digest(digest)

Every annotation of this project produced under `digest` (lacing#111).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### finishes(query)

Yield annotations that finish with the query interval but start later (Allen `finishes`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### get_meta(key)

Return the metadata value stored under `key`, or `None`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### get_tier(name)

Return the tier with the given name, or `None`.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### intersects(query)

Yield annotations whose interval intersects the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### is_no_overlap_enforced(tier_name)

Whether the database enforces no overlap within a tier.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### lock(key)

Exclusive lock named `key` for this `(owner, project)`, across hosts.

A session-level `pg_advisory_lock` keyed on a 64-bit hash of
`owner_id` + `project_id` + `key`, taken on a dedicated connection
(never the store’s own, which other threads and transactions share; borrowed
from the pool the store uses, else opened for the call) and released in
`finally`. If the holder crashes, Postgres drops the lock
when its connection dies, so nothing can go stale. Blocks until
available; not re-entrant.

Every write through the server or the worker holds one
([`lacing.store.locking.writing()`](_autosummary/lacing.store.locking.html.md#lacing.store.locking.writing)), so on a store without a pool a write
costs a connection set-up. Needs a direct connection or a *session*-mode pooler: behind a
transaction-mode pooler (pgbouncer, Supabase’s port 6543) the lock and
the unlock can reach different backends and the lock is never freed.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

#### meets(query)

Yield annotations that end exactly where the query interval starts (Allen `meets`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### overlaps(query)

Yield annotations that overlap the start of the query interval (Allen `overlaps`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### *property* owner_id *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Identifier of the owner this store is scoped to.

#### *property* project_id *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Identifier of the project this store is scoped to.

#### *property* rate *: [int](https://docs.python.org/3/builtins/functions.html#int)*

The tick rate (ticks per second) of this store.

#### relate(query, relations)

Yield annotations standing in the given Allen relation to the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### remove(annotation_id)

Remove the annotation with the given id; return it, or `None` if absent.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove_tier(name)

Unregister an unused tier; return it, or `None` if absent.

Raises `lacing.tier.TierInUseError` while annotations or child tiers
refer to it.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### *property* schema_version *: [int](https://docs.python.org/3/builtins/functions.html#int)*

The schema version recorded in the store.

#### set_meta(key, value)

Store a metadata value under `key`.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### starts(query)

Yield annotations that start with the query interval but end earlier (Allen `starts`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### tiers()

Return the registered tiers.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)]

#### update(annotation)

Replace the row with this id in ONE `UPDATE` statement (lacing#66).

A single statement is atomic in any isolation mode, so a concurrent
reader sees the old row or the new one — unlike `remove` then `add`,
which commit twice. Raises `KeyError` if the id is not in this
`(owner, project)` and `TierOverlapError` like [`add()`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.PostgresStore.add).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### update_many(annotations)

[`update()`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.PostgresStore.update) several in one transaction: all of them, or none.

Rows are written in the order given, so on a tier with no-overlap
enforcement a move must not overlap an annotation not yet moved.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *exception* lacing.store.postgres.RateMismatchError

Bases: [`LossyTimeConversionError`](_autosummary/lacing.time.html.md#lacing.time.LossyTimeConversionError)

Raised when an annotation’s interval cannot be represented at the project rate.

### lacing.store.postgres.SCHEMA_VERSION *= 4*

Current schema version stored in the `meta` table.

v2 (Phase 4, reelee#177) added tenant columns (`owner_id` / `project_id`)
to `tiers` and `annotations`, and a per-`(owner, project)` `projects`
table holding the rate (was a single `meta` row in v1).

v3 (lacing#14, defect D5): `prov_was_derived_from` may contain 64-hex
artifact `asset_id` strings alongside annotation UUIDs. Layout and rows
unchanged — the bump makes pre-v3 builds (whose read path eagerly
`UUID()`-parses the column) refuse rather than crash mid-read.

v4 (lacing#111, #112, #105; one bump for all three): four optional, nullable
columns decompose the new optional `Provenance` fields:
`prov_parameters_digest` (indexed), `prov_was_derived_from_roles`
(JSONB), `prov_made_at_value` / `prov_made_at_rate`. Existing rows read
back with the fields unset. **Irreversible after release:** once this build
migrates a database, an older build refuses it (“newer than this build”).

The migration ladder ([`lacing.store.migrations`](_autosummary/lacing.store.migrations.html.md#module-lacing.store.migrations),
`store_kind="postgres"`) starts at v3: no Postgres database at v1/v2 ever
held real data (verified 2026-08-15, lacing#15), so those dev databases are
recreated, not migrated. v3 -> v4 is opt-in: `PostgresStore(..., migrate=True)`
(or [`lacing.store.migrations.migrate_postgres_connection()`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.migrate_postgres_connection)).

### *exception* lacing.store.postgres.TierOverlapError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised when an insert would violate a per-tier no-overlap constraint.

### lacing.store.postgres.close_all_pools()

Close every registered connection pool (test teardown / shutdown).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.store.postgres.from_memory(memory_store, connection_string, `*`, rate=24000, owner_id='default', project_id='default')

Replicate an in-memory store into a Postgres database (one tenant).

* **Return type:**
  [`PostgresStore`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.PostgresStore)

### lacing.store.postgres.get_pool(connection_string, \*\*pool_kwargs)

Return a process-wide `psycopg_pool.ConnectionPool` for a conninfo.

One pool per distinct `connection_string` (the keying happens here, not at
the call-site), created lazily on first request. Raises [`ImportError`](https://docs.python.org/3/builtins/exceptions.html#ImportError)
if `psycopg_pool` is not installed — callers that want a graceful fallback
catch it (see [`PostgresStore`](_autosummary/lacing.store.postgres.html.md#lacing.store.postgres.PostgresStore)).

* **Parameters:**
  * **connection_string** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – psycopg conninfo URL (the registry key).
  * **\*\*pool_kwargs** – forwarded to `ConnectionPool` on
    first creation (e.g. `min_size`, `max_size`); ignored on reuse.
* **Returns:**
  The shared pool for this conninfo.

### lacing.store.postgres.to_memory(pg_store)

Snapshot a `PostgresStore` into a `MemoryStore`.


# _autosummary/lacing.store.sqlite.html.md

# lacing.store.sqlite

SQLite-backed annotation store and the `.annot` portable file format.

A `SqliteStore` is both:

1. A persistent backend implementing the `IntervalAnnotationStore`
   protocol over a single SQLite file.
2. The on-disk shape of the `.annot` portable handoff format
   (BACK-DOC §3.1: “SQLite-as-app-format” — Git-trackable,
   email-attachable, single-file).

Design notes:

- The integer pair `(start_value, start_rate)` and `(end_value, end_rate)`
  are the **source of truth** for time. Rational arithmetic stays exact.
- The R\*Tree index uses `REAL` (float seconds) because SQLite’s R\*Tree
  requires it. We treat R\*Tree results as a **pre-filter** and re-check
  boundary cases against the integer-pair columns. Any annotation whose
  rational seconds matches the query’s bounds exactly will still be
  filtered correctly because we widen the R\*Tree query by one ULP.
- Tier hierarchy is enforced via FK; stereotype validation is the
  application’s job (see `lacing.tier.validate_tier_constraint`).
- `schema_version` lives in the `meta` table; migrations register
  upgrade functions keyed on the from-version in
  [`lacing.store.migrations`](_autosummary/lacing.store.migrations.html.md#module-lacing.store.migrations) (the store-level counterpart of the
  > body ladder in [`lacing.schema`](_autosummary/lacing.schema.html.md#module-lacing.schema)). Opening a stale file refuses
  > unless asked to migrate (`SqliteStore(path, migrate=True)` or
  > `lacing migrate <path>`), and refuses *before* touching the file.

See `lacing-architecture` (Phase 1) and BACK-DOC §3.1 for the why.

### Module Attributes

| [`SCHEMA_VERSION`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SCHEMA_VERSION)   | Current `.annot` schema version.   |
|-------------------------------------------------------------------|------------------------------------|

### Functions

| [`from_memory`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.from_memory)(memory_store, target)   | Persist an in-memory store to a new `.annot` file.   |
|--------------------------------------------------------------------------------------|------------------------------------------------------|
| [`to_memory`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.to_memory)(sqlite_store)             | Load a `.annot` file fully into a `MemoryStore`.     |

### Classes

| [`SqliteStore`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SqliteStore)(path, \*[, check_same_thread, ...])   | SQLite-backed `IntervalAnnotationStore`.   |
|----------------------------------------------------------------------------------------------------|--------------------------------------------|

### Exceptions

| [`SchemaMismatchError`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SchemaMismatchError)     | Raised when opening a `.annot` file with an incompatible schema.                                                  |
|--------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------|
| [`SqliteStoreRefusedError`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SqliteStoreRefusedError) | SQLite's refusal: a `StoreRefusedError`, and still the `sqlite3.IntegrityError` callers caught before lacing#240. |

### lacing.store.sqlite.SCHEMA_VERSION *= 3*

Current `.annot` schema version. Increment + register a migration
([`lacing.store.migrations.register_store_migration()`](_autosummary/lacing.store.migrations.html.md#lacing.store.migrations.register_store_migration), with
`store_kind="sqlite"`) when making a breaking change to the table
layout.

v2 (lacing#14, defect D5): `prov_was_derived_from` may contain 64-hex
artifact `asset_id` strings alongside annotation UUIDs. The table layout
and every existing row are unchanged — the bump exists because \*\*pre-v2
builds eagerly `UUID()`-parse the column on read\*\* and crash on the
first asset id, so they must refuse v2 files instead of opening them and
failing row-by-row. The v1→v2 migration step is accordingly stamp-only
(see [`lacing.store.migrations`](_autosummary/lacing.store.migrations.html.md#module-lacing.store.migrations)).

v3 (lacing#111, #112, #105; one bump for all three): four optional, nullable
columns decompose the new optional `Provenance` fields:
`prov_parameters_digest` (indexed), `prov_was_derived_from_roles` (JSON
object), `prov_made_at_value` / `prov_made_at_rate`. Existing rows read
back with the fields unset. **Irreversible after release:** once this build
migrates a file, an older build refuses it (“newer than this build”), and
`Provenance` is `extra="forbid"`, so older readers cannot carry rows
that use the fields either. The v2→v3 step is `ALTER TABLE ADD COLUMN`.

Operational caveat: the version gate runs at **open**. A pre-v2 build’s
already-open connection survives the stamp and keeps reading — safe until
some v2 writer mints an asset-id ref, at which point it fails as a raw
`ValueError` mid-read rather than a refusal. Restart long-lived
pre-v2 services after migrating a file they serve.

### *exception* lacing.store.sqlite.SchemaMismatchError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Raised when opening a `.annot` file with an incompatible schema.

### *class* lacing.store.sqlite.SqliteStore(path, `*`, check_same_thread=True, migrate=False)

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
    [`lacing.store.migrations`](_autosummary/lacing.store.migrations.html.md#module-lacing.store.migrations). Off by default — silently
    rewriting someone’s file on open is worse than refusing.
    Every open-time schema failure — refusal *or* failed migration
    — raises [`SchemaMismatchError`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SchemaMismatchError); a failed migration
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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### at_tier(tier_name, query)

Yield annotations of one tier that intersect the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### by_id(annotation_id)

The annotation with this id, or `None`.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### by_tier(tier_name)

Iterate over the annotations of one tier.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### close()

Release the underlying resources.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### contains(query)

Yield annotations that contain the query interval (Allen `contains`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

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
  [`SqliteStore`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SqliteStore)

#### during(query)

Yield annotations lying strictly during the query interval (Allen `during`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### equals(query)

Yield annotations whose interval equals the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### extend(annotations)

Add several annotations at once.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### find_by_parameters_digest(digest)

Every annotation produced under `digest` (indexed; lacing#111).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### finishes(query)

Yield annotations that finish with the query interval but start later (Allen `finishes`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### get_meta(key)

Return the metadata value stored under `key`, or `None`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### get_tier(name)

Return the tier with the given name, or `None`.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### intersects(query)

Yield annotations whose interval intersects the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### overlaps(query)

Yield annotations that overlap the start of the query interval (Allen `overlaps`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### *property* path *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [PathLike](https://docs.python.org/3/library/os.html#os.PathLike)*

Filesystem path of the backing database file.

#### relate(query, relations)

Yield annotations standing in the given Allen relation to the query interval.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### remove(annotation_id)

Remove the annotation with the given id; return it, or `None` if absent.

* **Return type:**
  [`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### remove_tier(name)

Unregister an unused tier; return it, or `None` if absent.

Raises `lacing.tier.TierInUseError` while annotations or child tiers
refer to it.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### *property* schema_version *: [int](https://docs.python.org/3/builtins/functions.html#int)*

The schema version recorded in the store.

#### set_meta(key, value)

Store a metadata value under `key`.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### starts(query)

Yield annotations that start with the query interval but end earlier (Allen `starts`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### tiers()

Return the registered tiers.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)]

#### update(annotation)

Replace the row with this id (and its R\*Tree entry) in one transaction.

Readers take the same lock (`_fetchall()`), so on a connection
shared between threads — where a reader would otherwise see this
transaction’s uncommitted state — they get the old annotation or the
new one, never neither (lacing#66).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### update_many(annotations)

[`update()`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SqliteStore.update) several in one transaction: all of them, or none.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *exception* lacing.store.sqlite.SqliteStoreRefusedError

Bases: [`StoreRefusedError`](_autosummary/lacing.store.base.html.md#lacing.store.base.StoreRefusedError), [`IntegrityError`](https://docs.python.org/3/library/sqlite3.html#sqlite3.IntegrityError)

SQLite’s refusal: a `StoreRefusedError`, and still the
`sqlite3.IntegrityError` callers caught before lacing#240.

### lacing.store.sqlite.from_memory(memory_store, target)

Persist an in-memory store to a new `.annot` file.

* **Return type:**
  [`SqliteStore`](_autosummary/lacing.store.sqlite.html.md#lacing.store.sqlite.SqliteStore)

### lacing.store.sqlite.to_memory(sqlite_store)

Load a `.annot` file fully into a `MemoryStore`.


# _autosummary/lacing.territory.html.md

# lacing.territory

Territories: the vocabulary a `territory_excluded` restriction is written in.

A [`lacing.Restriction`](_autosummary/lacing.html.md#lacing.Restriction) of kind `lacing.TERRITORY_EXCLUDED` records
its `codes` verbatim (ISO 3166-1 alpha-2 country codes, or a region code such
as `"EU"`). Reading one against a use needs the code set, the spellings that
name a country by another code, and what a region covers. They live here, beside
the kind, so every consumer (foley’s licence gate, an’s credits) reads codes the
same way instead of keeping its own copy (reeleehq/an#743).

```pycon
>>> normalize_territory(" uk "), normalize_territory("EL"), normalize_territory("")
('GB', 'GR', None)
>>> territory_excluded({"EU", "GB"}, "fr"), territory_excluded({"EU"}, "US")
(True, False)
```

### Module Attributes

| [`ISO_COUNTRY_CODES`](_autosummary/lacing.territory.html.md#lacing.territory.ISO_COUNTRY_CODES)   | The ISO 3166-1 alpha-2 country codes (the 249 officially assigned).                                                                                                                                 |
|----------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`TERRITORY_ALIASES`](_autosummary/lacing.territory.html.md#lacing.territory.TERRITORY_ALIASES)   | the UK's common one and the EU's code for Greece.                                                                                                                                                   |
| [`WORLDWIDE`](_autosummary/lacing.territory.html.md#lacing.territory.WORLDWIDE)           | The territory of a use everywhere (online publishing reaches every country): it falls in any exclusion.                                                                                             |
| [`EU_MEMBER_STATES`](_autosummary/lacing.territory.html.md#lacing.territory.EU_MEMBER_STATES)    | The EU's member states, with the EU territories that carry their own codes: France's outermost regions (Réunion, French Guiana, Guadeloupe, Martinique, Mayotte, Saint-Martin) and Finland's Åland. |
| [`REGIONS`](_autosummary/lacing.territory.html.md#lacing.territory.REGIONS)             | Region codes an exclusion may name, and the country codes each covers.                                                                                                                              |

### Functions

| [`normalize_territory`](_autosummary/lacing.territory.html.md#lacing.territory.normalize_territory)(territory)                     | `territory` as an ISO 3166-1 alpha-2 code (or [`WORLDWIDE`](_autosummary/lacing.territory.html.md#lacing.territory.WORLDWIDE)), `None` when unstated.                                                                        |
|-----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`territory_excluded`](_autosummary/lacing.territory.html.md#lacing.territory.territory_excluded)(excluded, territory, \*[, ...]) | Whether a use in `territory` falls in `excluded` (a region covers its members).                                                                                                                         |
| [`unplaceable_codes`](_autosummary/lacing.territory.html.md#lacing.territory.unplaceable_codes)(codes, \*[, regions])            | The recorded `codes` no use can be placed against, as recorded: one that is not an ISO code, an alias of one, or a region, and [`WORLDWIDE`](_autosummary/lacing.territory.html.md#lacing.territory.WORLDWIDE) (everywhere). |

### lacing.territory.EU_MEMBER_STATES *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= frozenset({'AT', 'AX', 'BE', 'BG', 'CY', 'CZ', 'DE', 'DK', 'EE', 'ES', 'FI', 'FR', 'GF', 'GP', 'GR', 'HR', 'HU', 'IE', 'IT', 'LT', 'LU', 'LV', 'MF', 'MQ', 'MT', 'NL', 'PL', 'PT', 'RE', 'RO', 'SE', 'SI', 'SK', 'YT'})*

The EU’s member states, with the EU territories that carry their own codes:
France’s outermost regions (Réunion, French Guiana, Guadeloupe, Martinique,
Mayotte, Saint-Martin) and Finland’s Åland. (The Canaries, Azores, Madeira,
Ceuta and Melilla have none.)

### lacing.territory.ISO_COUNTRY_CODES *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= frozenset({'AD', 'AE', 'AF', 'AG', 'AI', 'AL', 'AM', 'AO', 'AQ', 'AR', 'AS', 'AT', 'AU', 'AW', 'AX', 'AZ', 'BA', 'BB', 'BD', 'BE', 'BF', 'BG', 'BH', 'BI', 'BJ', 'BL', 'BM', 'BN', 'BO', 'BQ', 'BR', 'BS', 'BT', 'BV', 'BW', 'BY', 'BZ', 'CA', 'CC', 'CD', 'CF', 'CG', 'CH', 'CI', 'CK', 'CL', 'CM', 'CN', 'CO', 'CR', 'CU', 'CV', 'CW', 'CX', 'CY', 'CZ', 'DE', 'DJ', 'DK', 'DM', 'DO', 'DZ', 'EC', 'EE', 'EG', 'EH', 'ER', 'ES', 'ET', 'FI', 'FJ', 'FK', 'FM', 'FO', 'FR', 'GA', 'GB', 'GD', 'GE', 'GF', 'GG', 'GH', 'GI', 'GL', 'GM', 'GN', 'GP', 'GQ', 'GR', 'GS', 'GT', 'GU', 'GW', 'GY', 'HK', 'HM', 'HN', 'HR', 'HT', 'HU', 'ID', 'IE', 'IL', 'IM', 'IN', 'IO', 'IQ', 'IR', 'IS', 'IT', 'JE', 'JM', 'JO', 'JP', 'KE', 'KG', 'KH', 'KI', 'KM', 'KN', 'KP', 'KR', 'KW', 'KY', 'KZ', 'LA', 'LB', 'LC', 'LI', 'LK', 'LR', 'LS', 'LT', 'LU', 'LV', 'LY', 'MA', 'MC', 'MD', 'ME', 'MF', 'MG', 'MH', 'MK', 'ML', 'MM', 'MN', 'MO', 'MP', 'MQ', 'MR', 'MS', 'MT', 'MU', 'MV', 'MW', 'MX', 'MY', 'MZ', 'NA', 'NC', 'NE', 'NF', 'NG', 'NI', 'NL', 'NO', 'NP', 'NR', 'NU', 'NZ', 'OM', 'PA', 'PE', 'PF', 'PG', 'PH', 'PK', 'PL', 'PM', 'PN', 'PR', 'PS', 'PT', 'PW', 'PY', 'QA', 'RE', 'RO', 'RS', 'RU', 'RW', 'SA', 'SB', 'SC', 'SD', 'SE', 'SG', 'SH', 'SI', 'SJ', 'SK', 'SL', 'SM', 'SN', 'SO', 'SR', 'SS', 'ST', 'SV', 'SX', 'SY', 'SZ', 'TC', 'TD', 'TF', 'TG', 'TH', 'TJ', 'TK', 'TL', 'TM', 'TN', 'TO', 'TR', 'TT', 'TV', 'TW', 'TZ', 'UA', 'UG', 'UM', 'US', 'UY', 'UZ', 'VA', 'VC', 'VE', 'VG', 'VI', 'VN', 'VU', 'WF', 'WS', 'YE', 'YT', 'ZA', 'ZM', 'ZW'})*

The ISO 3166-1 alpha-2 country codes (the 249 officially assigned).

### lacing.territory.REGIONS *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]]* *= {'EU': frozenset({'AT', 'AX', 'BE', 'BG', 'CY', 'CZ', 'DE', 'DK', 'EE', 'ES', 'FI', 'FR', 'GF', 'GP', 'GR', 'HR', 'HU', 'IE', 'IT', 'LT', 'LU', 'LV', 'MF', 'MQ', 'MT', 'NL', 'PL', 'PT', 'RE', 'RO', 'SE', 'SI', 'SK', 'YT'})}*

Region codes an exclusion may name, and the country codes each covers.

### lacing.territory.TERRITORY_ALIASES *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= {'EL': 'GR', 'UK': 'GB'}*

the UK’s common one and the
EU’s code for Greece.

* **Type:**
  Spellings that name a country by another code

### lacing.territory.WORLDWIDE *= 'WORLD'*

The territory of a use everywhere (online publishing reaches every country):
it falls in any exclusion.

### lacing.territory.normalize_territory(territory)

`territory` as an ISO 3166-1 alpha-2 code (or [`WORLDWIDE`](_autosummary/lacing.territory.html.md#lacing.territory.WORLDWIDE)), `None` when unstated.

```pycon
>>> normalize_territory("world")
'WORLD'
```

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – If it is not a country code (a name, an alpha-3 code, a
      region): a gate cannot judge a use it cannot place.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.territory.territory_excluded(excluded, territory, `*`, regions={'EU': frozenset({'AT', 'AX', 'BE', 'BG', 'CY', 'CZ', 'DE', 'DK', 'EE', 'ES', 'FI', 'FR', 'GF', 'GP', 'GR', 'HR', 'HU', 'IE', 'IT', 'LT', 'LU', 'LV', 'MF', 'MQ', 'MT', 'NL', 'PL', 'PT', 'RE', 'RO', 'SE', 'SI', 'SK', 'YT'})})

Whether a use in `territory` falls in `excluded` (a region covers its members).

It fails closed on both sides. Whenever anything is excluded, an unstated
territory (`None`), a worldwide one, and one that is not a country code
all count as excluded. And a recorded code is read through its aliases: one
that names no country, no key of `regions` and not [`WORLDWIDE`](_autosummary/lacing.territory.html.md#lacing.territory.WORLDWIDE)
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

### lacing.territory.unplaceable_codes(codes, `*`, regions={'EU': frozenset({'AT', 'AX', 'BE', 'BG', 'CY', 'CZ', 'DE', 'DK', 'EE', 'ES', 'FI', 'FR', 'GF', 'GP', 'GR', 'HR', 'HU', 'IE', 'IT', 'LT', 'LU', 'LV', 'MF', 'MQ', 'MT', 'NL', 'PL', 'PT', 'RE', 'RO', 'SE', 'SI', 'SK', 'YT'})})

The recorded `codes` no use can be placed against, as recorded: one that
is not an ISO code, an alias of one, or a region, and [`WORLDWIDE`](_autosummary/lacing.territory.html.md#lacing.territory.WORLDWIDE)
(everywhere). A restriction recording any of them excludes every use.

```pycon
>>> unplaceable_codes(["eu", "Franc", "uk", "WORLD"])
['Franc', 'WORLD']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/lacing.testing.html.md

# lacing.testing

Test helpers that downstream packages can import (lacing#166).

`lacing.testing.postgres` is the per-test Postgres harness’s shared part.
`lacing.testing.alpha_contract` is the contract a Krippendorff’s alpha adapter runs in its
own tests (lacing#115).

### Modules

| [`alpha_contract`](_autosummary/lacing.testing.alpha_contract.html.md#module-lacing.testing.alpha_contract)   | The contract every Krippendorff's alpha adapter must meet (lacing#115).   |
|--------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------|
| [`postgres`](_autosummary/lacing.testing.postgres.html.md#module-lacing.testing.postgres)               | The shared part of a per-test Postgres harness (lacing#166).              |


# _autosummary/lacing.testing.alpha_contract.html.md

# lacing.testing.alpha_contract

The contract every Krippendorff’s alpha adapter must meet (lacing#115).

[`lacing.quality.krippendorff_alpha()`](_autosummary/lacing.quality.html.md#lacing.quality.krippendorff_alpha) is the fleet’s one implementation. A package that
keeps its own front door for it (a different default level, a numpy input, no raise on
degenerate data) writes an **adapter** over it and proves the adapter honest by running
[`check_alpha_adapter()`](_autosummary/lacing.testing.alpha_contract.html.md#lacing.testing.alpha_contract.check_alpha_adapter) in its own tests:

```default
from lacing.testing.alpha_contract import check_alpha_adapter

def test_my_alpha_meets_the_contract():
    check_alpha_adapter(lambda rows, level: my_alpha(rows, level=level))
```

What the contract pins is what must not differ between adapters: the number for a given
rating matrix and level, with missing ratings handled as Krippendorff (2011) does. What an
adapter may choose for itself (its default level, what it returns when no unit has two
ratings, its input container) is outside it: write a test of your own that pins it.

### Module Attributes

| [`AlphaAdapter`](_autosummary/lacing.testing.alpha_contract.html.md#lacing.testing.alpha_contract.AlphaAdapter)   | `rows` is one list per rater, one entry per unit, `missing` where a rater did not rate the unit; `level` is a lacing level name.   |
|-----------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------|

### Functions

| [`check_alpha_adapter`](_autosummary/lacing.testing.alpha_contract.html.md#lacing.testing.alpha_contract.check_alpha_adapter)(alpha, \*[, levels, ...])   | Assert that `alpha` computes Krippendorff's alpha as lacing does, or raise `AssertionError` naming the case.   |
|--------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------|

### lacing.testing.alpha_contract.AlphaAdapter

`rows` is one list per rater, one entry per unit,
`missing` where a rater did not rate the unit; `level` is a lacing level name.

* **Type:**
  `alpha(rows, level) -> float`

alias of `Callable`[[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`float`](https://docs.python.org/3/builtins/functions.html#float)]

### lacing.testing.alpha_contract.check_alpha_adapter(alpha, `*`, levels=('nominal', 'ordinal', 'interval', 'ratio'), missing=None, trials=25, seed=115)

Assert that `alpha` computes Krippendorff’s alpha as lacing does, or raise
`AssertionError` naming the case.

* **Parameters:**
  * **alpha** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`float`](https://docs.python.org/3/builtins/functions.html#float)]) – The adapter under test, `alpha(rows, level) -> float`.
  * **levels** ([`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – The levels the adapter supports (default: all four).
  * **missing** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – What the adapter takes as a missing rating (`None`, or `float("nan")`).
  * **trials** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Random matrices compared against [`lacing.quality.krippendorff_alpha()`](_autosummary/lacing.quality.html.md#lacing.quality.krippendorff_alpha).
  * **seed** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Seed of those matrices.
* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/lacing.testing.postgres.html.md

# lacing.testing.postgres

The shared part of a per-test Postgres harness (lacing#166).

lacing’s store tests and downstream packages (nw, reelee) all need the same two
things around pytest-postgresql: a reason to skip when a local Postgres cannot
start here, and a libpq connection string for its `postgresql` fixture:

```default
from lacing.testing.postgres import conninfo, postgres_unavailable

if (why := postgres_unavailable()) is not None: ...  # skip
dsn = conninfo(postgresql)
```

Nothing here imports pytest, psycopg or pytest-postgresql at module import.

### Module Attributes

| [`POSTGRES_BINARIES`](_autosummary/lacing.testing.postgres.html.md#lacing.testing.postgres.POSTGRES_BINARIES)   | Executables all of which must be on `PATH` for a local Postgres to start: pytest-postgresql runs `pg_ctl`, so a bare `postgres` binary is not enough.   |
|----------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------|

### Functions

| [`conninfo`](_autosummary/lacing.testing.postgres.html.md#lacing.testing.postgres.conninfo)(postgresql)                          | A libpq connection string for pytest-postgresql's `postgresql` fixture.   |
|------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------|
| [`postgres_unavailable`](_autosummary/lacing.testing.postgres.html.md#lacing.testing.postgres.postgres_unavailable)(\*[, modules, binaries]) | Why a per-test Postgres cannot run here, or `None` when it can.           |

### lacing.testing.postgres.POSTGRES_BINARIES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('pg_ctl',)*

Executables all of which must be on `PATH` for a local Postgres to start:
pytest-postgresql runs `pg_ctl`, so a bare `postgres` binary is not enough.

### lacing.testing.postgres.conninfo(postgresql)

A libpq connection string for pytest-postgresql’s `postgresql` fixture.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.testing.postgres.postgres_unavailable(`*`, modules=('pytest_postgresql', 'psycopg'), binaries=('pg_ctl',))

Why a per-test Postgres cannot run here, or `None` when it can.

```pycon
>>> postgres_unavailable(modules=("no_such_module_xyz",))
'needs no_such_module_xyz (pip install pytest-postgresql "psycopg[binary]")'
>>> postgres_unavailable(modules=(), binaries=())
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/lacing.tier.html.md

# lacing.tier

Tiers and the five ELAN stereotypes.

A tier is a named layer of annotations. Stereotypes constrain how a tier
relates to its parent. We adopt ELAN’s five stereotypes verbatim — see
ANN-DOC §C and OSS-DOC tier-2.4.

### Functions

| [`require_unused`](_autosummary/lacing.tier.html.md#lacing.tier.require_unused)(name, \*, tiers, annotations)   | Raise [`TierInUseError`](_autosummary/lacing.tier.html.md#lacing.tier.TierInUseError) unless nothing refers to the tier `name`.   |
|-------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------|
| [`validate_tier_constraint`](_autosummary/lacing.tier.html.md#lacing.tier.validate_tier_constraint)(parent, child, ...)   | Check that `child_intervals` satisfy `child.stereotype` against `parent_intervals`.                               |

### Classes

| [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)(name, \*[, stereotype, parent, metadata])   | A named annotation layer with optional parent and stereotype.   |
|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------|
| [`TierStereotype`](_autosummary/lacing.tier.html.md#lacing.tier.TierStereotype)(\*values)                         | Constraints on how a child tier relates to its parent tier.     |

### Exceptions

| [`TierInUseError`](_autosummary/lacing.tier.html.md#lacing.tier.TierInUseError)   | A tier cannot be removed while annotations or child tiers refer to it.   |
|-------------------------------------------------------------------|--------------------------------------------------------------------------|

### *class* lacing.tier.Tier(name, `*`, stereotype=TierStereotype.NONE, parent=None, metadata=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A named annotation layer with optional parent and stereotype.

Tiers are pure metadata; they don’t own annotations. The store is keyed
by interval, not by tier — annotations carry their tier name as a field.
This matches ELAN’s TIME_ORDER indirection (see ANN-DOC §C).

#### *classmethod* from_wire(d)

Rebuild from [`to_wire()`](_autosummary/lacing.tier.html.md#lacing.tier.Tier.to_wire) output.

* **Return type:**
  [`Tier`](_autosummary/lacing.tier.html.md#lacing.tier.Tier)

#### *property* metadata *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

A copy of the tier’s metadata.

#### *property* name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The tier’s name.

#### *property* parent *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)*

Name of the parent tier, or `None`.

#### *property* stereotype *: [TierStereotype](_autosummary/lacing.tier.html.md#lacing.tier.TierStereotype)*

The tier’s [`TierStereotype`](_autosummary/lacing.tier.html.md#lacing.tier.TierStereotype).

#### to_wire()

Serialise to the JSON wire format.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### *exception* lacing.tier.TierInUseError

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

A tier cannot be removed while annotations or child tiers refer to it.

### *class* lacing.tier.TierStereotype(\*values)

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

### lacing.tier.require_unused(name, `*`, tiers, annotations)

Raise [`TierInUseError`](_autosummary/lacing.tier.html.md#lacing.tier.TierInUseError) unless nothing refers to the tier `name`.

`tiers` are the registered tiers and `annotations` those filed under `name`.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.tier.validate_tier_constraint(parent, child, parent_intervals, child_intervals)

Check that `child_intervals` satisfy `child.stereotype` against `parent_intervals`.

Returns a list of violation messages (empty list = valid). Pure function;
callers decide whether to raise, log, or surface in UI.

Lives here rather than on `Tier` so the constraint logic is testable
in isolation and reusable from server validators and UI plugins alike.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/lacing.time.html.md

# lacing.time

Rational time and half-open intervals — the foundations.

Time in lacing is always rational, never float. See
`.claude/skills/lacing-time-and-intervals/SKILL.md` and BACK-DOC §2.1.

Wire format: `{"v": int, "r": int}`. Python uses `fractions.Fraction`
for arithmetic. `to_seconds()` is a one-way escape hatch for display
and third-party libs that demand a float.

### Module Attributes

| [`DEFAULT_RATE`](_autosummary/lacing.time.html.md#lacing.time.DEFAULT_RATE)              | Default rate (ticks/second).                                                      |
|----------------------------------------------------------------------------|-----------------------------------------------------------------------------------|
| [`RATIONAL_TIME_JSON_SCHEMA`](_autosummary/lacing.time.html.md#lacing.time.RATIONAL_TIME_JSON_SCHEMA) | JSON Schema for the `RationalTime` wire shape `{"v": int, "r": int}`.             |
| [`TIME_INTERVAL_JSON_SCHEMA`](_autosummary/lacing.time.html.md#lacing.time.TIME_INTERVAL_JSON_SCHEMA) | JSON Schema for the `TimeInterval` wire shape `{"start": ..., "end": ...}`.       |
| [`QuantizeMode`](_autosummary/lacing.time.html.md#lacing.time.QuantizeMode)              | nearest (ties to even), or the one at or before, or at or after, the exact value. |

### Classes

| [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)(value[, rate])   | A point in time as `value / rate` seconds.   |
|--------------------------------------------------------------------------------|----------------------------------------------|
| [`TimeInterval`](_autosummary/lacing.time.html.md#lacing.time.TimeInterval)(start, end)      | A half-open interval `[start, end)`.         |

### Exceptions

| [`LossyTimeConversionError`](_autosummary/lacing.time.html.md#lacing.time.LossyTimeConversionError)   | Raised when a rate or seconds conversion would lose precision.   |
|-----------------------------------------------------------------------------|------------------------------------------------------------------|

### lacing.time.DEFAULT_RATE *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 24000*

Default rate (ticks/second). LCM 1008000 covers all common video rates exactly.

### *exception* lacing.time.LossyTimeConversionError

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

Raised when a rate or seconds conversion would lose precision.

### lacing.time.QuantizeMode

nearest (ties to even), or the one
at or before, or at or after, the exact value.

* **Type:**
  How `from_seconds_lossy` picks a tick

alias of [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[‘round’, ‘floor’, ‘ceil’]

### lacing.time.RATIONAL_TIME_JSON_SCHEMA *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'additionalProperties': False, 'description': 'A point in time as v/r seconds. Both members are integers — never a float, never a JSON number with a fractional part.', 'properties': {'r': {'description': 'Rate in ticks per second. Strictly positive.', 'exclusiveMinimum': 0, 'type': 'integer'}, 'v': {'description': 'Tick count (may be negative).', 'type': 'integer'}}, 'required': ['v', 'r'], 'title': 'RationalTime', 'type': 'object'}*

JSON Schema for the `RationalTime` wire shape `{"v": int, "r": int}`.

Non-negotiable 1 lives here as much as in the constructor: `integer`, not
`number`. A JSON Schema validator must reject `{"v": 0.5, "r": 48000}`.

### *class* lacing.time.RationalTime(value, rate=24000)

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
  [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)

#### *classmethod* from_seconds(seconds, rate=24000)

Build from seconds. Quantizes to `rate`; raises if lossy.

`seconds` may be a `str` like `"1.001"` to avoid float ingestion,
or any real number (see [`from_seconds_lossy()`](_autosummary/lacing.time.html.md#lacing.time.RationalTime.from_seconds_lossy)).

* **Return type:**
  [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)

#### *classmethod* from_seconds_lossy(seconds, `*`, rate=24000, mode='round')

Build from seconds, quantizing to the nearest sample at `rate`.

Unlike [`from_seconds()`](_autosummary/lacing.time.html.md#lacing.time.RationalTime.from_seconds) — which raises
[`LossyTimeConversionError`](_autosummary/lacing.time.html.md#lacing.time.LossyTimeConversionError) when the value cannot be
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
the common case for user-supplied durations. Use [`from_seconds()`](_autosummary/lacing.time.html.md#lacing.time.RationalTime.from_seconds)
when exactness matters and a lossy conversion should be an error.

### Examples

```pycon
>>> RationalTime.from_seconds_lossy("0.1", rate=3).value
0
>>> RationalTime.from_seconds_lossy("0.1", rate=3, mode="ceil").value
1
```

* **Return type:**
  [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)

#### *classmethod* from_wire(d)

Build from the wire form. Unknown keys are an error, not ignored.

`RATIONAL_TIME_JSON_SCHEMA` sets `additionalProperties: false` and
lacing-ui’s Zod mirror is `.strict()`; accepting extras here would
make Python the one lax end of a contract both other ends enforce, so
a `{"v": 0, "r": 1, "seconds": 0.0}` payload would round-trip through
Python and then be rejected by the frontend.

* **Return type:**
  [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)

#### *classmethod* now(rate=24000)

Wall-clock time as a [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime), quantized to `rate`.

Uses `time.time_ns()` and builds the value directly, sidestepping
the float-quantization landmine of `from_seconds(float)`. Every
producer of an annotation or artifact needs this for
`Provenance.generated_at_time` — the only value that field reads
as a *known* time. Tick 0 there is the UNKNOWN sentinel
(`lacing.model.UNKNOWN_GENERATED_AT`), never the epoch.

* **Return type:**
  [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)

#### *property* rate *: [int](https://docs.python.org/3/builtins/functions.html#int)*

The tick rate (ticks per second).

#### to_fraction()

Return the time in seconds as an exact [`Fraction`](https://docs.python.org/3/library/fractions.html#fractions.Fraction).

* **Return type:**
  [`Fraction`](https://docs.python.org/3/library/fractions.html#fractions.Fraction)

#### to_rate(new_rate)

Re-express at `new_rate`. Raises `LossyTimeConversionError` on loss.

* **Return type:**
  [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)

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
the epoch. Producers stamp [`now()`](_autosummary/lacing.time.html.md#lacing.time.RationalTime.now) there.

* **Return type:**
  [`RationalTime`](_autosummary/lacing.time.html.md#lacing.time.RationalTime)

### lacing.time.TIME_INTERVAL_JSON_SCHEMA *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'additionalProperties': False, 'description': 'A half-open interval [start, end). start == end is a point.', 'properties': {'end': {'additionalProperties': False, 'description': 'A point in time as v/r seconds. Both members are integers — never a float, never a JSON number with a fractional part.', 'properties': {'r': {'description': 'Rate in ticks per second. Strictly positive.', 'exclusiveMinimum': 0, 'type': 'integer'}, 'v': {'description': 'Tick count (may be negative).', 'type': 'integer'}}, 'required': ['v', 'r'], 'title': 'RationalTime', 'type': 'object'}, 'start': {'additionalProperties': False, 'description': 'A point in time as v/r seconds. Both members are integers — never a float, never a JSON number with a fractional part.', 'properties': {'r': {'description': 'Rate in ticks per second. Strictly positive.', 'exclusiveMinimum': 0, 'type': 'integer'}, 'v': {'description': 'Tick count (may be negative).', 'type': 'integer'}}, 'required': ['v', 'r'], 'title': 'RationalTime', 'type': 'object'}}, 'required': ['start', 'end'], 'title': 'TimeInterval', 'type': 'object'}*

JSON Schema for the `TimeInterval` wire shape `{"start": ..., "end": ...}`.

`start <= end` is a constructor invariant that JSON Schema cannot express;
Pydantic validation still enforces it.

### *class* lacing.time.TimeInterval(start, end)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A half-open interval `[start, end)`.

`start == end` is a valid point annotation, not a degenerate case.
Always `start <= end`; constructor raises `ValueError` otherwise.

#### *property* duration *: [RationalTime](_autosummary/lacing.time.html.md#lacing.time.RationalTime)*

`end - start` at the same rate as `start`.

#### *property* end *: [RationalTime](_autosummary/lacing.time.html.md#lacing.time.RationalTime)*

The (exclusive) end time.

#### *classmethod* from_seconds(start, end, rate=24000)

Build an interval from start and end given in seconds.

* **Return type:**
  [`TimeInterval`](_autosummary/lacing.time.html.md#lacing.time.TimeInterval)

#### *classmethod* from_seconds_lossy(start, end, `*`, rate=24000, mode='round')

Build from seconds, quantizing each end to a tick at `rate`.

The interval form of [`RationalTime.from_seconds_lossy()`](_autosummary/lacing.time.html.md#lacing.time.RationalTime.from_seconds_lossy), with
its exact rule (the float’s own value as a `Fraction`, then
`mode`: `"round"`, ties to even; `"floor"`; `"ceil"`), so
every caller holding computed float timings quantizes the same way
instead of each writing `round(x * rate)`, which rounds the float
product and disagrees on inputs such as `0.0005`. Both ends use
`mode`, which keeps `start <= end` and puts the shared edge of two
adjacent windows on one tick; a window shorter than a tick can collapse
to a point. Use [`from_seconds()`](_autosummary/lacing.time.html.md#lacing.time.TimeInterval.from_seconds) when a lossy conversion should be
an error.

### Examples

```pycon
>>> TimeInterval.from_seconds_lossy(3.48, 4.0, rate=1000)
TimeInterval(RationalTime(3480, 1000), RationalTime(4000, 1000))
>>> TimeInterval.from_seconds_lossy("0.1", "0.2", rate=3, mode="ceil").start.value
1
```

* **Return type:**
  [`TimeInterval`](_autosummary/lacing.time.html.md#lacing.time.TimeInterval)

#### *classmethod* from_wire(d)

Build from the wire form. See [`RationalTime.from_wire()`](_autosummary/lacing.time.html.md#lacing.time.RationalTime.from_wire) on extras.

* **Return type:**
  [`TimeInterval`](_autosummary/lacing.time.html.md#lacing.time.TimeInterval)

#### *property* is_point *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether the interval is a point (`start == end`).

#### *classmethod* point(t)

Build a point interval at `t`.

* **Return type:**
  [`TimeInterval`](_autosummary/lacing.time.html.md#lacing.time.TimeInterval)

#### shift(by)

Return the interval moved by `by`.

* **Return type:**
  [`TimeInterval`](_autosummary/lacing.time.html.md#lacing.time.TimeInterval)

#### *property* start *: [RationalTime](_autosummary/lacing.time.html.md#lacing.time.RationalTime)*

The (inclusive) start time.

#### to_wire()

Serialise to the JSON wire format.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`int`](https://docs.python.org/3/builtins/functions.html#int)]]


# _autosummary/lacing.tracks.html.md

# lacing.tracks

High-level “track-shaped” facades on top of `lacing`.

A `track` is an opinionated bundle of tiers that shows up in the wild
together. `subtitle` is the canonical example: `sections`,
`lines`, `words` over one audio asset, with a builder that hides
the `Annotation` / `MediaRef` / `Provenance` plumbing and a
query layer that takes `float` seconds instead of `RationalTime`.

These facades sit *on top of* the core store/tier/annotation API —
they don’t introduce new storage. Anything you can build with a
track facade can be built with the raw API; the facade just makes
the common case ergonomic and consistent.

### Functions

| [`from_aligned_track`](_autosummary/lacing.tracks.html.md#lacing.tracks.from_aligned_track)(track[, store, rate, ...])   | The track as annotations in `store` (a new `MemoryStore` by default).                                                                                                                                       |
|--------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`register_subtitle_schemas`](_autosummary/lacing.tracks.html.md#lacing.tracks.register_subtitle_schemas)()                     | Deprecated no-op: the section, line and word schemas are built-in bodies, registered when this module (or [`lacing.bodies`](_autosummary/lacing.bodies.html.md#module-lacing.bodies)) is imported. |
| [`to_aligned_track`](_autosummary/lacing.tracks.html.md#lacing.tracks.to_aligned_track)(store, \*, asset_id[, ...])    | The spans of `store` about `asset_id` as a wire document.                                                                                                                                                   |

### Classes

| [`SubtitleBuilder`](_autosummary/lacing.tracks.html.md#lacing.tracks.SubtitleBuilder)(store, \*, asset_id[, rate, ...])   | Builder for `(sections, lines, words)` tiers over one asset.   |
|------------------------------------------------------------------------------------------------------|----------------------------------------------------------------|
| [`SubtitleTrack`](_autosummary/lacing.tracks.html.md#lacing.tracks.SubtitleTrack)(store, \*, asset_id[, rate])          | Read-side facade for `(sections, lines, words)` over an asset. |

### *class* lacing.tracks.SubtitleBuilder(store, `*`, asset_id, rate=1000, was_generated_by='processor:lacing.tracks.subtitle', was_attributed_to='lacing', ensure_tiers=True)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Builder for `(sections, lines, words)` tiers over one asset.

The builder is a context manager *only as a convenience*; it has no
transactional semantics. Calling `.section()` / `.line()` /
`.word()` writes immediately, in the order given.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Any `IntervalAnnotationStore` (memory, sqlite, postgres).
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The `MediaRef.asset_id` to attach every annotation
    to. Typically a path or content-hash of the audio file.
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Tick rate for time intervals. Defaults to 1000 (ms).
  * **was_generated_by** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `Provenance.was_generated_by`. Defaults to
    `"processor:lacing.tracks.subtitle"`.
  * **was_attributed_to** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `Provenance.was_attributed_to`.
  * **ensure_tiers** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True (default), creates the three tiers if
    they don’t exist. Pass False if your store uses different
    tier names and you’ve created them yourself.

#### add(`*`, tier, body_schema_uri, body, start_s, end_s)

Add an annotation to `tier` with explicit schema/body.

* **Return type:**
  `_BuiltAnnotation`

#### line(text, start_s, end_s, `*`, line_index=None, section='', words=(), extra=None)

Add a lyric line. `words` is an optional list of
`(text, start, end)` or `(text, start, end, confidence)`
tuples that will be inserted on the `words` tier.

* **Return type:**
  `_BuiltAnnotation`

#### section(label, start_s, end_s, `*`, title='', energy='', mood='', extra=None)

Add a song section.

* **Return type:**
  `_BuiltAnnotation`

#### word(text, start_s, end_s, `*`, line_index=None, confidence=None, extra=None)

Add one word. `confidence` goes in the body and on the envelope
(`Annotation.confidence`, which `low_confidence_review` reads).

* **Return type:**
  `_BuiltAnnotation`

### *class* lacing.tracks.SubtitleTrack(store, `*`, asset_id, rate=1000)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Read-side facade for `(sections, lines, words)` over an asset.

Methods take `float` seconds; conversions to `RationalTime` are
handled internally. Returned annotations are sorted by start time.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Any `IntervalAnnotationStore`.
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – When set, query results are filtered to annotations
    whose `MediaRef.asset_id` equals this value. Pass
    `None` to ignore asset filtering (rarely what you want).
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Tick rate used to build query intervals.

#### all_lines()

Return every line annotation.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### all_sections()

Return every section annotation.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### all_words()

Return every word annotation.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### lines_in(start_s, end_s)

Lines that overlap `[start_s, end_s]`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### sections_covering(t)

Sections whose interval contains `t` (typically one).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### words_in(start_s, end_s)

Words that overlap `[start_s, end_s]`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

### lacing.tracks.from_aligned_track(track, store=None, `*`, rate=1000, attribution='anonymous', tiers={'line': 'lines', 'phone': 'phones', 'section': 'sections', 'syllable': 'syllables', 'word': 'words'}, text_tier='text')

The track as annotations in `store` (a new `MemoryStore` by default).

One tier per level present (`tiers` names them, each `INCLUDED_IN` the
nearest coarser level present; a tier the store already has is kept), and
one annotation on `text_tier` holding the text. Millisecond times become
`RationalTime` at `rate`, which must hold a millisecond exactly (else
`LossyTimeConversionError`). One track per asset: a store that already
holds one for `track.asset_id` raises `ValueError`.

* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)

### lacing.tracks.register_subtitle_schemas()

Deprecated no-op: the section, line and word schemas are built-in bodies,
registered when this module (or [`lacing.bodies`](_autosummary/lacing.bodies.html.md#module-lacing.bodies)) is imported.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.tracks.to_aligned_track(store, `*`, asset_id, language=None, quantize=None)

The spans of `store` about `asset_id` as a wire document.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – A store with aligned-span annotations (what
    [`from_aligned_track()`](_autosummary/lacing.tracks.html.md#lacing.tracks.from_aligned_track) writes) and/or the sections, lines and
    words of a `SubtitleBuilder` (read as `imported` times, with
    the generator as source, since the builder does not say whether
    they were measured).
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The media whose annotations to export.
  * **language** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – BCP 47 tag for the document; defaults to the stored text’s.
  * **quantize** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[`'round'`, `'floor'`, `'ceil'`]]) – `None` (the default) raises `LossyTimeConversionError`
    for a time that is not a whole millisecond; `"round"` (ties to
    even, unlike JavaScript’s `Math.round`), `"floor"` or
    `"ceil"` quantizes it.
* **Return type:**
  [`AlignedTrackV1`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedTrackV1)

### Modules

| [`aligned`](_autosummary/lacing.tracks.aligned.html.md#module-lacing.tracks.aligned)   | Aligned tracks: one text, spans at every level, in a store and on the wire.   |
|-----------------------------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`subtitle`](_autosummary/lacing.tracks.subtitle.html.md#module-lacing.tracks.subtitle) | Subtitle / lyric / caption tracks — the (sections, lines, words) trio.        |


# _autosummary/lacing.tracks.aligned.html.md

# lacing.tracks.aligned

Aligned tracks: one text, spans at every level, in a store and on the wire.

The wire document is [`lacing.bodies.aligned_track.AlignedTrackV1`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedTrackV1)
(integer milliseconds, the text stored once, a time-provenance on every span,
exported as JSON Schema for the TypeScript side). A store holds the same spans
as annotations (`RationalTime` intervals) on one tier per level, with the
`annot://schema/aligned-span/v1` body. Two converters, exact both ways:

- [`from_aligned_track()`](_autosummary/lacing.tracks.aligned.html.md#lacing.tracks.aligned.from_aligned_track): a wire document into a store;
- [`to_aligned_track()`](_autosummary/lacing.tracks.aligned.html.md#lacing.tracks.aligned.to_aligned_track): a store into a wire document. It reads the spans
  of the aligned-span body and also, as `imported` times, what
  [`lacing.tracks.subtitle.SubtitleBuilder`](_autosummary/lacing.tracks.subtitle.html.md#lacing.tracks.subtitle.SubtitleBuilder) writes (sections, lines,
  > words), so a store that exists today can be exported without a rewrite.

```pycon
>>> from lacing.bodies.aligned_track import AlignedSpan, AlignedTrackV1, SpanTime
>>> track = AlignedTrackV1(
...     asset_id="song.mp3",
...     text="hello world",
...     spans=[
...         AlignedSpan(level="line", chars=(0, 11), start_ms=0, end_ms=1000,
...                     time=SpanTime(kind="imported")),
...         AlignedSpan(level="word", chars=(0, 5), start_ms=0, end_ms=400, parent=0,
...                     time=SpanTime(kind="measured", confidence=0.9)),
...         AlignedSpan(level="word", chars=(6, 11), start_ms=400, end_ms=1000, parent=0,
...                     time=SpanTime(kind="interpolated")),
...     ],
... )
>>> to_aligned_track(from_aligned_track(track), asset_id="song.mp3") == track
True
```

A store keeps what the document says, so the round trip is exact: the text on
one `aligned-text` annotation, and on each span’s body its `chars` and the
`id` of its parent’s annotation. A store that never held a track (a
`SubtitleBuilder` one) has neither, and an export works them out: the
parent is the innermost enclosing span of a coarser level, and the text is the
lines joined by newlines (else the words, or the syllables, joined by spaces),
a finer span being located, in order, in its parent’s range (ignoring case).
Spans come out in pre-order: a parent, then what it holds, siblings by start,
then text position (`chars`), then the longer first; the round trip is exact for a document in that order
(the validator does not require it, so another order comes back reordered).
A stored `parent_id` or `chars` an edit made inconsistent (a parent
deleted, a span moved) is dropped on export, not an error.

### Module Attributes

| [`LEVEL_TIERS`](_autosummary/lacing.tracks.aligned.html.md#lacing.tracks.aligned.LEVEL_TIERS)   | The tier each level lives on in a store.                  |
|----------------------------------------------------------------|-----------------------------------------------------------|
| [`TEXT_TIER`](_autosummary/lacing.tracks.aligned.html.md#lacing.tracks.aligned.TEXT_TIER)     | The tier of the one annotation that holds a track's text. |

### Functions

| [`from_aligned_track`](_autosummary/lacing.tracks.aligned.html.md#lacing.tracks.aligned.from_aligned_track)(track[, store, rate, ...])   | The track as annotations in `store` (a new `MemoryStore` by default).   |
|--------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| [`to_aligned_track`](_autosummary/lacing.tracks.aligned.html.md#lacing.tracks.aligned.to_aligned_track)(store, \*, asset_id[, ...])    | The spans of `store` about `asset_id` as a wire document.               |

### lacing.tracks.aligned.LEVEL_TIERS *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= {'line': 'lines', 'phone': 'phones', 'section': 'sections', 'syllable': 'syllables', 'word': 'words'}*

The tier each level lives on in a store.

### lacing.tracks.aligned.TEXT_TIER *= 'text'*

The tier of the one annotation that holds a track’s text.

### lacing.tracks.aligned.from_aligned_track(track, store=None, `*`, rate=1000, attribution='anonymous', tiers={'line': 'lines', 'phone': 'phones', 'section': 'sections', 'syllable': 'syllables', 'word': 'words'}, text_tier='text')

The track as annotations in `store` (a new `MemoryStore` by default).

One tier per level present (`tiers` names them, each `INCLUDED_IN` the
nearest coarser level present; a tier the store already has is kept), and
one annotation on `text_tier` holding the text. Millisecond times become
`RationalTime` at `rate`, which must hold a millisecond exactly (else
`LossyTimeConversionError`). One track per asset: a store that already
holds one for `track.asset_id` raises `ValueError`.

* **Return type:**
  [`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)

### lacing.tracks.aligned.to_aligned_track(store, `*`, asset_id, language=None, quantize=None)

The spans of `store` about `asset_id` as a wire document.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – A store with aligned-span annotations (what
    [`from_aligned_track()`](_autosummary/lacing.tracks.aligned.html.md#lacing.tracks.aligned.from_aligned_track) writes) and/or the sections, lines and
    words of a `SubtitleBuilder` (read as `imported` times, with
    the generator as source, since the builder does not say whether
    they were measured).
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The media whose annotations to export.
  * **language** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – BCP 47 tag for the document; defaults to the stored text’s.
  * **quantize** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[`'round'`, `'floor'`, `'ceil'`]]) – `None` (the default) raises `LossyTimeConversionError`
    for a time that is not a whole millisecond; `"round"` (ties to
    even, unlike JavaScript’s `Math.round`), `"floor"` or
    `"ceil"` quantizes it.
* **Return type:**
  [`AlignedTrackV1`](_autosummary/lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedTrackV1)


# _autosummary/lacing.tracks.subtitle.html.md

# lacing.tracks.subtitle

Subtitle / lyric / caption tracks — the (sections, lines, words) trio.

`SubtitleBuilder` lets callers add sections, lines, and words to a
store with float seconds and a single `asset_id`, instead of
hand-rolling `Annotation` / `MediaRef` / `Provenance` /
`TimeInterval`. `SubtitleTrack` provides matching read-side
convenience: `lines_in(window)`, `words_in(window)`,
`sections_covering(t)`.

Body schemas are conventional URIs:

- `annot://schema/song-section/v1` — `{label, title?, energy?, mood?}`
- `annot://schema/lyric-line/v1` — `{text, line_index?, section?}`
- `annot://schema/word/v1` — `{text, line_index?, confidence?}`, the
  : built-in strict [`lacing.bodies.word`](_autosummary/lacing.bodies.word.html.md#module-lacing.bodies.word) schema, registered on import.

All three are built-in body schemas ([`lacing.bodies`](_autosummary/lacing.bodies.html.md#module-lacing.bodies)), registered on
import. Sections and lines are permissive (a caller’s `extra=` keys are
kept); `word/v1` is strict, so wherever bodies are validated
(`validate_body`, the server) a word’s `extra=` keys must be fields of that
schema: use [`SubtitleBuilder.add()`](_autosummary/lacing.tracks.subtitle.html.md#lacing.tracks.subtitle.SubtitleBuilder.add) with your own URI for anything else.

Quick start:

```default
from lacing import MemoryStore
from lacing.tracks.subtitle import SubtitleBuilder, SubtitleTrack

store = MemoryStore()
with SubtitleBuilder(store, asset_id="song/audio.mp3") as b:
    b.section("intro", 0.0, 12.5)
    b.line("I came down to the river", 12.5, 16.2,
           section="verse_1", words=[
               ("I",     12.5, 12.7),
               ("came",  12.7, 13.0),
               ("down",  13.0, 13.3),
           ])

track = SubtitleTrack(store, asset_id="song/audio.mp3")
chorus_lines = track.lines_in(35.0, 55.0)
section_at_42 = track.sections_covering(42.0)
```

### Module Attributes

| [`BUILT_IN_BODY_SCHEMAS`](_autosummary/lacing.tracks.subtitle.html.md#lacing.tracks.subtitle.BUILT_IN_BODY_SCHEMAS)   | an inline reference for callers building outside the builder.                                                                                           |
|--------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`SUBTITLE_BODY_MODELS`](_autosummary/lacing.tracks.subtitle.html.md#lacing.tracks.subtitle.SUBTITLE_BODY_MODELS)    | The section and line schemas, registered on import of [`lacing.bodies`](_autosummary/lacing.bodies.html.md#module-lacing.bodies) (lacing#144). |

### Functions

| [`register_subtitle_schemas`](_autosummary/lacing.tracks.subtitle.html.md#lacing.tracks.subtitle.register_subtitle_schemas)()   | Deprecated no-op: the section, line and word schemas are built-in bodies, registered when this module (or [`lacing.bodies`](_autosummary/lacing.bodies.html.md#module-lacing.bodies)) is imported.   |
|--------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|

### Classes

| [`SubtitleBuilder`](_autosummary/lacing.tracks.subtitle.html.md#lacing.tracks.subtitle.SubtitleBuilder)(store, \*, asset_id[, rate, ...])   | Builder for `(sections, lines, words)` tiers over one asset.   |
|------------------------------------------------------------------------------------------------------|----------------------------------------------------------------|
| [`SubtitleTrack`](_autosummary/lacing.tracks.subtitle.html.md#lacing.tracks.subtitle.SubtitleTrack)(store, \*, asset_id[, rate])          | Read-side facade for `(sections, lines, words)` over an asset. |

### lacing.tracks.subtitle.BUILT_IN_BODY_SCHEMAS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]]* *= {'annot://schema/lyric-line/v1': {'line_index': 0, 'section': 'verse_1', 'text': 'I came down to the river'}, 'annot://schema/song-section/v1': {'energy': 'medium', 'label': 'verse_1', 'mood': 'wistful', 'title': 'verse 1'}, 'annot://schema/word/v1': {'confidence': 0.94, 'line_index': 0, 'text': 'river'}}*

an inline reference for
callers building outside the builder. Each validates against its built-in
schema.

* **Type:**
  *Mapping* of body URI → minimal example body

### lacing.tracks.subtitle.SUBTITLE_BODY_MODELS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [type](https://docs.python.org/3/builtins/functions.html#type)[BaseModel]]* *= {'annot://schema/lyric-line/v1': <class 'lacing.bodies.lyric_line.LyricLineBodyV1'>, 'annot://schema/song-section/v1': <class 'lacing.bodies.song_section.SongSectionBodyV1'>}*

The section and line schemas, registered on import of [`lacing.bodies`](_autosummary/lacing.bodies.html.md#module-lacing.bodies)
(lacing#144). Words use the built-in `word/v1` schema. Kept for callers of
the 0.0.8x API; `lacing.schema.get_body_schema(uri)` is the general lookup.

### *class* lacing.tracks.subtitle.SubtitleBuilder(store, `*`, asset_id, rate=1000, was_generated_by='processor:lacing.tracks.subtitle', was_attributed_to='lacing', ensure_tiers=True)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Builder for `(sections, lines, words)` tiers over one asset.

The builder is a context manager *only as a convenience*; it has no
transactional semantics. Calling `.section()` / `.line()` /
`.word()` writes immediately, in the order given.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Any `IntervalAnnotationStore` (memory, sqlite, postgres).
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The `MediaRef.asset_id` to attach every annotation
    to. Typically a path or content-hash of the audio file.
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Tick rate for time intervals. Defaults to 1000 (ms).
  * **was_generated_by** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `Provenance.was_generated_by`. Defaults to
    `"processor:lacing.tracks.subtitle"`.
  * **was_attributed_to** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `Provenance.was_attributed_to`.
  * **ensure_tiers** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True (default), creates the three tiers if
    they don’t exist. Pass False if your store uses different
    tier names and you’ve created them yourself.

#### add(`*`, tier, body_schema_uri, body, start_s, end_s)

Add an annotation to `tier` with explicit schema/body.

* **Return type:**
  `_BuiltAnnotation`

#### line(text, start_s, end_s, `*`, line_index=None, section='', words=(), extra=None)

Add a lyric line. `words` is an optional list of
`(text, start, end)` or `(text, start, end, confidence)`
tuples that will be inserted on the `words` tier.

* **Return type:**
  `_BuiltAnnotation`

#### section(label, start_s, end_s, `*`, title='', energy='', mood='', extra=None)

Add a song section.

* **Return type:**
  `_BuiltAnnotation`

#### word(text, start_s, end_s, `*`, line_index=None, confidence=None, extra=None)

Add one word. `confidence` goes in the body and on the envelope
(`Annotation.confidence`, which `low_confidence_review` reads).

* **Return type:**
  `_BuiltAnnotation`

### *class* lacing.tracks.subtitle.SubtitleTrack(store, `*`, asset_id, rate=1000)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Read-side facade for `(sections, lines, words)` over an asset.

Methods take `float` seconds; conversions to `RationalTime` are
handled internally. Returned annotations are sorted by start time.

* **Parameters:**
  * **store** ([`IntervalAnnotationStore`](_autosummary/lacing.store.base.html.md#lacing.store.base.IntervalAnnotationStore)) – Any `IntervalAnnotationStore`.
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – When set, query results are filtered to annotations
    whose `MediaRef.asset_id` equals this value. Pass
    `None` to ignore asset filtering (rarely what you want).
  * **rate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Tick rate used to build query intervals.

#### all_lines()

Return every line annotation.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### all_sections()

Return every section annotation.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### all_words()

Return every word annotation.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### lines_in(start_s, end_s)

Lines that overlap `[start_s, end_s]`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### sections_covering(t)

Sections whose interval contains `t` (typically one).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

#### words_in(start_s, end_s)

Words that overlap `[start_s, end_s]`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Annotation`](_autosummary/lacing.model.html.md#lacing.model.Annotation)]

### lacing.tracks.subtitle.register_subtitle_schemas()

Deprecated no-op: the section, line and word schemas are built-in bodies,
registered when this module (or [`lacing.bodies`](_autosummary/lacing.bodies.html.md#module-lacing.bodies)) is imported.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/lacing.worker.html.md

# lacing.worker

Optional Arq integration — queue processors through Redis.

This module imports `arq` only when needed, so it’s safe to import
even without `[arq]` installed. The actual `WorkerSettings` class is
constructed lazily by [`build_worker_settings()`](_autosummary/lacing.worker.html.md#lacing.worker.build_worker_settings).

Usage:

```default
# In a worker process — assumes Redis is running.
import asyncio
from lacing.worker import build_worker_settings
from arq import run_worker

settings = build_worker_settings(
    store_factory=lambda: SqliteStore("project.annot", check_same_thread=False),
    oplog_factory=lambda: SqliteOpLog("project.annot.oplog", check_same_thread=False),
)
run_worker(settings)

# In your app — enqueue a processor:
from arq.connections import create_pool, RedisSettings

redis = await create_pool(RedisSettings())
await redis.enqueue_job(
    "run_processor",
    "low_confidence_review",
    threshold=0.4,
)
```

For testing and small-scale work, prefer [`lacing.processors.run_sync()`](_autosummary/lacing.processors.html.md#lacing.processors.run_sync)
— it runs the same registered processor in the current event loop with
no Redis needed.

### Functions

| [`build_worker_settings`](_autosummary/lacing.worker.html.md#lacing.worker.build_worker_settings)(\*, store_factory, ...)   | Build an Arq `WorkerSettings` class with lacing processors registered.   |
|--------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|

### lacing.worker.build_worker_settings(`*`, store_factory, oplog_factory, redis_settings=None)

Build an Arq `WorkerSettings` class with lacing processors registered.

* **Parameters:**
  * **store_factory** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]) – Zero-arg callable returning a fresh
    `IntervalAnnotationStore` (per-job; processors mutate it).
  * **oplog_factory** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]) – Zero-arg callable returning a fresh `OpLog`.
  * **redis_settings** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Optional `arq.connections.RedisSettings`.
* **Return type:**
  [`type`](https://docs.python.org/3/builtins/functions.html#type)
* **Returns:**
  A class suitable for `arq.run_worker(...)`.


# ai-agents.html.md

# For AI agents

`lacing` ships artifacts for coding agents alongside its code. This page lists
them, says where each lives in the repository, and points at the
machine-readable copies of this documentation.

## Skills

Skills are folders holding a `SKILL.md` (the [Agent Skills](https://agentskills.io) format): a description that tells an agent when to use it and a body with the procedure. Install one into your agent with `gh skill` (any host: `--agent claude-code`, `copilot`, `cursor`, `codex`, `gemini`), or use the copy bundled in the wheel.

### `lacing-adapter-authoring`

Use when adding, modifying, or reviewing an I/O format adapter for lacing — Praat TextGrid, ELAN EAF, WebVTT, JAMS, Label Studio JSON, W3C Web Annotation, OpenTimelineIO, CoNLL, brat standoff, SubRip, TTML, CSV, or any new format. Triggers on “add a … adapter”, “import/export … format”, “support … in lacing”, “round-trip … format”, or any work under lacing/adapters/. Encodes the plugin contract, the round-trip test pattern, license-checking the underlying parser, schema URI conventions, and the common pitfalls (offset invalidation, rate mismatch, lossy round-trips).

Source: [`.claude/skills/lacing-adapter-authoring`](https://github.com/reeleehq/lacing/tree/HEAD/.claude/skills/lacing-adapter-authoring).

### `lacing-architecture`

Use when starting any non-trivial work on the lacing package — adding modules, designing APIs, choosing dependencies, planning a new feature, or making architectural decisions. Triggers on tasks like “implement X in lacing”, “design the Y component”, “add support for Z format”, “where should this code go”, or any edit under lacing/ or lacing-ui/. Loads the ten non-negotiables, the package decomposition, and pointers to the design docs.

Source: [`.claude/skills/lacing-architecture`](https://github.com/reeleehq/lacing/tree/HEAD/.claude/skills/lacing-architecture).

### `lacing-schema-codegen`

Use when modifying lacing’s data model, body schemas, or the Pydantic→JSON-Schema→Zod codegen pipeline. Triggers on edits to lacing/model.py, lacing/schema.py, lacing/tier.py, body_schema_uri, schema migrations, schema versioning, or anything in lacing-ui/src/types/generated/ or src/domain/envelope.ts that mirrors a Python type. Encodes the single-source-of-truth rule (Pydantic v2 is SoT), the additive-by-default versioning rule, the migration-registration pattern, and the codegen wiring (lacing-ui’s `npm run codegen` via scripts/codegen.mjs, CI-freshness-gated).

Source: [`.claude/skills/lacing-schema-codegen`](https://github.com/reeleehq/lacing/tree/HEAD/.claude/skills/lacing-schema-codegen).

### `lacing-time-and-intervals`

Use when writing or reviewing any code in the lacing project that touches time, intervals, durations, rates, frame numbers, sample positions, timestamps, or interval queries. Triggers on `RationalTime`, `TimeInterval`, `fractions.Fraction`, `intervaltree`, Allen relations (overlap/during/meets/before), interval boundaries, half-open ranges, snapping, or any conversion between seconds/ticks/frames/samples. Catches the most common landmines: float drift, closed-vs-open boundaries, mixed rates, and ad-hoc overlap predicates.

Source: [`.claude/skills/lacing-time-and-intervals`](https://github.com/reeleehq/lacing/tree/HEAD/.claude/skills/lacing-time-and-intervals).

## Instruction files

Files agents read before working in this repository.

- [`CLAUDE.md`](https://github.com/reeleehq/lacing/tree/HEAD/CLAUDE.md): read by Claude Code

## Machine-readable documentation

This site publishes the same documentation in forms that fit an agent’s context window:

- [`llms.txt`](https://reeleehq.github.io/lacing/llms.txt): an index of every page with a one-line description ([llms.txt](https://llmstxt.org) format)
- [`lacing.md`](https://reeleehq.github.io/lacing/lacing.md): the whole documentation as one Markdown file
- `<page>.html.md`: a rendered Markdown twin of every page, advertised from each page’s `<head>` with `<link rel="alternate" type="text/markdown">`
- [`objects.inv`](https://reeleehq.github.io/lacing/objects.inv): the Sphinx inventory: a symbol-to-URL index (`sphobjinv convert plain objects.inv -`)


# about-this-build.html.md

# About this build

This documentation was built on **2026-12-23 02:02 UTC** from commit 7760c68 on branch main, for **lacing 0.0.154** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 7760c68d6d84a68df2273d09d223a92ced47082b |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/lacing       |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/lacing                                                               |
| Run          | 51223665729                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 7760c68d6d84a68df2273d09d223a92ced47082b (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.26  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                                         |
|---------------|-----------------------------------------|
| theme         | auto (Sphinx theme pydata_sphinx_theme) |
| accent        | #006e59                                 |
| api_generator | autosummary                             |
| ignore        | tests/, scrap/, examples/               |
| agent_outputs | true                                    |
| aggregates    | md                                      |
| ai_artifacts  | true                                    |

## Package on PyPI

Latest release: 0.0.154, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/lacing && cd lacing
git checkout 7760c68d6d84a68df2273d09d223a92ced47082b
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).


