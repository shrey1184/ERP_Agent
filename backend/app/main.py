import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import Base, engine
from .orchestrator import merge_duplicates, poll_once
from .routers.api import public, router

log = logging.getLogger("poller")


def _poll_loop(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            poll_once()
        except Exception:
            log.exception("poll failed")
        stop.wait(settings.poll_interval_seconds)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    try:
        merge_duplicates()   # tidy up duplicates that already exist
    except Exception:
        log.exception("duplicate merge failed")
    stop = threading.Event()
    if settings.poll_enabled:
        threading.Thread(target=_poll_loop, args=(stop,), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="Branch onboarding email agent", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_methods=["*"], allow_headers=["*"])
app.include_router(public)
app.include_router(router)
