from __future__ import annotations

import os
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.agent_core import FortiGuardianAgent
from app.agent import tools as agent_tools
from app.core.config import get_settings
from app.db.database import get_session
from app.reports.pdf_report import generate_executive_report
from app.services import predictive

router = APIRouter()
settings = get_settings()
agent = FortiGuardianAgent()


class AskRequest(BaseModel):
    question: str


class ReportRequest(BaseModel):
    language: str = "ar"


@router.get("/health")
async def health_check():
    return {"status": "ok", "app": settings.APP_NAME, "env": settings.APP_ENV}


@router.post("/agent/ask")
async def ask_agent(payload: AskRequest, session: AsyncSession = Depends(get_session)):
    """Natural-language endpoint: 'What happened today?', 'Any suspicious connections?', etc."""
    return await agent.ask(payload.question, session)


@router.get("/device/health")
async def device_health(session: AsyncSession = Depends(get_session)):
    return await agent_tools.tool_get_device_health(session)


@router.get("/sessions")
async def active_sessions(limit: int = 20, session: AsyncSession = Depends(get_session)):
    return await agent_tools.tool_get_active_sessions(session, limit=limit)


@router.get("/websites")
async def visited_websites(hours: int = 24, session: AsyncSession = Depends(get_session)):
    return await agent_tools.tool_get_visited_websites(session, hours=hours)


@router.get("/threats")
async def threats(hours: int = 24, session: AsyncSession = Depends(get_session)):
    return await agent_tools.tool_detect_intrusions(session, hours=hours)


@router.get("/policies/unused")
async def unused_policies(idle_days: int = 30, session: AsyncSession = Depends(get_session)):
    return await agent_tools.tool_get_unused_policies(session, idle_days=idle_days)


@router.get("/forecast/bandwidth")
async def forecast_bandwidth(days: int = 7, session: AsyncSession = Depends(get_session)):
    return await agent_tools.tool_forecast_bandwidth(session, days=days)


@router.get("/summary/today")
async def today_summary(session: AsyncSession = Depends(get_session)):
    return await agent_tools.tool_get_today_summary(session)


@router.post("/reports/executive")
async def create_executive_report(payload: ReportRequest, session: AsyncSession = Depends(get_session)):
    """Generate the executive PDF report and return its file path."""
    device_health = await agent_tools.tool_get_device_health(session)
    intrusions = await agent_tools.tool_detect_intrusions(session, hours=24)
    unused = await agent_tools.tool_get_unused_policies(session, idle_days=30)
    forecast_result = await agent_tools.tool_forecast_bandwidth(session, days=7)

    threat_stats = {
        "total_events": (await agent_tools.tool_get_today_summary(session))["total_events"],
        "anomalies": len(intrusions),
        "high_severity": len([i for i in intrusions if i["severity"] in ("high", "critical")]),
    }

    filename = f"fortiguardian_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    output_path = os.path.join(settings.REPORTS_DIR, filename)

    generate_executive_report(
        output_path=output_path,
        language=payload.language,
        device_health=device_health,
        threat_stats=threat_stats,
        unused_policies=unused,
        forecast=forecast_result["forecast"],
    )
    return {"report_path": output_path, "filename": filename}
