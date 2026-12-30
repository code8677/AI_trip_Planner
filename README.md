# TripMate AI — Multi-Agent Autonomous Travel Planning System

TripMate AI is a beginner-friendly, portfolio-ready multi-agent travel planning application built with **Google Agent Development Kit (ADK)**, **Agent-to-Agent (A2A) Protocol**, **Model Context Protocol (MCP Python SDK v2)**, **Gemini API**, **SQLite**, and **Streamlit**.

> **Honesty & Data Policy:** When live travel API credentials (`AMADEUS_CLIENT_ID` / `AMADEUS_CLIENT_SECRET`) are not set or external APIs are unreachable, TripMate AI falls back to clearly labeled `DEMO` datasets so you can run and demo the entire system immediately. Real-time prices, availability, and ratings are **never** fabricated. No real bookings or financial transactions are ever performed.

---

## Key Features

- **Multi-Agent Architecture (Google ADK):** 1 Host Orchestrator Agent + 4 Specialist Agents (`flight_agent`, `hotel_agent`, `activity_agent`, `budget_agent`).
- **A2A Protocol (`google.adk` + `a2a-sdk`):** Exposes Flight, Hotel, and Activity agents as independent HTTP services with auto-generated `/.well-known/agent-card.json` Agent Cards via `to_a2a()`, consumed via `RemoteA2aAgent`.
- **Shared MCP Server (`mcp.server.mcpserver.MCPServer`):** One unified stdio MCP server exposing 8 typed tools (`search_flights`, `compare_flights`, `search_hotels`, `compare_hotels`, `search_attractions`, `search_nearby_places`, `calculate_budget`, `optimize_budget`) connected to ADK agents via `McpToolset` + `StdioConnectionParams`.
- **Deterministic Budget Optimization:** Financial math runs purely in Python (never delegated to the LLM). Optimization loops are capped at **2 attempts** and never silently drop flights or hotels.
- **Short-Term & Long-Term Memory (SQLite):** Tracks active session state (`ShortTermTripState`) and persists `users`, `user_preferences`, `trips`, and `trip_preferences` across sessions.
- **Human-in-the-Loop Approval:** Users can **Approve & Save**, **Modify Budget**, **Change Flight**, **Change Hotel**, or **Regenerate** before any itinerary is marked `APPROVED`.
- **Works Out of the Box:** Runs immediately in `DEMO_MODE=true` using the real shared MCP stdio server even before you add `GEMINI_API_KEY` or Amadeus credentials. Adding `GEMINI_API_KEY` and launching `python -m a2a_layer.server` upgrades execution seamlessly to live **ADK + Gemini + A2A + MCP**.

---

## Architecture Diagram

```mermaid
flowchart TD
    UI["Streamlit UI (app.py)"] --> HOST["Host Agent (Travel Orchestrator)"]
    HOST <--> MEM["SQLite Memory (Users, Preferences, Trips)"]
    HOST -->|"A2A (parallel)"| FL["Flight Agent (Port 8001)"]
    HOST -->|"A2A (parallel)"| HT["Hotel Agent (Port 8002)"]
    HOST -->|"A2A (parallel)"| AC["Activity Agent (Port 8003)"]
    HOST -->|"In-process sub-agent"| BG["Budget Agent (Deterministic Python)"]

    FL -->|"MCP stdio"| MCP["Shared TripMate MCP Server"]
    HT -->|"MCP stdio"| MCP
    AC -->|"MCP stdio"| MCP
    BG -->|"MCP stdio"| MCP

    MCP --> AMD["Amadeus Test API (Flights & Hotels)"]
    MCP --> OSM["OpenStreetMap (Nominatim & Overpass)"]
    MCP --> DEMO["Labeled DEMO JSON Datasets"]
```

---

## Agent Responsibilities

| Agent | Deployment | MCP Tools Used | Responsibility |
| --- | --- | --- | --- |
| **Host Agent** | Orchestrator (`app.py`) | Orchestrates all | Validates inputs, loads preferences, calls specialists in parallel, builds balanced day-wise itinerary, handles Human-in-the-Loop edits |
| **Flight Agent** | Remote A2A (`:8001`) | `search_flights`, `compare_flights` | Calls Amadeus Flight Offers Search (or DEMO fallback), ranks top 3 offers by preference, stops, and price |
| **Hotel Agent** | Remote A2A (`:8002`) | `search_hotels`, `compare_hotels` | Calls Amadeus Hotel List/Offers (or DEMO fallback), filters by budget cap and tier, preserves `None` if API omits rating |
| **Activity Agent** | Remote A2A (`:8003`) | `search_attractions`, `search_nearby_places` | Queries OpenStreetMap Nominatim + Overpass (or DEMO fallback), caps daily activities, labels all costs as estimates |
| **Budget Agent** | In-process sub-agent | `calculate_budget`, `optimize_budget` | Deterministic cost breakdown (flights, hotel, activities, food, transport) + bounded 2-pass optimization |

---

## Project Structure

```text
tripmate-ai/
├── app.py                        # 4-page Streamlit frontend + Human-in-the-Loop
├── agents/
│   ├── mcp_helper.py             # Shared ADK McpToolset factory (stdio)
│   ├── host_agent/agent.py       # Orchestrator + parallel execution + itinerary builder
│   ├── flight_agent/agent.py     # Flight ADK LlmAgent
│   ├── hotel_agent/agent.py      # Hotel ADK LlmAgent
│   ├── activity_agent/agent.py   # Activity ADK LlmAgent
│   └── budget_agent/agent.py     # Budget ADK LlmAgent
├── mcp_server/
│   ├── server.py                 # Single shared MCPServer (stdio)
│   ├── flight_tools.py
│   ├── hotel_tools.py
│   ├── activity_tools.py
│   └── budget_tools.py
├── a2a_layer/                    # Named a2a_layer to avoid shadowing official `a2a` package
│   ├── server.py                 # Exposes remote agents via ADK `to_a2a()`
│   └── client.py                 # Agent Card discovery + `RemoteA2aAgent` calls
├── services/
│   ├── amadeus_service.py        # Amadeus OAuth2 + Flights/Hotels + DEMO fallback
│   └── location_service.py       # OSM Nominatim + Overpass + DEMO fallback
├── memory/
│   ├── database.py               # SQLite schema & connection helper
│   ├── short_term_memory.py      # Active session trip state
│   └── long_term_memory.py       # Users, preferences, and trip history CRUD
├── schemas/travel_models.py      # Shared Pydantic v2 models
├── utils/
│   ├── config.py                 # Env configuration
│   ├── validators.py             # Date, budget, city, IATA validation
│   └── logger.py                 # Secret-redacting logger (stderr-safe for MCP stdio)
├── evaluation/
│   ├── metrics.py                # Execution & quality metrics helpers
│   └── test_scenarios.py         # 7 end-to-end evaluation scenarios
├── tests/                        # pytest unit tests
│   ├── test_budget.py
│   ├── test_validators.py
│   └── test_memory.py
├── data/                         # Clearly labeled DEMO JSON fallback datasets
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Setup & Installation

### 1. Create / Activate Virtual Environment

```powershell
cd "C:\Users\Dhruvika Verma\.gemini\antigravity\scratch\tripmate-ai"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

Edit `.env` to add your keys (all optional for initial DEMO testing):

```env
# Provide EITHER GEMINI_API_KEY (default) OR GROQ_API_KEY (via ADK LiteLLM)
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-2.5-flash

GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=qwen/qwen3.8-27b

AMADEUS_CLIENT_ID=your_amadeus_client_id
AMADEUS_CLIENT_SECRET=your_amadeus_client_secret
AMADEUS_BASE_URL=https://test.api.amadeus.com

DEMO_MODE=true
```

---

## How to Run

### Mode A: Quick Start (Local MCP Stdio + DEMO Mode — zero API keys needed)

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the URL printed by Streamlit (typically `http://localhost:8501`).

### Mode B: Full Live Multi-Agent Mode (ADK + Gemini/Groq + A2A + MCP)

**Terminal 1 — Start the 3 Remote A2A Agents (Flight `:8001`, Hotel `:8002`, Activity `:8003`):**

```powershell
.\.venv\Scripts\python.exe -m a2a_layer.server
```

Verify Agent Cards:
- `http://127.0.0.1:8001/.well-known/agent-card.json`
- `http://127.0.0.1:8002/.well-known/agent-card.json`
- `http://127.0.0.1:8003/.well-known/agent-card.json`

**Terminal 2 — Start Streamlit:**

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

When `GEMINI_API_KEY` is set and the 3 A2A Agent Cards respond `200 OK`, the Host Agent automatically switches to `adk_a2a_mcp` mode!

### Run Tests & Evaluation

```powershell
# Unit tests (budget, validators, SQLite memory)
pytest -v

# All 7 end-to-end evaluation scenarios
python -m evaluation.test_scenarios

# Verify MCP stdio server directly
python -m mcp_server.server
```

---

## Memory Design

- **Short-Term Memory (`memory/short_term_memory.py`):** Tracks the active session's destination, dates, budget, selected flight/hotel/activities, itinerary status (`IDLE → PLANNING → DRAFT → APPROVED`), and recent interaction events.
- **Long-Term Memory (`memory/long_term_memory.py` + `database.py`):** SQLite database with 4 tables:
  - `users` — user profile identity
  - `user_preferences` — saved hotel type, travel style, preferred flight time, typical travellers, interests, notes
  - `trips` — full serialized `TripPlanResult` history with status (`DRAFT` / `MODIFIED` / `APPROVED`)
  - `trip_preferences` — snapshot of preferences applied to each trip

---

## Limitations & Future Improvements

- **Amadeus Test API:** Test environment inventory is limited compared to production fares and may return fewer cities or EUR/USD quotes (converted via static approximate rates with a clear note).
- **OpenStreetMap Pricing:** Nominatim and Overpass supply place names and locations, **not** ticket prices. Activity costs are labeled rough estimates.
- **Future Improvements:**
  - Add multi-currency live FX conversion.
  - Persist ADK sessions using `DatabaseSessionService` across restarts.
  - Deploy each A2A agent as a separate Cloud Run / Docker container using `StreamableHTTPConnectionParams` for MCP.
  - Add interactive map visualization of daily attractions.

---

## Interview Prep: 10 Key Design Questions

1. **Why did you use multiple agents?**
   Separation of concerns: flights, hotels, activities, and budget optimization have distinct APIs, prompts, schemas, and failure modes. Specialist agents are easier to test, swap, and scale independently than one monolithic prompt.
2. **Why use ADK instead of writing agents from scratch?**
   Google ADK provides standardized abstractions for `LlmAgent`, tool execution, session state, native `McpToolset` integration, and built-in A2A exposure (`to_a2a` / `RemoteA2aAgent`), avoiding fragile custom glue code.
3. **What is the difference between A2A and MCP?**
   **MCP** connects an *agent to tools/data sources* (vertical integration: agent → Amadeus/OSM/SQLite tool server). **A2A** connects *agents to other agents* (horizontal integration: Host Agent → remote Flight/Hotel/Activity agents with discoverable Agent Cards).
4. **How does the Host Agent coordinate agents?**
   It validates inputs, loads long-term preferences from SQLite, dispatches parallel requests to Flight, Hotel, and Activity agents (`asyncio.gather`), gathers their structured Pydantic results, runs deterministic Budget optimization, builds the balanced day-wise itinerary, and pauses for Human-in-the-Loop approval.
5. **How is short-term memory different from long-term memory?**
   Short-term memory holds transient state for the *current* planning session (active destination, selected flight/hotel, draft status). Long-term memory persists across *sessions* in SQLite (`user_preferences`, `trips`) so returning users automatically receive personalized defaults.
6. **How does the Budget Agent optimize the trip?**
   It uses deterministic Python arithmetic (`calculate_budget` / `optimize_budget`) rather than LLM math. When over budget, it selects cheaper flight/hotel options, lowers optional food/transport style estimates toward `Budget`, and trims expensive optional activities — capped at **2 optimization passes** to prevent infinite loops.
7. **How do you handle API failures?**
   Every external call has timeouts, HTTP 429 rate-limit handling, and structured exception catching. If `DEMO_MODE=true`, the system transparently falls back to labeled `DEMO` data and logs a redacted warning. If `DEMO_MODE=false`, it surfaces the error cleanly without fabricating results.
8. **How do you prevent hallucinated flight prices?**
   The Host and specialist agents are strictly forbidden from inventing prices; all prices originate from MCP tool responses (Amadeus API or labeled DEMO JSON). Every offer carries a `data_source` tag (`AMADEUS_TEST` or `DEMO`), and financial totals are computed solely in Python.
9. **How do you handle parallel agent execution?**
   In `plan_trip_async()`, Flight, Hotel, and Activity requests execute concurrently via `asyncio.gather(..., return_exceptions=True)`, so total latency is bounded by the slowest specialist rather than their sum, and a single failure does not crash the others.
10. **How would you scale this application?**
    Containerize each A2A agent independently behind Cloud Run/Kubernetes, swap stdio MCP for a shared Streamable HTTP MCP service with Redis caching for Amadeus/OSM queries, replace local SQLite with managed PostgreSQL, add OpenTelemetry tracing (already supported by ADK/A2A), and implement per-user auth.
