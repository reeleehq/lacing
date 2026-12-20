# lacing.artifact_store

Artifact store — a metadata catalog and a blob store behind one facade.

An [`Artifact`](lacing.artifact.html.md#lacing.artifact.Artifact) describes a generated file; this module
*persists* artifacts. It is the storage layer that `reelee` (and any other
producer) builds on so artifacts survive a process restart and are reachable
from another machine — not just from the browser tab that generated them.

## Design

The store keeps **three concerns separate** (see
`misc/docs/Artifact Store Architecture — design notes.md`):

- **Data organization** — artifacts are *physically flat*: a **catalog**
  (`id -> record`) holds metadata, a **blob store** (`content_hash ->
  bytes`) holds the heavy bytes. Neither key encodes ownership or grouping.
- **Infrastructure mapping** — [`ArtifactStore`](#lacing.artifact_store.ArtifactStore) is a thin *facade* that
  composes two **injected** key-value stores. The backing stores are ordinary
  `MutableMapping` objects, so the backend swaps (in-memory -> filesystem ->
  object store) by dependency injection, with no change to callers.
- **Access calculus** — deliberately *absent here*. [`ArtifactStore`](#lacing.artifact_store.ArtifactStore) is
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

| [`content_hash_of`](#lacing.artifact_store.content_hash_of)(record)                           | The content hash naming `record`'s bytes in the blob store, if it has one.                                                                        |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------|
| [`keep_rights`](#lacing.artifact_store.keep_rights)(record, previous, \*[, content_hash]) | `record`, carrying forward the `rights` of the record it replaces when it states none for the same bytes (lacing#60; the choice is in lacing#94). |
| [`resolve_in_mall`](#lacing.artifact_store.resolve_in_mall)(ref, mall, \*, default_store)     | What `ref` names in `mall` (store names -> [`ArtifactStore`](#lacing.artifact_store.ArtifactStore)).                                       |

### Classes

| [`ArtifactStore`](#lacing.artifact_store.ArtifactStore)(catalog[, blobs, on_write, ...])    | Facade over an artifact `catalog` and an optional `blobs` store.                     |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------|
| [`ResolvedArtifact`](#lacing.artifact_store.ResolvedArtifact)(key, record, content_hash, data) | What [`ArtifactStore.resolve()`](#lacing.artifact_store.ArtifactStore.resolve) found. |

### *class* lacing.artifact_store.ArtifactStore(catalog, blobs=None, \*, on_write=<function keep_rights>, content_hash_of=<function content_hash_of>)

Bases: [`MutableMapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.MutableMapping)

Facade over an artifact `catalog` and an optional `blobs` store.

The object *is* a `MutableMapping[str, record]` over the catalog —
`store[artifact_id]`, iteration, `len`, `get`, `clear` and the
rest of the mapping surface all act on artifact **metadata records**. The
heavier byte operations ([`put_blob()`](#lacing.artifact_store.ArtifactStore.put_blob), [`get_blob()`](#lacing.artifact_store.ArtifactStore.get_blob),
[`has_blob()`](#lacing.artifact_store.ArtifactStore.has_blob)) are rich methods that are deliberately *not* squeezed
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
    containment check, so go through [`delete_blob()`](#lacing.artifact_store.ArtifactStore.delete_blob) and
    [`iter_blobs()`](#lacing.artifact_store.ArtifactStore.iter_blobs) (and the read methods) rather than touching
    `store.blobs` directly (lacing#55).
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Keyword-only. `on_write(record, previous) -> record`, the
    policy every catalog write through the facade (`store[k] = r`,
    [`save()`](#lacing.artifact_store.ArtifactStore.save), `update`) passes through. `previous()` reads the
    record being replaced: `None` for a new key; it raises
    `ValueError` when that record cannot be read (it may hold rights,
    so delete it to write over it). The default,
    [`keep_rights()`](#lacing.artifact_store.keep_rights), keeps the `rights` of a record replaced by a
    rights-less one for the same bytes (lacing#60); `None` writes
    records as given (last write wins). The default policy matches
    records by the store’s `content_hash_of`; a policy that wraps
    [`keep_rights()`](#lacing.artifact_store.keep_rights) passes it on itself (`content_hash=`). Writes straight to
    `catalog` bypass it.
  * **content_hash_of** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – Keyword-only. `content_hash_of(record) -> str | None`, how
    the store reads the blob hash a record names. [`resolve()`](#lacing.artifact_store.ArtifactStore.resolve),
    [`count_refs()`](#lacing.artifact_store.ArtifactStore.count_refs) and the default `on_write` ([`keep_rights()`](#lacing.artifact_store.keep_rights))
    all use it. Defaults to [`content_hash_of()`](#lacing.artifact_store.content_hash_of); [`from_sql()`](#lacing.artifact_store.ArtifactStore.from_sql)
    sets it from its `content_hash_of` argument, so the store and
    its `content_hash` column agree.

Construct one with [`in_memory()`](#lacing.artifact_store.ArtifactStore.in_memory) or [`from_directory()`](#lacing.artifact_store.ArtifactStore.from_directory) rather than
wiring the backing stores by hand, unless you are injecting a custom
backend.

#### blob_location(content_hash)

Resolve the cheapest *servable* location for a blob — without
reading its bytes. The capability the HTTP layer probes to serve a
blob the most efficient way, generalizing [`blob_path()`](#lacing.artifact_store.ArtifactStore.blob_path) so
filesystem / S3 / R2 backends all answer one probe:

- **object-store** backends (S3/R2) that expose a presigned-URL
  capability — a `url_for(content_hash)` callable — return a \*\*URL
  string\*\*, so the caller can 302-redirect and let the object store
  serve the bytes (and HTTP `Range`) directly, off the app process;
- **filesystem** backends return a local **Path** (see
  [`blob_path()`](#lacing.artifact_store.ArtifactStore.blob_path)) so the caller hands the OS the file (Range free);
- everything else (plain `dict`, or a missing blob) returns
  `None` — the cue to fall back to [`iter_blob()`](#lacing.artifact_store.ArtifactStore.iter_blob) streaming.

Callers treat `None` as “stream it”, not as an error.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### blob_path(content_hash)

Return the local filesystem path of the blob, or `None`.

The store’s blob backend is opaque (any `MutableMapping`), but some
backends — notably the filesystem-backed `dol.Files` produced by
[`from_directory()`](#lacing.artifact_store.ArtifactStore.from_directory) — store each blob as one file under a known
root directory. This method exposes that path *when available*, so a
caller (e.g. a FastAPI route serving video) can hand the OS the file
descriptor and let it answer HTTP `Range` requests directly. It
returns `None` for:

- blob stores without a `rootdir` attribute (e.g. plain `dict`,
  object-store backends — callers should fall back to
  [`iter_blob()`](#lacing.artifact_store.ArtifactStore.iter_blob));
- blobs that are not present.
- a `content_hash` that does not resolve to a path *inside*
  `rootdir` (path traversal, e.g. `"../../etc/passwd"` or an
  absolute path, or a same-named symlink pointing outside the
  store) — refused rather than served (lacing#50).

Callers must treat `None` as the cue to use the streaming read
path, not as an error. Deleting and listing blobs have contained
counterparts too ([`delete_blob()`](#lacing.artifact_store.ArtifactStore.delete_blob), [`iter_blobs()`](#lacing.artifact_store.ArtifactStore.iter_blobs)), and the
[`from_directory()`](#lacing.artifact_store.ArtifactStore.from_directory) catalog confines artifact ids the same way
(lacing#55).

The containment check is *point-in-time*: the returned path is the
fully resolved, symlink-free location of a regular file that was
inside `rootdir` when checked. The caller opens it later, by name,
so if untrusted parties can write into `rootdir` itself, open it
with `O_NOFOLLOW` — or serve via [`iter_blob()`](#lacing.artifact_store.ArtifactStore.iter_blob), which reads
through a descriptor and has no such window.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### content_hash_of()

The content hash naming `record`’s bytes in the blob store, if it has one.

Its `asset_id` (a [`lacing.Artifact`](lacing.html.md#lacing.Artifact)) when that is a string, else its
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
[`blob_location()`](#lacing.artifact_store.ArtifactStore.blob_location) probing a blob store for `url_for`): a catalog
backend that can answer the count cheaply — the SQL catalog from
[`from_sql()`](#lacing.artifact_store.ArtifactStore.from_sql), via an indexed `content_hash` column — exposes a
`refcount_by_content_hash` callable, and this method uses it so the
count is **one indexed query, not a full catalog scan**. Any other
catalog (dict, `Files`) falls back to scanning every record. The
facade is unchanged either way; only the speed differs. The scan reads
each record’s hash with the store’s `content_hash_of`, the accessor
[`from_sql()`](#lacing.artifact_store.ArtifactStore.from_sql) also fills its column with, so both agree.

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
a key is deleted only if [`has_blob()`](#lacing.artifact_store.ArtifactStore.has_blob) would say it exists — a
regular file that resolves inside `rootdir` (see
`_ContainedDirStore`, the same gate the catalog of
[`from_directory()`](#lacing.artifact_store.ArtifactStore.from_directory) uses). A key that escapes (`..`, an absolute path, a
NUL, a symlink pointing outside) raises `KeyError` exactly like a
missing blob, as does any key with a `..` segment, and nothing
outside the root is touched. The deletion itself is delegated to the
backend’s own `__delitem__` on the key as given (normalised), so the
backend’s delete policy (e.g. `dol.Files` moving files to the
trash) is unchanged, and deleting an in-root symlink removes the
link, never the blob it points at.

The check is point-in-time, like [`blob_path()`](#lacing.artifact_store.ArtifactStore.blob_path): a party that can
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

A thin convenience over [`from_s3()`](#lacing.artifact_store.ArtifactStore.from_s3) (blobs) and [`from_sql()`](#lacing.artifact_store.ArtifactStore.from_sql)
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
  * **s3_kwargs** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Extra kwargs forwarded to [`from_s3()`](#lacing.artifact_store.ArtifactStore.from_s3) (credentials,
    `endpoint_url` for R2/MinIO/Supabase, `region_name`, …).
  * **sql_kwargs** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Extra kwargs forwarded to [`from_sql()`](#lacing.artifact_store.ArtifactStore.from_sql)
    (`content_hash_of`, SQLAlchemy engine kwargs, …).
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](#lacing.artifact_store.ArtifactStore)).
* **Return type:**
  [`ArtifactStore`](#lacing.artifact_store.ArtifactStore)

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
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](#lacing.artifact_store.ArtifactStore)).
  * **create** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Lay out `catalog/` and `blobs/` now (the default).
    `False` makes nothing until the first write, so a host that
    opens stores over many roots leaves no empty folders behind
    (lacing#155): a missing folder reads as empty, each write
    makes the folder it needs, and a failed write removes it
    again. `store.blobs` is then a `dol.mk_dirs_if_missing`
    store, so a raw nested key (`store.blobs["a/b"]`) makes
    `blobs/a/`; keys leaving `blobs/` are still refused.
* **Return type:**
  [`ArtifactStore`](#lacing.artifact_store.ArtifactStore)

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
immutable, dedup-friendly, forever-cacheable keys. [`blob_location()`](#lacing.artifact_store.ArtifactStore.blob_location)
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
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](#lacing.artifact_store.ArtifactStore)).
  * **\*\*s3_kwargs** – Forwarded to `s3dol.s3_store` — `endpoint_url`
    (set for R2 / MinIO / Supabase), `region_name`, `profile`,
    `credentials`, `preset`, `anon`, `on_missing_bucket`.
    The pre-v1 spellings (`aws_access_key_id` /
    `aws_secret_access_key` / `aws_session_token` /
    `profile_name` / `make_bucket`) are still accepted and
    translated, with a `DeprecationWarning`.
* **Return type:**
  [`ArtifactStore`](#lacing.artifact_store.ArtifactStore)

Requires `s3dol>=1` (and `boto3`) — imported lazily so the
dependency is only needed when this constructor is used.

#### *classmethod* from_sql(uri, \*, blobs=None, record_type=<class 'lacing.artifact.Artifact'>, collection_name='artifact_catalog', content_hash_of=None, on_write=<function keep_rights>, create_content_hash_index=True, \*\*db_kwargs)

An ArtifactStore with a **SQL-backed catalog** (durable, queryable)
via `sqldol` — the SQL counterpart of [`from_s3()`](#lacing.artifact_store.ArtifactStore.from_s3)’s object store.

The catalog row schema is deliberately minimal and **vendor-neutral**:
one `TEXT` column holds the record serialized exactly as
[`from_directory()`](#lacing.artifact_store.ArtifactStore.from_directory) serializes it (`record.model_dump_json` out,
`record_type.model_validate_json` in), and one indexed `content_hash`
column carries the record’s blob hash so the GC reference count
([`count_refs()`](#lacing.artifact_store.ArtifactStore.count_refs)) and the holder of pinned bytes whose key moved
([`resolve()`](#lacing.artifact_store.ArtifactStore.resolve)) are each a single indexed query rather than a full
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
persistence; see [`from_aws()`](#lacing.artifact_store.ArtifactStore.from_aws) for the common S3 + SQL pairing).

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
    [`ArtifactStore`](#lacing.artifact_store.ArtifactStore)), so [`resolve()`](#lacing.artifact_store.ArtifactStore.resolve), [`count_refs()`](#lacing.artifact_store.ArtifactStore.count_refs)
    and [`keep_rights()`](#lacing.artifact_store.keep_rights) read the same hash as the column.
  * **on_write** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`BaseModel`, [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], `BaseModel` | [`None`](https://docs.python.org/3/builtins/constants.html#None)]], `BaseModel`] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The write policy (see [`ArtifactStore`](#lacing.artifact_store.ArtifactStore)).
  * **create_content_hash_index** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Create the `content_hash` index on open
    (best-effort, `IF NOT EXISTS`). Pass `False` where the index
    is managed out of band, e.g. built `CONCURRENTLY` on a large
    Postgres table, which a plain build would lock for writes.
  * **\*\*db_kwargs** – Forwarded to `sqldol.SQLAlchemyStore` /
    SQLAlchemy’s `create_engine` (e.g. `connect_args`,
    `pool_size`).
* **Return type:**
  [`ArtifactStore`](#lacing.artifact_store.ArtifactStore)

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

On a filesystem-backed store this is exactly “would [`get_blob()`](#lacing.artifact_store.ArtifactStore.get_blob)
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
[`ArtifactStore`](#lacing.artifact_store.ArtifactStore)).

* **Return type:**
  [`ArtifactStore`](#lacing.artifact_store.ArtifactStore)

#### index()

Return the whole catalog as a plain dict (e.g. for UI hydration).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), `BaseModel`]

#### interrupted_writes()

The staging files of writes that never finished (lacing#104, #118).

[`put_blob_stream()`](#lacing.artifact_store.ArtifactStore.put_blob_stream) (and so [`put_blob()`](#lacing.artifact_store.ArtifactStore.put_blob)) stages into a hidden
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

The streaming counterpart to [`get_blob()`](#lacing.artifact_store.ArtifactStore.get_blob) — what an HTTP response
body iterates over when serving a large blob without holding it all
in process memory. The default implementation reads the whole blob
via [`get_blob()`](#lacing.artifact_store.ArtifactStore.get_blob) and re-chunks it; a filesystem-backed store can
be swapped for a true streaming reader without changing this API.

* **Raises:**
  [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – no blob exists for `content_hash`.
* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes)]

#### iter_blobs()

Yield the content hash (key) of every blob in the blob store.

The contained counterpart of `iter(store.blobs)` (lacing#55). On a
filesystem-backed store it yields exactly the keys [`has_blob()`](#lacing.artifact_store.ArtifactStore.has_blob)
accepts — regular files inside `rootdir` — and never descends into
a symlinked directory (`dol.Files` does, so its listing can yield
files that live outside the root, or loop on a symlink cycle).
Hidden entries are skipped, as `dol.Files` skips them, which also
keeps the in-flight staging files of [`put_blob_stream()`](#lacing.artifact_store.ArtifactStore.put_blob_stream) (dol’s
hidden `.<name>.<hex>.tmp`, or an older version’s `.blob-*.part`)
out of the listing.

Yields nothing when no blob store is configured; other backends are
iterated as they are.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### on_write(previous, \*, content_hash=<function content_hash_of>)

`record`, carrying forward the `rights` of the record it replaces when
it states none for the same bytes (lacing#60; the choice is in lacing#94).

[`ArtifactStore`](#lacing.artifact_store.ArtifactStore)’s default `on_write` policy. Identical bytes carry
the same third-party obligations whoever records them again, and
`rights is None` reads as “we made this”, so a rights-less re-record must
not erase them. An explicit `rights` replaces the old one; other bytes
(another [`content_hash_of()`](#lacing.artifact_store.content_hash_of)) do not inherit; to clear rights on
purpose, delete the record first.

`previous` is called only when a carry is possible: `record` is a
pydantic model with a `rights` field set to `None` and a content hash.
Anything else (a dict, a record without `rights`, a record filed before
its bytes exist) is returned as given, without reading the catalog. A
rights-less record *with* a content hash costs one catalog read. The
guarantee holds for one writer at a time: the read and the write are not
atomic. `content_hash` reads a record’s hash (as the default policy,
[`ArtifactStore`](#lacing.artifact_store.ArtifactStore) passes its own `content_hash_of`).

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
whose bytes went bad on disk; [`verify_blobs()`](#lacing.artifact_store.ArtifactStore.verify_blobs) finds such a blob
and [`repair_blob()`](#lacing.artifact_store.ArtifactStore.repair_blob) rewrites it. Its file mode is kept too.
Delegates to [`put_blob_stream()`](#lacing.artifact_store.ArtifactStore.put_blob_stream) so there is one write path for new
blobs, and therefore one atomicity story (lacing#25); [`repair_blob()`](#lacing.artifact_store.ArtifactStore.repair_blob), which
overwrites a bad one, goes through the same dol write path.

* **Raises:**
  [**RuntimeError**](https://docs.python.org/3/builtins/exceptions.html#RuntimeError) – no blob store is configured.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### put_blob_stream(chunks)

Stream `chunks` content-addressed; return their SHA-256 hash.

The streaming-friendly counterpart to [`put_blob()`](#lacing.artifact_store.ArtifactStore.put_blob) — callers hand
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
  went bad ([`repair_blob()`](#lacing.artifact_store.ArtifactStore.repair_blob) does) nor resets its file mode.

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
be held in memory, as for [`put_blob_stream()`](#lacing.artifact_store.ArtifactStore.put_blob_stream)). It must hash to
`content_hash` (`ValueError` otherwise, nothing written; an iterable is only checked
when a write happens), so a repair can only ever put back the right bytes. Returns `False` when the stored blob already hashes
to its name (nothing written, a chunk iterable is not consumed), `True` when it
was missing or corrupt and has been rewritten. On a filesystem store the rewrite
goes through the one write path of [`put_blob_stream()`](#lacing.artifact_store.ArtifactStore.put_blob_stream)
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

`ref` is an [`lacing.ArtifactRef`](lacing.html.md#lacing.ArtifactRef) or its text. Its `store` is not
consulted: this store is the one it names. References spanning a mall go
through [`resolve_in_mall()`](#lacing.artifact_store.resolve_in_mall), which picks the store first.

Unpinned, it reads the record at `ref.key` and the bytes its content
hash names (the store’s `content_hash_of`). Pinned, it reads the pinned bytes
even when the key has since been saved with other content or removed. A
pin is the store’s content hash: the SHA-256 hex digest of the bytes, as
[`save()`](#lacing.artifact_store.ArtifactStore.save) and [`put_blob()`](#lacing.artifact_store.ArtifactStore.put_blob) compute it. The record is the one at
the key if it still holds those bytes, else the first other record that
does, else `None`. That other record comes from one indexed lookup
when the catalog offers it (the SQL catalog of [`from_sql()`](#lacing.artifact_store.ArtifactStore.from_sql)), else
from a scan of the catalog.

With `read=False` it only checks that the bytes exist
([`has_blob()`](#lacing.artifact_store.ArtifactStore.has_blob)) and leaves `data` as `None`, so a caller that
streams (a video, say) can use [`iter_blob()`](#lacing.artifact_store.ArtifactStore.iter_blob) or [`blob_path()`](#lacing.artifact_store.ArtifactStore.blob_path)
on `content_hash`. That mode does **not** check the bytes against the
pin; with `read=True` a pinned read does.

* **Raises:**
  * [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – no record at the key (unpinned), a record with no content
        yet, no blob store (`blobs=None`), or no bytes for the content.
  * [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – `ref` text is not a reference, the record at the key
        is damaged (unpinned; pydantic’s error), or the bytes read do
        not hash to the pin.
* **Return type:**
  [`ResolvedArtifact`](#lacing.artifact_store.ResolvedArtifact)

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
        [`from_directory()`](#lacing.artifact_store.ArtifactStore.from_directory)’s does) is asked first, so a refused
        id or record leaves no blob (lacing#160). Catalogs without one
        (dict, SQL, S3) refuse nothing a dry run could predict. A
        write that fails for another reason (a read-only folder, a full
        disk) still leaves the blob, which is content-addressed and so
        harmless to keep.

#### verify_blobs()

Yield the name of every blob whose bytes do not hash to that name.

The check plain reads skip (lacing#232): [`get_blob()`](#lacing.artifact_store.ArtifactStore.get_blob) serves what is
on disk, and [`put_blob()`](#lacing.artifact_store.ArtifactStore.put_blob) keeps a same-size blob already there
rather than rewriting it, so a flipped byte or a zero-filled file after
a power loss would otherwise go unnoticed until a pinned
[`resolve()`](#lacing.artifact_store.ArtifactStore.resolve). Re-hashes every entry listed by [`iter_blobs()`](#lacing.artifact_store.ArtifactStore.iter_blobs),
streaming a filesystem blob in chunks. Repair one with
[`repair_blob()`](#lacing.artifact_store.ArtifactStore.repair_blob).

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

What [`ArtifactStore.resolve()`](#lacing.artifact_store.ArtifactStore.resolve) found.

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

Its `asset_id` (a [`lacing.Artifact`](lacing.html.md#lacing.Artifact)) when that is a string, else its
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

[`ArtifactStore`](#lacing.artifact_store.ArtifactStore)’s default `on_write` policy. Identical bytes carry
the same third-party obligations whoever records them again, and
`rights is None` reads as “we made this”, so a rights-less re-record must
not erase them. An explicit `rights` replaces the old one; other bytes
(another [`content_hash_of()`](#lacing.artifact_store.content_hash_of)) do not inherit; to clear rights on
purpose, delete the record first.

`previous` is called only when a carry is possible: `record` is a
pydantic model with a `rights` field set to `None` and a content hash.
Anything else (a dict, a record without `rights`, a record filed before
its bytes exist) is returned as given, without reading the catalog. A
rights-less record *with* a content hash costs one catalog read. The
guarantee holds for one writer at a time: the read and the write are not
atomic. `content_hash` reads a record’s hash (as the default policy,
[`ArtifactStore`](#lacing.artifact_store.ArtifactStore) passes its own `content_hash_of`).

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

What `ref` names in `mall` (store names -> [`ArtifactStore`](#lacing.artifact_store.ArtifactStore)).

The store is the one `ArtifactRef.locate()` picks; the rest is that
store’s [`ArtifactStore.resolve()`](#lacing.artifact_store.ArtifactStore.resolve).

* **Raises:**
  * [**LookupError**](https://docs.python.org/3/builtins/exceptions.html#LookupError) – the store is not in `mall` (the message names those
        that are); a plain `LookupError`, so `except KeyError` still
        tells “no such key” from “no such store”.
  * [**TypeError**](https://docs.python.org/3/builtins/exceptions.html#TypeError) – the store has no `resolve` method.
  * [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError)**,** [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – what [`ArtifactStore.resolve()`](#lacing.artifact_store.ArtifactStore.resolve) raises.
* **Return type:**
  [`ResolvedArtifact`](#lacing.artifact_store.ResolvedArtifact)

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
