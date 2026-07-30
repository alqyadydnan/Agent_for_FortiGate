# 🛡️ FortiGuardian
### AI Operations Agent for FortiGate Next-Generation Firewalls

> An AI-powered operations agent for FortiGate devices — answers network administrators' questions in natural language, monitors device health, detects anomalous patterns, generates executive reports, and forecasts bandwidth consumption.

[![Tests](https://img.shields.io/badge/tests-35%20passing-brightgreen)]()
[![Coverage](https://img.shields.io/badge/coverage-75%25-brightgreen)]()
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)]()
[![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)]()

---

## 🏗️ Agent for FortiGate

```mermaid
flowchart LR
    subgraph FGT["FortiGate NGFW"]
        direction TB
        F1["REST API v2\n(system status, sessions, policies)"]
        F2["Syslog Export\n(traffic / UTM / event logs)"]
    end

    subgraph CORE["FortiGuardian Core (Docker)"]
        direction TB
        SYS["Syslog UDP Listener\n+ Regex Parser\n+ Anomaly Rule Engine"]
        DB[("SQLite\nevents / health / policies")]
        REDIS[("Redis\nquery cache")]
        TOOLS["Tool Layer\n(get_health, get_sessions,\ndetect_intrusions, forecast...)"]
        MCP["MCP Server\n(stdio, exposes Tool Layer)"]
        AGENT["Agent Core\nTool-calling loop\n(Claude API / local Ollama)"]
        PRED["Predictive Engine\nProphet / linear fallback"]
        REPORT["PDF Report Generator\nEN / AR (reportlab)"]
        API["FastAPI REST API"]
    end

    subgraph CLIENTS["Clients"]
        DASH["Streamlit Dashboard\n(charts, chat, reports)"]
        MCPCLIENT["External MCP Client\n(e.g. Claude Desktop)"]
        USER(["Network Operator"])
    end

    F1 -- "polled" --> TOOLS
    F2 -- "UDP:5514" --> SYS
    SYS --> DB
    TOOLS --> DB
    TOOLS --> REDIS
    TOOLS --> PRED
    TOOLS -.exposed via.-> MCP
    MCP <--> MCPCLIENT
    AGENT --> TOOLS
    AGENT --> API
    API --> TOOLS
    API --> REPORT
    REPORT --> DASH
    API <--> DASH
    USER -- "natural language question" --> DASH
    DASH -- "answer + charts" --> USER
```


## 📌 Table of Contents
1. [Concept & Academic Vision](#-concept--academic-vision)
2. [Screenshots](#-screenshots)
3. [Architecture Diagram](#-architecture-diagram)
4. [Use Cases](#-use-cases)
5. [Tech Stack](#-tech-stack)
6. [Step-by-Step Setup](#-step-by-step-setup)
7. [Connecting to a Real FortiGate Device](#-connecting-to-a-real-fortigate-device)
8. [Project Structure](#-project-structure)
9. [Testing](#-testing)
10. [Roadmap](#-roadmap)

---

## 🎓 Concept & Academic Vision

Modern enterprises manage complex networks that generate thousands of logs daily from security appliances like FortiGate. However, the vast majority of these logs are never read or analyzed until a security incident occurs. The gap between **available data** and **actionable insight** is exactly what this project aims to bridge — by leveraging Large Language Models (LLMs) as a natural language interaction layer over network infrastructure.

**Why This Matters Academically and Practically:**

- **From Manual Queries to Natural Dialogue**: Instead of administrators manually searching through CLI or GUI for answers (e.g., "who tried to connect to port 3389?"), they ask the question directly and receive answers based on real data via **Tool Calling** — not on model hallucination.
- **Standardized Protocol (MCP)**: Rather than building custom integrations for each AI client, the project exposes its capabilities as a standard **MCP server**, allowing any compatible client (Claude Desktop, or another agent) to use the same tools without redevelopment.
- **Proactive Instead of Reactive**: Integrating time-series forecasting models (Prophet/linear regression) transforms historical data into capacity planning decisions **before** congestion occurs.
- **Fully Local Deployment**: By supporting Ollama as a local AI provider, the agent can run entirely on-premises without sending any sensitive data (IP addresses, traffic logs) to external cloud services — a critical consideration for enterprise and government network environments.

This project is submitted as part of a Master's program application in the field of Networks/Cybersecurity, aiming to demonstrate the ability to combine: **Software Engineering** (FastAPI/Docker/CI), **Networking** (FortiOS REST API/Syslog), and **Applied Data Science** (anomaly detection, time-series forecasting).

---

## 🖼️ Screenshots

> **Note**: Since no physical FortiGate device was available during the initial setup of this repository, the screenshots below are **mockups** that accurately reflect the actual interface design. When running the project against a real device or even in **Demo Mode** (enabled by default with realistic synthetic data), you will get the same interfaces with real live data. It is recommended to replace these files with actual screenshots after the first run.

### Dashboard — Overview
![Dashboard Overview](docs/images/dashboard_overview.svg)

### Agent Chat Interface
![Agent Chat](docs/images/agent_chat.svg)

### Executive Report (Bilingual PDF)
![Executive Report](docs/images/executive_report.svg)

---

## 🏗️ Architecture Diagram

The following diagram illustrates the data flow: from **FortiGate** (via REST API for direct queries, and via **Syslog** for real-time events) → to the **Tool Layer** stored in SQLite/Redis → to the **AI Agent** which invokes these tools via **MCP** protocol or directly through the API → and finally to the user via the Streamlit dashboard or any external MCP client.

```mermaid
flowchart LR
    subgraph FGT["FortiGate NGFW"]
        direction TB
        F1["REST API v2\n(system status, sessions, policies)"]
        F2["Syslog Export\n(traffic / UTM / event logs)"]
    end

    subgraph CORE["FortiGuardian Core (Docker)"]
        direction TB
        SYS["Syslog UDP Listener\n+ Regex Parser\n+ Anomaly Rule Engine"]
        DB[("SQLite\nevents / health / policies")]
        REDIS[("Redis\nquery cache")]
        TOOLS["Tool Layer\n(get_health, get_sessions,\ndetect_intrusions, forecast...)"]
        MCP["MCP Server\n(stdio, exposes Tool Layer)"]
        AGENT["Agent Core\nTool-calling loop\n(Claude API / local Ollama)"]
        PRED["Predictive Engine\nProphet / linear fallback"]
        REPORT["PDF Report Generator\nEN / AR (reportlab)"]
        API["FastAPI REST API"]
    end

    subgraph CLIENTS["Clients"]
        DASH["Streamlit Dashboard\n(charts, chat, reports)"]
        MCPCLIENT["External MCP Client\n(e.g. Claude Desktop)"]
        USER(["Network Operator"])
    end

    F1 -- "polled" --> TOOLS
    F2 -- "UDP:5514" --> SYS
    SYS --> DB
    TOOLS --> DB
    TOOLS --> REDIS
    TOOLS --> PRED
    TOOLS -.exposed via.-> MCP
    MCP <--> MCPCLIENT
    AGENT --> TOOLS
    AGENT --> API
    API --> TOOLS
    API --> REPORT
    REPORT --> DASH
    API <--> DASH
    USER -- "natural language question" --> DASH
    DASH -- "answer + charts" --> USER
```

**Sample Query Flow ("What happened today?"):**

1. User types the question in the dashboard (Streamlit) → sent to `POST /api/v1/agent/ask`.
2. `agent_core.py` passes the question + available tools list (JSON Schema) to the LLM (Claude API or local Ollama).
3. The model decides to call tools such as `get_today_summary` and/or `detect_intrusions`.
4. The Tool Layer (`tools.py`) queries SQLite (for parsed logs) and/or the FortiGate REST API (for real-time data).
5. Tool results are returned to the model, which formulates a final natural language response (Arabic/English depending on the question's language).
6. The response + tools used + response time are logged in the `agent_queries` table for auditability.

---

## 💡 Use Cases

| Scenario | Example Question | Tool Called |
|---|---|---|
| **Daily Summary** | "What happened today?" | `get_today_summary` |
| **Intrusion / Suspicious Activity Detection** | "Are there any suspicious connections or port scan attempts?" | `detect_intrusions` |
| **Web Browsing Activity Monitoring** | "Which websites were visited today?" | `get_visited_websites` |
| **Device / Session Activity** | "What devices are currently active?" | `get_active_sessions` |
| **Performance Optimization / Policy Cleanup** | "Which policies haven't been used in 30 days?" | `get_unused_policies` |
| **Capacity Planning** | "What's the bandwidth consumption forecast for next week?" | `forecast_bandwidth` |
| **Compliance & Auditing** | Review a monthly executive report documenting device health and unused policies | `POST /reports/executive` |
| **Real-time Device Health** | "What's the current CPU utilization?" | `get_device_health` |

---

## 🧱 Tech Stack

| Layer | Technology |
|---|---|
| API | FastAPI (async) |
| Dashboard | Streamlit + Plotly |
| AI Agent | Custom tool-calling loop over Claude API or local Ollama, with standard **MCP** server |
| Storage | SQLite (persistent data) + Redis (caching) via SQLAlchemy Async |
| Predictive Analytics | Prophet with automatic fallback to linear regression if library is unavailable |
| Log Processing | Custom Regex parser + rule engine for anomaly detection (port scans, UTM hits, sensitive ports) |
| Reports | ReportLab + arabic-reshaper + python-bidi (full Arabic/English support) |
| Containerization | Docker + docker-compose (API, Dashboard, Redis, MCP server) |
| Testing | Pytest + pytest-asyncio + pytest-cov (≥70% coverage) |

---

## 🚀 Step-by-Step Setup

### Option 1: Docker Compose (Recommended)

```bash
# 1) Clone the repository
git clone https://github.com/<your-username>/fortiguardian.git
cd fortiguardian

# 2) Set up environment file
cp .env.example .env
# Edit .env: FORTIGATE_HOST, FORTIGATE_API_TOKEN, AI_PROVIDER ... etc.
# Note: If you leave FORTIGATE_API_TOKEN=CHANGE_ME, the project will
# automatically run in "Demo Mode" with realistic synthetic data —
# perfect for demonstration without a real device.

# 3) Start all services
docker compose up --build

# 4) Access the services:
#    - API (Swagger docs):  http://localhost:8000/docs
#    - Dashboard:           http://localhost:8501
```

### Option 2: Local Setup Without Docker

```bash
python -m venv venv
source venv/bin/activate        # On Windows: venv\Scripts\activate

pip install -r requirements.txt
cp .env.example .env

# Run the API
uvicorn app.main:app --reload --port 8000

# In another terminal: Run the dashboard
streamlit run dashboard/app.py

# (Optional) Run MCP server independently for external MCP clients like Claude Desktop
python -m app.agent.mcp_server
```

### Option 3: Quick API Test

```bash
# Health check
curl http://localhost:8000/api/v1/health

# Ask the agent
curl -X POST http://localhost:8000/api/v1/agent/ask \
     -H "Content-Type: application/json" \
     -d '{"question": "What happened today?"}'

# Generate executive PDF report (Arabic)
curl -X POST http://localhost:8000/api/v1/reports/executive \
     -H "Content-Type: application/json" \
     -d '{"language": "ar"}'
```

### From Zero to Report (Complete Path Summary)

1. `docker compose up --build` (or local setup as above).
2. Open `http://localhost:8501` → You'll see realistic demo data immediately (Demo Mode).
3. In the **"💬 Ask the Agent"** tab, ask: *"What happened today?"*
4. In the **"🚨 Threats"** tab, review detected anomalous events.
5. In the **"📄 Executive Report"** tab, click **Generate report** and download the PDF.

---

## 🔌 Connecting to a Real FortiGate Device

1. **Create a REST API token** from the FortiGate interface:
   `System > Administrators > Create New > REST API Admin` → Set appropriate permissions (Read-Only is sufficient for most tools) → Copy the generated token.
2. Set values in `.env`:
   ```
   FORTIGATE_HOST=<FortiGate IP address>
   FORTIGATE_API_TOKEN=<the token you created>
   FORTIGATE_VERIFY_SSL=true   # if using a properly signed certificate
   ```
3. **Configure Syslog forwarding** from FortiGate to FortiGuardian for real-time log processing and anomaly detection:
   `Log & Report > Log Settings > Syslog Server`:
   ```
   IP Address : <IP of the server running FortiGuardian>
   Port       : 5514 (UDP)
   Format     : Default (FortiGate CSV/KV)
   ```
4. Restart the service (`docker compose restart api`) — it will automatically switch from Demo Mode to real connection once a valid token is detected.

---

## 📁 Project Structure

```
fortiguardian/
├── app/
│   ├── main.py                  # FastAPI entry point + Syslog listener startup
│   ├── core/config.py           # Central configuration (pydantic-settings)
│   ├── db/                      # SQLAlchemy models + database setup
│   ├── services/
│   │   ├── fortigate_client.py  # FortiGate REST API client (+ Demo Mode)
│   │   ├── syslog_processor.py  # UDP listener + Regex parser + Anomaly detection engine
│   │   └── predictive.py        # Bandwidth forecasting (Prophet/fallback)
│   ├── agent/
│   │   ├── tools.py             # Shared tool layer (single source of truth)
│   │   ├── mcp_server.py        # MCP server exposing tools to compatible clients
│   │   └── agent_core.py        # Tool-calling loop (Claude API / Ollama)
│   ├── reports/pdf_report.py    # Arabic/English PDF report generation
│   └── api/routes.py            # REST API endpoints
├── dashboard/app.py             # Streamlit dashboard
├── tests/                       # Pytest tests (35 tests, ≥70% coverage)
├── docs/
│   ├── diagrams/architecture.mmd
│   └── images/*.svg
├── Dockerfile, Dockerfile.dashboard, docker-compose.yml
├── requirements.txt
├── .env.example
└── README.md
```

---

## ✅ Testing

```bash
pytest --cov=app --cov-report=term-missing
```

35 tests covering: Syslog parsing and anomaly detection engine, predictive analysis (primary path and fallback), FortiGate client in demo mode, PDF report generation (Arabic/English), and REST API endpoints — with total coverage **≥ 70%** as required by project specifications.

---

## 🗺️ Roadmap

- [ ] Multi-tenant support for managing multiple FortiGate devices from a single dashboard.
- [ ] FortiAnalyzer integration for deeper historical analytics beyond real-time Syslog.
- [ ] Proactive alerts via Slack/Telegram when thresholds are exceeded.
- [ ] SSO authentication for the dashboard interface.

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).

