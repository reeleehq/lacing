"""Artifact store — a metadata catalog and a blob store behind one facade.

An :class:`~lacing.artifact.Artifact` describes a generated file; this module
*persists* artifacts. It is the storage layer that ``reelee`` (and any other
producer) builds on so artifacts survive a process restart and are reachable
from another machine — not just from the browser tab that generated them.

Design
------

The store keeps **three concerns separate** (see
``misc/docs/Artifact Store Architecture — design notes.md``):

- **Data organization** — artifacts are *physically flat*: a **catalog**
  (``id -> record``) holds metadata, a **blob store** (``content_hash ->
  bytes``) holds the heavy bytes. Neither key encodes ownership or grouping.
- **Infrastructure mapping** — :class:`ArtifactStore` is a thin *facade* that
  composes two **injected** key-value stores. The backing stores are ordinary
  ``MutableMapping`` objects, so the backend swaps (in-memory -> filesystem ->
  object store) by dependency injection, with no change to callers.
- **Access calculus** — deliberately *absent here*. :class:`ArtifactStore` is
  an unprivileged primitive that checks nothing; a caller that needs access
  control wraps it in a permission-enforcing facade of its own.

Identity is an **explicit string key**, not assumed to be the content hash:
artifacts often get a stable id *before* their bytes exist (and hence before
they can be hashed). The catalog is therefore generic over the record type and
keyed by whatever id the caller chooses; the content hash, when known, is just
a field on the record and the key of the blob store.

Consistency: there is no transaction spanning the two stores, so :meth:`save`
writes the **blob first, then the catalog row**. Because blobs are
content-addressed the blob write is idempotent; a crash in between leaves at
worst an unreferenced (orphan) blob — never a catalog row pointing at missing
bytes.

Examples
--------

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
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
from collections.abc import Callable, Iterable, Iterator, Mapping, MutableMapping
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

from pydantic import BaseModel, TypeAdapter

from dol import Files, filt_iter, mk_dirs_if_missing, wrap_kvs
from dol import dir_made
from dol.atomic import (
    TEMP_NAME_PATTERN,
    ContentNameMismatch,
    atomic_write,
    interrupted_writes as dol_interrupted_writes,
    write_content_addressed,
)

from lacing.artifact import Artifact, hash_bytes
from lacing.artifact_ref import ArtifactRef


#: Pre-v1 ``s3dol.store.S3Store`` kwarg names -> their ``s3dol.s3_store``
#: equivalents. Kept so callers of :meth:`ArtifactStore.from_s3` that still
#: spell credentials the old way keep working (with a DeprecationWarning)
#: rather than getting an opaque TypeError from a signature they never saw.
_S3DOL_LEGACY_KWARGS = {
    "profile_name": "profile",
    "path": "prefix",
}


def _s3_kwargs_to_v1(s3_kwargs: dict) -> dict:
    """Translate pre-v1 s3dol kwargs to the v1 ``s3_store`` signature.

    s3dol v1 takes credentials as one ``credentials=`` value (normalised to a
    picklable spec, so the store survives a process hop) rather than three
    loose ``aws_*`` kwargs, and replaces the ``make_bucket`` tri-state with
    ``on_missing_bucket``.

    >>> _s3_kwargs_to_v1({'endpoint_url': 'https://x', 'region_name': 'eu-west-1'})
    {'endpoint_url': 'https://x', 'region_name': 'eu-west-1'}
    """
    import warnings

    kwargs = dict(s3_kwargs)
    deprecated = []

    access = kwargs.pop("aws_access_key_id", None)
    secret = kwargs.pop("aws_secret_access_key", None)
    token = kwargs.pop("aws_session_token", None)
    if access or secret or token:
        deprecated.append("aws_access_key_id/aws_secret_access_key/aws_session_token")
        if not (access and secret):
            raise TypeError(
                "from_s3 needs both aws_access_key_id and aws_secret_access_key "
                "(a token alone is not a credential). Better: pass s3dol v1's "
                "credentials=(key, secret) or credentials='<profile-name>'."
            )
        kwargs["credentials"] = (access, secret, token) if token else (access, secret)

    if "make_bucket" in kwargs:
        deprecated.append("make_bucket")
        # v0 tri-state -> v1 policy. Note v1's default never probes and never
        # creates, so a missing bucket surfaces on first use rather than being
        # silently minted from a typo.
        kwargs["on_missing_bucket"] = {
            True: "create",
            False: "raise",
            None: "assume",
        }[kwargs.pop("make_bucket")]

    for old, new in _S3DOL_LEGACY_KWARGS.items():
        if old in kwargs:
            deprecated.append(old)
            kwargs[new] = kwargs.pop(old)

    if deprecated:
        warnings.warn(
            f"from_s3 received pre-v1 s3dol kwarg(s): {', '.join(deprecated)}. "
            f"They were translated to the s3dol>=1 signature "
            f"(credentials=/profile=/prefix=/on_missing_bucket=); pass those "
            f"directly instead. Translation will be removed in a future lacing.",
            DeprecationWarning,
            stacklevel=3,
        )
    return kwargs


__all__ = [
    "ArtifactStore",
    "ResolvedArtifact",
    "content_hash_of",
    "keep_rights",
    "resolve_in_mall",
]

#: ``on_write(record, previous) -> record``: see :class:`ArtifactStore`.
WritePolicy = Callable[[BaseModel, Callable[[], BaseModel | None]], BaseModel]


def _mk_sql_content_hash_queries(
    sql_store, *, create_index: bool = True
) -> tuple[Callable[[str], int], Callable[[str], list[str]]]:
    """Index a ``sqldol`` store's ``content_hash`` column and build the two
    queries that use it: ``(refcount, keys_by_content_hash)``.

    ``refcount(content_hash)`` counts the rows naming ``content_hash`` (the GC
    reference count :meth:`ArtifactStore.count_refs` probes for);
    ``keys_by_content_hash(content_hash)`` lists their ``artifact_id`` keys (the
    lookup :meth:`ArtifactStore.resolve` probes for when a pinned key has moved,
    lacing#96). Each is one query on the index, not a scan.

    ``sqldol`` indexes only its key fields, so the index is created here
    (``create_index``), ``IF NOT EXISTS``: a reopened database keeps the one it
    has, one created before the index existed gets it, and two processes
    opening at once do not collide. Creating it is best-effort, since it is
    only a speed-up: a read-only connection or a non-owner warns and carries on
    with unindexed (correct, slower) queries. Reaches through the
    ``sqldol.SQLAlchemyStore`` to its persister's table and ORM session; plain
    SQLAlchemy, so the same on SQLite and Postgres.
    """
    from sqlalchemy import func

    persister = sql_store.store  # the SQLAlchemyPersister behind the dol Store
    table = persister.table.__table__
    content_hash_column = table.c.content_hash
    if create_index:
        _create_index_if_absent(persister.session.get_bind(), content_hash_column)

    def rows_naming(content_hash: str, column):
        return persister.session.query(column).filter(
            content_hash_column == content_hash
        )

    def refcount(content_hash: str) -> int:
        return rows_naming(content_hash, func.count()).scalar()

    def keys_by_content_hash(content_hash: str) -> list[str]:
        rows = rows_naming(content_hash, table.c.artifact_id)
        return [artifact_id for (artifact_id,) in rows]

    return refcount, keys_by_content_hash


_MAX_INDEX_NAME = 63  # Postgres' identifier limit, the tightest of the backends


def _index_name(table_name: str, column_name: str) -> str:
    """``ix_<table>_<column>``, shortened with a digest of the table name when
    that would exceed :data:`_MAX_INDEX_NAME`.

    >>> _index_name("artifact_catalog", "content_hash")
    'ix_artifact_catalog_content_hash'
    >>> len(_index_name("t" * 60, "content_hash")) <= _MAX_INDEX_NAME
    True
    """
    name = f"ix_{table_name}_{column_name}"
    if len(name) <= _MAX_INDEX_NAME:
        return name
    digest = hashlib.sha256(table_name.encode()).hexdigest()[:12]
    return f"ix_{digest}_{column_name}"


def _create_index_if_absent(bind, column) -> None:
    """Best-effort ``CREATE INDEX IF NOT EXISTS`` on ``column``; warns instead of
    raising, since the index only speeds queries up."""
    import warnings

    from sqlalchemy import Index
    from sqlalchemy.exc import SQLAlchemyError
    from sqlalchemy.schema import CreateIndex

    index = Index(_index_name(column.table.name, column.name), column)
    try:
        with bind.begin() as conn:
            conn.execute(CreateIndex(index, if_not_exists=True))
    except SQLAlchemyError as error:
        warnings.warn(
            f"Could not index {column.table.name}.{column.name} ({error}); "
            "content-hash lookups stay correct but scan the table. On a large "
            "Postgres table, create it out of band with CREATE INDEX "
            "CONCURRENTLY and pass create_content_hash_index=False.",
            stacklevel=4,
        )


def content_hash_of(record: Any) -> str | None:
    """The content hash naming ``record``'s bytes in the blob store, if it has one.

    Its ``asset_id`` (a :class:`lacing.Artifact`) when that is a string, else its
    ``content_hash`` (reelee's records) when that is, else ``None`` (a record
    filed before its bytes exist).

    >>> from types import SimpleNamespace as Record
    >>> content_hash_of(Record(asset_id="a1", content_hash="c1"))
    'a1'
    >>> content_hash_of(Record(content_hash="c1")), content_hash_of(Record())
    ('c1', None)
    """
    for name in ("asset_id", "content_hash"):
        value = getattr(record, name, None)
        if isinstance(value, str):
            return value
    return None


# ``from_sql`` takes a ``content_hash_of`` argument, which shadows the function.
_default_content_hash_of = content_hash_of


def keep_rights(
    record: BaseModel,
    previous: Callable[[], BaseModel | None],
    *,
    content_hash: Callable[[Any], str | None] = content_hash_of,
) -> BaseModel:
    """``record``, carrying forward the ``rights`` of the record it replaces when
    it states none for the same bytes (lacing#60; the choice is in lacing#94).

    :class:`ArtifactStore`'s default ``on_write`` policy. Identical bytes carry
    the same third-party obligations whoever records them again, and
    ``rights is None`` reads as "we made this", so a rights-less re-record must
    not erase them. An explicit ``rights`` replaces the old one; other bytes
    (another :func:`content_hash_of`) do not inherit; to clear rights on
    purpose, delete the record first.

    ``previous`` is called only when a carry is possible: ``record`` is a
    pydantic model with a ``rights`` field set to ``None`` and a content hash.
    Anything else (a dict, a record without ``rights``, a record filed before
    its bytes exist) is returned as given, without reading the catalog. A
    rights-less record *with* a content hash costs one catalog read. The
    guarantee holds for one writer at a time: the read and the write are not
    atomic. ``content_hash`` reads a record's hash (as the default policy,
    :class:`ArtifactStore` passes its own ``content_hash_of``).

    Raises:
        ValueError: the carried ``rights`` do not validate on ``record``'s
            type, or the replaced record cannot be read. Refusing the write
            beats silently erasing obligations.

    >>> from lacing import Artifact, Rights
    >>> def made(rights=None):
    ...     return Artifact.from_bytes(b"x", kind="image", was_generated_by="user:t",
    ...                                was_attributed_to="u", rights=rights)
    >>> acquired = made(Rights(provider="openverse"))
    >>> keep_rights(made(), lambda: acquired).rights.provider
    'openverse'
    >>> keep_rights(made(), lambda: None).rights is None  # a new key
    True
    """
    if not isinstance(record, BaseModel):
        return record
    if "rights" not in type(record).model_fields or record.rights is not None:
        return record  # nothing to keep: no field, or a statement of its own
    hash_ = content_hash(record)
    if hash_ is None:
        return record  # no bytes yet, so nothing to be "the same bytes" as
    replaced = previous()
    kept = getattr(replaced, "rights", None)
    if kept is None or content_hash(replaced) != hash_:
        return record
    if isinstance(kept, BaseModel):
        kept = kept.model_dump()
    rights_type = type(record).model_fields["rights"].annotation
    try:
        # Validate only the carried value: re-validating the whole record from
        # its dump would refuse valid records (computed or excluded fields).
        carried = TypeAdapter(rights_type).validate_python(kept)
    except ValueError as error:
        raise ValueError(
            f"A rights-less {type(record).__name__} for content {hash_} "
            f"replaces a record with rights, and those rights cannot be carried "
            f"forward onto it ({error}). Refusing the write rather than erasing "
            f"the obligations: state the rights explicitly, or delete the old "
            f"record first."
        ) from error
    return record.model_copy(update={"rights": carried})


class ResolvedArtifact(NamedTuple):
    """What :meth:`ArtifactStore.resolve` found.

    - ``key``: the catalog key whose ``record`` was used; ``None``, as is
      ``record``, for pinned bytes no record holds any more.
    - ``content_hash``: the blob's key (the pin, when the reference had one).
    - ``data``: the bytes, or ``None`` when resolved with ``read=False``.
    """

    key: str | None
    record: BaseModel | None
    content_hash: str
    data: bytes | None


def resolve_in_mall(
    ref: ArtifactRef | str,
    mall: Mapping[str, Any],
    *,
    default_store: str,
    read: bool = True,
) -> ResolvedArtifact:
    """What ``ref`` names in ``mall`` (store names -> :class:`ArtifactStore`).

    The store is the one :meth:`ArtifactRef.locate` picks; the rest is that
    store's :meth:`ArtifactStore.resolve`.

    Raises:
        LookupError: the store is not in ``mall`` (the message names those
            that are); a plain ``LookupError``, so ``except KeyError`` still
            tells "no such key" from "no such store".
        TypeError: the store has no ``resolve`` method.
        KeyError, ValueError: what :meth:`ArtifactStore.resolve` raises.

    >>> from lacing import Artifact
    >>> takes = ArtifactStore.in_memory()
    >>> art = Artifact.from_bytes(b"x", kind="text", was_generated_by="user:t",
    ...                           was_attributed_to="u")
    >>> _ = takes.save("a", art, data=b"x")
    >>> mall = {"transcripts": ArtifactStore.in_memory(), "takes": takes}
    >>> resolve_in_mall("artifact:takes/a", mall, default_store="transcripts").data
    b'x'
    """
    if isinstance(ref, str):
        ref = ArtifactRef.parse(ref)
    located = ref.locate(mall, default_store=default_store)
    if located.store not in mall:
        raise LookupError(
            f"{ref}: no store {located.store!r} in the mall, whose stores are "
            f"{', '.join(map(repr, mall))}"
        )
    store = mall[located.store]
    resolve = getattr(store, "resolve", None)
    if not callable(resolve):
        raise TypeError(
            f"{ref}: the mall's store {located.store!r} is a "
            f"{type(store).__name__}, which has no resolve method"
        )
    return resolve(located, read=read)


@dataclass(eq=False)
class ArtifactStore(MutableMapping):
    """Facade over an artifact ``catalog`` and an optional ``blobs`` store.

    The object *is* a ``MutableMapping[str, record]`` over the catalog —
    ``store[artifact_id]``, iteration, ``len``, ``get``, ``clear`` and the
    rest of the mapping surface all act on artifact **metadata records**. The
    heavier byte operations (:meth:`put_blob`, :meth:`get_blob`,
    :meth:`has_blob`) are rich methods that are deliberately *not* squeezed
    into the mapping protocol.

    Args:
        catalog: Injected ``id -> record`` store. Records are pydantic models
            (``lacing.Artifact`` by default, but any ``BaseModel`` works). The
            store itself does not inspect the record's shape; the default
            ``on_write`` policy reads a ``rights`` field when there is one.
        blobs: Injected ``content_hash -> bytes`` store, or ``None`` for a
            catalog-only store (Stage-1 metadata persistence). Blob methods
            raise / no-op when it is ``None``. This is the *raw* backend:
            on a filesystem backend its own ``del`` and iteration do no
            containment check, so go through :meth:`delete_blob` and
            :meth:`iter_blobs` (and the read methods) rather than touching
            ``store.blobs`` directly (lacing#55).
        on_write: Keyword-only. ``on_write(record, previous) -> record``, the
            policy every catalog write through the facade (``store[k] = r``,
            :meth:`save`, ``update``) passes through. ``previous()`` reads the
            record being replaced: ``None`` for a new key; it raises
            ``ValueError`` when that record cannot be read (it may hold rights,
            so delete it to write over it). The default,
            :func:`keep_rights`, keeps the ``rights`` of a record replaced by a
            rights-less one for the same bytes (lacing#60); ``None`` writes
            records as given (last write wins). The default policy matches
            records by the store's ``content_hash_of``; a policy that wraps
            :func:`keep_rights` passes it on itself (``content_hash=``). Writes straight to
            ``catalog`` bypass it.
        content_hash_of: Keyword-only. ``content_hash_of(record) -> str | None``, how
            the store reads the blob hash a record names. :meth:`resolve`,
            :meth:`count_refs` and the default ``on_write`` (:func:`keep_rights`)
            all use it. Defaults to :func:`content_hash_of`; :meth:`from_sql`
            sets it from its ``content_hash_of`` argument, so the store and
            its ``content_hash`` column agree.

    Construct one with :meth:`in_memory` or :meth:`from_directory` rather than
    wiring the backing stores by hand, unless you are injecting a custom
    backend.
    """

    catalog: MutableMapping[str, BaseModel]
    blobs: MutableMapping[str, bytes] | None = None
    on_write: WritePolicy | None = field(default=keep_rights, kw_only=True)
    content_hash_of: Callable[[Any], str | None] = field(
        default=_default_content_hash_of, kw_only=True
    )

    # -- catalog: the MutableMapping surface (artifact_id -> record) --------

    def __getitem__(self, artifact_id: str) -> BaseModel:
        return self.catalog[artifact_id]

    def __setitem__(self, artifact_id: str, record: BaseModel) -> None:
        self.catalog[artifact_id] = self._admitted(artifact_id, record)

    def __delitem__(self, artifact_id: str) -> None:
        del self.catalog[artifact_id]

    def __iter__(self) -> Iterator[str]:
        return iter(self.catalog)

    def __len__(self) -> int:
        return len(self.catalog)

    # -- domain verbs ------------------------------------------------------

    def save(
        self, artifact_id: str, record: BaseModel, *, data: bytes | None = None
    ) -> str | None:
        """Persist one artifact, optionally with its bytes.

        Writes the blob (if ``data`` is given) **before** the catalog row, so a
        crash never leaves the catalog pointing at missing bytes. Idempotent on
        ``artifact_id`` — and, for the blob, on content — so retries are safe.

        Args:
            artifact_id: The stable string id this artifact is filed under.
            record: The metadata record to store in the catalog.
            data: Optional raw bytes. When given, they are stored
                content-addressed and the content hash is returned; the caller
                is responsible for also recording that hash on ``record``.

        Returns:
            The blob's content hash if ``data`` was written, else ``None``.

        Raises:
            RuntimeError: ``data`` was given but no blob store is configured.
            KeyError: the catalog refuses ``artifact_id``. A catalog that
                exposes ``check_write(artifact_id, record)`` (a dry run of its
                write: it raises what the write would, and writes nothing;
                :meth:`from_directory`'s does) is asked first, so a refused
                id or record leaves no blob (lacing#160). Catalogs without one
                (dict, SQL, S3) refuse nothing a dry run could predict. A
                write that fails for another reason (a read-only folder, a full
                disk) still leaves the blob, which is content-addressed and so
                harmless to keep.
        """
        record = self._admitted(artifact_id, record)  # a refusal leaves no blob
        check_write = getattr(self.catalog, "check_write", None)
        if callable(check_write):
            check_write(artifact_id, record)  # nor does a refused catalog write
        content_hash: str | None = None
        if data is not None:
            if self.blobs is None:
                raise RuntimeError(
                    "ArtifactStore.save received blob bytes but has no blob "
                    "store configured. Construct it with .in_memory() or "
                    ".from_directory(), or inject a `blobs` store."
                )
            content_hash = hash_bytes(data)
            self.blobs[content_hash] = data  # content-addressed -> idempotent
        self.catalog[artifact_id] = record
        return content_hash

    def _admitted(self, artifact_id: str, record: BaseModel) -> BaseModel:
        """``record`` as the ``on_write`` policy admits it at ``artifact_id``."""
        if self.on_write is None:
            return record
        previous = partial(self._replaced, artifact_id)
        if self.on_write is keep_rights:  # match records by the store's accessor
            return keep_rights(record, previous, content_hash=self.content_hash_of)
        return self.on_write(record, previous)

    def _replaced(self, artifact_id: str) -> BaseModel | None:
        """The record at ``artifact_id`` that a write is about to replace;
        ``None`` for a new key. A damaged record raises: it may hold rights."""
        try:
            return self.catalog[artifact_id]
        except KeyError:
            return None
        except ValueError as error:
            raise ValueError(
                f"The record at {artifact_id!r} cannot be read "
                f"({type(error).__name__}), and it may hold rights the write "
                f"would erase: delete it first to write over it."
            ) from error

    def index(self) -> dict[str, BaseModel]:
        """Return the whole catalog as a plain dict (e.g. for UI hydration)."""
        return dict(self.catalog)

    # -- references ----------------------------------------------------------

    def resolve(self, ref: ArtifactRef | str, *, read: bool = True) -> ResolvedArtifact:
        """The record and bytes ``ref`` names in this store.

        ``ref`` is an :class:`lacing.ArtifactRef` or its text. Its ``store`` is not
        consulted: this store is the one it names. References spanning a mall go
        through :func:`resolve_in_mall`, which picks the store first.

        Unpinned, it reads the record at ``ref.key`` and the bytes its content
        hash names (the store's ``content_hash_of``). Pinned, it reads the pinned bytes
        even when the key has since been saved with other content or removed. A
        pin is the store's content hash: the SHA-256 hex digest of the bytes, as
        :meth:`save` and :meth:`put_blob` compute it. The record is the one at
        the key if it still holds those bytes, else the first other record that
        does, else ``None``. That other record comes from one indexed lookup
        when the catalog offers it (the SQL catalog of :meth:`from_sql`), else
        from a scan of the catalog.

        With ``read=False`` it only checks that the bytes exist
        (:meth:`has_blob`) and leaves ``data`` as ``None``, so a caller that
        streams (a video, say) can use :meth:`iter_blob` or :meth:`blob_path`
        on ``content_hash``. That mode does **not** check the bytes against the
        pin; with ``read=True`` a pinned read does.

        Raises:
            KeyError: no record at the key (unpinned), a record with no content
                yet, no blob store (``blobs=None``), or no bytes for the content.
            ValueError: ``ref`` text is not a reference, the record at the key
                is damaged (unpinned; pydantic's error), or the bytes read do
                not hash to the pin.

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
        """
        if isinstance(ref, str):
            ref = ArtifactRef.parse(ref)
        if ref.pin is None:
            record = self[ref.key]
            content_hash = self.content_hash_of(record)
            if content_hash is None:
                raise KeyError(f"{ref}: the record at {ref.key!r} has no content yet")
            data = self._content(ref, content_hash, read=read)
            return ResolvedArtifact(ref.key, record, content_hash, data)
        data = self._content(ref, ref.pin, read=read)
        if data is not None and hash_bytes(data) != ref.pin:
            raise ValueError(f"{ref}: the stored bytes do not hash to the pin")
        holder = next(self._records_with_content(ref.pin, [ref.key]), None)
        if holder is None:
            candidates = self._candidate_keys(ref.pin)
            holder = next(self._records_with_content(ref.pin, candidates), None)
        key, record = holder or (None, None)
        return ResolvedArtifact(key, record, ref.pin, data)

    def _candidate_keys(self, content_hash: str) -> Iterable[str]:
        """The keys that may hold ``content_hash``: the catalog's
        ``keys_by_content_hash`` when it offers one (one indexed query, read
        whole), else the live catalog itself, which must not be deleted from
        while it is iterated. A candidate's record still has to be checked."""
        # The probe pattern of ``count_refs``.
        fast = getattr(self.catalog, "keys_by_content_hash", None)
        return fast(content_hash) if callable(fast) else self

    def _records_with_content(
        self, content_hash: str, keys: Iterable[str]
    ) -> Iterator[tuple[str, BaseModel]]:
        """``(key, record)`` for each of ``keys`` whose record names ``content_hash``;
        unreadable records are skipped."""
        for key in keys:
            try:
                record = self[key]
            except (KeyError, ValueError):  # a racing delete, or a damaged record
                continue
            if self.content_hash_of(record) == content_hash:
                yield key, record

    def _content(
        self, ref: ArtifactRef, content_hash: str, *, read: bool
    ) -> bytes | None:
        """The bytes for ``content_hash`` (``None`` unless ``read``); ``KeyError``
        when there are none."""
        if self.blobs is None:
            raise KeyError(f"{ref}: this store has no blob store, so no bytes")
        if not read:
            if not self.has_blob(content_hash):
                raise KeyError(f"{ref}: no bytes for content {content_hash}")
            return None
        data = self.get_blob(content_hash)
        if data is None:
            raise KeyError(f"{ref}: no bytes for content {content_hash}")
        return data

    # -- blobs: rich byte methods ------------------------------------------

    def put_blob(self, data: bytes) -> str:
        """Store ``data`` content-addressed; return its content hash.

        Idempotent: identical bytes always map to the same hash. On a
        filesystem store a blob already there with the same size is kept, not
        rewritten (lacing#192), so a re-put does not repair a same-size blob
        whose bytes went bad on disk; :meth:`verify_blobs` finds such a blob
        and :meth:`repair_blob` rewrites it. Its file mode is kept too.
        Delegates to :meth:`put_blob_stream` so there is one write path for new
        blobs, and therefore one atomicity story (lacing#25); :meth:`repair_blob`, which
        overwrites a bad one, goes through the same dol write path.

        Raises:
            RuntimeError: no blob store is configured.
        """
        return self.put_blob_stream((data,))

    def put_blob_stream(self, chunks: Iterable[bytes]) -> str:
        """Stream ``chunks`` content-addressed; return their SHA-256 hash.

        The streaming-friendly counterpart to :meth:`put_blob` — callers hand
        in an iterable (e.g. ``requests.Response.iter_content``) instead of
        materializing the whole bytestring upfront. The hash is computed on
        the fly.

        When the blob store is filesystem-backed (exposes ``rootdir``, as the
        default directory store does), the bytes spool straight to a
        same-directory tempfile and are renamed into place with
        ``os.replace`` once the hash is known (lacing#25). Consequences a
        caller may rely on:

        - **peak memory is one chunk**, not 2× the payload — 100 MB videos
          flow through without a 200 MB spike;
        - **a partial blob is never observable under its content address** —
          the name a reader could find only exists after the rename, which is
          atomic on POSIX and on Windows for same-directory renames — so
          ``has_blob(h) == True`` really does mean the full bytes are there;
        - a failed or abandoned stream leaves nothing behind (the tempfile is
          unlinked);
        - a blob already stored with the same size is kept, not rewritten
          (lacing#192): a re-put neither repairs a same-size blob whose bytes
          went bad (:meth:`repair_blob` does) nor resets its file mode.

        Backends without a ``rootdir`` (plain ``dict``, object-store
        mappings) fall back to buffering the payload and assigning it whole —
        their ``__setitem__`` is the atomicity story there.

        Raises:
            RuntimeError: no blob store is configured.
        """
        if self.blobs is None:
            raise RuntimeError("ArtifactStore has no blob store configured.")
        rootdir = getattr(self.blobs, "rootdir", None)
        if rootdir is not None:
            return _spool_chunks_to_dir(chunks, Path(rootdir))
        hasher = hashlib.sha256()
        buf = bytearray()
        for chunk in chunks:
            hasher.update(chunk)
            buf.extend(chunk)
        content_hash = hasher.hexdigest()
        self.blobs[content_hash] = bytes(buf)
        return content_hash

    def get_blob(self, content_hash: str) -> bytes | None:
        """Return the bytes for ``content_hash``, or ``None`` if absent.

        On a filesystem-backed store (one exposing ``rootdir``) the bytes are
        read through :func:`_open_within`, never by re-opening the path by
        name, so a key that would land outside ``rootdir`` — by ``..``, an
        absolute path, or a symlink, including one swapped in *after* the
        containment check (lacing#50) — reads as absent.
        """
        if self.blobs is None:
            return None
        rootdir = getattr(self.blobs, "rootdir", None)
        if rootdir is not None:
            opened = _open_within(rootdir, content_hash)
            if opened is None:
                return None
            with os.fdopen(opened[1], "rb") as blob_file:
                return blob_file.read()
        try:
            return self.blobs[content_hash]
        except KeyError:
            return None

    def iter_blob(
        self, content_hash: str, *, chunk_size: int = 1 << 16
    ) -> Iterator[bytes]:
        """Yield the blob's bytes in ``chunk_size`` chunks.

        The streaming counterpart to :meth:`get_blob` — what an HTTP response
        body iterates over when serving a large blob without holding it all
        in process memory. The default implementation reads the whole blob
        via :meth:`get_blob` and re-chunks it; a filesystem-backed store can
        be swapped for a true streaming reader without changing this API.

        Raises:
            KeyError: no blob exists for ``content_hash``.
        """
        data = self.get_blob(content_hash)
        if data is None:
            raise KeyError(content_hash)
        for offset in range(0, len(data), chunk_size):
            yield data[offset : offset + chunk_size]

    def blob_path(self, content_hash: str) -> Path | None:
        """Return the local filesystem path of the blob, or ``None``.

        The store's blob backend is opaque (any ``MutableMapping``), but some
        backends — notably the filesystem-backed ``dol.Files`` produced by
        :meth:`from_directory` — store each blob as one file under a known
        root directory. This method exposes that path *when available*, so a
        caller (e.g. a FastAPI route serving video) can hand the OS the file
        descriptor and let it answer HTTP ``Range`` requests directly. It
        returns ``None`` for:

        - blob stores without a ``rootdir`` attribute (e.g. plain ``dict``,
          object-store backends — callers should fall back to
          :meth:`iter_blob`);
        - blobs that are not present.
        - a ``content_hash`` that does not resolve to a path *inside*
          ``rootdir`` (path traversal, e.g. ``"../../etc/passwd"`` or an
          absolute path, or a same-named symlink pointing outside the
          store) — refused rather than served (lacing#50).

        Callers must treat ``None`` as the cue to use the streaming read
        path, not as an error. Deleting and listing blobs have contained
        counterparts too (:meth:`delete_blob`, :meth:`iter_blobs`), and the
        :meth:`from_directory` catalog confines artifact ids the same way
        (lacing#55).

        The containment check is *point-in-time*: the returned path is the
        fully resolved, symlink-free location of a regular file that was
        inside ``rootdir`` when checked. The caller opens it later, by name,
        so if untrusted parties can write into ``rootdir`` itself, open it
        with ``O_NOFOLLOW`` — or serve via :meth:`iter_blob`, which reads
        through a descriptor and has no such window.
        """
        if self.blobs is None:
            return None
        rootdir = getattr(self.blobs, "rootdir", None)
        if rootdir is None:
            return None
        opened = _open_within(rootdir, content_hash)
        if opened is None:
            return None
        path, fd = opened
        os.close(fd)
        return path

    def has_blob(self, content_hash: str) -> bool:
        """Whether the blob store holds ``content_hash``.

        On a filesystem-backed store this is exactly "would :meth:`get_blob`
        return bytes": ``False`` for a key that resolves outside ``rootdir``
        or names anything but a regular file — see :func:`_open_within`.
        Backends without a ``rootdir`` (``dict``, object stores) have no
        filesystem to escape, so their keys pass through unfiltered.
        """
        if self.blobs is None:
            return False
        rootdir = getattr(self.blobs, "rootdir", None)
        if rootdir is None:
            return content_hash in self.blobs
        opened = _open_within(rootdir, content_hash)
        if opened is None:
            return False
        os.close(opened[1])
        return True

    def delete_blob(self, content_hash: str) -> None:
        """Delete the blob ``content_hash``; ``KeyError`` if there is none.

        The contained counterpart of ``del store.blobs[content_hash]``
        (lacing#55). On a filesystem-backed store (one exposing ``rootdir``)
        a key is deleted only if :meth:`has_blob` would say it exists — a
        regular file that resolves inside ``rootdir`` (see
        :class:`_ContainedDirStore`, the same gate the catalog of
        :meth:`from_directory` uses). A key that escapes (``..``, an absolute path, a
        NUL, a symlink pointing outside) raises ``KeyError`` exactly like a
        missing blob, as does any key with a ``..`` segment, and nothing
        outside the root is touched. The deletion itself is delegated to the
        backend's own ``__delitem__`` on the key as given (normalised), so the
        backend's delete policy (e.g. ``dol.Files`` moving files to the
        trash) is unchanged, and deleting an in-root symlink removes the
        link, never the blob it points at.

        The check is point-in-time, like :meth:`blob_path`: a party that can
        write into ``rootdir`` and swap a *directory* component of a nested
        key for a symlink between the check and the delete can still redirect
        it. Flat content-hash keys, which is all this store writes, have no
        such component.

        Backends without a ``rootdir`` (``dict``, object stores) have no
        filesystem to escape; the key passes through to their ``del``.

        Raises:
            KeyError: no such blob, the key escapes the root, or no blob store
                is configured.
        """
        if self.blobs is None:
            raise KeyError(content_hash)
        if getattr(self.blobs, "rootdir", None) is None:
            del self.blobs[content_hash]
            return
        del _ContainedDirStore(self.blobs)[content_hash]

    def iter_blobs(self) -> Iterator[str]:
        """Yield the content hash (key) of every blob in the blob store.

        The contained counterpart of ``iter(store.blobs)`` (lacing#55). On a
        filesystem-backed store it yields exactly the keys :meth:`has_blob`
        accepts — regular files inside ``rootdir`` — and never descends into
        a symlinked directory (``dol.Files`` does, so its listing can yield
        files that live outside the root, or loop on a symlink cycle).
        Hidden entries are skipped, as ``dol.Files`` skips them, which also
        keeps the in-flight staging files of :meth:`put_blob_stream` (dol's
        hidden ``.<name>.<hex>.tmp``, or an older version's ``.blob-*.part``)
        out of the listing.

        Yields nothing when no blob store is configured; other backends are
        iterated as they are.
        """
        if self.blobs is None:
            return
        if getattr(self.blobs, "rootdir", None) is None:
            yield from self.blobs
            return
        yield from _ContainedDirStore(self.blobs)

    def verify_blobs(self) -> Iterator[str]:
        """Yield the name of every blob whose bytes do not hash to that name.

        The check plain reads skip (lacing#232): :meth:`get_blob` serves what is
        on disk, and :meth:`put_blob` keeps a same-size blob already there
        rather than rewriting it, so a flipped byte or a zero-filled file after
        a power loss would otherwise go unnoticed until a pinned
        :meth:`resolve`. Re-hashes every entry listed by :meth:`iter_blobs`,
        streaming a filesystem blob in chunks. Repair one with
        :meth:`repair_blob`.

        It reports entries, not only blobs: a stray file in the blob folder has
        a name no content hashes to, so it is yielded too, as is an entry that
        is there but cannot be read (refused, an I/O error). An entry gone by
        the time it is hashed is skipped: it is missing, not corrupt, and
        repairing it would bring back a blob deleted on purpose.

        >>> store = ArtifactStore.in_memory()
        >>> good = store.put_blob(b"hello")
        >>> store.blobs[good[::-1]] = b"hello"  # a name its bytes do not match
        >>> list(store.verify_blobs()) == [good[::-1]]
        True
        """
        rootdir = getattr(self.blobs, "rootdir", None)
        for content_hash in self.iter_blobs():
            try:
                stored = self._stored_sha256(content_hash)
            except OSError:  # opened, then failed mid-read: a bad sector
                yield content_hash
                continue
            if stored is None:  # gone, or there and unreadable
                still_there = (
                    content_hash in self.blobs
                    if rootdir is None
                    else os.path.lexists(Path(rootdir) / content_hash)
                )
                if still_there:
                    yield content_hash
            elif stored != content_hash:
                yield content_hash

    def repair_blob(self, content_hash: str, data: bytes | Iterable[bytes]) -> bool:
        """Rewrite blob ``content_hash`` with ``data`` if its stored bytes are bad.

        ``data`` is the whole blob as bytes, or an iterable of chunks (a video need not
        be held in memory, as for :meth:`put_blob_stream`). It must hash to
        ``content_hash`` (``ValueError`` otherwise, nothing written; an iterable is only checked
        when a write happens), so a repair can only ever put back the right bytes. Returns ``False`` when the stored blob already hashes
        to its name (nothing written, a chunk iterable is not consumed), ``True`` when it
        was missing or corrupt and has been rewritten. On a filesystem store the rewrite
        goes through the one write path of :meth:`put_blob_stream`
        (``dol.write_content_addressed``, ``keep_existing="if_hash_matches"``): the chunks
        are staged in a same-folder temp and renamed over the name, so a reader sees the old
        bytes or the new, never a mix, and whatever sits under the name, a symlink included,
        is replaced itself by the rename and never written through, with no window between
        a check and a write. The file is synced to disk and has the blob file mode.

        >>> store = ArtifactStore.in_memory()
        >>> h = store.put_blob(b"hello")
        >>> store.blobs[h] = b"hellO"  # went bad
        >>> store.repair_blob(h, [b"he", b"llo"]), store.get_blob(h)
        (True, b'hello')
        >>> store.repair_blob(h, b"hello")
        False

        Raises:
            ValueError: ``data`` does not hash to ``content_hash``.
            RuntimeError: no blob store is configured.
            OSError: something other than a file holds the name (a folder).
        """
        if self.blobs is None:
            raise RuntimeError("ArtifactStore has no blob store configured.")
        whole = data if isinstance(data, (bytes, bytearray, memoryview)) else None
        if whole is not None and hashlib.sha256(whole).hexdigest() != content_hash:
            raise ValueError(f"data does not hash to {content_hash}")
        if self._stored_sha256(content_hash) == content_hash:
            return False
        chunks = [bytes(whole)] if whole is not None else data
        rootdir = getattr(self.blobs, "rootdir", None)
        if rootdir is None:  # no filesystem: assigning is the atomicity story
            buf = b"".join(chunks)
            if hashlib.sha256(buf).hexdigest() != content_hash:
                raise ValueError(f"data does not hash to {content_hash}")
            self.blobs[content_hash] = buf
            return True
        try:
            with dir_made(rootdir):  # the blob folder may be gone, as put_blob allows
                write_content_addressed(
                    rootdir,
                    chunks,
                    keep_existing="if_hash_matches",
                    expect_name=content_hash,
                    perms=_BLOB_MODE,
                    fsync=True,
                )
        except ContentNameMismatch as error:  # the chunks hash to something else
            raise ValueError(f"data does not hash to {content_hash}") from error
        return True

    def _stored_sha256(self, content_hash: str) -> str | None:
        """SHA-256 hex of the bytes stored under ``content_hash``, or ``None``."""
        rootdir = getattr(self.blobs, "rootdir", None)
        if rootdir is None:
            data = self.get_blob(content_hash)
            return None if data is None else hashlib.sha256(data).hexdigest()
        opened = _open_within(rootdir, content_hash)
        if opened is None:
            return None
        hasher = hashlib.sha256()
        with os.fdopen(opened[1], "rb") as blob_file:
            for chunk in iter(lambda: blob_file.read(_HASH_CHUNK_BYTES), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    def interrupted_writes(self) -> list[Path]:
        """The staging files of writes that never finished (lacing#104, #118).

        :meth:`put_blob_stream` (and so :meth:`put_blob`) stages into a hidden
        temp file beside the blobs (``dol.write_content_addressed``'s
        ``.<name>.<hex>.tmp``; an older lacing's ``.blob-*.part`` is listed
        too), and a filesystem catalog writes
        each record through ``dol.atomic_write`` (a hidden
        ``.<name>.<hex>.tmp`` sibling); both rename into place when complete,
        and a failed write unlinks its file. A process killed mid-write
        (SIGKILL, power loss) cannot, and the file, possibly a whole video,
        stays where no listing sees it. This lists those files, for a collector
        to delete.

        It also lists writes **in flight right now**: a collector should spare
        a file modified recently (``an cache gc`` does, by mtime). Paths are
        absolute. Empty for a store whose blobs are not on a filesystem (no
        ``rootdir``), for one with no blob store, and when the blob folder does
        not exist.

        Raises:
            OSError: a folder exists but cannot be listed (not a directory, no
                permission, or any other listing error). Nothing is known, so
                a collector should delete nothing.
        """
        blob_root = getattr(self.blobs, "rootdir", None)
        catalog_root = getattr(self.catalog, "rootdir", None)
        # dol owns the listing rules and atomic_write's temp name (lacing#141).
        # A record key may have folders, so the catalog is searched
        # recursively; spool files sit beside the blobs.
        blob_temps = (
            []
            if blob_root is None
            else dol_interrupted_writes(blob_root, pattern=_SPOOL_NAME_PATTERN)
        )
        catalog_temps = (
            []
            if catalog_root is None
            else dol_interrupted_writes(catalog_root, recursive=True)
        )
        return sorted({Path(p) for p in (*blob_temps, *catalog_temps)})

    def blob_location(self, content_hash: str) -> "str | Path | None":
        """Resolve the cheapest *servable* location for a blob — without
        reading its bytes. The capability the HTTP layer probes to serve a
        blob the most efficient way, generalizing :meth:`blob_path` so
        filesystem / S3 / R2 backends all answer one probe:

        - **object-store** backends (S3/R2) that expose a presigned-URL
          capability — a ``url_for(content_hash)`` callable — return a **URL
          string**, so the caller can 302-redirect and let the object store
          serve the bytes (and HTTP ``Range``) directly, off the app process;
        - **filesystem** backends return a local **Path** (see
          :meth:`blob_path`) so the caller hands the OS the file (Range free);
        - everything else (plain ``dict``, or a missing blob) returns
          ``None`` — the cue to fall back to :meth:`iter_blob` streaming.

        Callers treat ``None`` as "stream it", not as an error.
        """
        if not self.has_blob(content_hash):
            return None
        url_for = getattr(self.blobs, "url_for", None)
        if callable(url_for):
            try:
                url = url_for(content_hash)
            except Exception as error:
                # A backend may *refuse* to sign rather than sign wrongly —
                # s3dol>=1 does exactly that when its store has been wrapped
                # by a key codec, because the URL could then address a
                # different object. "No safe URL" is not an error here, it is
                # the documented cue to stream; but it should not pass in
                # silence, since streaming through the app is the expensive
                # path this method exists to avoid.
                import warnings

                warnings.warn(
                    f"{type(self.blobs).__name__}.url_for refused to sign "
                    f"({type(error).__name__}: {error}); falling back to "
                    f"streaming. Serving stays correct, just slower.",
                    stacklevel=2,
                )
                url = None
            if url:
                return url
        return self.blob_path(content_hash)

    # -- constructors ------------------------------------------------------

    @classmethod
    def in_memory(cls, *, on_write: WritePolicy | None = keep_rights) -> ArtifactStore:
        """An ArtifactStore backed entirely by in-memory dicts.

        For tests, scratch work, and as the trivial reference backend. Nothing
        persists across processes. ``on_write`` is the write policy (see
        :class:`ArtifactStore`).
        """
        return cls(catalog={}, blobs={}, on_write=on_write)

    @classmethod
    def from_directory(
        cls,
        root: Path | str,
        *,
        record_type: type[BaseModel] = Artifact,
        blob_delete_func: Callable[[str], Any] | None = None,
        catalog_delete_func: Callable[[str], Any] | None = None,
        on_write: WritePolicy | None = keep_rights,
        create: bool = True,
    ) -> ArtifactStore:
        """An ArtifactStore persisted under ``root``.

        Lays out two subdirectories: ``catalog/`` (one ``<id>.json`` file per
        record) and ``blobs/`` (one file per content hash). Both are ``dol``
        filesystem stores, so the same facade works unchanged over any other
        ``dol`` backend (object storage, etc.) when injected directly.

        Artifact ids are confined to ``catalog/`` (lacing#55): an id whose
        ``<id>.json`` would resolve outside it — ``..`` segments, an absolute
        path, a NUL, or a symlink pointing out — is refused with ``KeyError``
        on get, save and delete, and is simply not ``in`` the store. Nested
        ids (``"a/b"``) that stay inside keep working (``save`` creates the
        missing parent directory), and listing never
        follows a symlinked directory out of ``catalog/``. See
        :class:`_ContainedDirStore`.

        Args:
            root: Directory to hold the store. Created if missing (see
                ``create``).
            record_type: The pydantic model the catalog deserializes JSON into.
                Defaults to :class:`~lacing.artifact.Artifact`; callers with
                their own record schema pass their model here.
            blob_delete_func: How the blob store deletes a file, given its
                path. ``None`` keeps ``dol.Files``' default (move to the OS
                trash); pass ``os.remove`` when blobs are derived data and a
                delete should free the disk.
            catalog_delete_func: The same for the catalog's record files.
                ``None`` keeps ``dol.Files``' default (move to the OS trash,
                a sensible default for records); pass ``os.remove`` for a
                delete that is final.
            on_write: The write policy (see :class:`ArtifactStore`).
            create: Lay out ``catalog/`` and ``blobs/`` now (the default).
                ``False`` makes nothing until the first write, so a host that
                opens stores over many roots leaves no empty folders behind
                (lacing#155): a missing folder reads as empty, each write
                makes the folder it needs, and a failed write removes it
                again. ``store.blobs`` is then a ``dol.mk_dirs_if_missing``
                store, so a raw nested key (``store.blobs["a/b"]``) makes
                ``blobs/a/``; keys leaving ``blobs/`` are still refused.

        >>> import tempfile
        >>> root = Path(tempfile.mkdtemp()) / "lazy"
        >>> store = ArtifactStore.from_directory(root, create=False)
        >>> root.exists(), list(store.catalog)
        (False, [])
        """
        root = Path(root)
        catalog_dir = root / "catalog"
        blob_dir = root / "blobs"
        if create:
            catalog_dir.mkdir(parents=True, exist_ok=True)
            blob_dir.mkdir(parents=True, exist_ok=True)

        contained = _ContainedDirStore(
            Files(str(catalog_dir), delete_func=catalog_delete_func)
        )

        def check_write(artifact_id: str, record: BaseModel) -> None:
            contained.writable_target(_catalog_filename(artifact_id))
            _record_json(record)

        catalog = wrap_kvs(
            filt_iter(contained, filt=lambda k: k.endswith(".json")),
            key_encoder=_catalog_filename,
            key_decoder=lambda filename: (
                filename[:-5] if filename.endswith(".json") else filename
            ),
            value_encoder=_record_json,
            value_decoder=lambda raw: record_type.model_validate_json(raw),
        )
        # A bare Files raises KeyError writing into a missing folder; the catalog
        # (_ContainedDirStore) and the spooled writes make theirs already.
        files = Files if create else mk_dirs_if_missing(Files)
        blobs = files(str(blob_dir), delete_func=blob_delete_func)
        catalog.check_write = check_write  # the probe ``save`` looks for
        return cls(catalog=catalog, blobs=blobs, on_write=on_write)

    def count_refs(self, content_hash: str) -> int:
        """How many catalog records point at ``content_hash`` (a blob).

        The reference count that a garbage collector needs: a blob is safe to
        delete only when **no** catalog record still names its content hash.
        Content-addressed blobs are deduplicated, so two artifacts can share
        one blob — deleting the blob the moment one of them goes away would
        orphan the other.

        This is the *probe* half of a capability pair (mirroring
        :meth:`blob_location` probing a blob store for ``url_for``): a catalog
        backend that can answer the count cheaply — the SQL catalog from
        :meth:`from_sql`, via an indexed ``content_hash`` column — exposes a
        ``refcount_by_content_hash`` callable, and this method uses it so the
        count is **one indexed query, not a full catalog scan**. Any other
        catalog (dict, ``Files``) falls back to scanning every record. The
        facade is unchanged either way; only the speed differs. The scan reads
        each record's hash with the store's ``content_hash_of``, the accessor
        :meth:`from_sql` also fills its column with, so both agree.

        Args:
            content_hash: The blob's content hash (``Artifact.asset_id``).

        Returns:
            The number of catalog records whose content hash equals
            ``content_hash``.
        """
        fast = getattr(self.catalog, "refcount_by_content_hash", None)
        if callable(fast):
            return fast(content_hash)
        # Fallback: scan every record.
        return sum(
            1
            for record in self.catalog.values()
            if self.content_hash_of(record) == content_hash
        )

    @classmethod
    def from_s3(
        cls,
        bucket_name: str,
        *,
        catalog: "MutableMapping[str, BaseModel] | None" = None,
        prefix: str | None = None,
        on_write: WritePolicy | None = keep_rights,
        **s3_kwargs,
    ) -> ArtifactStore:
        """An ArtifactStore with **blobs in an S3-compatible object store**
        (AWS S3 / Cloudflare R2 / MinIO / Supabase) via ``s3dol``.

        Content-addressed blobs are a natural fit for object storage: flat,
        immutable, dedup-friendly, forever-cacheable keys. :meth:`blob_location`
        returns a presigned GET URL (via s3dol's ``url_for``) so a serving layer
        can 302-redirect and let the store deliver the bytes (and HTTP ``Range``)
        directly, off the app process.

        The blob and catalog backends are independent by design: the catalog
        defaults to an in-memory dict here — swap in a durable catalog (e.g. a
        Postgres-backed ``MutableMapping``) for production.

        Args:
            bucket_name: The object-store bucket.
            catalog: The ``id -> record`` catalog ``MutableMapping``. Defaults
                to ``{}`` (in-memory).
            prefix: Optional key prefix within the bucket (e.g. ``"blobs"``).
            on_write: The write policy (see :class:`ArtifactStore`).
            **s3_kwargs: Forwarded to ``s3dol.s3_store`` — ``endpoint_url``
                (set for R2 / MinIO / Supabase), ``region_name``, ``profile``,
                ``credentials``, ``preset``, ``anon``, ``on_missing_bucket``.
                The pre-v1 spellings (``aws_access_key_id`` /
                ``aws_secret_access_key`` / ``aws_session_token`` /
                ``profile_name`` / ``make_bucket``) are still accepted and
                translated, with a ``DeprecationWarning``.

        Requires ``s3dol>=1`` (and ``boto3``) — imported lazily so the
        dependency is only needed when this constructor is used.
        """
        from s3dol import s3_store

        blobs = s3_store(
            bucket_name, prefix=prefix or "", **_s3_kwargs_to_v1(s3_kwargs)
        )
        return cls(
            catalog={} if catalog is None else catalog, blobs=blobs, on_write=on_write
        )

    @classmethod
    def from_sql(
        cls,
        uri: str,
        *,
        blobs: "MutableMapping[str, bytes] | None" = None,
        record_type: type[BaseModel] = Artifact,
        collection_name: str = "artifact_catalog",
        content_hash_of: "Callable[[BaseModel], str | None] | None" = None,
        on_write: WritePolicy | None = keep_rights,
        create_content_hash_index: bool = True,
        **db_kwargs,
    ) -> ArtifactStore:
        """An ArtifactStore with a **SQL-backed catalog** (durable, queryable)
        via ``sqldol`` — the SQL counterpart of :meth:`from_s3`'s object store.

        The catalog row schema is deliberately minimal and **vendor-neutral**:
        one ``TEXT`` column holds the record serialized exactly as
        :meth:`from_directory` serializes it (``record.model_dump_json`` out,
        ``record_type.model_validate_json`` in), and one indexed ``content_hash``
        column carries the record's blob hash so the GC reference count
        (:meth:`count_refs`) and the holder of pinned bytes whose key moved
        (:meth:`resolve`) are each a single indexed query rather than a full
        scan. The index (``ix_<collection_name>_content_hash``) is created on
        open when it is missing, so an existing database gains it too.

        Because the connection is just a SQLAlchemy URI, the *same* code runs
        on SQLite for tests and on Postgres in production — that is the whole
        point of the facade. Pick the backend with the ``uri`` alone::

            ArtifactStore.from_sql("sqlite:///artifacts.db")          # local / tests
            ArtifactStore.from_sql("postgresql://u:p@host:5432/db")   # production

        The catalog and blob backends are independent: pass ``blobs`` to pair a
        SQL catalog with any blob store (e.g. ``from_s3``'s ``S3Store``), or
        leave it ``None`` for a catalog-only store (Stage-1 metadata
        persistence; see :meth:`from_aws` for the common S3 + SQL pairing).

        Args:
            uri: SQLAlchemy connection URI (``sqlite:///…`` or
                ``postgresql://…``). The single knob that selects the vendor.
            blobs: Optional ``content_hash -> bytes`` blob store. ``None`` for a
                catalog-only store.
            record_type: The pydantic model the catalog deserializes JSON into.
                Defaults to :class:`~lacing.artifact.Artifact`; callers with
                their own record schema pass their model here.
            collection_name: The SQL table name for the catalog.
            content_hash_of: How to read a record's blob hash for the indexed
                ``content_hash`` column. Defaults to ``asset_id`` (the canonical
                Artifact field), then ``content_hash``. Pass a callable for a
                record whose hash lives elsewhere; records without a hash store
                an empty string. It becomes the store's ``content_hash_of`` (see
                :class:`ArtifactStore`), so :meth:`resolve`, :meth:`count_refs`
                and :func:`keep_rights` read the same hash as the column.
            on_write: The write policy (see :class:`ArtifactStore`).
            create_content_hash_index: Create the ``content_hash`` index on open
                (best-effort, ``IF NOT EXISTS``). Pass ``False`` where the index
                is managed out of band, e.g. built ``CONCURRENTLY`` on a large
                Postgres table, which a plain build would lock for writes.
            **db_kwargs: Forwarded to ``sqldol.SQLAlchemyStore`` /
                SQLAlchemy's ``create_engine`` (e.g. ``connect_args``,
                ``pool_size``).

        Requires ``sqldol`` (and ``SQLAlchemy``) — imported lazily so the
        dependency is only needed when this constructor is used.
        """
        from sqldol import SQLAlchemyStore
        from sqldol.sql_base import SQLAlchemyPersister

        if content_hash_of is None:
            content_hash_of = _default_content_hash_of

        raw = SQLAlchemyStore(
            uri=uri,
            collection_name=collection_name,
            key_fields={"artifact_id": SQLAlchemyPersister.TYPE_STRING},
            data_fields={
                "record_json": SQLAlchemyPersister.TYPE_TEXT,
                "content_hash": SQLAlchemyPersister.TYPE_STRING,
            },
            **db_kwargs,
        )

        def _key_of_id(row_or_key):
            # ``wrap_kvs`` hands this a key dict on writes and a ``RowKey`` on
            # iteration (sqldol's ``__iter__`` yields ``RowKey``s, which are
            # dicts that also read as attributes). The attribute branch is only
            # for older sqldol releases that iterated ORM rows.
            if isinstance(row_or_key, dict):
                return row_or_key["artifact_id"]
            return row_or_key.artifact_id

        catalog = wrap_kvs(
            raw,
            key_encoder=lambda artifact_id: {"artifact_id": artifact_id},
            key_decoder=_key_of_id,
            value_encoder=lambda record: {
                "record_json": record.model_dump_json(),
                "content_hash": content_hash_of(record) or "",
            },
            value_decoder=lambda row: record_type.model_validate_json(row.record_json),
        )
        # Attach the content-hash capabilities that ``count_refs`` and ``resolve``
        # probe for, so each is a single indexed query (see ``count_refs``).
        (
            catalog.refcount_by_content_hash,
            catalog.keys_by_content_hash,
        ) = _mk_sql_content_hash_queries(raw, create_index=create_content_hash_index)
        return cls(
            catalog=catalog,
            blobs=blobs,
            on_write=on_write,
            content_hash_of=content_hash_of,
        )

    @classmethod
    def from_aws(
        cls,
        bucket_name: str,
        uri: str,
        *,
        record_type: type[BaseModel] = Artifact,
        collection_name: str = "artifact_catalog",
        prefix: str | None = None,
        s3_kwargs: "dict | None" = None,
        sql_kwargs: "dict | None" = None,
        on_write: WritePolicy | None = keep_rights,
    ) -> ArtifactStore:
        """The production pairing: **S3-compatible blobs + SQL catalog**.

        A thin convenience over :meth:`from_s3` (blobs) and :meth:`from_sql`
        (catalog) so the common cloud deployment is one call. The blob store is
        an ``S3Store`` (AWS S3 / Cloudflare R2 / MinIO / Supabase); the catalog
        is the durable, queryable SQL table — Postgres in production, SQLite for
        a smoke test. Vendor specifics live only in the two kwargs dicts.

        Args:
            bucket_name: Object-store bucket for the content-addressed blobs.
            uri: SQLAlchemy URI for the catalog (``postgresql://…`` in prod).
            record_type: Pydantic model the catalog (de)serializes.
            collection_name: SQL table name for the catalog.
            prefix: Optional key prefix within the bucket.
            s3_kwargs: Extra kwargs forwarded to :meth:`from_s3` (credentials,
                ``endpoint_url`` for R2/MinIO/Supabase, ``region_name``, …).
            sql_kwargs: Extra kwargs forwarded to :meth:`from_sql`
                (``content_hash_of``, SQLAlchemy engine kwargs, …).
            on_write: The write policy (see :class:`ArtifactStore`).
        """
        s3_store = cls.from_s3(bucket_name, prefix=prefix, **(s3_kwargs or {}))
        return cls.from_sql(
            uri,
            blobs=s3_store.blobs,
            record_type=record_type,
            collection_name=collection_name,
            on_write=on_write,
            **(sql_kwargs or {}),
        )


def _resolve_within(rootdir: "Path | str", key: str) -> Path | None:
    """Resolve ``rootdir / key``; return it only if it stays inside ``rootdir``.

    Both sides are fully resolved (``..`` segments collapsed, symlinks
    followed), then compared by path *components* via ``Path.parents`` — never
    by string prefix, so a sibling ``<root>-evil`` is not mistaken for being
    inside ``<root>``. An absolute ``key`` (or, on Windows, one with another
    drive) replaces ``rootdir`` in the join and so resolves outside it. The
    root itself is not a blob, so ``key`` resolving *to* ``rootdir`` is
    refused too.

    Returns ``None`` — never raises — for a key the OS cannot even represent
    (an embedded NUL byte) or cannot resolve (a symlink loop): such a key is
    simply not a blob in this store.

    >>> import tempfile
    >>> root = tempfile.mkdtemp()
    >>> _resolve_within(root, "ab" * 32) == Path(root).resolve() / ("ab" * 32)
    True
    >>> _resolve_within(root, "../outside") is None
    True
    >>> _resolve_within(root, "a\\x00b") is None
    True
    """
    try:
        root = Path(rootdir).resolve()
        path = (root / key).resolve()
    except (OSError, ValueError, RuntimeError):
        return None
    return path if root in path.parents else None


def _open_within(rootdir: "Path | str", key: str) -> tuple[Path, int] | None:
    """Open blob ``key`` under ``rootdir`` read-only: ``(path, fd)`` or ``None``.

    The one containment gate every filesystem blob read goes through
    (:meth:`ArtifactStore.get_blob`, hence ``iter_blob``; ``has_blob``;
    ``blob_path``, hence ``blob_location``) — lacing#50. It must guard all
    of them, not just ``blob_path``: ``blob_path`` returning ``None`` is the
    documented cue to fall back to ``iter_blob``, and ``dol.Files`` itself
    follows ``..`` segments and symlinks.

    :func:`_resolve_within` alone is a *check*; re-opening the path by name
    afterwards leaves a window in which an entry inside ``rootdir`` can be
    swapped for a symlink to a file outside it (check-then-use race). So the
    resolved, symlink-free path is opened component by component from a
    descriptor on the root, with ``O_NOFOLLOW`` on every step: a component
    swapped for a symlink after the check fails to open instead of being
    followed. The descriptor is then required to be a regular file —
    opened ``O_NONBLOCK`` so a FIFO planted under a blob's name cannot
    hang the reader. Symlinks that stay inside ``rootdir`` still work,
    because they were already resolved away by the check.

    Where the OS lacks ``openat``/``O_NOFOLLOW`` (Windows) the resolved path
    is opened directly: the check still holds, the race window does not
    close. Not addressed, by design: hard links (indistinguishable from the
    blob's own name; creating one needs write access to ``rootdir`` and, on
    Linux with ``fs.protected_hardlinks``, to the target) and bind mounts.
    """
    path = _resolve_within(rootdir, key)
    if path is None:
        return None
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    nofollow = getattr(os, "O_NOFOLLOW", 0)

    def openat_nofollow(root: Path, parts: tuple[str, ...]) -> int:
        dir_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            for part in parts[:-1]:
                next_fd = os.open(
                    part, os.O_RDONLY | os.O_DIRECTORY | nofollow, dir_fd=dir_fd
                )
                os.close(dir_fd)
                dir_fd = next_fd
            return os.open(parts[-1], flags | nofollow, dir_fd=dir_fd)
        finally:
            os.close(dir_fd)

    try:
        if nofollow and os.open in os.supports_dir_fd:
            root = Path(rootdir).resolve()
            fd = openat_nofollow(root, path.relative_to(root).parts)
        else:
            fd = os.open(path, flags)
    except (OSError, ValueError):
        return None
    try:
        if stat.S_ISREG(os.fstat(fd).st_mode):
            return path, fd
    except OSError:
        pass
    os.close(fd)
    return None


def _iter_within(rootdir: "Path | str") -> Iterator[str]:
    """Yield the relative key of every file :func:`_open_within` would open.

    Walks ``rootdir`` without following symlinked directories and skips
    hidden entries (as ``dol.Files`` does). A plain regular file met on that
    walk is physically inside the root and is yielded as is; a symlink is
    yielded only if it passes the same gate every read goes through, so a
    listing never names a file the store would then refuse to read, and a
    symlink cycle cannot loop it. Keys use the OS separator, like
    ``dol.Files``' relative keys, and come out sorted per directory.
    """
    root = Path(rootdir)

    def walk(relative_dir: str) -> Iterator[str]:
        try:
            with os.scandir(root / relative_dir) as scan:
                entries = sorted(scan, key=lambda entry: entry.name)
        except OSError:
            return
        for entry in entries:
            if entry.name.startswith("."):
                continue
            key = os.path.join(relative_dir, entry.name) if relative_dir else entry.name
            try:
                if entry.is_dir(follow_symlinks=False):
                    yield from walk(key)
                elif entry.is_file(follow_symlinks=False):
                    yield key
                elif entry.is_symlink():
                    opened = _open_within(root, key)
                    if opened is not None:
                        os.close(opened[1])
                        yield key
            except OSError:
                continue

    return walk("")


class _ContainedDirStore(MutableMapping):
    """A ``dol.Files``-like store whose keys cannot leave its ``rootdir``.

    ``dol.Files`` joins keys onto its root by string and follows ``..`` and
    symlinks, so a key is a path anywhere on disk. This wrapper routes every
    key through the containment seam of the blob reads (lacing#50/#55).
    A key is accepted only if (see :meth:`_contained_key`):

    - it has no ``..`` segment — refused outright rather than normalised, so
      ``"x/../b"`` can never alias record ``b``;
    - it is relative (no absolute path, no drive) and :func:`_resolve_within`
      keeps it inside ``rootdir`` — which refuses NUL bytes and symlinks
      pointing out; and
    - its parent directory resolves inside ``rootdir`` too, so acting on the
      final *name* (a delete never follows it) cannot land outside.

    Reads go through :func:`_open_within`, the same descriptor-based,
    ``O_NOFOLLOW`` read as :meth:`ArtifactStore.get_blob`. Writes go to the
    resolved path through ``dol.atomic_write`` (a same-folder temp file, then
    a rename), so a write killed mid-way leaves the previous value, never a
    truncated one (lacing#118). A rename needs write access to the folder, not
    the file: a read-only record is replaced (its mode is kept), hard links to
    it are detached and its owner is not kept. Deletes are delegated to the wrapped store on
    the (normalised) key the caller gave, so its delete policy (e.g. trash) is
    unchanged, and deleting an in-root symlink removes the link, not its
    target. Writing over something that is not a regular file (a FIFO would
    hang the writer) is refused. Listing is :func:`_iter_within`: no
    symlinked directories followed.

    A refused key raises ``KeyError`` on get/set/del and is not ``in`` the
    store. Writes are checked by name, then written by name through
    ``atomic_write``: a party that can already write inside ``rootdir`` could
    race a symlink in between. That is the same point-in-time caveat as
    :meth:`ArtifactStore.blob_path`; keys from outside the store cannot open
    it.

    >>> import tempfile
    >>> store = _ContainedDirStore(Files(tempfile.mkdtemp()))
    >>> store["a.json"] = b"{}"
    >>> list(store), "a.json" in store, "../a.json" in store
    (['a.json'], True, False)
    >>> store["../../escaped.json"] = b"{}"
    Traceback (most recent call last):
    ...
    KeyError: "'../../escaped.json' does not resolve inside the store root"
    """

    def __init__(self, store: MutableMapping) -> None:
        self.store = store
        self.rootdir = store.rootdir

    def _contained_key(self, key: object) -> str | None:
        """``key`` normalised, if it names an entry inside ``rootdir``; else None."""
        if not isinstance(key, str) or os.path.isabs(key) or os.path.splitdrive(key)[0]:
            return None
        separators = {"/", os.sep, os.altsep} - {None}
        if key.endswith(tuple(separators)):
            return None  # names a directory, never an entry
        segments = [key]
        for separator in separators:
            segments = [part for seg in segments for part in seg.split(separator)]
        if ".." in segments or _resolve_within(self.rootdir, key) is None:
            return None
        normalised = os.path.normpath(key)
        parent = os.path.dirname(normalised)
        if parent and _resolve_within(self.rootdir, parent) is None:
            return None
        return normalised

    def _refuse(
        self, key: object, reason: str = "does not resolve inside the store root"
    ) -> KeyError:
        return KeyError(f"{key!r} {reason}")

    def __getitem__(self, key: str) -> bytes:
        contained = self._contained_key(key)
        opened = None if contained is None else _open_within(self.rootdir, contained)
        if opened is None:
            raise KeyError(key)
        with os.fdopen(opened[1], "rb") as file:
            return file.read()

    def writable_target(self, key: str) -> str:
        """The path a write of ``key`` would land on; ``KeyError`` if it would
        be refused. Touches nothing: :meth:`__setitem__` is this, then the write."""
        contained = self._contained_key(key)
        if contained is None:
            raise self._refuse(key)
        target = _resolve_within(self.rootdir, contained)
        if target is None:
            raise self._refuse(key)
        too_long = _name_too_long(contained, self.rootdir)
        if too_long is not None:  # stat says "not found" below a missing folder
            raise self._refuse(
                key, f"has a name part too long to write ({too_long!r:.40})"
            )
        try:
            is_regular = stat.S_ISREG(os.stat(target).st_mode)
        except FileNotFoundError:
            is_regular = True  # nothing there yet: a plain create
        except OSError as error:  # e.g. a name too long for the filesystem
            raise self._refuse(key, f"cannot be written ({error})") from error
        if not is_regular:
            raise self._refuse(key, "names something that is not a regular file")
        return target

    def __setitem__(self, key: str, value: bytes) -> None:
        target = self.writable_target(key)
        # dol's Files does not create parent directories; ``target`` is already
        # resolved inside rootdir, so creating its parents cannot escape.
        try:
            with dir_made(Path(target).parent):
                # Old record or new one, never a truncated one (lacing#118).
                atomic_write(target, value)
        except OSError as error:
            raise self._refuse(key, f"cannot be written ({error})") from error

    def __delitem__(self, key: str) -> None:
        if key not in self:
            raise KeyError(key)
        del self.store[self._contained_key(key)]

    def __contains__(self, key: object) -> bool:
        contained = self._contained_key(key)
        if contained is None:
            return False
        opened = _open_within(self.rootdir, contained)
        if opened is None:
            return False
        os.close(opened[1])
        return True

    def __iter__(self) -> Iterator[str]:
        return _iter_within(self.rootdir)

    def __len__(self) -> int:
        return sum(1 for _ in self)


_FALLBACK_NAME_MAX = 255  # bytes: the common filesystem limit


def _name_too_long(path: str, rootdir: str) -> str | None:
    """The first part of ``path`` whose UTF-8 length exceeds the filesystem's
    name limit under ``rootdir``, else None. A write below a missing folder
    cannot be probed with ``stat`` (it says "not found", not "too long")."""
    try:
        limit = os.pathconf(rootdir, "PC_NAME_MAX")
    except (AttributeError, ValueError, OSError):  # Windows, or no such folder
        limit = _FALLBACK_NAME_MAX
    parts = path.replace(os.sep, "/").split("/")
    return next((p for p in parts if len(p.encode("utf-8")) > limit), None)


def _record_json(record: BaseModel) -> bytes:
    """A catalog record as the bytes :meth:`ArtifactStore.from_directory` files."""
    return record.model_dump_json(indent=2).encode("utf-8")


def _catalog_filename(artifact_id: str) -> str:
    """``<id>.json``; an id ending in a separator names a directory: ``KeyError``."""
    if artifact_id.endswith(("/", os.sep)):
        raise KeyError(f"{artifact_id!r} names a directory, not an artifact")
    return f"{artifact_id}.json"


_SPOOL_PREFIX, _SPOOL_SUFFIX = ".blob-", ".part"
"""How lacing named its blob staging file before it moved to
``dol.write_content_addressed``. A kill during an older version's write leaves such a
file, so :meth:`ArtifactStore.interrupted_writes` still lists it. The leading ``.`` is
load-bearing: hidden entries are what keep staging files out of
:meth:`ArtifactStore.iter_blobs` (and ``dol.Files``' listing)."""


_SPOOL_NAME_PATTERN = re.compile(
    "(?:"
    + TEMP_NAME_PATTERN.pattern
    + ")|(?:"
    + re.escape(_SPOOL_PREFIX)
    + ".+"
    + re.escape(_SPOOL_SUFFIX)
    + ")",
    re.DOTALL,
)
"""The full name of a blob staging file, for ``dol.interrupted_writes``: dol's own
temp name (what ``write_content_addressed`` stages under) or the older
``.blob-*.part`` spool."""

_BLOB_MODE = 0o600
"""Blobs are private to their owner; dol's default would follow the umask."""

_HASH_CHUNK_BYTES = 1 << 20
"""Bytes read at a time when re-hashing a stored blob (:meth:`ArtifactStore.verify_blobs`)."""


def _spool_chunks_to_dir(chunks: Iterable[bytes], rootdir: Path) -> str:
    """Write ``chunks`` into ``rootdir`` under their sha256, atomically; return the hash.

    ``dol.write_content_addressed`` hashes while it stages the bytes in a same-folder
    temp and renames it to the hash name, so a reader that finds the hash finds the
    whole blob, never a prefix of it (lacing#25); a blob already there with the same
    size is kept, not rewritten. ``dir_made`` creates ``rootdir`` for the write and
    removes what it made if the write fails (lacing#155).
    """
    with dir_made(rootdir):
        return write_content_addressed(rootdir, chunks, perms=_BLOB_MODE)
