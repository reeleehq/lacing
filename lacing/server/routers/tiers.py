"""Tier endpoints.

POST   /tiers          create or update a tier
GET    /tiers          list all
GET    /tiers/{name}   get one
DELETE /tiers/{name}   delete an unused tier (idempotent; 409 while in use)
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from lacing.server.deps import get_oplog, get_store
from lacing.store.locking import writing
from lacing.server.operations import remove_tier
from lacing.store.base import StoreRefusedError
from lacing.tier import Tier, TierInUseError, TierStereotype


#: Starlette renamed the 422 constant; the number is the stable spelling.
_UNPROCESSABLE = 422

router = APIRouter(prefix="/tiers", tags=["tiers"])


class TierIn(BaseModel):
    """Body for POST /tiers."""

    model_config = {"extra": "forbid"}
    name: str = Field(..., description="Tier name (unique within the store).")
    stereotype: TierStereotype = TierStereotype.NONE
    parent: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TierOut(BaseModel):
    """Response model describing a tier."""

    name: str
    stereotype: TierStereotype
    parent: str | None
    metadata: dict[str, Any]

    @classmethod
    def from_tier(cls, tier: Tier) -> "TierOut":
        """Build the response model from a :class:`~lacing.tier.Tier`."""
        return cls(
            name=tier.name,
            stereotype=tier.stereotype,
            parent=tier.parent,
            metadata=tier.metadata,
        )


@router.post("", status_code=status.HTTP_201_CREATED, response_model=TierOut)
def create_tier(
    payload: TierIn,
    response: Response,
    store=Depends(get_store),
    oplog=Depends(get_oplog),
) -> TierOut:
    """Create a tier."""
    with writing(store):
        # A stereotype that takes no parent, or a parent the store lacks, is
        # the client's request: a 422, not a 500 (lacing#240).
        try:
            tier = Tier(
                payload.name,
                stereotype=payload.stereotype,
                parent=payload.parent,
                metadata=payload.metadata,
            )
        except ValueError as exc:  # the tier's own rules (Tier.__init__)
            raise HTTPException(_UNPROCESSABLE, detail=f"tier refused: {exc}") from exc
        # POST creates: it never silently replaces a tier of another definition
        # (lacing#244). Posting the same tier again stays harmless.
        existing = store.get_tier(tier.name)
        if existing is not None and existing != tier:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail=f"tier {tier.name!r} already exists with another definition; "
                "delete it first to replace it",
            )
        try:
            store.add_tier(tier)
        except StoreRefusedError as exc:
            raise HTTPException(_UNPROCESSABLE, detail=f"tier refused: {exc}") from exc
        clock = oplog.append(
            "add_tier",
            target_id=tier.name,
            payload={
                "name": tier.name,
                "stereotype": tier.stereotype.value,
                "parent": tier.parent,
                "metadata": tier.metadata,
            },
        )
        response.headers["X-Lacing-Clock"] = str(clock)
        return TierOut.from_tier(tier)


@router.get("", response_model=list[TierOut])
def list_tiers(store=Depends(get_store)) -> list[TierOut]:
    """List the tiers of the store."""
    return [TierOut.from_tier(t) for t in store.tiers()]


@router.get("/{name}", response_model=TierOut)
def get_tier(name: str, store=Depends(get_store)) -> TierOut:
    """Return the tier with the given name, or ``None``."""
    tier = store.get_tier(name)
    if tier is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail=f"tier {name!r} not found"
        )
    return TierOut.from_tier(tier)


@router.delete("/{name}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tier(
    name: str, store=Depends(get_store), oplog=Depends(get_oplog)
) -> Response:
    """Delete a tier that nothing refers to. Deleting an absent one also succeeds."""
    with writing(store):
        if not hasattr(store, "remove_tier"):
            raise HTTPException(
                status.HTTP_501_NOT_IMPLEMENTED, detail="store cannot remove tiers"
            )
        try:
            clock = remove_tier(store, oplog, name)
        except TierInUseError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        response = Response(status_code=status.HTTP_204_NO_CONTENT)
        if clock is not None:
            response.headers["X-Lacing-Clock"] = str(clock)
        return response
