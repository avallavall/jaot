"""A database that stops answering stops its own requests and nothing else.

# CONTRACT-TEST: no query runs on the event loop, and the health check answers
# without the database.

The maintenance check, the session lookup and the AI routes queried on the event
loop. With PostgreSQL frozen, the first request froze the process: /metrics and the
health check timed out with the rest for as long as it lasted (2026-12-16).
"""

import asyncio
import threading
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

import anyio
import httpx
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool

import app.api.v2.health as health
import app.shared.db.session as session_module
from app.api.v2.llm import _stream_llm_response
from app.main import create_app
from app.models.llm_conversation import LLMConversation, LLMMessage
from app.shared.core import auth_middleware, maintenance_middleware
from app.shared.utils.datetime_helpers import utcnow
from tests._helpers.freezable_postgres import FreezablePostgres

#: What "does not wait for the database" means here. A healthy answer takes
#: milliseconds; the health check gives the database 0.8 s.
PROMPT = 2.0
#: How long the code that does wait would be stuck.
FREEZE = 8.0


@pytest.fixture
def postgres(db_engine) -> Iterator[FreezablePostgres]:
    door = FreezablePostgres(db_engine.url)
    yield door
    door.close()


@pytest.fixture
def factory(postgres, monkeypatch) -> Iterator[sessionmaker[Session]]:
    """Every session of the application goes through the door."""
    engine = create_engine(postgres.url, poolclass=QueuePool, pool_size=10, max_overflow=0)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(session_module, "SessionLocal", sessions)
    monkeypatch.setattr(auth_middleware, "_session_factory", sessions)
    monkeypatch.setattr(maintenance_middleware, "_session_factory", sessions)
    monkeypatch.setattr(maintenance_middleware, "_skip_maintenance_check", False)
    # Open connections now, as a running server has them.
    warm = [engine.connect() for _ in range(6)]
    for connection in warm:
        connection.execute(text("SELECT 1"))
        connection.close()
    yield sessions
    engine.dispose()


@asynccontextmanager
async def _longest_stall() -> AsyncIterator[list[float]]:
    """The longest time the event loop went without running anything, in ``[0]``."""
    longest = [0.0]

    async def tick() -> None:
        last = time.monotonic()
        while True:
            await asyncio.sleep(0.02)
            now = time.monotonic()
            longest[0] = max(longest[0], now - last)
            last = now

    ticking = asyncio.create_task(tick())
    try:
        yield longest
    finally:
        await asyncio.sleep(0.05)
        ticking.cancel()


def _client() -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=create_app(), raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test", timeout=30)


async def _timed(client: httpx.AsyncClient, path: str, **kwargs: Any) -> tuple[Any, float]:
    started = time.monotonic()
    return await client.get(path, **kwargs), time.monotonic() - started


@pytest.mark.parametrize("signed_in", [False, True])
def test_health_and_metrics_answer_while_the_database_is_frozen(
    postgres, factory, test_api_key, signed_in
):
    headers = {"Authorization": f"Bearer {test_api_key.plaintext}"} if signed_in else {}
    ordinary = "/api/v2/projects" if signed_in else "/api/v2/home/announcement"

    async def scenario():
        async with _client() as client, _longest_stall() as stall:
            with postgres.frozen(at_most=FREEZE):
                stuck = [asyncio.create_task(client.get(ordinary, headers=headers)) for _ in "abcd"]
                await asyncio.sleep(0.2)
                answers = []
                # More rounds than the health check has threads. The session cookie or
                # key goes along, as it does from a browser.
                for _ in range(3):
                    for path in ("/api/v2/health/status", "/metrics", "/api/v2/health"):
                        answers.append((path, *await _timed(client, path, headers=headers)))
                assert not any(task.done() for task in stuck)
            await asyncio.wait_for(asyncio.gather(*stuck), timeout=20)
            back = await client.get("/api/v2/health/status")
        return answers, [task.result().status_code for task in stuck], back, stall[0]

    answers, stuck, back, stall = asyncio.run(scenario())

    for path, response, seconds in answers:
        assert response.status_code == 200, path
        assert seconds < PROMPT, f"{path} took {seconds:.1f} s"
    assert stall < 1.0
    (database,) = [c for c in answers[0][1].json()["components"] if c["name"] == "database"]
    assert database["status"] == "down"
    assert "no answer" in database["message"]
    # Whoever was waiting is served when it comes back, and health says so.
    assert set(stuck) == {200}
    (database,) = [c for c in back.json()["components"] if c["name"] == "database"]
    assert database["status"] == "healthy"


class _Connected:
    async def is_disconnected(self) -> bool:
        return False


@pytest.fixture
def conversation(factory, test_user, test_organization) -> Iterator[LLMConversation]:
    with factory() as db:
        row = LLMConversation(
            organization_id=test_organization.id,
            user_id=test_user.id,
            created_at=utcnow(),
            expires_at=utcnow() + timedelta(days=1),
        )
        db.add(row)
        db.commit()
        yield row


def _stream(db: Session, conversation: LLMConversation, events: AsyncIterator[dict[str, Any]]):
    return _stream_llm_response(
        stream_gen=events,
        request=_Connected(),  # type: ignore[arg-type]
        db=db,
        conv=conversation,
        org_id=conversation.organization_id,
        model="claude-sonnet-5-5",
        request_id="req",
        is_explanation=True,
    )


def test_an_ai_reply_that_ends_during_the_freeze_waits_alone(postgres, factory, conversation):
    """It is stored when the database is back, and the other requests do not notice."""

    async def reply():
        yield {"type": "delta", "text": "Ship less oil."}
        yield {"type": "usage", "input_tokens": 100, "output_tokens": 20}
        yield {"type": "done"}

    async def scenario(db, mine):
        events = []

        async def read() -> None:
            async for event in _stream(db, mine, reply()):
                events.append(event["event"])

        async with _longest_stall() as stall:
            with postgres.frozen(at_most=FREEZE):
                reading = asyncio.create_task(read())
                await asyncio.sleep(1.5)
                assert not reading.done()
            await asyncio.wait_for(reading, timeout=20)
        return events, stall[0]

    with factory() as db:
        events, stall = asyncio.run(scenario(db, db.merge(conversation)))
        stored = db.query(LLMMessage).filter_by(conversation_id=conversation.id).all()

    assert stall < 1.0
    assert events == ["delta", "done"]
    assert [(m.content, m.output_tokens) for m in stored] == [("Ship less oil.", 20)]


def test_closing_the_tab_still_books_what_was_spent(factory, conversation, monkeypatch):
    """The tab closes by cancelling the stream, which also cancels what it awaits."""
    booked: list[dict[str, Any]] = []
    monkeypatch.setattr(
        "app.api.v2.llm.record_standalone_llm_spend", lambda db, **spend: booked.append(spend)
    )

    async def reply():
        yield {"type": "usage", "input_tokens": 100, "output_tokens": 20}
        yield {"type": "delta", "text": "Ship"}
        await anyio.sleep(30)

    async def scenario(db, mine):
        async with anyio.create_task_group() as group:

            async def read() -> None:
                async for _ in _stream(db, mine, reply()):
                    group.cancel_scope.cancel()

            group.start_soon(read)

    with factory() as db:
        anyio.run(scenario, db, db.merge(conversation))

    assert [(b["input_tokens"], b["output_tokens"]) for b in booked] == [(100, 20)]


def test_a_stuck_question_costs_one_thread(postgres, factory):
    """The health check asks every 30 seconds for as long as the freeze lasts."""

    def asking() -> int:
        return sum(t.name == "jaot-health-database" for t in threading.enumerate())

    with postgres.frozen(at_most=FREEZE):
        for _ in range(3):
            with pytest.raises(TimeoutError):
                health._database_probe.ask(health._time_a_query, within=0.2)
        assert asking() == 1
    deadline = time.monotonic() + 10
    while asking() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert health._database_probe.ask(health._time_a_query, within=5) > 0
