"""A request holds one database connection while it is served, not three.

# CONTRACT-TEST: the maintenance and auth middlewares give their connection back
# before they call the application.

Both kept their session open until the answer went out. With the handler's own,
an authenticated request held three of the ten connections a worker has, and a
middleware waits for one on the event loop, which stops the whole process: the
handlers holding the connections cannot finish. On 2026-12-15 a crawler opening
some pages at once froze the production API for minutes, and the pages waiting
for it filled the frontend's memory until it crashed.

The pool here has ONE connection, so holding a second is an error and not a
matter of timing.
"""

import asyncio

import httpx
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.shared.core import auth_middleware, maintenance_middleware
from app.shared.core.auth_middleware import ASGIAuthMiddleware
from app.shared.core.maintenance_middleware import MaintenanceMiddleware


@pytest.fixture
def one_connection(db_engine, monkeypatch):
    """Both middlewares and the handler share a pool of a single connection."""
    engine = create_engine(
        db_engine.url, poolclass=QueuePool, pool_size=1, max_overflow=0, pool_timeout=0.5
    )
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(auth_middleware, "_session_factory", factory)
    monkeypatch.setattr(maintenance_middleware, "_session_factory", factory)
    monkeypatch.setattr(maintenance_middleware, "_skip_maintenance_check", False)
    yield factory
    engine.dispose()


def _app(factory):
    def handler(request):
        with factory() as db:
            db.execute(text("SELECT 1"))
        user = getattr(request.state, "user", None)
        org = getattr(request.state, "organization", None)
        return JSONResponse(
            {
                "user": user and user.email,
                "org": org and org.name,
                "admin": bool(user and user.is_admin),
            }
        )

    app = Starlette(
        routes=[
            Route("/api/v2/home/announcement", handler),
            Route("/api/v2/projects", handler),
        ]
    )
    app.add_middleware(ASGIAuthMiddleware)
    app.add_middleware(MaintenanceMiddleware)
    return app


async def _burst(app, path: str, headers: dict[str, str], requests: int = 12):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await asyncio.gather(*(client.get(path, headers=headers) for _ in range(requests)))


def test_a_signed_in_request_needs_one_connection(one_connection, test_user, test_api_key):
    headers = {"Authorization": f"Bearer {test_api_key.plaintext}"}

    (answer,) = asyncio.run(_burst(_app(one_connection), "/api/v2/projects", headers, requests=1))

    assert answer.status_code == 200, answer.text
    # Read after the session that loaded them was closed.
    assert answer.json()["user"] == test_user.email
    assert answer.json()["org"]


def test_a_public_request_needs_one_connection(one_connection, caplog):
    (answer,) = asyncio.run(
        _burst(_app(one_connection), "/api/v2/home/announcement", {}, requests=1)
    )
    assert answer.status_code == 200, answer.text
    assert "Maintenance check failed" not in caplog.text


def test_maintenance_still_blocks_and_calls_nothing(one_connection, monkeypatch):
    monkeypatch.setattr(maintenance_middleware, "_force_maintenance", True)
    (answer,) = asyncio.run(
        _burst(_app(one_connection), "/api/v2/home/announcement", {}, requests=1)
    )
    assert answer.status_code == 503


def test_a_handler_that_fails_runs_once(one_connection):
    """Its error was taken for a failed maintenance check, and it ran again."""
    calls: list[str] = []

    def broken(request):
        calls.append(request.url.path)
        raise RuntimeError("handler failed")

    app = Starlette(routes=[Route("/api/v2/home/announcement", broken)])
    app.add_middleware(MaintenanceMiddleware)

    with pytest.raises(RuntimeError, match="handler failed"):
        asyncio.run(_burst(app, "/api/v2/home/announcement", {}, requests=1))
    assert calls == ["/api/v2/home/announcement"]
