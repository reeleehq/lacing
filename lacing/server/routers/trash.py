"""Deleted annotations: list them, restore one, or purge it for good (lacing#217).

GET    /trash                   what was deleted, newest first
POST   /trash/{id}/restore      put an annotation back
DELETE /trash/{id}              forget it

``DELETE /annotations/{id}`` removes the row from the store, so no reader needs a
filter, and keeps a copy here. Where the copies live is the
:func:`~lacing.server.deps.get_trash` dependency.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status

from lacing.model import Annotation
from lacing.server.deps import get_oplog, get_store, get_trash
from lacing.store.locking import write_lock_for, writing
from lacing.server.etag import annotation_etag
from lacing.server.trash_bin import deleted_at_of, discard, forget, readable_entries
from lacing.server.routers.annotations import _as_stored, _lookup, _refusals_as_http

router = APIRouter(prefix="/trash", tags=["trash"])


def _entry(trash: Any, annotation_id: UUID) -> dict[str, Any]:
    try:
        return trash[str(annotation_id)]
    except KeyError:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail=f"annotation {annotation_id} is not in the trash",
        ) from None
    except ValueError:  # a corrupt file: it can be purged, not restored
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"the trash entry {annotation_id} is corrupt; purge it",
        ) from None


@router.get("")
def list_trash(
    store=Depends(get_store), trash=Depends(get_trash)
) -> list[dict[str, Any]]:
    """Entries ``{"annotation", "deleted_at"}``, the most recently deleted first."""
    with write_lock_for(
        store
    ):  # a delete in this process must not resize the bin mid-read
        entries = list(readable_entries(trash))
    return sorted(entries, key=deleted_at_of, reverse=True)


@router.post("/{annotation_id}/restore", status_code=status.HTTP_201_CREATED)
def restore(
    annotation_id: UUID,
    response: Response,
    store=Depends(get_store),
    oplog=Depends(get_oplog),
    trash=Depends(get_trash),
) -> dict[str, Any]:
    """Put a deleted annotation back under its own id, and drop the trash entry.

    409 if that id is in the store again; 422 if the store refuses it because its
    tier is gone (stores that accept unregistered tiers just take it back).
    """
    with writing(store):
        annotation = Annotation.model_validate(
            _entry(trash, annotation_id)["annotation"]
        )
        if _lookup(store, annotation_id) is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail=f"annotation {annotation_id} already exists",
            )
        try:
            with _refusals_as_http():
                store.add(annotation)
        except HTTPException:
            raise
        except Exception as exc:  # e.g. a database's own constraint error
            if store.get_tier(annotation.tier) is not None:
                raise
            raise HTTPException(
                422, detail=f"tier {annotation.tier!r} is gone"
            ) from exc
        annotation = _as_stored(store, annotation)
        clock = oplog.append(
            "add_annotation",
            target_id=str(annotation.id),
            payload={"annotation": annotation.model_dump(mode="json")},
            actor=annotation.provenance.was_attributed_to,
        )
        forget(
            trash, str(annotation_id)
        )  # restored and logged already: a stuck file is not a failure
    response.headers["ETag"] = annotation_etag(annotation)
    response.headers["X-Lacing-Clock"] = str(clock)
    return annotation.model_dump(mode="json")


@router.delete("/{annotation_id}", status_code=status.HTTP_204_NO_CONTENT)
def purge(
    annotation_id: UUID, store=Depends(get_store), trash=Depends(get_trash)
) -> Response:
    """Drop an entry from the trash.

    Not an erasure: the op-log still holds the annotation as it was added.
    """
    with writing(store):
        if str(annotation_id) not in trash:
            _entry(trash, annotation_id)  # the 404
        try:
            discard(
                trash, str(annotation_id)
            )  # without reading it: a corrupt entry can go
        except OSError as exc:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"cannot remove the trash entry: {exc.strerror or exc}",
            ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
