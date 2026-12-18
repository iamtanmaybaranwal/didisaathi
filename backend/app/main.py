"""Didi Saathi API. Run: uvicorn app.main:app --reload (from backend/)."""
from __future__ import annotations

import asyncio
import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from . import scheduler, seed
from .agent import events
from .api import routes_admin, routes_core, routes_sim
from .bus import bus
from .config import REPO_ROOT, settings
from .db import session as dbs
from .db.models import Group

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("didi")
WEB_DIST = REPO_ROOT / "web" / "dist"
_stop = threading.Event()


def _poller():
    while not _stop.wait(15):
        try:
            routes_admin.poll_razorpay_once()
        except Exception:  # noqa: BLE001
            log.exception("payment poller")


@asynccontextmanager
async def lifespan(app: FastAPI):
    dbs.create_all()
    with dbs.session_scope() as s:
        if settings.demo_mode and s.execute(select(Group)).scalars().first() is None:
            log.info("empty database: seeding demo data %s", seed.seed(s))
    bus.bind(asyncio.get_running_loop())
    events.start()
    scheduler.start()
    threading.Thread(target=_poller, name="didi-payments", daemon=True).start()
    from .channels import whatsapp as _wa

    threading.Thread(target=_wa.check_token, name="didi-wa-check", daemon=True).start()
    log.info("Didi Saathi ready · demo_mode=%s · gemini=%s · sarvam=%s · whatsapp=%s · razorpay=%s",
             settings.demo_mode, settings.gemini_enabled, settings.sarvam_enabled, settings.whatsapp_enabled,
             settings.razorpay_enabled)
    yield
    _stop.set()
    scheduler.stop()
    events.stop()


app = FastAPI(title="Didi Saathi API", version="0.1.0", lifespan=lifespan,
              description="Hindi voice agent that runs a women's SHG bulk order from quote to payout.")
app.add_middleware(GZipMiddleware, minimum_size=1024)  # small payloads matter on patchy rural networks
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(routes_core.router)
app.include_router(routes_sim.router)
app.include_router(routes_sim.public)
app.include_router(routes_admin.router)
app.include_router(routes_admin.hooks)
app.mount("/media", StaticFiles(directory=str(settings.media_dir)), name="media")

if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(WEB_DIST / "assets")), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith(("api/", "webhooks/", "media/", "pay/", "docs", "openapi")):
            raise HTTPException(404)
        f = (WEB_DIST / path).resolve()
        if path and f.is_file() and WEB_DIST.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(WEB_DIST / "index.html")
