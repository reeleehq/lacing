"""Where deleted annotations are kept, shared by the HTTP and MCP surfaces.

A bin is a ``MutableMapping`` ``str(id) -> {"annotation", "deleted_at"}``.
:func:`trash_for` picks the default one: in memory, so it lasts as long as the
process. :func:`persistent_trash` keeps one in a folder, for a server to install
with ``app.dependency_overrides[get_trash]``. Both are :class:`BoundedTrash`: a
bin forgets entries older than :data:`DFLT_MAX_AGE` and keeps at most
:data:`DFLT_MAX_ENTRIES` (lacing#217).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Hashable, Iterator, MutableMapping
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

#: How long a deleted annotation stays restorable.
DFLT_MAX_AGE = timedelta(days=30)
#: The most entries a bin keeps; the oldest deletions go first.
DFLT_MAX_ENTRIES = 1000
#: Suffix of the folder :func:`persistent_trash` keeps beside a store's file.
TRASH_FOLDER_SUFFIX = ".trash"


class BoundedTrash(MutableMapping):
    """A bin over ``entries`` that forgets: each put drops the entries older than
    ``max_age`` and, past ``max_entries``, the oldest deletions.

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
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self.entries = entries
        self.max_entries = max_entries
        self.max_age = max_age
        self._now = now

    def __getitem__(self, key: str) -> dict:
        return self.entries[key]

    def __setitem__(self, key: str, entry: dict) -> None:
        self.entries[key] = entry
        self._prune(keep=key)

    def __delitem__(self, key: str) -> None:
        del self.entries[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self.entries)

    def __len__(self) -> int:
        return len(self.entries)

    def _prune(self, *, keep: str) -> None:
        by_age = sorted(
            (
                (datetime.fromisoformat(e["deleted_at"]), k)
                for k, e in self.entries.items()
            ),
            reverse=True,  # newest first
        )
        cutoff = None if self.max_age is None else self._now() - self.max_age
        for rank, (deleted_at, key) in enumerate(by_age):
            too_many = self.max_entries is not None and rank >= self.max_entries
            too_old = cutoff is not None and deleted_at < cutoff
            if key != keep and (too_many or too_old):
                self.entries.pop(key, None)


def persistent_trash(
    store: Any, *, folder: str | os.PathLike | None = None, **bounds
) -> BoundedTrash:
    """A bin kept as one JSON file per entry in ``folder``, so it survives a restart.

    ``folder`` defaults to ``<store file>.trash`` for a store on a file; a store with
    no file (Postgres, in memory) needs one given. Each file is written atomically.
    ``bounds`` are :class:`BoundedTrash`'s ``max_entries``, ``max_age`` and ``now``.
    Install it in a server::

        app.dependency_overrides[get_trash] = (
            lambda store=Depends(get_store): persistent_trash(store)
        )
    """
    from dol import Jsons

    if folder is None:
        identity = _identity(store)
        if identity is None or identity[0] != "file":
            raise ValueError(
                "this store has no file to keep its trash beside: pass folder="
            )
        folder = identity[1] + TRASH_FOLDER_SUFFIX
    os.makedirs(folder, exist_ok=True)
    return BoundedTrash(Jsons(os.fspath(folder), atomic=True), **bounds)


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
        "deleted_at": datetime.now(timezone.utc).isoformat(),
    }
    removed = None
    try:
        removed = store.remove(annotation_id)
    finally:
        if removed is None:
            del trash[key]
    return removed
