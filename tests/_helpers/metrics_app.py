"""A small application counted by the real instrumentation, for the tests that need
several real processes (tests/contracts/test_metrics_across_processes.py)."""

import asyncio
import os

from fastapi import FastAPI, HTTPException

from app.shared.core.metrics_exposition import instrument_http
from app.shared.core.prometheus_metrics import init_app_info

app = FastAPI()
instrument_http(app)
init_app_info()


@app.get("/work")
async def work() -> dict[str, int]:
    return {"pid": os.getpid()}


@app.get("/fail")
async def fail() -> None:
    raise HTTPException(status_code=503)


@app.get("/hold")
async def hold() -> None:
    await asyncio.sleep(60)
