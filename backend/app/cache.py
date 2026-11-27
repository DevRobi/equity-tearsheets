"""Persistent disk cache used for external API responses.

Different data sources age at different rates, so callers can pass a TTL
appropriate to the data type (e.g. a company's reported 10-K facts are
effectively static once filed; a live quote ages in seconds).
"""
from __future__ import annotations

from typing import Any, Callable, TypeVar

import diskcache

from .config import settings

T = TypeVar("T")

_cache = diskcache.Cache(str(settings.cache_path))

# Default TTLs (seconds)
TTL_QUOTE = 60
TTL_PROFILE = 24 * 3600
TTL_FILINGS = 6 * 3600
TTL_PRICES = 15 * 60
TTL_SEARCH = 7 * 24 * 3600


def get(key: str) -> Any | None:
    return _cache.get(key)


def set_(key: str, value: Any, ttl: int | None = None) -> None:
    _cache.set(key, value, expire=ttl)


def delete(key: str) -> None:
    _cache.delete(key)


def clear_prefix(prefix: str) -> int:
    """Evict every cached key starting with *prefix*. Returns the count removed."""
    removed = 0
    for key in list(_cache):
        if isinstance(key, str) and key.startswith(prefix):
            _cache.delete(key)
            removed += 1
    return removed


def memoize(key: str, fn: Callable[[], T], ttl: int | None = None) -> T:
    hit = _cache.get(key)
    if hit is not None:
        return hit  # type: ignore[return-value]
    value = fn()
    if value is not None:
        _cache.set(key, value, expire=ttl)
    return value


async def amemoize(key: str, fn: Callable[[], Any], ttl: int | None = None) -> Any:
    """Async-aware memoize: fn should be a coroutine function/zero-arg lambda
    returning a coroutine."""
    hit = _cache.get(key)
    if hit is not None:
        return hit
    value = await fn()
    if value is not None:
        _cache.set(key, value, expire=ttl)
    return value
