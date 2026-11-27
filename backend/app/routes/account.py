"""Per-account data: watchlist, portfolio, comparisons, custom screens.

Every endpoint is scoped to the authenticated user via the ``current_user``
dependency, so accounts never see each other's data.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import current_user
from ..models import (
    Comparison,
    CustomScreen,
    PortfolioPosition,
    SavedScreen,
    User,
    UserFollow,
    WatchlistItem,
)

router = APIRouter(prefix="/api/account", tags=["account"])


def _norm_ticker(t: str) -> str:
    return t.strip().upper()


# --------------------------------------------------------------------------- #
# Watchlist
# --------------------------------------------------------------------------- #
class WatchlistItemPayload(BaseModel):
    ticker: str
    thesis: str | None = None
    rating: int = Field(default=0, ge=0, le=5)
    tag: str | None = None


def _watch_dict(item: WatchlistItem) -> dict[str, Any]:
    return {
        "ticker": item.ticker,
        "thesis": item.thesis,
        "rating": item.rating,
        "tag": item.tag,
        "sort_order": item.sort_order,
    }


@router.get("/watchlist")
async def get_watchlist(
    user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(WatchlistItem)
            .where(WatchlistItem.user_id == user.id)
            .order_by(WatchlistItem.sort_order, WatchlistItem.created_at)
        )
    ).scalars().all()
    return {"items": [_watch_dict(r) for r in rows]}


@router.post("/watchlist")
async def upsert_watchlist_item(
    payload: WatchlistItemPayload,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    ticker = _norm_ticker(payload.ticker)
    if not ticker:
        raise HTTPException(status_code=400, detail="Ticker is required")
    item = (
        await session.execute(
            select(WatchlistItem).where(
                WatchlistItem.user_id == user.id, WatchlistItem.ticker == ticker
            )
        )
    ).scalar_one_or_none()
    if item is None:
        item = WatchlistItem(user_id=user.id, ticker=ticker)
        session.add(item)
    item.thesis = payload.thesis
    item.rating = payload.rating
    item.tag = (payload.tag or "").strip() or None
    await session.commit()
    await session.refresh(item)
    return {"item": _watch_dict(item)}


class WatchlistBulkPayload(BaseModel):
    tickers: list[str]


@router.put("/watchlist")
async def replace_watchlist(
    payload: WatchlistBulkPayload,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """Reconcile the watchlist to exactly ``tickers`` (order preserved).

    Existing items keep their thesis/rating/tag; new ones are appended.
    """
    desired: list[str] = []
    seen: set[str] = set()
    for t in payload.tickers:
        u = _norm_ticker(t)
        if u and u not in seen:
            seen.add(u)
            desired.append(u)

    rows = (
        await session.execute(
            select(WatchlistItem).where(WatchlistItem.user_id == user.id)
        )
    ).scalars().all()
    by_ticker = {r.ticker: r for r in rows}

    for r in rows:
        if r.ticker not in seen:
            await session.delete(r)
    for order, ticker in enumerate(desired):
        item = by_ticker.get(ticker)
        if item is None:
            session.add(WatchlistItem(user_id=user.id, ticker=ticker, sort_order=order))
        else:
            item.sort_order = order
    await session.commit()
    return await get_watchlist(user=user, session=session)


@router.delete("/watchlist/{ticker}")
async def delete_watchlist_item(
    ticker: str,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    item = (
        await session.execute(
            select(WatchlistItem).where(
                WatchlistItem.user_id == user.id,
                WatchlistItem.ticker == _norm_ticker(ticker),
            )
        )
    ).scalar_one_or_none()
    if item is not None:
        await session.delete(item)
        await session.commit()
    return await get_watchlist(user=user, session=session)


# --------------------------------------------------------------------------- #
# Portfolio
# --------------------------------------------------------------------------- #
class PositionPayload(BaseModel):
    ticker: str
    shares: float = 0.0
    cost_basis: float | None = None
    notes: str | None = None
    thesis: str | None = None
    rating: int = Field(default=0, ge=0, le=5)
    tag: str | None = None
    added_at: int | None = None
    added_price: float | None = None


class PortfolioBulkPayload(BaseModel):
    positions: list[PositionPayload]


def _pos_dict(p: PortfolioPosition) -> dict[str, Any]:
    return {
        "ticker": p.ticker,
        "shares": p.shares,
        "cost_basis": p.cost_basis,
        "notes": p.notes,
        "thesis": p.thesis,
        "rating": p.rating,
        "tag": p.tag,
        "added_at": p.added_at,
        "added_price": p.added_price,
        "sort_order": p.sort_order,
    }


def _public_user_dict(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "display_name": user.display_name,
        "email": user.email,
    }


@router.get("/portfolio")
async def get_portfolio(
    user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(PortfolioPosition)
            .where(PortfolioPosition.user_id == user.id)
            .order_by(PortfolioPosition.sort_order, PortfolioPosition.ticker)
        )
    ).scalars().all()
    return {"positions": [_pos_dict(p) for p in rows]}


@router.post("/portfolio")
async def upsert_position(
    payload: PositionPayload,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    ticker = _norm_ticker(payload.ticker)
    if not ticker:
        raise HTTPException(status_code=400, detail="Ticker is required")
    pos = (
        await session.execute(
            select(PortfolioPosition).where(
                PortfolioPosition.user_id == user.id,
                PortfolioPosition.ticker == ticker,
            )
        )
    ).scalar_one_or_none()
    if pos is None:
        pos = PortfolioPosition(user_id=user.id, ticker=ticker)
        session.add(pos)
    pos.shares = payload.shares
    pos.cost_basis = payload.cost_basis
    pos.notes = payload.notes
    pos.thesis = payload.thesis
    pos.rating = payload.rating
    pos.tag = (payload.tag or "").strip() or None
    pos.added_at = payload.added_at
    pos.added_price = payload.added_price
    await session.commit()
    await session.refresh(pos)
    return {"position": _pos_dict(pos)}


@router.delete("/portfolio/{ticker}")
async def delete_position(
    ticker: str,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    pos = (
        await session.execute(
            select(PortfolioPosition).where(
                PortfolioPosition.user_id == user.id,
                PortfolioPosition.ticker == _norm_ticker(ticker),
            )
        )
    ).scalar_one_or_none()
    if pos is not None:
        await session.delete(pos)
        await session.commit()
    return await get_portfolio(user=user, session=session)


@router.put("/portfolio")
async def replace_portfolio(
    payload: PortfolioBulkPayload,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """Reconcile the portfolio to exactly ``positions`` (order preserved)."""
    desired: list[PositionPayload] = []
    seen: set[str] = set()
    for raw in payload.positions:
        ticker = _norm_ticker(raw.ticker)
        if not ticker or ticker in seen:
            continue
        seen.add(ticker)
        desired.append(raw.model_copy(update={"ticker": ticker}))

    rows = (
        await session.execute(
            select(PortfolioPosition).where(PortfolioPosition.user_id == user.id)
        )
    ).scalars().all()
    by_ticker = {r.ticker: r for r in rows}

    for r in rows:
        if r.ticker not in seen:
            await session.delete(r)
    for order, item in enumerate(desired):
        pos = by_ticker.get(item.ticker)
        if pos is None:
            pos = PortfolioPosition(user_id=user.id, ticker=item.ticker)
            session.add(pos)
        pos.shares = item.shares
        pos.cost_basis = item.cost_basis
        pos.notes = item.notes
        pos.thesis = item.thesis
        pos.rating = item.rating
        pos.tag = (item.tag or "").strip() or None
        pos.added_at = item.added_at
        pos.added_price = item.added_price
        pos.sort_order = order
    await session.commit()
    return await get_portfolio(user=user, session=session)


async def _portfolio_for_user(
    session: AsyncSession, user_id: int
) -> list[dict[str, Any]]:
    rows = (
        await session.execute(
            select(PortfolioPosition)
            .where(PortfolioPosition.user_id == user_id)
            .order_by(PortfolioPosition.sort_order, PortfolioPosition.ticker)
        )
    ).scalars().all()
    return [_pos_dict(p) for p in rows]


# --------------------------------------------------------------------------- #
# Following (platform investors)
# --------------------------------------------------------------------------- #
@router.get("/following")
async def get_following(
    user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Investors this user follows, each with their live portfolio."""
    follows = (
        await session.execute(
            select(UserFollow)
            .where(UserFollow.follower_id == user.id)
            .order_by(UserFollow.created_at.desc())
        )
    ).scalars().all()
    if not follows:
        return {"following": []}

    following_ids = [f.following_id for f in follows]
    users = (
        await session.execute(select(User).where(User.id.in_(following_ids)))
    ).scalars().all()
    by_id = {u.id: u for u in users}

    out: list[dict[str, Any]] = []
    for follow in follows:
        target = by_id.get(follow.following_id)
        if target is None:
            continue
        positions = await _portfolio_for_user(session, target.id)
        out.append(
            {
                "user": _public_user_dict(target),
                "positions": positions,
                "followed_at": follow.created_at.isoformat()
                if follow.created_at
                else None,
            }
        )
    return {"following": out}


@router.post("/following/{user_id}")
async def follow_user(
    user_id: int,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    if user_id == user.id:
        raise HTTPException(status_code=400, detail="You cannot follow yourself")
    target = (
        await session.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()
    if target is None or not target.is_active:
        raise HTTPException(status_code=404, detail="User not found")

    existing = (
        await session.execute(
            select(UserFollow).where(
                UserFollow.follower_id == user.id,
                UserFollow.following_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        session.add(UserFollow(follower_id=user.id, following_id=user_id))
        await session.commit()
    return await get_following(user=user, session=session)


@router.delete("/following/{user_id}")
async def unfollow_user(
    user_id: int,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    row = (
        await session.execute(
            select(UserFollow).where(
                UserFollow.follower_id == user.id,
                UserFollow.following_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if row is not None:
        await session.delete(row)
        await session.commit()
    return await get_following(user=user, session=session)


# --------------------------------------------------------------------------- #
# Comparisons
# --------------------------------------------------------------------------- #
class ComparisonPayload(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    tickers: list[str] = Field(default_factory=list)


def _cmp_dict(c: Comparison) -> dict[str, Any]:
    return {"id": c.id, "label": c.label, "tickers": c.tickers or []}


@router.get("/comparisons")
async def list_comparisons(
    user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(Comparison)
            .where(Comparison.user_id == user.id)
            .order_by(Comparison.created_at.desc())
        )
    ).scalars().all()
    return {"comparisons": [_cmp_dict(c) for c in rows]}


@router.post("/comparisons")
async def create_comparison(
    payload: ComparisonPayload,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    cmp = Comparison(
        user_id=user.id,
        label=payload.label.strip(),
        tickers=[_norm_ticker(t) for t in payload.tickers if t.strip()],
    )
    session.add(cmp)
    await session.commit()
    await session.refresh(cmp)
    return {"comparison": _cmp_dict(cmp)}


@router.put("/comparisons/{comparison_id}")
async def update_comparison(
    comparison_id: int,
    payload: ComparisonPayload,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    cmp = await session.get(Comparison, comparison_id)
    if cmp is None or cmp.user_id != user.id:
        raise HTTPException(status_code=404, detail="Comparison not found")
    cmp.label = payload.label.strip()
    cmp.tickers = [_norm_ticker(t) for t in payload.tickers if t.strip()]
    await session.commit()
    await session.refresh(cmp)
    return {"comparison": _cmp_dict(cmp)}


@router.delete("/comparisons/{comparison_id}")
async def delete_comparison(
    comparison_id: int,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    cmp = await session.get(Comparison, comparison_id)
    if cmp is not None and cmp.user_id == user.id:
        await session.delete(cmp)
        await session.commit()
    return await list_comparisons(user=user, session=session)


# --------------------------------------------------------------------------- #
# Custom screens
# --------------------------------------------------------------------------- #
class CustomScreenPayload(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    market: str = "sec"
    params: dict[str, Any] = Field(default_factory=dict)


def _screen_dict(s: CustomScreen) -> dict[str, Any]:
    return {
        "id": s.id,
        "label": s.label,
        "market": s.market,
        "params": s.params or {},
    }


@router.get("/custom-screens")
async def list_custom_screens(
    user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(CustomScreen)
            .where(CustomScreen.user_id == user.id)
            .order_by(CustomScreen.updated_at.desc())
        )
    ).scalars().all()
    return {"screens": [_screen_dict(s) for s in rows]}


@router.post("/custom-screens")
async def create_custom_screen(
    payload: CustomScreenPayload,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    screen = CustomScreen(
        user_id=user.id,
        label=payload.label.strip(),
        market=payload.market.strip().lower() or "sec",
        params=payload.params,
    )
    session.add(screen)
    await session.commit()
    await session.refresh(screen)
    return {"screen": _screen_dict(screen)}


@router.put("/custom-screens/{screen_id}")
async def update_custom_screen(
    screen_id: int,
    payload: CustomScreenPayload,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    screen = await session.get(CustomScreen, screen_id)
    if screen is None or screen.user_id != user.id:
        raise HTTPException(status_code=404, detail="Custom screen not found")
    screen.label = payload.label.strip()
    screen.market = payload.market.strip().lower() or "sec"
    screen.params = payload.params
    await session.commit()
    await session.refresh(screen)
    return {"screen": _screen_dict(screen)}


@router.delete("/custom-screens/{screen_id}")
async def delete_custom_screen(
    screen_id: int,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    screen = await session.get(CustomScreen, screen_id)
    if screen is not None and screen.user_id == user.id:
        await session.delete(screen)
        await session.commit()
    return await list_custom_screens(user=user, session=session)


# --------------------------------------------------------------------------- #
# Saved screener runs (with rows) — synced per account
# --------------------------------------------------------------------------- #
_MAX_SAVED_SCREENS = 60


class SavedScreenPayload(BaseModel):
    id: str
    label: str = "Saved screen"
    params: dict[str, Any] = Field(default_factory=dict)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    startedAt: int | None = None
    finishedAt: int | None = None
    universeSize: int | None = None
    scannedSize: int | None = None
    savedAt: int | None = None


def _saved_dict(s: SavedScreen) -> dict[str, Any]:
    return {
        "id": s.screen_id,
        "label": s.label,
        "params": s.params or {},
        "rows": s.rows or [],
        "startedAt": s.started_at,
        "finishedAt": s.finished_at,
        "universeSize": s.universe_size,
        "scannedSize": s.scanned_size,
        "savedAt": s.saved_at,
    }


async def _saved_list(user_id: int, session: AsyncSession) -> list[dict[str, Any]]:
    rows = (
        await session.execute(
            select(SavedScreen)
            .where(SavedScreen.user_id == user_id)
            .order_by(SavedScreen.saved_at.desc())
        )
    ).scalars().all()
    return [_saved_dict(s) for s in rows]


@router.get("/saved-screens")
async def list_saved_screens(
    user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    return {"screens": await _saved_list(user.id, session)}


@router.post("/saved-screens")
async def save_saved_screen(
    payload: SavedScreenPayload,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    screen_id = payload.id.strip()
    if not screen_id:
        raise HTTPException(status_code=400, detail="Screen id is required")
    existing = (
        await session.execute(
            select(SavedScreen).where(
                SavedScreen.user_id == user.id, SavedScreen.screen_id == screen_id
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        existing = SavedScreen(user_id=user.id, screen_id=screen_id)
        session.add(existing)
    existing.label = payload.label.strip() or "Saved screen"
    existing.params = payload.params
    existing.rows = payload.rows
    existing.started_at = payload.startedAt
    existing.finished_at = payload.finishedAt
    existing.universe_size = payload.universeSize
    existing.scanned_size = payload.scannedSize
    existing.saved_at = payload.savedAt or 0
    await session.commit()

    # Trim to the most recent N per account.
    stale = (
        await session.execute(
            select(SavedScreen.id)
            .where(SavedScreen.user_id == user.id)
            .order_by(SavedScreen.saved_at.desc())
            .offset(_MAX_SAVED_SCREENS)
        )
    ).scalars().all()
    if stale:
        for sid in stale:
            obj = await session.get(SavedScreen, sid)
            if obj is not None:
                await session.delete(obj)
        await session.commit()

    return {"screens": await _saved_list(user.id, session)}


@router.delete("/saved-screens/{screen_id}")
async def delete_saved_screen(
    screen_id: str,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    obj = (
        await session.execute(
            select(SavedScreen).where(
                SavedScreen.user_id == user.id, SavedScreen.screen_id == screen_id
            )
        )
    ).scalar_one_or_none()
    if obj is not None:
        await session.delete(obj)
        await session.commit()
    return {"screens": await _saved_list(user.id, session)}
