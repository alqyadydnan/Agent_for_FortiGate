from __future__ import annotations

import asyncio

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.api.routes import router
from app.core.config import get_settings
from app.db.database import init_db, AsyncSessionLocal
from app.services.syslog_processor import SyslogUDPServer
from app.db.models import SyslogEvent

settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    description="AI Operations Agent for FortiGate Next-Generation Firewalls",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/v1")


async def _persist_syslog_event(event: dict) -> None:
    async with AsyncSessionLocal() as session:
        session.add(SyslogEvent(**{k: v for k, v in event.items() if k != "level"}))
        await session.commit()


@app.on_event("startup")
async def on_startup() -> None:
    await init_db()
    logger.info(f"{settings.APP_NAME} API starting up in '{settings.APP_ENV}' mode")
    # Launch the syslog UDP listener as a background task
    server = SyslogUDPServer(on_event=_persist_syslog_event)
    asyncio.create_task(server.start(host=settings.SYSLOG_HOST, port=settings.SYSLOG_PORT))


@app.get("/")
async def root():
    return {"message": f"{settings.APP_NAME} API is running", "docs": "/docs"}
