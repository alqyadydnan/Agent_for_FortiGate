import pytest

from app.services.fortigate_client import FortiGateClient


@pytest.fixture
def demo_client():
    return FortiGateClient(host="192.168.1.99", token="", verify_ssl=False)


def test_demo_mode_enabled_without_token(demo_client):
    assert demo_client.demo_mode is True


@pytest.mark.asyncio
async def test_get_system_status_demo(demo_client):
    status = await demo_client.get_system_status()
    assert "hostname" in status
    assert "version" in status


@pytest.mark.asyncio
async def test_get_resource_usage_demo_within_bounds(demo_client):
    usage = await demo_client.get_resource_usage()
    assert 0 <= usage["cpu"] <= 100
    assert 0 <= usage["memory"] <= 100
    assert usage["active_sessions"] >= 0


@pytest.mark.asyncio
async def test_get_active_sessions_demo_respects_limit(demo_client):
    sessions = await demo_client.get_active_sessions(limit=10)
    assert len(sessions) == 10
    for s in sessions:
        assert "src_ip" in s and "dst_port" in s


@pytest.mark.asyncio
async def test_get_firewall_policies_demo_returns_policies(demo_client):
    policies = await demo_client.get_firewall_policies()
    assert len(policies) > 0
    assert all("policyid" in p for p in policies)
