"""A crowd waits its turn and everybody is served.

# CONTRACT-TEST: more requests at once than database connections end in answers,
# not in pool timeouts.

Each request here does what a real one does: a dependency queries, which takes the
connection, and then the endpoint needs a thread. The pool has 3 connections and
gives up after a second.
"""

import asyncio
from typing import Annotated

import httpx
import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool

from app.shared.core import admission_middleware
from app.shared.core.admission_middleware import AdmissionMiddleware, configure_admission

CONNECTIONS = 3


@pytest.fixture
def queued_app(db_engine):
    engine = create_engine(
        db_engine.url, poolclass=QueuePool, pool_size=CONNECTIONS, max_overflow=0, pool_timeout=1
    )
    factory = sessionmaker(bind=engine)

    def get_session():
        with factory() as session:
            yield session

    SessionDep = Annotated[Session, Depends(get_session)]

    def who(session: SessionDep) -> int:
        return session.execute(text("SELECT 1")).scalar_one()

    application = FastAPI()
    application.add_middleware(AdmissionMiddleware)

    @application.api_route("/api/v2/work", methods=["GET", "POST"])
    def work(session: SessionDep, _who: Annotated[int, Depends(who)]) -> dict[str, int]:
        return {"rows": session.execute(text("SELECT 1 FROM pg_sleep(0.02)")).scalar_one()}

    @application.get("/api/v2/health")
    def health() -> dict[str, str]:
        return {"status": "healthy"}

    @application.get("/api/v2/stream")
    async def stream() -> StreamingResponse:
        async def tokens():
            for _ in range(5):
                await asyncio.sleep(0.1)
                yield b"data: x\n\n"

        return StreamingResponse(tokens(), media_type="text/event-stream")

    @application.post("/api/v2/upload")
    async def upload(request: Request) -> dict[str, int]:
        return {"bytes": len(await request.body())}

    @application.get("/api/v2/hold")
    async def hold(request: Request) -> dict[str, bool]:
        await application.state.release.wait()
        return {"held": True}

    yield application
    configure_admission(None)
    engine.dispose()


def _client(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_everybody_in_a_crowd_is_served(queued_app, method):
    async def crowd():
        configure_admission(CONNECTIONS)
        async with _client(queued_app) as client:
            kwargs = {"json": {"n": 1}} if method == "POST" else {}
            return await asyncio.gather(
                *(client.request(method, "/api/v2/work", **kwargs) for _ in range(60))
            )

    answers = asyncio.run(crowd())
    assert [a.status_code for a in answers] == [200] * 60


def test_a_big_upload_queues_when_it_has_arrived_and_comes_through_whole(queued_app):
    size = 3 * 1024 * 1024

    async def upload():
        configure_admission(1)
        async with _client(queued_app) as client:
            return await asyncio.gather(
                *(client.post("/api/v2/upload", content=b"x" * size) for _ in range(4)),
                client.post("/api/v2/upload", content=b"tiny"),
            )

    assert [a.json() for a in asyncio.run(upload())] == [{"bytes": size}] * 4 + [{"bytes": 4}]


def test_one_that_waits_too_long_is_told_to_retry(queued_app, monkeypatch):
    monkeypatch.setattr(admission_middleware, "WAIT_SECONDS", 0.2)

    async def full_house():
        configure_admission(1)
        queued_app.state.release = asyncio.Event()
        async with _client(queued_app) as client:
            holding = asyncio.create_task(client.get("/api/v2/hold"))
            await asyncio.sleep(0.05)
            refused = await client.get("/api/v2/work")
            refused_with_body = await client.post("/api/v2/work", json={"n": 1})
            healthy = await client.get("/api/v2/health")
            queued_app.state.release.set()
            held = await holding
            after = await client.get("/api/v2/work")
        return refused, refused_with_body, healthy, held, after

    refused, refused_with_body, healthy, held, after = asyncio.run(full_house())
    for answer in (refused, refused_with_body):
        assert answer.status_code == 503
        assert answer.headers["retry-after"] == "2"
        assert "busy" in answer.json()["detail"]
    assert healthy.status_code == 200
    assert held.status_code == 200
    # Nobody kept the slot: the refused ones never had it, the holder gave it back.
    assert after.status_code == 200


def test_a_token_stream_does_not_keep_its_slot(queued_app):
    async def while_streaming():
        configure_admission(1)
        async with _client(queued_app) as client:
            streaming = asyncio.create_task(client.get("/api/v2/stream"))
            await asyncio.sleep(0.15)
            other = await asyncio.wait_for(client.get("/api/v2/work"), timeout=0.3)
            assert not streaming.done()
            return other, await streaming

    other, stream = asyncio.run(while_streaming())
    assert other.status_code == 200
    assert stream.text.count("data: x") == 5
