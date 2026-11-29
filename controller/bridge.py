"""Private OpenAI-compatible relay, GPU lifecycle and conservative admission ledger.

Single replica only. Provider invoices, not this ledger, are the authoritative costs.
No paid resource creation. The Vast instance must already exist and be dedicated.
"""
import asyncio
import contextlib
import hmac
import json
import os
import sqlite3
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse, Response
from kubernetes import client, config

PROFILES = json.loads(Path(os.getenv("PROFILES_PATH", "/config/profiles.json")).read_text())
DB = os.getenv("LEDGER_PATH", "/data/ledger.sqlite")
NS = "inference"
LOCK = asyncio.Lock()
ACTIVE = 0
LAST = 0.0
CURRENT = None
DEADLINE = 0.0
INSTANCE = os.getenv("VAST_INSTANCE_ID", "")
AUTO = os.getenv("VAST_AUTOSTART", "false").lower() == "true"
LEASE = int(os.getenv("VAST_LEASE_SECONDS", "1800"))
IDLE = int(os.getenv("VAST_IDLE_SECONDS", "180"))
RATE = float(os.getenv("VAST_RATE_USD_HOUR", "0"))
VAST_GPU_COUNT = int(os.getenv("VAST_GPU_COUNT", "1"))
MAX_OUTPUT = 4096
VAST_NAMES = [name for name in PROFILES if name.endswith("-vast")]
K8S = None

def db():
    c = sqlite3.connect(DB, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS reservations (month TEXT, provider TEXT, amount REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS lease (id INTEGER PRIMARY KEY, profile TEXT, deadline REAL)")
    return c

def reserve(provider, dollars, ceiling):
    """Reserve pessimistically; do not refund automatically or promise exact billing."""
    if not 0 < dollars <= ceiling:
        raise HTTPException(429, "Invalid cost reservation or budget exhausted")
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    with contextlib.closing(db()) as c:
        c.execute("BEGIN IMMEDIATE")
        total, provider_total = c.execute(
            "SELECT COALESCE(SUM(amount), 0), "
            "COALESCE(SUM(CASE WHEN provider=? THEN amount ELSE 0 END), 0) "
            "FROM reservations WHERE month=?", (provider, month)
        ).fetchone()
        shared_limit = float(os.getenv("MONTHLY_COMPUTE_LIMIT", "15"))
        if not (total + dollars <= shared_limit + 1e-9 and provider_total + dollars <= ceiling + 1e-9):
            c.rollback()
            raise HTTPException(429, "Conservative monthly compute allowance exhausted")
        row = c.execute("INSERT INTO reservations VALUES (?,?,?)", (month, provider, dollars))
        c.commit()
        return row.lastrowid

def settle(reservation, amount):
    """Adjust a reservation only after a completed response; not invoice reconciliation."""
    with contextlib.closing(db()) as c, c:
        c.execute("UPDATE reservations SET amount=? WHERE rowid=?", (max(0, amount), reservation))

def persist(profile, deadline):
    with contextlib.closing(db()) as c, c:
        c.execute("DELETE FROM lease")
        if profile:
            c.execute("INSERT INTO lease VALUES (1,?,?)", (profile, deadline))

async def vast(action):
    if not INSTANCE.isdigit() or not os.getenv("VAST_API_KEY"):
        raise RuntimeError("Dedicated Vast instance ID and API key required")
    # CLI auth is passed explicitly, never printed.
    proc = await asyncio.create_subprocess_exec("vastai", action, "instance", INSTANCE,
        "--api-key", os.environ["VAST_API_KEY"], stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(proc.communicate(), 45)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.communicate()
        raise RuntimeError("Vast command timed out")
    if proc.returncode:
        raise RuntimeError("Vast command failed; inspect provider console")

async def scale(name, replicas):
    await asyncio.to_thread(K8S.patch_namespaced_deployment_scale, name, NS,
                            {"spec": {"replicas": replicas}})

async def stop():
    global CURRENT, DEADLINE
    # Always attempt provider stop, even if the Kubernetes API fails.
    try:
        for name in VAST_NAMES:
            await scale(name, 0)
    finally:
        await vast("stop")
    CURRENT = None
    DEADLINE = 0
    persist(None, 0)

async def watchdog():
    while True:
        await asyncio.sleep(5)
        async with LOCK:
            if CURRENT and (time.time() >= DEADLINE or
                            (ACTIVE == 0 and time.monotonic() - LAST >= IDLE)):
                try:
                    await stop()
                except Exception:
                    # Retain persisted lease and retry; operator must check billing.
                    print("GPU stop failed; retrying", flush=True)

@asynccontextmanager
async def lifespan(app):
    global K8S, CURRENT, DEADLINE
    if os.getenv("BRIDGE_MODAL_ONLY") == "1":
        if AUTO:
            raise RuntimeError("Modal-only sessions require Vast autostart to be disabled")
        yield
        return
    config.load_incluster_config()
    K8S = client.AppsV1Api()
    with contextlib.closing(db()) as c:
        old = c.execute("SELECT profile,deadline FROM lease WHERE id=1").fetchone()
    if old:
        CURRENT, DEADLINE = old[0], 0.0
    job = asyncio.create_task(watchdog())
    try:
        yield
    finally:
        job.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await job
        if CURRENT:
            with contextlib.suppress(Exception):
                await stop()

app = FastAPI(lifespan=lifespan)

def auth(request):
    expected = os.getenv("BRIDGE_KEY", "")
    if not expected or not hmac.compare_digest(request.headers.get("Authorization", ""), "Bearer " + expected):
        raise HTTPException(401, "Unauthorized")

def profile(name):
    if name not in PROFILES:
        raise HTTPException(404, "Unknown model")
    return PROFILES[name]

def modal_url(name):
    url = os.getenv("MODAL_" + name.upper() + "_URL", "").rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or not parsed.hostname.endswith((".modal.run", ".modal.direct")) or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise HTTPException(503, "Configure a trusted Modal endpoint URL")
    return url.removesuffix("/v1") + "/v1"

@app.get("/health")
async def health():
    return {"ok": True}

@app.get("/{name}/v1/models")
async def models(name: str, request: Request):
    auth(request)
    p = profile(name)
    # Model discovery never wakes an expensive GPU.
    return {"object": "list", "data": [{"id": p["alias"], "object": "model", "created": 0, "owned_by": "self-hosted"}]}

async def ensure_vast(name):
    global CURRENT, DEADLINE, LAST
    if not AUTO or not INSTANCE.isdigit():
        raise HTTPException(503, "Vast automatic wake is disabled; configure a dedicated instance")
    p = profile(name)
    if p["tp"] * p["pp"] > VAST_GPU_COUNT:
        raise HTTPException(409, "Requested profile exceeds the configured GPU count; no VM started")
    if CURRENT and time.time() >= DEADLINE:
        await stop()
    if CURRENT and CURRENT != name:
        if ACTIVE:
            raise HTTPException(409, "Another model is serving on the dedicated GPU VM")
        await stop()
    if not CURRENT:
        reserve("vast", RATE * (LEASE + 120) / 3600,
                float(os.getenv("VAST_MONTHLY_COMPUTE_LIMIT", "15")))
        CURRENT, DEADLINE = name, time.time() + LEASE
        persist(CURRENT, DEADLINE)
        try:
            await vast("start")
            for other in VAST_NAMES:
                await scale(other, int(other == name))
        except Exception:
            DEADLINE = 0
            raise HTTPException(503, "GPU start failed; cleanup scheduled")
    LAST = time.monotonic()

async def ready(url, deadline):
    async with httpx.AsyncClient(timeout=5) as c:
        while time.time() < deadline:
            try:
                if (await c.get(url + "/health")).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            await asyncio.sleep(5)
    raise HTTPException(503, "Model did not become ready within its lease")

@app.post("/{name}/v1/chat/completions")
async def completion(name: str, request: Request):
    global ACTIVE, LAST
    auth(request)
    p = profile(name)
    try:
        data = await request.json()
    except ValueError as exc:
        raise HTTPException(400, "Invalid JSON body") from exc
    if not isinstance(data, dict):
        raise HTTPException(400, "Expected JSON object")
    n = data.get("n", 1)
    if type(n) is not int or n != 1:
        raise HTTPException(400, "Only one completion per request")
    limit = data.get("max_completion_tokens")
    if limit is None:
        limit = data.get("max_tokens")
    if limit is None:
        limit = MAX_OUTPUT
    if type(limit) is not int or not 1 <= limit <= MAX_OUTPUT:
        raise HTTPException(400, "Output token limit exceeded")
    data.pop("max_completion_tokens", None)
    data["max_tokens"] = limit
    data["model"] = p["alias"]
    is_vast = name.endswith("-vast")
    counted = False
    modal_reservation = None
    modal_started = None
    modal_rate = None
    session = None
    upstream = None
    try:
        if is_vast:
            async with LOCK:
                await ensure_vast(name)
                ACTIVE += 1
                counted = True
                deadline = DEADLINE
            base = "http://" + name + ":8000"
            await ready(base, min(deadline - 30, time.time() + 900))
            url = base + "/v1"
            headers = {}
        else:
            url = modal_url(name)
            headers = {"Modal-Key": os.getenv("MODAL_PROXY_KEY", ""),
                       "Modal-Secret": os.getenv("MODAL_PROXY_SECRET", "")}
            if not all(headers.values()):
                raise HTTPException(503, "Modal proxy authentication missing")
            # Hold a conservative 47-minute estimate until the response finishes.
            # Then account for observed wall time plus a two-minute idle buffer.
            # This estimate can overcount overlapping requests and is not a billing cap.
            modal_rate = float(os.getenv("MODAL_" + name.upper() + "_RATE", str(p["rate"])))
            modal_reservation = reserve("modal", modal_rate * 2820 / 3600,
                                        float(os.getenv("MODAL_MONTHLY_ESTIMATE_LIMIT", "15")))
            modal_started = time.monotonic()
        session = httpx.AsyncClient(timeout=httpx.Timeout(1200, connect=20), follow_redirects=False)
        upstream = await session.send(session.build_request("POST", url + "/chat/completions",
                                      json=data, headers=headers), stream=True)
        # Modal may return an asynchronous result redirect; follow only trusted same-origin links
        # and never replay the POST. Never send credentials to a different host.
        for _ in range(4):
            if upstream.status_code != 303:
                break
            location = upstream.headers.get("location", "").strip()
            if is_vast or not location:
                raise HTTPException(502, "Unexpected provider redirect")
            try:
                next_url = upstream.url.join(location)
            except (ValueError, httpx.InvalidURL) as exc:
                raise HTTPException(502, "Invalid provider redirect") from exc
            if (next_url.scheme != "https" or next_url.host != upstream.url.host
                    or next_url.port != upstream.url.port or next_url.userinfo):
                raise HTTPException(502, "Untrusted provider redirect")
            await upstream.aclose()
            upstream = await session.send(session.build_request("GET", next_url, headers=headers), stream=True)
        if upstream.status_code >= 300:
            status = upstream.status_code
            await upstream.aread()
            raise HTTPException(502, f"Self-hosted backend returned HTTP {status}")

        async def release():
            global ACTIVE, LAST
            if upstream:
                await upstream.aclose()
            if session:
                await session.aclose()
            if counted:
                async with LOCK:
                    ACTIVE -= 1
                    LAST = time.monotonic()

        async def stream():
            try:
                async for chunk in upstream.aiter_bytes():
                    yield chunk
                if modal_reservation is not None:
                    settle(modal_reservation, modal_rate * (time.monotonic() - modal_started + 120) / 3600)
            finally:
                await release()
        return StreamingResponse(stream(), media_type=upstream.headers.get("content-type", "application/json"))
    except BaseException:
        if upstream:
            await upstream.aclose()
        if session:
            await session.aclose()
        if counted:
            async with LOCK:
                ACTIVE -= 1
                LAST = time.monotonic()
        raise

