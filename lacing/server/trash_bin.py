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
import threading
from collections.abc import Callable, Hashable, Iterator, MutableMapping
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from lacing.store.locking import store_identity as _identity

#: How long a deleted annotation stays restorable.
DFLT_MAX_AGE = timedelta(days=30)
#: The most entries a bin keeps; the oldest deletions go first.
DFLT_MAX_ENTRIES = 1000
#: How often, at most, a put scans the whole bin for expired entries; a bin past
#: ``max_entries`` is pruned on every put regardless.
DFLT_PRUNE_EVERY = timedelta(hours=1)
#: Past ``max_entries``, a prune keeps this share of it, so the next full scan is
#: some puts away rather than on every put.
DFLT_PRUNE_TO = 0.9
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
    otherwise at most once per ``prune_every``; so an entry past ``max_age`` is
    forgotten at the next deletion after that scan is due, and can be listed until then. It never fails the put: an entry whose
    ``deleted_at`` is missing or unreadable ranks as the oldest, a naive one is
    read as UTC, a corrupt one (bad JSON) is dropped first, one whose read fails
    (permissions, file handles) is kept and logged, and an entry another process
    removes meanwhile is skipped. Going over ``max_entries`` prunes down to
    ``prune_to`` of it, so the scans stay rare in a full bin. Keys are
    ``str(UUID)``: a backend of files needs flat names.

    >>> from datetime import datetime, timedelta, timezone
    >>> t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    >>> bin = BoundedTrash(
    ...     {}, max_entries=2, max_age=timedelta(days=1), prune_to=1.0, now=lambda: t0
    ... )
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
        prune_to: float = DFLT_PRUNE_TO,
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
        if not 0 < prune_to <= 1:  # also refuses NaN
            raise ValueError(f"prune_to must be in (0, 1], got {prune_to}")
        self.prune_to = prune_to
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

    def __contains__(self, key: object) -> bool:
        return key in self.entries  # without reading it: a corrupt entry is still there

    def __iter__(self) -> Iterator[str]:
        return iter(self.entries)

    def __len__(self) -> int:
        return len(self.entries)

    def _prune_if_due(self, *, keep: str) -> None:
        now = self._now()
        over = self.max_entries is not None and len(self.entries) > self.max_entries
        due = (
            self._last_scan is None
            or now < self._last_scan  # the clock went back
            or now - self._last_scan >= self.prune_every
        )
        if over or (due and self.max_age is not None):
            self._last_scan = now
            keep_count = None
            if self.max_entries is not None:
                keep_count = self.max_entries
                if over:  # down to a low-water mark, so the next puts do not scan
                    keep_count = max(1, int(self.max_entries * self.prune_to))
            self._prune(keep=keep, now=now, keep_count=keep_count)

    def _prune(self, *, keep: str, now: datetime, keep_count: int | None) -> None:
        dated = []
        for key in list(self.entries):
            try:
                dated.append((deleted_at_of(self.entries[key]), key))
            except KeyError:  # removed by another process meanwhile
                continue
            except ValueError:  # a corrupt entry (bad JSON or bytes): drop it first
                dated.append((_OLDEST, key))
            except Exception:  # a read that failed (permissions, file handles): keep it
                _log.warning("cannot read trash entry %r", key, exc_info=True)
                continue
        dated.sort(reverse=True)  # newest first
        cutoff = None if self.max_age is None else now - self.max_age
        for rank, (deleted_at, key) in enumerate(dated):
            too_many = keep_count is not None and rank >= keep_count
            too_old = cutoff is not None and deleted_at < cutoff
            if key != keep and (too_many or too_old):
                try:
                    discard(self.entries, key)
                except OSError:  # one undeletable file does not stop the prune
                    _log.warning("cannot remove trash entry %r", key, exc_info=True)


def readable_entries(trash: MutableMapping) -> Iterator[dict]:
    """The entries of ``trash`` that can be read, skipping a corrupt or vanished one."""
    try:
        keys = list(trash)
    except Exception:  # the folder itself cannot be listed: say so, do not look empty
        _log.warning("cannot list the trash", exc_info=True)
        return
    for key in keys:
        try:
            entry = trash[key]
        except KeyError:  # forgotten by another process since the listing
            continue
        except Exception:
            _log.warning("skipping unreadable trash entry %r", key, exc_info=True)
            continue
        if isinstance(entry, dict):
            yield entry
        else:
            _log.warning(
                "skipping trash entry %r: not an entry (%s)", key, type(entry).__name__
            )


def discard(trash: MutableMapping, key: str) -> None:
    """``del trash[key]`` if it is there: another process may have pruned it."""
    try:
        del trash[key]
    except KeyError:
        pass


def forget(trash: MutableMapping, key: str) -> None:
    """:func:`discard`, for when the entry's removal comes after the work it must not
    undo: a failure to remove it is logged, not raised."""
    try:
        discard(trash, key)
    except OSError:
        _log.warning("cannot remove trash entry %r", key, exc_info=True)


def deleted_at_of(entry: Any) -> datetime:
    """When ``entry`` was deleted, aware; the oldest possible time if unreadable."""
    try:
        at = datetime.fromisoformat(entry[DELETED_AT])
    except (TypeError, KeyError, ValueError):
        return _OLDEST
    return at if at.tzinfo is not None else at.replace(tzinfo=timezone.utc)


_PERSISTENT: dict[Hashable, BoundedTrash] = {}
#: The bounds a folder's bin is made with, and a later call must repeat (``now`` is not one).
_BOUND_NAMES = frozenset({"max_entries", "max_age", "prune_every", "prune_to"})


def persistent_trash(
    store: Any, *, folder: str | os.PathLike | None = None, **bounds
) -> BoundedTrash:
    """A bin kept as one JSON file per entry in ``folder``, so it survives a restart.

    ``folder`` defaults to ``<store file>.trash`` for a store on a file; a store with
    no file (Postgres, in memory) needs one given. The folder is created if missing
    on every call. Each file is written atomically, and a forgotten entry's file is
    removed, not moved to the OS trash. ``bounds`` are :class:`BoundedTrash`'s
    keywords, applied when the folder's bin is first made (other bounds for it
    later raise ``ValueError``; a keyword that is none of them, ``TypeError``): one bin per folder is
    kept for the process, so calling this per request is cheap. One process per
    folder: :func:`lacing.store.locking.writing` orders the writers of a store,
    not of its trash folder. Install it in a server (and pass the same bin to
    :func:`lacing.server.mcp.build_mcp_server` as ``trash=``)::

        app.dependency_overrides[get_trash] = (
            lambda store=Depends(get_store): persistent_trash(store)
        )
    """
    unknown = sorted(set(bounds) - _BOUND_NAMES - {"now"})
    if unknown:
        raise TypeError(f"persistent_trash() got unexpected keyword(s) {unknown}")
    if folder is None:
        identity = _identity(store)
        if identity is None or identity[0] != "file":
            raise ValueError(
                "this store has no file to keep its trash beside: pass folder="
            )
        folder = identity[1] + TRASH_FOLDER_SUFFIX
    folder = os.path.realpath(folder)
    os.makedirs(folder, exist_ok=True)  # again on each call: it may have been removed
    bin = _PERSISTENT.get(folder)
    checked = {
        n: v for n, v in bounds.items() if n in _BOUND_NAMES
    }  # `now` is a clock, not a bound
    if bin is not None and checked:
        made = {n: getattr(bin, n) for n in checked}
        if made != checked:
            raise ValueError(
                f"the trash bin in {folder!r} was made with {made}, not {checked}: "
                "a folder has one bin per process, so pass its bounds once"
            )
    if bin is None:
        from dol import Jsons

        # strict: a failed read or delete (EACCES, EMFILE) must raise so it is logged, not read as a missing key
        files = Jsons(
            folder, atomic=True, delete_func=os.remove, strict_key_errors=True
        )
        bin = _PERSISTENT[folder] = BoundedTrash(files, **bounds)
    return bin


_BINS: dict[Hashable, BoundedTrash] = {}
_BINDING = threading.Lock()


def trash_for(store: Any) -> MutableMapping:
    """The default bin of ``store``.

    Stores opened on the same file, or the same database ``(owner, project)``,
    share one, so a server that opens a store per request keeps its trash. Any
    other store holds its own.
    """
    identity = _identity(store)
    if identity is not None:
        return _BINS.setdefault(identity, BoundedTrash({}))
    if getattr(store, "_trash", None) is None:
        with _BINDING:  # two first requests at once must get the same bin
            if getattr(store, "_trash", None) is None:
                store._trash = BoundedTrash({})
    return store._trash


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
            forget(trash, key)
    return removed
