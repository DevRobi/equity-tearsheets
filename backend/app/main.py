"""FastAPI application entry point."""
from __future__ import annotations

import contextlib
import logging
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import init_db
from .routes import (
    account,
    auth,
    best_ideas,
    screen_jobs,
    screen_results,
    screener,
    screens,
    search,
    stock,
    superinvestors,
    watchlist,
)

log = logging.getLogger("valueline")


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await init_db()
    try:
        yield
    finally:
        pass


app = FastAPI(
    title="DevenIQ API",
    version="0.1.0",
    description="Investment research API with equity sheets, screeners, and SEC EDGAR data.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(search.router)
app.include_router(stock.router)
app.include_router(screener.router)
app.include_router(screens.router)
app.include_router(watchlist.router)
app.include_router(screen_results.router)
app.include_router(screen_jobs.router)
app.include_router(auth.router)
app.include_router(account.router)
app.include_router(superinvestors.router)
app.include_router(best_ideas.router)


@app.get("/api/health")
def health() -> dict[str, object]:
    return {
        "ok": True,
        "sec_user_agent_configured": settings.sec_user_agent != "DevenIQ Research contact@example.com",
        "finnhub_configured": bool(settings.finnhub_api_key),
    }
