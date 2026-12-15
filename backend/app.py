"""Local, offline-only research server. No order submission or broker network permissions."""

import os
from pathlib import Path
import secrets
from threading import BoundedSemaphore
import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from execution import monitor, request_stop
from monitoring import audit
from research import DEFAULTS, Run
from research.pipeline import backtest
from research.registry import history, get, trial, digest, code_hash
from research.program import programme

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["127.0.0.1", "localhost", "[::1]", *filter(None, [os.getenv("QF_HOST")])],
)
worker = BoundedSemaphore(2)


@app.middleware("http")
async def guard(request: Request, call_next):
    start = time.monotonic()
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if (
            not size.isdecimal()
            or len(size) > 5
            or int(size) > 8192
            or "transfer-encoding" in request.headers
        ):
            return JSONResponse({"detail": "Request size rejected"}, 413)
        if request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
            return JSONResponse({"detail": "Same origin required"}, 403)
        if (
            request.url.path == "/api/run"
            and request.headers.get("content-type", "").split(";")[0] != "application/json"
        ):
            return JSONResponse({"detail": "JSON required"}, 415)
    try:
        response = await call_next(request)
    except Exception:
        audit("internal_error", status=500)
        return JSONResponse({"detail": "Action failed. Check local service state."}, 500)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        audit(
            "api", status=response.status_code, duration_ms=round((time.monotonic() - start) * 1000)
        )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )
    return response


@app.get("/api/status")
def status():
    return {"halted": monitor()["halted"]}


@app.post("/api/stop")
def stop(request: Request):
    token = os.environ.get("QF_STOP_TOKEN", "")
    if len(token) < 32 or not secrets.compare_digest(
        request.headers.get("authorization", "").encode(), ("Bearer " + token).encode()
    ):
        audit("stop_denied", status=403)
        raise HTTPException(403, "Local operator token required")
    halted = request_stop()["halted"]
    audit("paper_stop_latched", status=200)
    return {"halted": halted}


@app.get("/api/history")
def list_runs():
    return history(demo_only=True)


@app.get("/api/history/{run_id}")
def details(run_id: str):
    try:
        return get(run_id, demo_only=True)
    except KeyError:
        raise HTTPException(404, "No completed demonstration found") from None


@app.post("/api/prop/{run_id}")
def prop_simulation(run_id: str):
    report = details(run_id)
    if not worker.acquire(blocking=False):
        raise HTTPException(429, "Two trials already running")
    try:
        key = digest(("prop/" + run_id + "/" + code_hash()).encode())
        return trial(
            "analysis/synthetic", {"replay": run_id}, key, lambda: {"result": programme(report)}
        )["result"]
    except ValueError:
        raise HTTPException(422, "Insufficient sessions or incomplete trading events") from None
    finally:
        worker.release()


@app.post("/api/run")
def run(config: Run):
    if not worker.acquire(blocking=False):
        raise HTTPException(429, "Two trials already running")
    try:
        return backtest(config)
    except ValueError:
        raise HTTPException(422, "Invalid research configuration or insufficient data") from None
    finally:
        worker.release()


@app.get("/api/demo")
def demo():
    return run(Run(**DEFAULTS))


if Path("frontend/dist/index.html").exists():
    app.mount("/", StaticFiles(directory="frontend/dist", html=True), name="terminal")
