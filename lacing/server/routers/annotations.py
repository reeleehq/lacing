"""Annotation endpoints.

POST   /annotations                 create
GET    /annotations                 list (filter by tier + time window + relation)
GET    /annotations/{id}            get one (returns ETag header)
PATCH  /annotations/{id}            partial update (requires If-Match)
PATCH  /annotations                 several partial updates, all or none
DELETE /annotations/{id}            remove
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, ValidationError

from lacing.allen import AllenRelation
from lacing.model import (
    Annotation,
    AnnotationRef,
    MediaRef,
    NodeRef,
    Provenance,
    Reference,
)
from lacing.server.deps import get_oplog, get_store, get_trash
from lacing.store.base import StoreRefusedError
from lacing.store.locking import writing
from lacing.server.etag import annotation_etag, matches, parse_if_match
from lacing.server.trash_bin import remove_keeping_copy
from lacing.server.operations import default_provenance
from lacing.store.postgres import TierOverlapError
from lacing.time import RationalTime, TimeInterval


router = APIRouter(prefix="/annotations", tags=["annotations"])


# ---------------------------------------------------------------------------
# DTOs
# ---------------------------------------------------------------------------


class AnnotationIn(BaseModel):
    """Wire-format incoming annotation. ``id`` and ``provenance`` are optional;
    server fills them in if missing.
    """

    model_config = {"extra": "forbid"}

    id: UUID | None = None
    tier: str
    reference: dict[str, Any] = Field(
        ..., description="Discriminated reference (kind: media|node|annotation)."
    )
    body: dict[str, Any]
    body_schema_uri: str
    provenance: dict[str, Any] | None = None
    confidence: float | None = None


#: Entries one ``PATCH /annotations`` may carry.
MAX_BATCH_PATCH = 1000

#: Unprocessable content: a well-formed request whose values are invalid
#: (starlette renamed the constant; the code is what the wire carries).
_UNPROCESSABLE = 422

_REFERENCE_MODELS = {"media": MediaRef, "node": NodeRef, "annotation": AnnotationRef}


def _build_reference(payload: dict[str, Any]) -> Reference:
    """A reference from its wire form: 400 for an unknown ``kind``, 422 for one
    whose values are invalid (an interval ending before it starts), never a 500."""
    model = _REFERENCE_MODELS.get(payload.get("kind"))
    if model is not None:
        try:
            return model.model_validate(payload)
        except ValidationError as exc:
            raise HTTPException(_UNPROCESSABLE, detail=str(exc)) from exc
    kind = payload.get("kind")
    raise HTTPException(
        status.HTTP_400_BAD_REQUEST,
        detail=f"reference.kind must be media|node|annotation, got {kind!r}",
    )


def _build_annotation(payload: AnnotationIn) -> Annotation:
    """An annotation from its wire form: 422 for invalid values (a confidence
    outside [0, 1], a bad ``body_schema_uri``, an incomplete provenance), never a 500."""
    reference = _build_reference(payload.reference)
    try:
        if payload.provenance is None:
            provenance = default_provenance()
        else:
            provenance = Provenance.model_validate(payload.provenance)
        return Annotation(
            id=payload.id or uuid4(),
            tier=payload.tier,
            reference=reference,
            body=payload.body,
            body_schema_uri=payload.body_schema_uri,
            provenance=provenance,
            confidence=payload.confidence,
        )
    except ValidationError as exc:
        raise HTTPException(_UNPROCESSABLE, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _lookup(store: Any, annotation_id: UUID) -> Annotation | None:
    """By the store's ``by_id`` when it has one, else a scan."""
    by_id = getattr(store, "by_id", None)
    if callable(by_id):
        return by_id(annotation_id)
    return next((a for a in store.all() if a.id == annotation_id), None)


def _find(store: Any, annotation_id: UUID) -> Annotation:
    annotation = _lookup(store, annotation_id)
    if annotation is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail=f"annotation {annotation_id} not found"
        )
    return annotation


def _as_stored(store: Any, annotation: Annotation) -> Annotation:
    """What a later read returns: a store may normalise on write (a time rate),
    and the ETag handed out must be the one that read will carry.

    A failing re-read falls back to what was sent: the write has happened, and it
    still has to reach the op-log.
    """
    try:
        return _lookup(store, annotation.id) or annotation
    except Exception:
        return annotation


# ---------------------------------------------------------------------------
# endpoints
# ---------------------------------------------------------------------------


@router.post("", status_code=status.HTTP_201_CREATED)
def create_annotation(
    payload: AnnotationIn,
    response: Response,
    store=Depends(get_store),
    oplog=Depends(get_oplog),
) -> dict[str, Any]:
    """Create an annotation from the request body."""
    with writing(store):
        annotation = _build_annotation(payload)
        if payload.id is not None and _lookup(store, payload.id) is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail=f"annotation {payload.id} already exists",
            )
        with _refusals_as_http():  # a tier the store lacks is a 422, not a 500
            store.add(annotation)
        annotation = _as_stored(store, annotation)
        clock = oplog.append(
            "add_annotation",
            target_id=str(annotation.id),
            payload={"annotation": annotation.model_dump(mode="json")},
            actor=annotation.provenance.was_attributed_to,
        )
        response.headers["ETag"] = annotation_etag(annotation)
        response.headers["X-Lacing-Clock"] = str(clock)
        return annotation.model_dump(mode="json")


@router.get("/{annotation_id}")
def get_annotation(
    annotation_id: UUID,
    response: Response,
    store=Depends(get_store),
) -> dict[str, Any]:
    """Find an annotation by id, or ``None``."""
    annotation = _find(store, annotation_id)
    response.headers["ETag"] = annotation_etag(annotation)
    return annotation.model_dump(mode="json")


@router.delete("/{annotation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_annotation(
    annotation_id: UUID,
    store=Depends(get_store),
    oplog=Depends(get_oplog),
    trash=Depends(get_trash),
) -> Response:
    """Delete an annotation by id. A copy goes to the trash (see ``/trash``)."""
    with writing(store):
        removed = remove_keeping_copy(store, trash, annotation_id)
        if removed is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                detail=f"annotation {annotation_id} not found",
            )
        clock = oplog.append(
            "remove_annotation",
            target_id=str(annotation_id),
            payload={},
            actor=removed.provenance.was_attributed_to,
        )
        response = Response(status_code=status.HTTP_204_NO_CONTENT)
        response.headers["X-Lacing-Clock"] = str(clock)
        return response


@router.get("")
def list_annotations(
    store=Depends(get_store),
    tier: str | None = Query(None, description="Filter by tier name."),
    start: float | None = Query(
        None, description="Window start (seconds); requires `end`."
    ),
    end: float | None = Query(
        None, description="Window end (seconds); requires `start`."
    ),
    relation: str = Query(
        "intersects",
        description="Allen relation: intersects, during, contains, overlaps, "
        "meets, starts, finishes, equals.",
    ),
    rate: int = Query(24000, description="Quantization rate for window seconds."),
    limit: int = Query(1000, ge=1, le=10000),
) -> list[dict[str, Any]]:
    """List annotations, optionally filtered by tier and time window."""
    iter_all = getattr(store, "all", None)
    if not callable(iter_all):
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR, detail="store does not expose .all()"
        )

    iter_anns = iter_all()
    if start is not None or end is not None:
        if start is None or end is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="`start` and `end` must be given together",
            )
        try:
            window = TimeInterval(
                RationalTime.from_seconds(str(start), rate=rate),
                RationalTime.from_seconds(str(end), rate=rate),
            )
        except Exception as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        method = getattr(store, relation, None)
        if method is None or not callable(method):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail=f"unknown relation {relation!r}. Try one of: "
                f"{', '.join(r.name.lower() for r in AllenRelation)}",
            )
        iter_anns = method(window)

    if tier is not None:
        iter_anns = (a for a in iter_anns if a.tier == tier)

    results: list[dict[str, Any]] = []
    for ann in iter_anns:
        if len(results) >= limit:
            break
        results.append(ann.model_dump(mode="json"))
    return results


class AnnotationPatch(BaseModel):
    """Partial update payload.

    ``reference`` moves the annotation (another interval, another asset, or a
    node or annotation target): a timeline editor's drag, resize, ripple and
    nudge (lacing#213). It is validated as on create; the patched annotation is
    validated whole, and written with the store's atomic :meth:`update`, so the
    interval index moves in the same write.
    """

    model_config = {"extra": "forbid"}

    tier: str | None = None
    reference: dict[str, Any] | None = Field(
        None, description="Discriminated reference (kind: media|node|annotation)."
    )
    body: dict[str, Any] | None = None
    body_schema_uri: str | None = None
    confidence: float | None = None


def _patched(
    current: Annotation, patch: AnnotationPatch, if_match: str | None
) -> Annotation:
    """``current`` with ``patch`` applied; HTTPException if it may not be."""
    current_etag = annotation_etag(current)

    try:
        target = parse_if_match(if_match)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if target is None:
        raise HTTPException(
            status.HTTP_428_PRECONDITION_REQUIRED,
            detail="If-Match header is required for PATCH",
        )
    if not matches(current_etag, target):
        raise HTTPException(
            status.HTTP_412_PRECONDITION_FAILED,
            detail=f"ETag mismatch: have {current_etag}, requested If-Match {target!r}",
        )

    updates: dict[str, Any] = {}
    if patch.tier is not None:
        updates["tier"] = patch.tier
    if patch.reference is not None:
        updates["reference"] = _build_reference(patch.reference)
    if patch.body is not None:
        updates["body"] = patch.body
    if patch.body_schema_uri is not None:
        updates["body_schema_uri"] = patch.body_schema_uri
    if patch.confidence is not None:
        updates["confidence"] = patch.confidence

    try:  # model_copy does not validate: the whole patched annotation is
        updated = Annotation.model_validate({**current.model_dump(), **updates})
    except ValidationError as exc:
        raise HTTPException(_UNPROCESSABLE, detail=str(exc)) from exc
    return updated


@contextmanager
def _refusals_as_http():
    """Turn a write the store refuses into a 4xx instead of a 500."""
    try:
        yield
    except KeyError as exc:  # removed since it was read
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail=f"annotation {exc} not found"
        ) from exc
    except TierOverlapError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except StoreRefusedError as exc:  # every backend's integrity refusal (lacing#240)
        raise HTTPException(_UNPROCESSABLE, detail=str(exc)) from exc


def _log_update(oplog: Any, updated: Annotation) -> int:
    return oplog.append(
        "update_annotation",
        target_id=str(updated.id),
        payload={"annotation": updated.model_dump(mode="json")},
        actor=updated.provenance.was_attributed_to,
    )


@router.patch("/{annotation_id}")
def update_annotation(
    annotation_id: UUID,
    patch: AnnotationPatch,
    response: Response,
    if_match: str | None = Header(None, alias="If-Match"),
    store=Depends(get_store),
    oplog=Depends(get_oplog),
) -> dict[str, Any]:
    """Partial update with optimistic concurrency.

    Requires an ``If-Match`` header carrying the current ETag (or ``*``).
    Returns 412 Precondition Failed on mismatch.
    """
    with writing(store):
        updated = _patched(_find(store, annotation_id), patch, if_match)
        with _refusals_as_http():
            store.update(updated)  # one write: the id is never in neither place
        updated = _as_stored(store, updated)

        clock = _log_update(oplog, updated)
        response.headers["ETag"] = annotation_etag(updated)
        response.headers["X-Lacing-Clock"] = str(clock)
        return updated.model_dump(mode="json")


class BatchPatchItem(BaseModel):
    """One entry of ``PATCH /annotations``."""

    model_config = {"extra": "forbid"}

    id: UUID
    patch: AnnotationPatch
    if_match: str | None = None


@router.patch("")
def update_annotations(
    items: list[BatchPatchItem],
    response: Response,
    store=Depends(get_store),
    oplog=Depends(get_oplog),
) -> list[dict[str, Any]]:
    """Apply up to :data:`MAX_BATCH_PATCH` partial updates, all of them or none.

    Each entry is checked as ``PATCH /annotations/{id}`` checks it. If any fails,
    nothing is written and the response carries the first failure's status, with
    ``detail`` listing every failing entry as ``{id, status, detail}``. A write the
    store refuses (unregistered tier, overlap) fails the whole batch the same way.
    On success returns ``[{"annotation": ..., "etag": ...}]`` in the order given.
    """
    if not hasattr(store, "update_many"):
        raise HTTPException(
            status.HTTP_501_NOT_IMPLEMENTED, detail="store cannot update in batches"
        )
    if not 0 < len(items) <= MAX_BATCH_PATCH:
        raise HTTPException(
            _UNPROCESSABLE, detail=f"give 1 to {MAX_BATCH_PATCH} entries"
        )
    if len({item.id for item in items}) != len(items):
        raise HTTPException(_UNPROCESSABLE, detail="an id appears more than once")
    with writing(store):
        current = {item.id: _lookup(store, item.id) for item in items}

        updated, failures = [], []
        for item in items:
            try:
                if current[item.id] is None:
                    raise HTTPException(
                        status.HTTP_404_NOT_FOUND,
                        detail=f"annotation {item.id} not found",
                    )
                updated.append(_patched(current[item.id], item.patch, item.if_match))
            except HTTPException as exc:
                failures.append(
                    {
                        "id": str(item.id),
                        "status": exc.status_code,
                        "detail": exc.detail,
                    }
                )
        if failures:
            raise HTTPException(failures[0]["status"], detail=failures)

        with _refusals_as_http():
            store.update_many(updated)
        updated = [_as_stored(store, a) for a in updated]
        for annotation in updated:
            response.headers["X-Lacing-Clock"] = str(_log_update(oplog, annotation))
        return [
            {"annotation": a.model_dump(mode="json"), "etag": annotation_etag(a)}
            for a in updated
        ]
