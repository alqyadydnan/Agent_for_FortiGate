import pytest

from app.agent import tools as agent_tools
from app.db.database import AsyncSessionLocal


@pytest.mark.asyncio
async def test_get_device_health_tool():
    async with AsyncSessionLocal() as session:
        result = await agent_tools.tool_get_device_health(session)
    assert "cpu" in result


@pytest.mark.asyncio
async def test_get_active_sessions_tool():
    async with AsyncSessionLocal() as session:
        result = await agent_tools.tool_get_active_sessions(session, limit=3)
    assert len(result) == 3


@pytest.mark.asyncio
async def test_get_visited_websites_tool_empty_db():
    async with AsyncSessionLocal() as session:
        result = await agent_tools.tool_get_visited_websites(session, hours=24)
    assert result == []


@pytest.mark.asyncio
async def test_detect_intrusions_tool_empty_db():
    async with AsyncSessionLocal() as session:
        result = await agent_tools.tool_detect_intrusions(session, hours=24)
    assert result == []


@pytest.mark.asyncio
async def test_get_unused_policies_tool():
    async with AsyncSessionLocal() as session:
        result = await agent_tools.tool_get_unused_policies(session, idle_days=30)
    assert isinstance(result, list)


@pytest.mark.asyncio
async def test_forecast_bandwidth_tool_uses_demo_history_when_db_empty():
    async with AsyncSessionLocal() as session:
        result = await agent_tools.tool_forecast_bandwidth(session, days=5)
    assert len(result["forecast"]) == 5


@pytest.mark.asyncio
async def test_get_today_summary_tool_empty_db():
    async with AsyncSessionLocal() as session:
        result = await agent_tools.tool_get_today_summary(session)
    assert result["total_events"] == 0
    assert result["anomalies"] == 0
