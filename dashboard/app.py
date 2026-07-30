"""
FortiGuardian Streamlit dashboard.

Talks to the FastAPI backend over HTTP (`API_BASE_URL`). Run with:
    streamlit run dashboard/app.py
"""
from __future__ import annotations

import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000/api/v1")

st.set_page_config(page_title="FortiGuardian", page_icon="🛡️", layout="wide")

# ---------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------
st.sidebar.title("🛡️ FortiGuardian")
st.sidebar.caption("AI Operations Agent for FortiGate NGFW")
language = st.sidebar.radio("Report language / لغة التقرير", ["ar", "en"], horizontal=True)
page = st.sidebar.radio(
    "View",
    ["📊 Overview", "💬 Ask the Agent", "🚨 Threats", "📄 Executive Report"],
)


def api_get(path: str, **params):
    try:
        r = requests.get(f"{API_BASE_URL}{path}", params=params, timeout=15)
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        st.error(f"API error calling {path}: {exc}")
        return None


def api_post(path: str, json_body: dict):
    try:
        r = requests.post(f"{API_BASE_URL}{path}", json=json_body, timeout=30)
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        st.error(f"API error calling {path}: {exc}")
        return None


# ---------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------
if page == "📊 Overview":
    st.title("Device Health & Traffic Overview")

    health = api_get("/device/health") or {}
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("CPU", f"{health.get('cpu', 0)}%")
    col2.metric("Memory", f"{health.get('memory', 0)}%")
    col3.metric("Active Sessions", health.get("active_sessions", 0))
    col4.metric("Bandwidth", f"{health.get('bandwidth_mbps', 0)} Mbps")

    st.divider()

    left, right = st.columns(2)

    with left:
        st.subheader("Bandwidth Forecast (Next 7 Days)")
        forecast_data = api_get("/forecast/bandwidth", days=7)
        if forecast_data:
            df = pd.DataFrame(forecast_data["forecast"])
            df["ds"] = pd.to_datetime(df["ds"])
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=df["ds"], y=df["yhat"], name="Predicted", line=dict(color="#B3121D")))
            fig.add_trace(go.Scatter(x=df["ds"], y=df["yhat_upper"], name="Upper bound",
                                      line=dict(width=0), showlegend=False))
            fig.add_trace(go.Scatter(x=df["ds"], y=df["yhat_lower"], name="Lower bound",
                                      fill="tonexty", line=dict(width=0), fillcolor="rgba(179,18,29,0.15)"))
            fig.update_layout(margin=dict(l=10, r=10, t=10, b=10), height=350)
            st.plotly_chart(fig, use_container_width=True)
            st.caption(f"Engine: {forecast_data['engine']}")

    with right:
        st.subheader("Top Visited Websites (24h)")
        sites = api_get("/websites", hours=24)
        if sites:
            df = pd.DataFrame(sites)
            fig = px.bar(df.head(10), x="hits", y="url", orientation="h", color="hits",
                         color_continuous_scale="Reds")
            fig.update_layout(margin=dict(l=10, r=10, t=10, b=10), height=350, yaxis_title="")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No browsing data yet -- point FortiGate syslog at this host to populate it.")

    st.subheader("Firewall Policies -- Unused > 30 Days")
    unused = api_get("/policies/unused", idle_days=30)
    if unused:
        st.dataframe(pd.DataFrame(unused), use_container_width=True)

# ---------------------------------------------------------------------
# Ask the agent
# ---------------------------------------------------------------------
elif page == "💬 Ask the Agent":
    st.title("Ask FortiGuardian")
    st.caption("مثال: ماذا حدث اليوم؟ / What happened today? / Any suspicious connections?")

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    for msg in st.session_state.chat_history:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])

    question = st.chat_input("اسأل عن حالة الشبكة... / Ask about your network...")
    if question:
        st.session_state.chat_history.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.write(question)
        with st.chat_message("assistant"):
            with st.spinner("Analyzing FortiGate data..."):
                result = api_post("/agent/ask", {"question": question})
            if result:
                st.write(result["answer"])
                st.caption(f"Tools used: {', '.join(result['tools_used']) or 'none'} · {result['latency_ms']} ms")
                st.session_state.chat_history.append({"role": "assistant", "content": result["answer"]})

# ---------------------------------------------------------------------
# Threats
# ---------------------------------------------------------------------
elif page == "🚨 Threats":
    st.title("Anomalies & Suspicious Activity")
    hours = st.slider("Time window (hours)", 1, 168, 24)
    events = api_get("/threats", hours=hours)
    if events:
        df = pd.DataFrame(events)
        sev_counts = df["severity"].value_counts()
        fig = px.pie(values=sev_counts.values, names=sev_counts.index,
                     color=sev_counts.index,
                     color_discrete_map={"critical": "#7A0C13", "high": "#B3121D",
                                         "medium": "#E08A00", "low": "#4C8BF5"})
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(df, use_container_width=True)
    else:
        st.success("No anomalies detected in this window. ✅")

# ---------------------------------------------------------------------
# Executive report
# ---------------------------------------------------------------------
elif page == "📄 Executive Report":
    st.title("Generate Executive PDF Report")
    st.write("Summarizes device health, threats, unused policies and a 7-day bandwidth forecast.")
    if st.button("Generate report", type="primary"):
        with st.spinner("Building PDF..."):
            result = api_post("/reports/executive", {"language": language})
        if result:
            st.success(f"Report generated: {result['filename']}")
            path = result["report_path"]
            if os.path.exists(path):
                with open(path, "rb") as f:
                    st.download_button("⬇️ Download PDF", f, file_name=result["filename"], mime="application/pdf")
