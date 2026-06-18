from __future__ import annotations

import asyncio
import functools
import hashlib
import json
import os
from collections.abc import Callable
from typing import Any, TypeVar, cast

try:
    from redis import Redis
except Exception:  # pragma: no cover - Redis is optional in local/dev runs.
    Redis = None  # type: ignore[assignment]


T = TypeVar("T")
DEFAULT_REDIS_URL = os.getenv("FINSIGHT_REDIS_URL") or os.getenv("REDIS_URL") or "redis://127.0.0.1:6379/0"


def _redis_client() -> Any | None:
    if Redis is None:
        return None
    try:
        return Redis.from_url(DEFAULT_REDIS_URL, decode_responses=True)
    except Exception:
        return None


redis_client = _redis_client()


def cache_key(*args: Any, **kwargs: Any) -> str:
    payload = json.dumps({"args": args, "kwargs": kwargs}, sort_keys=True, ensure_ascii=False, default=str)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return f"finsight:{digest}"


def _cache_key_for_call(func: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
    return f"finsight:{func.__module__}.{func.__qualname__}:{cache_key(*args, **kwargs)}"


def _read_cached(key: str) -> Any | None:
    if redis_client is None:
        return None
    try:
        raw = redis_client.get(key)
    except Exception:
        return None
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def _write_cached(key: str, value: Any, ttl: int) -> None:
    if redis_client is None:
        return
    try:
        redis_client.setex(key, ttl, json.dumps(value, ensure_ascii=False, default=str))
    except Exception:
        return


def cached(ttl: int = 300):
    """Cache JSON-serializable function results in Redis when Redis is available."""

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        if asyncio.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                key = _cache_key_for_call(func, args, kwargs)
                cached_value = _read_cached(key)
                if cached_value is not None:
                    return cached_value
                result = await func(*args, **kwargs)
                _write_cached(key, result, ttl)
                return result

            return cast(Callable[..., T], async_wrapper)

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            key = _cache_key_for_call(func, args, kwargs)
            cached_value = _read_cached(key)
            if cached_value is not None:
                return cached_value
            result = func(*args, **kwargs)
            _write_cached(key, result, ttl)
            return result

        return cast(Callable[..., T], sync_wrapper)

    return decorator


def invalidate_cache(pattern: str = "*") -> int:
    """Delete cached FinSight keys matching a Redis glob suffix."""
    if redis_client is None:
        return 0
    redis_pattern = pattern if pattern.startswith("finsight:") else f"finsight:{pattern}"
    try:
        keys = list(redis_client.scan_iter(redis_pattern))
        if keys:
            return int(redis_client.delete(*keys))
    except Exception:
        return 0
    return 0
