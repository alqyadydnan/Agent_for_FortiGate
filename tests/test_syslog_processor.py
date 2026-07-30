from app.services.syslog_processor import parse_syslog_line, AnomalyDetector, parse_and_score

SAMPLE_TRAFFIC_LINE = (
    'date=2026-07-30 time=10:22:31 devname="FGT-01" devid="FGVM01" '
    'logid="0000000013" type="traffic" subtype="forward" level="notice" '
    'srcip=10.0.0.15 srcport=51422 dstip=8.8.8.8 dstport=443 '
    'action="accept" policyid="12" app="HTTPS" sentbyte=2048 rcvdbyte=10240 '
    'url="www.google.com"'
)

SAMPLE_VIRUS_LINE = (
    'date=2026-07-30 time=11:00:00 devname="FGT-01" devid="FGVM01" '
    'type="utm" subtype="virus" level="warning" srcip=10.0.0.22 dstip=91.1.2.3 '
    'dstport=445 action="blocked" policyid="4"'
)


def test_parse_syslog_line_extracts_fields():
    event = parse_syslog_line(SAMPLE_TRAFFIC_LINE)
    assert event["device_id"] == "FGVM01"
    assert event["log_type"] == "traffic"
    assert event["subtype"] == "forward"
    assert event["src_ip"] == "10.0.0.15"
    assert event["dst_ip"] == "8.8.8.8"
    assert event["dst_port"] == 443
    assert event["action"] == "accept"
    assert event["application"] == "HTTPS"
    assert event["bytes_sent"] == 2048
    assert event["url"] == "www.google.com"


def test_parse_syslog_line_handles_missing_fields_gracefully():
    event = parse_syslog_line("date=2026-07-30 type=traffic")
    assert event["src_ip"] == ""
    assert event["dst_port"] == 0


def test_anomaly_detector_flags_utm_virus_hits():
    detector = AnomalyDetector()
    event = parse_syslog_line(SAMPLE_VIRUS_LINE)
    is_anomalous, reason, severity = detector.evaluate(event)
    assert is_anomalous is True
    assert severity == "high"
    assert "virus" in reason


def test_anomaly_detector_flags_blocked_sensitive_port():
    detector = AnomalyDetector()
    line = (
        'type="traffic" subtype="forward" srcip=10.0.0.5 dstip=1.2.3.4 '
        'dstport=3389 action="deny" policyid="1"'
    )
    event = parse_syslog_line(line)
    is_anomalous, reason, severity = detector.evaluate(event)
    assert is_anomalous is True
    assert severity == "medium"


def test_anomaly_detector_flags_port_scan_pattern():
    detector = AnomalyDetector(scan_threshold=5)
    for port in range(1, 8):
        line = f'type="traffic" srcip=10.0.0.99 dstip=1.2.3.4 dstport={port} action="deny"'
        event = parse_syslog_line(line)
        is_anomalous, reason, severity = detector.evaluate(event)
    assert is_anomalous is True
    assert "port scan" in reason.lower()


def test_normal_traffic_is_not_anomalous():
    detector = AnomalyDetector()
    event = parse_syslog_line(SAMPLE_TRAFFIC_LINE)
    is_anomalous, reason, severity = detector.evaluate(event)
    assert is_anomalous is False
    assert severity == "info"


def test_parse_and_score_enriches_event_with_timestamp_and_severity():
    detector = AnomalyDetector()
    event = parse_and_score(SAMPLE_VIRUS_LINE, detector)
    assert "timestamp" in event
    assert event["is_anomalous"] is True
    assert event["severity"] == "high"
