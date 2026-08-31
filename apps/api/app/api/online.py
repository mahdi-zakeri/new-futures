"""Online data policy API. Runtime overlay in STORE; env remains the base layer."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.security.deps import require_user
from app.storage.memory import STORE

router = APIRouter(prefix="/api/v1/online-data", tags=["online-data"])


class FeaturePatch(BaseModel):
    enabled: bool | None = None
    online: bool | None = None
    sources: list[str] | None = None
    data_types: list[str] | None = None
    symbols: list[str] | None = None
    symbol_mode: str | None = None
    timeframes: list[str] | None = None
    min_interval_seconds: float | None = None


class OverlayIn(BaseModel):
    enabled: bool | None = None
    mode: str | None = Field(default=None, pattern="^(offline|cached|selective|full)$")
    selective: list[str] | None = None
    symbol_mode: str | None = None
    symbols: list[str] | None = None
    timeframes: list[str] | None = None
    min_interval_seconds: float | None = None
    sources: list[str] | None = None
    data_types: list[str] | None = None
    features: dict[str, FeaturePatch] | None = None


@router.get("")
async def online_status(_: str = Depends(require_user)):
    from app.online.policy import snapshot

    return snapshot()


@router.patch("")
async def online_patch(body: OverlayIn, _: str = Depends(require_user)):
    ov = dict(STORE.online_overlay or {})
    data = body.model_dump(exclude_none=True)
    feats = data.pop("features", None)
    ov.update(data)
    if feats:
        cur = dict(ov.get("features") or {})
        for fid, patch in feats.items():
            row = dict(cur.get(fid) or {})
            row.update(patch if isinstance(patch, dict) else patch.model_dump(exclude_none=True) if hasattr(patch, "model_dump") else {})
            cur[fid] = row
        ov["features"] = cur
    STORE.online_overlay = ov
    from app.online.policy import snapshot

    return snapshot()
