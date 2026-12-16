"""Ask something that may never be answered, and stop waiting for it.

A query to a database that froze does not fail. It waits, for as long as the freeze
lasts, and whoever asked waits with it. The health check asked on one of its two
threads, so two checks later there was no health check.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import Future
from typing import Generic, TypeVar

T = TypeVar("T")


class BoundedProbe(Generic[T]):
    """Runs one question at a time, on a thread of its own.

    While a question is stuck, whoever asks next waits for that same answer, up to
    their own limit. A freeze therefore costs one thread and not one per caller, and
    the first caller after it gets a fresh answer.
    """

    def __init__(self, name: str) -> None:
        self._name = name
        self._lock = threading.Lock()
        self._pending: Future[T] | None = None

    def ask(self, question: Callable[[], T], *, within: float) -> T:
        """The answer, or ``TimeoutError`` after ``within`` seconds."""
        with self._lock:
            pending = self._pending
            if pending is None or pending.done():
                pending = self._pending = Future()
                # A daemon: a stuck query must not keep the process from stopping.
                threading.Thread(
                    target=_answer, args=(pending, question), name=self._name, daemon=True
                ).start()
        return pending.result(timeout=within)


def _answer(pending: Future[T], question: Callable[[], T]) -> None:
    try:
        pending.set_result(question())
    except BaseException as exc:  # noqa: BLE001 — handed to whoever asked
        pending.set_exception(exc)
