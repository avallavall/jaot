"""Serve at once only the requests there are database connections for.

A request takes its connection in the first dependency that queries and keeps it
until its session closes. In between it waits for a thread to run its endpoint.
``_configure_threadpool`` (app/main.py) bounds the threads, so a crowd ended like
this: every thread held by a request waiting for a connection, every connection
held by a request waiting for a thread. Nothing moved until ``pool_timeout``, and
then only to fail (300 clients at once on one process: 283 answers in 47 seconds
and 18 errors, 2026-12-16).

The wait belongs before the request starts, where it holds nothing. This
middleware lets in as many requests as the pool can serve and queues the others
in arrival order. One that waits ``WAIT_SECONDS`` gets a 503 that says to retry.
"""

import asyncio
import logging

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

#: How long a request queues before it is told to come back.
WAIT_SECONDS = 15.0

_BUSY = "The server is busy. Try again in a few seconds."
_RETRY = {"Retry-After": "2"}

#: Never queued. Health and metrics must answer when everything else waits. An
#: MCP call runs its tool by calling this same application, so queueing both
#: would let the outer calls take every slot and wait for the inner ones.
_UNQUEUED: tuple[str, ...] = ("/api/v2/health", "/metrics", "/mcp", "/api/v2/mcp")

#: A body up to this size is read before the request queues.
_READ_FIRST_BYTES = 1024 * 1024

_slots: asyncio.Semaphore | None = None


def configure_admission(slots: int | None) -> None:
    """Set how many requests this process serves at once. None means no limit.

    Called when the application starts, inside its event loop.
    """
    global _slots
    _slots = asyncio.Semaphore(slots) if slots else None


class _Place:
    """A request's place: taken at most once, given back at most once."""

    def __init__(self, slots: asyncio.Semaphore) -> None:
        self._slots = slots
        self._asked = False
        self._held = False

    async def take(self) -> None:
        """Wait for a slot. Raises 503 after ``WAIT_SECONDS``."""
        if self._asked:
            return
        self._asked = True
        try:
            async with asyncio.timeout(WAIT_SECONDS):
                await self._slots.acquire()
        except TimeoutError:
            logger.warning("A request waited %.0f s for a free slot and was refused", WAIT_SECONDS)
            # An HTTPException, because it can surface while FastAPI reads the
            # body, and FastAPI turns any other exception there into a 400.
            raise HTTPException(status_code=503, detail=_BUSY, headers=_RETRY) from None
        self._held = True

    def give_back(self) -> None:
        if self._held:
            self._held = False
            self._slots.release()


class AdmissionMiddleware:
    """Pure ASGI middleware; see the module docstring."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        slots = _slots
        if slots is None or scope["type"] != "http" or scope["path"].startswith(_UNQUEUED):
            await self.app(scope, receive, send)
            return

        place = _Place(slots)
        length = _body_length(scope)
        arrived: list[Message] = []

        # A request with a body queues once the body is here. A slow upload would
        # otherwise keep a slot for as long as it takes to arrive. A small body is
        # read first and handed over after; a big one is not kept in memory, and
        # queues when the route has read the end of it.
        async def receive_then_queue() -> Message:
            if arrived:
                return arrived.pop(0)
            message = await receive()
            if message["type"] == "http.request" and not message.get("more_body", False):
                await place.take()
            return message

        # A token stream runs for minutes. It gives its slot back when it starts.
        async def send_and_watch(message: Message) -> None:
            if message["type"] == "http.response.start" and _is_event_stream(message):
                place.give_back()
            await send(message)

        if length is not None and 0 < length <= _READ_FIRST_BYTES:
            while True:
                message = await receive()
                arrived.append(message)
                if message["type"] != "http.request" or not message.get("more_body", False):
                    break

        try:
            if length is not None and length <= _READ_FIRST_BYTES:
                await place.take()
        except HTTPException as busy:
            response = JSONResponse({"detail": busy.detail}, busy.status_code, busy.headers)
            await response(scope, receive, send)
            return

        try:
            await self.app(scope, receive_then_queue, send_and_watch)
        finally:
            place.give_back()


def _body_length(scope: Scope) -> int | None:
    """The body's declared length; 0 with no body, None when it is not declared."""
    headers = dict(scope.get("headers", []))
    if b"transfer-encoding" in headers:
        return None
    try:
        return int(headers.get(b"content-length", b"0"))
    except ValueError:
        return None


def _is_event_stream(message: Message) -> bool:
    return any(
        name.lower() == b"content-type" and value.startswith(b"text/event-stream")
        for name, value in message.get("headers", [])
    )
