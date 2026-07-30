import os

from app.reports.pdf_report import generate_executive_report, rtl


def test_rtl_reshapes_arabic_text_without_error():
    result = rtl("تقرير تنفيذي")
    assert isinstance(result, str)
    assert len(result) > 0


def test_generate_executive_report_english(tmp_path):
    output_path = str(tmp_path / "report_en.pdf")
    result_path = generate_executive_report(
        output_path=output_path,
        language="en",
        device_health={"cpu": 22.5, "memory": 48.1, "active_sessions": 1200, "bandwidth_mbps": 85.4},
        threat_stats={"total_events": 5000, "anomalies": 12, "high_severity": 3},
        unused_policies=[{"policy_id": "7", "name": "OLD_RULE", "last_used": None}],
        forecast=[{"ds": "2026-08-01T00:00:00", "yhat": 90.2}],
    )
    assert os.path.exists(result_path)
    assert os.path.getsize(result_path) > 500


def test_generate_executive_report_arabic(tmp_path):
    output_path = str(tmp_path / "report_ar.pdf")
    result_path = generate_executive_report(
        output_path=output_path,
        language="ar",
        device_health={"cpu": 22.5, "memory": 48.1, "active_sessions": 1200, "bandwidth_mbps": 85.4},
        threat_stats={"total_events": 5000, "anomalies": 12, "high_severity": 3},
        unused_policies=[{"policy_id": "7", "name": "OLD_RULE", "last_used": None}],
        forecast=[{"ds": "2026-08-01T00:00:00", "yhat": 90.2}],
    )
    assert os.path.exists(result_path)
    assert os.path.getsize(result_path) > 500
