from __future__ import annotations

import functools
import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypeVar, cast


T = TypeVar("T")
CHECKPOINT_ROOT = Path(os.getenv("FINSIGHT_AGENT_CHECKPOINT_ROOT", Path(__file__).resolve().parents[1] / "data" / "agent_checkpoints"))


def _safe_name(value: str) -> str:
    return "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)[:120] or "default"


@dataclass
class AgentCheckpoint:
    agent_name: str
    session_id: str

    @property
    def checkpoint_dir(self) -> Path:
        return CHECKPOINT_ROOT / _safe_name(self.agent_name) / _safe_name(self.session_id)

    def save(self, step: str, payload: Any) -> None:
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        path = self.checkpoint_dir / f"{_safe_name(step)}.json"
        path.write_text(
            json.dumps(
                {"step": step, "saved_at": datetime.now(timezone.utc).isoformat(), "payload": payload},
                ensure_ascii=False,
                indent=2,
                default=str,
            )
            + "\n",
            encoding="utf-8",
        )

    def load(self, step: str) -> Any | None:
        path = self.checkpoint_dir / f"{_safe_name(step)}.json"
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        return data.get("payload") if isinstance(data, dict) else None

    def clear(self, step: str | None = None) -> None:
        if step:
            target = self.checkpoint_dir / f"{_safe_name(step)}.json"
            target.unlink(missing_ok=True)
            return
        for path in self.checkpoint_dir.glob("*.json"):
            path.unlink(missing_ok=True)


class RetryStrategy:
    def __init__(self, attempts: int = 3, base_delay: float = 1.0, max_delay: float = 30.0) -> None:
        self.attempts = max(1, attempts)
        self.base_delay = max(0.0, base_delay)
        self.max_delay = max(self.base_delay, max_delay)

    def run(self, func: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        last_error: Exception | None = None
        for attempt in range(self.attempts):
            try:
                return func(*args, **kwargs)
            except Exception as exc:
                last_error = exc
                if attempt + 1 >= self.attempts:
                    break
                time.sleep(min(self.max_delay, self.base_delay * (2**attempt)))
        assert last_error is not None
        raise last_error


class AgentRecoveryManager:
    def __init__(self, agent_name: str, session_id: str, *, retry: RetryStrategy | None = None) -> None:
        self.checkpoint = AgentCheckpoint(agent_name, session_id)
        self.retry = retry or RetryStrategy()

    def with_checkpoint(self, step: str) -> Callable[[Callable[..., T]], Callable[..., T]]:
        def decorator(func: Callable[..., T]) -> Callable[..., T]:
            @functools.wraps(func)
            def wrapper(*args: Any, **kwargs: Any) -> T:
                cached = self.checkpoint.load(step)
                if cached is not None:
                    return cast(T, cached)
                result = self.retry.run(func, *args, **kwargs)
                self.checkpoint.save(step, result)
                return result

            return wrapper

        return decorator

    def recovery_message(self, reason: str) -> str:
        return (
            f"检测到智能体执行异常：{reason}。\n"
            "系统已保留可用检查点；请缩小问题范围或从最近检查点继续。"
        )
