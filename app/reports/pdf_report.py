"""
Executive PDF report generator.

Produces a bilingual-capable (Arabic / English) summary report covering:
  - device health (CPU / memory / uptime)
  - session & threat statistics
  - unused firewall policies
  - bandwidth forecast summary

Arabic text must be reshaped (arabic_reshaper) and reordered for correct
visual direction (python-bidi) before being drawn with reportlab, since
reportlab has no built-in RTL/shaping support.
"""
from __future__ import annotations

import os
from datetime import datetime
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak,
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    ARABIC_SUPPORT = True
except ImportError:  # pragma: no cover
    ARABIC_SUPPORT = False


FONT_NAME = "Helvetica"  # fallback if no Arabic-capable TTF is bundled
_ARABIC_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
]


def _register_arabic_font() -> str:
    """Register a Unicode-capable TTF font if one is available on the system."""
    for path in _ARABIC_FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                pdfmetrics.registerFont(TTFont("ArabicFont", path))
                return "ArabicFont"
            except Exception:
                continue
    return FONT_NAME


def rtl(text: str) -> str:
    """Reshape + reorder Arabic text for correct rendering in reportlab."""
    if not ARABIC_SUPPORT:
        return text
    reshaped = arabic_reshaper.reshape(text)
    return get_display(reshaped)


TRANSLATIONS = {
    "ar": {
        "title": "تقرير FortiGuardian التنفيذي",
        "generated_on": "تاريخ الإنشاء",
        "device_health": "صحة الأجهزة",
        "cpu": "استخدام المعالج",
        "memory": "استخدام الذاكرة",
        "sessions": "الجلسات النشطة",
        "bandwidth": "استهلاك النطاق الترددي",
        "threat_summary": "ملخص التهديدات",
        "total_events": "إجمالي الأحداث",
        "anomalies": "الأحداث الشاذة",
        "high_severity": "أحداث عالية الخطورة",
        "unused_policies": "سياسات جدار الحماية غير المستخدمة",
        "policy_id": "رقم السياسة",
        "policy_name": "الاسم",
        "last_used": "آخر استخدام",
        "forecast": "توقع النطاق الترددي (7 أيام القادمة)",
        "day": "اليوم",
        "predicted_mbps": "التوقع (ميجابت/ثانية)",
        "never": "لم يُستخدم أبداً",
    },
    "en": {
        "title": "FortiGuardian Executive Report",
        "generated_on": "Generated on",
        "device_health": "Device Health",
        "cpu": "CPU Usage",
        "memory": "Memory Usage",
        "sessions": "Active Sessions",
        "bandwidth": "Bandwidth Usage",
        "threat_summary": "Threat Summary",
        "total_events": "Total Events",
        "anomalies": "Anomalous Events",
        "high_severity": "High Severity Events",
        "unused_policies": "Unused Firewall Policies",
        "policy_id": "Policy ID",
        "policy_name": "Name",
        "last_used": "Last Used",
        "forecast": "Bandwidth Forecast (Next 7 Days)",
        "day": "Day",
        "predicted_mbps": "Predicted (Mbps)",
        "never": "Never used",
    },
}


def generate_executive_report(
    output_path: str,
    language: str,
    device_health: dict[str, Any],
    threat_stats: dict[str, Any],
    unused_policies: list[dict[str, Any]],
    forecast: list[dict[str, Any]],
) -> str:
    """Render the executive PDF report and return the output path."""
    language = language if language in TRANSLATIONS else "en"
    t = TRANSLATIONS[language]
    is_arabic = language == "ar"
    font = _register_arabic_font() if is_arabic else FONT_NAME

    def L(text: str) -> str:
        return rtl(text) if is_arabic else text

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    doc = SimpleDocTemplate(output_path, pagesize=A4,
                             leftMargin=18 * mm, rightMargin=18 * mm,
                             topMargin=16 * mm, bottomMargin=16 * mm)

    styles = getSampleStyleSheet()
    alignment = 2 if is_arabic else 0  # 2 = right-aligned
    title_style = ParagraphStyle("Title2", parent=styles["Title"], fontName=font, alignment=alignment)
    h2_style = ParagraphStyle("H2", parent=styles["Heading2"], fontName=font, alignment=alignment,
                               spaceBefore=14, textColor=colors.HexColor("#B3121D"))
    normal_style = ParagraphStyle("Normal2", parent=styles["Normal"], fontName=font, alignment=alignment)

    story = [
        Paragraph(L(t["title"]), title_style),
        Paragraph(f"{L(t['generated_on'])}: {datetime.now().strftime('%Y-%m-%d %H:%M')}", normal_style),
        Spacer(1, 10 * mm),
    ]

    # --- Device health table ---
    story.append(Paragraph(L(t["device_health"]), h2_style))
    health_rows = [
        [L(t["cpu"]), f"{device_health.get('cpu', 0)}%"],
        [L(t["memory"]), f"{device_health.get('memory', 0)}%"],
        [L(t["sessions"]), str(device_health.get("active_sessions", 0))],
        [L(t["bandwidth"]), f"{device_health.get('bandwidth_mbps', 0)} Mbps"],
    ]
    if is_arabic:
        health_rows = [[b, a] for a, b in health_rows]
    story.append(_styled_table(health_rows, font))
    story.append(Spacer(1, 8 * mm))

    # --- Threat summary table ---
    story.append(Paragraph(L(t["threat_summary"]), h2_style))
    threat_rows = [
        [L(t["total_events"]), str(threat_stats.get("total_events", 0))],
        [L(t["anomalies"]), str(threat_stats.get("anomalies", 0))],
        [L(t["high_severity"]), str(threat_stats.get("high_severity", 0))],
    ]
    if is_arabic:
        threat_rows = [[b, a] for a, b in threat_rows]
    story.append(_styled_table(threat_rows, font))
    story.append(Spacer(1, 8 * mm))

    # --- Unused policies table ---
    story.append(Paragraph(L(t["unused_policies"]), h2_style))
    header = [L(t["policy_id"]), L(t["policy_name"]), L(t["last_used"])]
    if is_arabic:
        header = header[::-1]
    policy_rows = [header]
    for p in unused_policies[:20]:
        last_used = p.get("last_used") or L(t["never"])
        row = [str(p.get("policy_id", "")), L(str(p.get("name", ""))), str(last_used)]
        if is_arabic:
            row = row[::-1]
        policy_rows.append(row)
    story.append(_styled_table(policy_rows, font, header=True))
    story.append(Spacer(1, 8 * mm))

    # --- Forecast table ---
    story.append(Paragraph(L(t["forecast"]), h2_style))
    fheader = [L(t["day"]), L(t["predicted_mbps"])]
    if is_arabic:
        fheader = fheader[::-1]
    forecast_rows = [fheader]
    for point in forecast:
        day = point.get("ds", "")[:10]
        row = [day, f"{point.get('yhat', 0)}"]
        if is_arabic:
            row = row[::-1]
        forecast_rows.append(row)
    story.append(_styled_table(forecast_rows, font, header=True))

    doc.build(story)
    return output_path


def _styled_table(rows: list[list[str]], font: str, header: bool = False) -> Table:
    table = Table(rows, hAlign="CENTER")
    style = [
        ("FONTNAME", (0, 0), (-1, -1), font),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CCCCCC")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    if header:
        style += [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#B3121D")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), font),
        ]
    else:
        style += [("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F2F2F2"))]
    table.setStyle(TableStyle(style))
    return table
