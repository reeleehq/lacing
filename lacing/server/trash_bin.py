"""Where deleted annotations are kept, shared by the HTTP and MCP surfaces.

A bin is a ``MutableMapping`` ``str(id) -> {"annotation", "deleted_at"}``.
:func:`trash_for` picks the default one: in memory, so it lasts as long as the
process. :func:`persistent_trash` keeps one in a folder, for a server to install
with ``app.dependency_overrides[get_trash]``. Both are :class:`BoundedTrash`: a
bin forgets entries older than :data:`DFLT_MAX_AGE` and keeps at most
:data:`DFLT_MAX_ENTRIES` (lacing#217).
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Hashable, Iterator, MutableMapping
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

#: How long a deleted annotation stays restorable.
DFLT_MAX_AGE = timedelta(days=30)
#: The most entries a bin keeps; the oldest deletions go first.
DFLT_MAX_ENTRIES = 1000
#: How often, at most, a put scans the whole bin for expired entries; a bin past
#: ``max_entries`` is pruned on every put regardless.
DFLT_PRUNE_EVERY = timedelta(hours=1)
#: Suffix of the folder :func:`persistent_trash` keeps beside a store's file.
TRASH_FOLDER_SUFFIX = ".trash"
#: The field of a bin entry that holds when the annotation was deleted (ISO 8601).
DELETED_AT = "deleted_at"

_OLDEST = datetime.min.replace(tzinfo=timezone.utc)
_log = logging.getLogger(__name__)


class BoundedTrash(MutableMapping):
    """A bin over ``entries`` that forgets the deletions older than ``max_age`` and,
    past ``max_entries``, the oldest ones.

    Pruning happens on a put: on every put once the bin is over ``max_entries``,
    otherwise at most once per ``prune_every``; so an expired entry can still be
    listed until the next deletion. It never fails the put: an entry whose
    ``deleted_at`` is missing or unreadable ranks as the oldest, a naive one is
    read as UTC, and an entry another process removes meanwhile is skipped. Keys
    are ``str(UUID)``: a backend of files needs flat names.

    >>> from datetime import datetime, timedelta, timezone
    >>> t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    >>> bin = BoundedTrash({}, max_entries=2, max_age=timedelta(days=1), now=lambda: t0)
    >>> for i in range(3):
    ...     bin[str(i)] = {"annotation": {}, "deleted_at": (t0 + timedelta(seconds=i)).isoformat()}
    >>> sorted(bin)  # the oldest deletion went
    ['1', '2']
    """

    def __init__(
        self,
        entries: MutableMapping,
        *,
        max_entries: int | None = DFLT_MAX_ENTRIES,
        max_age: timedelta | None = DFLT_MAX_AGE,
        prune_every: timedelta = DFLT_PRUNE_EVERY,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        if max_entries is not None and max_entries < 1:
            raise ValueError(f"max_entries must be at least 1, got {max_entries}")
        if max_age is not None and max_age <= timedelta(0):
            raise ValueError(f"max_age must be positive, got {max_age}")
        self.entries = entries
        self.max_entries = max_entries
        self.max_age = max_age
        self.prune_every = prune_every
        self._now = now
        self._last_scan: datetime | None = None

    def __getitem__(self, key: str) -> dict:
        return self.entries[key]

    def __setitem__(self, key: str, entry: dict) -> None:
        self.entries[key] = entry
        try:
            self._prune_if_due(keep=key)
        except Exception:  # best effort: a deletion must not fail for its bin
            _log.warning("could not prune the trash", exc_info=True)

    def __delitem__(self, key: str) -> None:
        del self.entries[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self.entries)

    def __len__(self) -> int:
        return len(self.entries)

    def _prune_if_due(self, *, keep: str) -> None:
        now = self._now()
        over = self.max_entries is not None and len(self.entries) > self.max_entries
        due = self._last_scan is None or now - self._last_scan >= self.prune_every
        if over or (due and self.max_age is not None):
            self._last_scan = now
            self._prune(keep=keep, now=now)

    def _prune(self, *, keep: str, now: datetime) -> None:
        dated = []
        for key in list(self.entries):
            try:
                dated.append((_deleted_at(self.entries[key]), key))
            except KeyError:  # removed by another process meanwhile
                continue
        dated.sort(reverse=True)  # newest first
        cutoff = None if self.max_age is None else now - self.max_age
        for rank, (deleted_at, key) in enumerate(dated):
            too_many = self.max_entries is not None and rank >= self.max_entries
            too_old = cutoff is not None and deleted_at < cutoff
            if key != keep and (too_many or too_old):
                self.entries.pop(key, None)


def _deleted_at(entry: Any) -> datetime:
    """When ``entry`` was deleted, aware; the oldest possible time if unreadable."""
    try:
        at = datetime.fromisoformat(entry[DELETED_AT])
    except (TypeError, KeyError, ValueError):
        return _OLDEST
    return at if at.tzinfo is not None else at.replace(tzinfo=timezone.utc)


_PERSISTENT: dict[Hashable, BoundedTrash] = {}


def persistent_trash(
    store: Any, *, folder: str | os.PathLike | None = None, **bounds
) -> BoundedTrash:
    """A bin kept as one JSON file per entry in ``folder``, so it survives a restart.

    ``folder`` defaults to ``<store file>.trash`` for a store on a file; a store with
    no file (Postgres, in memory) needs one given. The folder is created on the
    first call. Each file is written atomically, and a forgotten entry's file is
    removed, not moved to the OS trash. ``bounds`` are :class:`BoundedTrash`'s
    keywords. One bin per folder and bounds is kept for the process, so calling
    this per request is cheap. Install it in a server::

        app.dependency_overrides[get_trash] = (
            lambda store=Depends(get_store): persistent_trash(store)
        )
    """
    if folder is None:
        identity = _identity(store)
        if identity is None or identity[0] != "file":
            raise ValueError(
                "this store has no file to keep its trash beside: pass folder="
            )
        folder = identity[1] + TRASH_FOLDER_SUFFIX
    folder = os.path.realpath(folder)
    key = (folder, tuple(sorted(bounds.items())))
    bin = _PERSISTENT.get(key)
    if bin is None:
        from dol import Jsons

        os.makedirs(folder, exist_ok=True)
        files = Jsons(folder, atomic=True, delete_func=os.remove)
        bin = _PERSISTENT[key] = BoundedTrash(files, **bounds)
    return bin


_BINS: dict[Hashable, BoundedTrash] = {}


def _identity(store: Any) -> Hashable | None:
    """What two store objects over the same data share, when it can be told."""
    path = getattr(store, "_path", None)
    if path is not None and os.fspath(path) not in (":memory:", ""):
        return ("file", os.path.realpath(path))
    if hasattr(store, "_conninfo"):  # Postgres: one project of one owner
        return ("db", repr(store._conninfo), store._owner_id, store._project_id)
    return None


def trash_for(store: Any) -> MutableMapping:
    """The default bin of ``store``.

    Stores opened on the same file, or the same database ``(owner, project)``,
    share one, so a server that opens a store per request keeps its trash. Any
    other store holds its own.
    """
    identity = _identity(store)
    if identity is not None:
        return _BINS.setdefault(identity, BoundedTrash({}))
    trash = getattr(store, "_trash", None)
    if trash is None:
        trash = store._trash = BoundedTrash({})
    return trash


def remove_keeping_copy(store: Any, trash: MutableMapping, annotation_id: UUID):
    """``store.remove``, with the annotation put in ``trash``; ``None`` if absent.

    The copy is written first, so a failure in between loses nothing, and taken
    back if the removal does not happen.
    """
    by_id = getattr(store, "by_id", None)
    doomed = (
        by_id(annotation_id)
        if callable(by_id)
        else next((a for a in store.all() if a.id == annotation_id), None)
    )
    if doomed is None:
        return store.remove(annotation_id)
    key = str(annotation_id)
    trash[key] = {
        "annotation": doomed.model_dump(mode="json"),
        DELETED_AT: datetime.now(timezone.utc).isoformat(),
    }
    removed = None
    try:
        removed = store.remove(annotation_id)
    finally:
        if removed is None:
            trash.pop(key, None)
    return removed
