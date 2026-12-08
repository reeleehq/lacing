"""Where deleted annotations are kept, shared by the HTTP and MCP surfaces.

A bin is a ``MutableMapping`` ``str(id) -> {"annotation", "deleted_at"}``.
:func:`trash_for` picks the default one: in memory, so it lasts as long as the
process.
"""

from __future__ import annotations

import os
from collections.abc import Hashable, MutableMapping
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

_BINS: dict[Hashable, dict] = {}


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
        return _BINS.setdefault(identity, {})
    trash = getattr(store, "_trash", None)
    if trash is None:
        trash = store._trash = {}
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
