"""
ORM models representing everything FortiGuardian stores locally:
parsed syslog events, device health snapshots, active sessions and
detected anomalies/threats.
"""
from datetime import datetime

from sqlalchemy import String, Integer, Float, DateTime, Text, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class SyslogEvent(Base):
    """A single parsed FortiGate syslog line."""
    __tablename__ = "syslog_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    raw_message: Mapped[str] = mapped_column(Text)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    device_id: Mapped[str] = mapped_column(String(64), default="unknown", index=True)
    log_type: Mapped[str] = mapped_column(String(32), default="unknown")   # traffic | utm | event
    subtype: Mapped[str] = mapped_column(String(32), default="")          # forward, virus, ips, webfilter...
    src_ip: Mapped[str] = mapped_column(String(64), default="")
    dst_ip: Mapped[str] = mapped_column(String(64), default="")
    src_port: Mapped[int] = mapped_column(Integer, default=0)
    dst_port: Mapped[int] = mapped_column(Integer, default=0)
    action: Mapped[str] = mapped_column(String(32), default="")           # allow | deny | block
    policy_id: Mapped[str] = mapped_column(String(32), default="")
    application: Mapped[str] = mapped_column(String(128), default="")
    url: Mapped[str] = mapped_column(String(512), default="")
    bytes_sent: Mapped[int] = mapped_column(Integer, default=0)
    bytes_received: Mapped[int] = mapped_column(Integer, default=0)
    severity: Mapped[str] = mapped_column(String(16), default="info")     # info | low | medium | high | critical
    is_anomalous: Mapped[bool] = mapped_column(Boolean, default=False)
    anomaly_reason: Mapped[str] = mapped_column(String(256), default="")


class DeviceHealthSnapshot(Base):
    """Periodic CPU/memory/session-count snapshot pulled from FortiGate REST API."""
    __tablename__ = "device_health"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    device_id: Mapped[str] = mapped_column(String(64), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    cpu_usage: Mapped[float] = mapped_column(Float, default=0.0)
    memory_usage: Mapped[float] = mapped_column(Float, default=0.0)
    active_sessions: Mapped[int] = mapped_column(Integer, default=0)
    bandwidth_mbps: Mapped[float] = mapped_column(Float, default=0.0)
    uptime_seconds: Mapped[int] = mapped_column(Integer, default=0)


class FirewallPolicy(Base):
    """Snapshot of a firewall policy plus its usage stats (for 'unused policy' audits)."""
    __tablename__ = "firewall_policies"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    policy_id: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(128), default="")
    source: Mapped[str] = mapped_column(String(128), default="")
    destination: Mapped[str] = mapped_column(String(128), default="")
    action: Mapped[str] = mapped_column(String(32), default="")
    hit_count: Mapped[int] = mapped_column(Integer, default=0)
    last_used: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_synced: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AgentQueryLog(Base):
    """Audit trail of every natural-language question asked to the AI agent."""
    __tablename__ = "agent_queries"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    tools_used: Mapped[str] = mapped_column(String(256), default="")
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
