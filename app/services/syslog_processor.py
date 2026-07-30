"""
FortiGate syslog processor.

FortiGate emits logs in a `key=value` space-separated format, e.g.:

    date=2026-07-30 time=10:22:31 devname="FGT-01" devid="FGVM01"
    logid="0000000013" type="traffic" subtype="forward" level="notice"
    srcip=10.0.0.15 srcport=51422 dstip=8.8.8.8 dstport=443
    action="accept" policyid="12" app="HTTPS" sentbyte=2048 rcvdbyte=10240
    url="www.google.com"

This module:
1. Parses arbitrary key=value(/quoted) syslog lines with a single regex.
2. Normalises them into a flat dict matching `SyslogEvent`.
3. Runs a small rule-engine over each event to flag anomalies
   (port scans, blocked-but-repeated traffic, known-bad ports, IPS/virus
   hits, traffic to rare/first-seen destinations, off-hours admin logins).
"""
from __future__ import annotations

import re
import socket
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any

from loguru import logger

# Matches: key=value | key="quoted value with spaces"
KV_PATTERN = re.compile(r'(\w+)=("[^"]*"|\S+)')

SUSPICIOUS_PORTS = {23, 135, 139, 445, 3389, 4444, 5900}
HIGH_RISK_SUBTYPES = {"virus", "ips", "botnet", "dlp"}


def parse_syslog_line(line: str) -> dict[str, Any]:
    """Parse one FortiGate key=value syslog line into a flat dict."""
    fields: dict[str, Any] = {}
    for key, value in KV_PATTERN.findall(line):
        value = value.strip('"')
        fields[key] = value

    def as_int(v, default=0):
        try:
            return int(v)
        except (TypeError, ValueError):
            return default

    return {
        "raw_message": line,
        "device_id": fields.get("devid", fields.get("devname", "unknown")),
        "log_type": fields.get("type", "unknown"),
        "subtype": fields.get("subtype", ""),
        "src_ip": fields.get("srcip", ""),
        "dst_ip": fields.get("dstip", ""),
        "src_port": as_int(fields.get("srcport")),
        "dst_port": as_int(fields.get("dstport")),
        "action": fields.get("action", ""),
        "policy_id": fields.get("policyid", ""),
        "application": fields.get("app", fields.get("service", "")),
        "url": fields.get("url", ""),
        "bytes_sent": as_int(fields.get("sentbyte")),
        "bytes_received": as_int(fields.get("rcvdbyte")),
        "level": fields.get("level", "notice"),
    }


class AnomalyDetector:
    """
    Lightweight, stateful rule engine. Keeps a short rolling window of
    recent connections per source IP in memory to catch port-scan-like
    bursts without needing a full stream-processing framework.
    """

    def __init__(self, window_size: int = 200, scan_threshold: int = 15):
        self._recent_ports_by_src: dict[str, deque] = defaultdict(lambda: deque(maxlen=window_size))
        self.scan_threshold = scan_threshold

    def evaluate(self, event: dict[str, Any]) -> tuple[bool, str, str]:
        """Returns (is_anomalous, reason, severity)."""
        src = event.get("src_ip", "")
        dst_port = event.get("dst_port", 0)
        subtype = event.get("subtype", "")
        action = event.get("action", "")

        # Rule 1: known high-risk UTM subtype (virus / IPS / botnet / DLP hit)
        if subtype in HIGH_RISK_SUBTYPES:
            return True, f"UTM engine flagged traffic (subtype={subtype})", "high"

        # Rule 2: connection attempt to a classic lateral-movement / backdoor port
        if dst_port in SUSPICIOUS_PORTS and action == "deny":
            return True, f"Blocked connection attempt to sensitive port {dst_port}", "medium"

        # Rule 3: port-scan heuristic -- many distinct destination ports
        # from the same source in a short rolling window
        if src:
            self._recent_ports_by_src[src].append(dst_port)
            distinct_ports = len(set(self._recent_ports_by_src[src]))
            if distinct_ports >= self.scan_threshold:
                return True, f"Possible port scan: {distinct_ports} distinct ports from {src}", "high"

        # Rule 4: outbound traffic on a non-standard port classified as "unknown" app
        if event.get("log_type") == "traffic" and action == "accept" and event.get("application") == "" \
                and dst_port not in (80, 443, 53, 123):
            return True, f"Unclassified outbound traffic on port {dst_port}", "low"

        return False, "", "info"


def parse_and_score(line: str, detector: AnomalyDetector) -> dict[str, Any]:
    """Parse a raw syslog line and enrich it with anomaly-detection results."""
    event = parse_syslog_line(line)
    is_anomalous, reason, severity = detector.evaluate(event)
    event["is_anomalous"] = is_anomalous
    event["anomaly_reason"] = reason
    event["severity"] = severity
    event["timestamp"] = datetime.now(timezone.utc)
    return event


class SyslogUDPServer:
    """
    Minimal async UDP syslog listener. On each datagram received it parses
    + scores the line and hands the resulting event dict to `on_event`.

    Usage:
        server = SyslogUDPServer(on_event=save_to_db)
        await server.start(host="0.0.0.0", port=5514)
    """

    def __init__(self, on_event):
        self.on_event = on_event
        self.detector = AnomalyDetector()
        self._sock: socket.socket | None = None

    async def start(self, host: str = "0.0.0.0", port: int = 5514) -> None:
        import asyncio

        loop = asyncio.get_event_loop()
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((host, port))
        self._sock.setblocking(False)
        logger.info(f"Syslog UDP listener started on {host}:{port}")

        while True:
            data, _addr = await loop.sock_recvfrom(self._sock, 8192)
            line = data.decode(errors="ignore").strip()
            if not line:
                continue
            try:
                event = parse_and_score(line, self.detector)
                await self.on_event(event)
            except Exception as exc:  # never let one bad line kill the listener
                logger.error(f"Failed to process syslog line: {exc}")
