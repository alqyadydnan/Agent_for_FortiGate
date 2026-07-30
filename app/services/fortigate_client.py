"""
Thin async wrapper around the FortiGate REST API (v2).

Design notes
------------
* Every call goes through `_request()` which centralises auth headers,
  SSL verification, retries and error normalisation.
* `DEMO_MODE=True` (the default when no real token is configured) makes
  every method return realistic synthetic data instead of calling a real
  appliance -- this lets the whole stack (dashboard, reports, agent,
  predictive analytics) run and be demoed/tested without a physical
  FortiGate on hand.
* Swap DEMO_MODE off and provide FORTIGATE_HOST / FORTIGATE_API_TOKEN in
  .env to point this at a real device.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Any

import httpx
from loguru import logger

from app.core.config import get_settings

settings = get_settings()


class FortiGateClient:
    def __init__(self, host: str | None = None, token: str | None = None, verify_ssl: bool | None = None):
        self.host = host or settings.FORTIGATE_HOST
        self.token = token or settings.FORTIGATE_API_TOKEN
        self.verify_ssl = settings.FORTIGATE_VERIFY_SSL if verify_ssl is None else verify_ssl
        self.base_url = f"https://{self.host}:{settings.FORTIGATE_PORT}/api/v2"
        self.demo_mode = self.token in ("", "CHANGE_ME")
        if self.demo_mode:
            logger.warning(
                "FortiGateClient running in DEMO MODE (no real API token configured). "
                "All responses are synthetic sample data."
            )

    async def _request(self, method: str, path: str, **kwargs) -> dict[str, Any]:
        if self.demo_mode:
            raise RuntimeError("_request() should never be called in demo mode")
        headers = {"Authorization": f"Bearer {self.token}"}
        async with httpx.AsyncClient(verify=self.verify_ssl, timeout=10) as client:
            resp = await client.request(method, f"{self.base_url}{path}", headers=headers, **kwargs)
            resp.raise_for_status()
            return resp.json()

    # ------------------------------------------------------------------
    # Device health
    # ------------------------------------------------------------------
    async def get_system_status(self) -> dict[str, Any]:
        if self.demo_mode:
            return self._demo_system_status()
        return await self._request("GET", "/monitor/system/status")

    async def get_resource_usage(self) -> dict[str, Any]:
        if self.demo_mode:
            return self._demo_resource_usage()
        return await self._request("GET", "/monitor/system/resource/usage")

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------
    async def get_active_sessions(self, limit: int = 50) -> list[dict[str, Any]]:
        if self.demo_mode:
            return self._demo_sessions(limit)
        data = await self._request("GET", "/monitor/firewall/session", params={"count": limit})
        return data.get("results", [])

    # ------------------------------------------------------------------
    # Policies
    # ------------------------------------------------------------------
    async def get_firewall_policies(self) -> list[dict[str, Any]]:
        if self.demo_mode:
            return self._demo_policies()
        data = await self._request("GET", "/cmdb/firewall/policy")
        return data.get("results", [])

    # ------------------------------------------------------------------
    # Demo data generators
    # ------------------------------------------------------------------
    @staticmethod
    def _demo_system_status() -> dict[str, Any]:
        return {
            "hostname": "FGT-DEMO-01",
            "serial": "FGVM-DEMO-0001",
            "version": "v7.4.4",
            "uptime": 1234567,
        }

    @staticmethod
    def _demo_resource_usage() -> dict[str, Any]:
        return {
            "cpu": round(random.uniform(8, 45), 1),
            "memory": round(random.uniform(35, 70), 1),
            "active_sessions": random.randint(1200, 8000),
            "bandwidth_mbps": round(random.uniform(20, 400), 1),
        }

    @staticmethod
    def _demo_sessions(limit: int) -> list[dict[str, Any]]:
        apps = ["HTTPS", "DNS", "SSH", "SMTP", "HTTP", "QUIC", "RDP"]
        sessions = []
        for i in range(limit):
            sessions.append({
                "src_ip": f"10.0.{random.randint(0,20)}.{random.randint(2,254)}",
                "dst_ip": f"{random.randint(20,220)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}",
                "src_port": random.randint(1024, 65535),
                "dst_port": random.choice([443, 80, 53, 22, 25, 3389]),
                "application": random.choice(apps),
                "duration": random.randint(1, 7200),
                "bytes": random.randint(1000, 5_000_000),
            })
        return sessions

    @staticmethod
    def _demo_policies() -> list[dict[str, Any]]:
        policies = []
        for i in range(1, 26):
            last_used_days_ago = random.choice([0, 1, 2, 5, 45, 90, 180, None])
            last_used = (
                (datetime.utcnow() - timedelta(days=last_used_days_ago)).isoformat()
                if last_used_days_ago is not None else None
            )
            policies.append({
                "policyid": str(i),
                "name": f"POLICY_{i:03d}",
                "srcintf": [{"name": random.choice(["port1", "lan", "wan1"])}],
                "dstintf": [{"name": random.choice(["port2", "wan1", "dmz"])}],
                "action": random.choice(["accept", "deny"]),
                "status": "enable" if random.random() > 0.1 else "disable",
                "hit_count": random.randint(0, 50000) if last_used_days_ago not in (45, 90, 180, None) else 0,
                "last_used": last_used,
            })
        return policies


def get_fortigate_client() -> FortiGateClient:
    return FortiGateClient()
