"""
Tool layer: a small set of well-defined operations against FortiGate +
the local database. These are exposed two ways:

  1. As an MCP server (`mcp_server.py`) so any MCP-compatible client
     (Claude Desktop, other agents) can call them directly.
  2. As JSON-schema tool definitions consumed by `agent_core.py`'s
     tool-calling loop against the configured LLM (Ollama or Claude API).

Keeping a single source of truth for the tool implementations avoids
drift between "what the MCP server exposes" and "what the chat agent
can do".
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import SyslogEvent, DeviceHealthSnapshot, FirewallPolicy
from app.services.fortigate_client import get_fortigate_client
from app.services import predictive


# ---------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------

async def tool_get_device_health(session: AsyncSession, **_) -> dict[str, Any]:
    """Latest CPU / memory / session / bandwidth snapshot for the firewall."""
    client = get_fortigate_client()
    usage = await client.get_resource_usage()
    status = await client.get_system_status()
    return {**usage, **status}


async def tool_get_active_sessions(session: AsyncSession, limit: int = 20, **_) -> list[dict[str, Any]]:
    """List currently active firewall sessions (source, destination, app, bytes)."""
    client = get_fortigate_client()
    return await client.get_active_sessions(limit=limit)


async def tool_get_visited_websites(session: AsyncSession, hours: int = 24, limit: int = 30, **_) -> list[dict[str, Any]]:
    """Distinct URLs/domains visited in the last N hours, from parsed syslog webfilter events."""
    since = datetime.utcnow() - timedelta(hours=hours)
    stmt = (
        select(SyslogEvent.url, SyslogEvent.src_ip, func.count(SyslogEvent.id).label("hits"))
        .where(SyslogEvent.timestamp >= since, SyslogEvent.url != "")
        .group_by(SyslogEvent.url, SyslogEvent.src_ip)
        .order_by(desc("hits"))
        .limit(limit)
    )
    result = await session.execute(stmt)
    return [{"url": r.url, "src_ip": r.src_ip, "hits": r.hits} for r in result.all()]


async def tool_detect_intrusions(session: AsyncSession, hours: int = 24, **_) -> list[dict[str, Any]]:
    """Anomalous / high-severity events flagged by the anomaly detector in the last N hours."""
    since = datetime.utcnow() - timedelta(hours=hours)
    stmt = (
        select(SyslogEvent)
        .where(SyslogEvent.timestamp >= since, SyslogEvent.is_anomalous.is_(True))
        .order_by(desc(SyslogEvent.timestamp))
        .limit(100)
    )
    result = await session.execute(stmt)
    return [
        {
            "timestamp": e.timestamp.isoformat(),
            "src_ip": e.src_ip,
            "dst_ip": e.dst_ip,
            "dst_port": e.dst_port,
            "severity": e.severity,
            "reason": e.anomaly_reason,
        }
        for e in result.scalars().all()
    ]


async def tool_get_unused_policies(session: AsyncSession, idle_days: int = 30, **_) -> list[dict[str, Any]]:
    """Firewall policies with no traffic hits in the last `idle_days` days -- candidates for cleanup."""
    client = get_fortigate_client()
    policies = await client.get_firewall_policies()
    cutoff = datetime.utcnow() - timedelta(days=idle_days)
    unused = []
    for p in policies:
        last_used = p.get("last_used")
        last_used_dt = datetime.fromisoformat(last_used) if last_used else None
        if last_used_dt is None or last_used_dt < cutoff:
            unused.append({
                "policy_id": p.get("policyid"),
                "name": p.get("name"),
                "action": p.get("action"),
                "last_used": last_used,
            })
    return unused


async def tool_forecast_bandwidth(session: AsyncSession, days: int = 7, **_) -> dict[str, Any]:
    """Forecast bandwidth (Mbps) usage for the next N days."""
    stmt = (
        select(DeviceHealthSnapshot)
        .order_by(DeviceHealthSnapshot.timestamp)
        .limit(2000)
    )
    result = await session.execute(stmt)
    rows = result.scalars().all()
    if len(rows) < 5:
        history = predictive.generate_demo_history(days=14)
    else:
        history = [{"timestamp": r.timestamp, "bandwidth_mbps": r.bandwidth_mbps} for r in rows]
    return predictive.forecast_bandwidth(history, horizon_days=days)


async def tool_get_today_summary(session: AsyncSession, **_) -> dict[str, Any]:
    """High-level summary of 'what happened today': event counts, top talkers, anomalies."""
    since = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    total_stmt = select(func.count(SyslogEvent.id)).where(SyslogEvent.timestamp >= since)
    anomaly_stmt = select(func.count(SyslogEvent.id)).where(
        SyslogEvent.timestamp >= since, SyslogEvent.is_anomalous.is_(True)
    )
    total = (await session.execute(total_stmt)).scalar_one()
    anomalies = (await session.execute(anomaly_stmt)).scalar_one()
    top_src_stmt = (
        select(SyslogEvent.src_ip, func.count(SyslogEvent.id).label("cnt"))
        .where(SyslogEvent.timestamp >= since, SyslogEvent.src_ip != "")
        .group_by(SyslogEvent.src_ip).order_by(desc("cnt")).limit(5)
    )
    top_sources = [{"ip": r.src_ip, "events": r.cnt} for r in (await session.execute(top_src_stmt)).all()]
    return {"total_events": total, "anomalies": anomalies, "top_source_ips": top_sources}


# ---------------------------------------------------------------------
# Registry + JSON schemas for LLM tool-calling
# ---------------------------------------------------------------------

TOOL_REGISTRY = {
    "get_device_health": tool_get_device_health,
    "get_active_sessions": tool_get_active_sessions,
    "get_visited_websites": tool_get_visited_websites,
    "detect_intrusions": tool_detect_intrusions,
    "get_unused_policies": tool_get_unused_policies,
    "forecast_bandwidth": tool_forecast_bandwidth,
    "get_today_summary": tool_get_today_summary,
}

TOOL_SCHEMAS = [
    {
        "name": "get_device_health",
        "description": "Get the latest CPU, memory, session count and bandwidth for the FortiGate device.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_active_sessions",
        "description": "List currently active firewall sessions.",
        "input_schema": {"type": "object", "properties": {
            "limit": {"type": "integer", "description": "Max sessions to return", "default": 20}
        }},
    },
    {
        "name": "get_visited_websites",
        "description": "List websites/URLs visited by internal hosts in the last N hours.",
        "input_schema": {"type": "object", "properties": {
            "hours": {"type": "integer", "default": 24},
            "limit": {"type": "integer", "default": 30},
        }},
    },
    {
        "name": "detect_intrusions",
        "description": "List anomalous / suspicious / intrusion-like events detected in the last N hours (port scans, IPS/virus hits, blocked sensitive-port attempts).",
        "input_schema": {"type": "object", "properties": {
            "hours": {"type": "integer", "default": 24}
        }},
    },
    {
        "name": "get_unused_policies",
        "description": "List firewall policies that have had no traffic for `idle_days` days -- candidates to clean up.",
        "input_schema": {"type": "object", "properties": {
            "idle_days": {"type": "integer", "default": 30}
        }},
    },
    {
        "name": "forecast_bandwidth",
        "description": "Forecast bandwidth usage (Mbps) for the next N days using historical data.",
        "input_schema": {"type": "object", "properties": {
            "days": {"type": "integer", "default": 7}
        }},
    },
    {
        "name": "get_today_summary",
        "description": "Get a high-level summary of what happened today: total events, anomaly count, top talking IPs. Good default tool for 'what happened today?' style questions.",
        "input_schema": {"type": "object", "properties": {}},
    },
]
