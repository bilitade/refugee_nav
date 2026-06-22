# RefugeeNav

**AI document navigator for asylum seekers in Ethiopia**

RefugeeNav is a multi-agent AI system that guides refugees through UNHCR registration, RSD interviews, document requirements, and legal aid referrals — in their native language, with no personal data stored beyond the active session.

Built with Google ADK for the [AI Agents: Intensive Vibe Coding Capstone Project](https://www.kaggle.com/competitions/ai-agents-intensive-vibe-coding-capstone-project) — **Agents for Good** track.

---

## The Problem

Refugees arriving in Ethiopia face a maze of bureaucratic procedures across UNHCR, ARRA (Agency for Refugees and Returnees Affairs), and partner NGOs. Critical information is scattered, often only available in English or Amharic, and informal intermediaries charge fees for what are legally free services. A first-time asylum seeker may not know:

- Which office to visit first
- What documents to bring — or what to do if they are missing
- Whether an RSD decision can be appealed
- Where to find a free lawyer

**RefugeeNav bridges this gap** by providing instant, reliable, multilingual guidance grounded in official UNHCR procedures.

---

## Solution Overview

| Capability | Detail |
|---|---|
| Languages | Amharic, Tigrinya, Somali, Arabic, Oromo, English — responds in the user's language automatically |
| Document Analysis | Upload UNHCR card, RSD letter, or registration slip — agent identifies, validates, and explains |
| Procedure Guidance | Step-by-step UNHCR and ARRA registration and appeal procedures |
| Legal Referrals | Nearest legal aid orgs by city, with contact details and what to say on arrival |
| Privacy | `InMemorySessionService` — zero personal data persisted after session ends |
| Fallback Resilience | OpenRouter multi-model fallback when Gemini quota is reached |

---

## Architecture

```mermaid
flowchart TD
    User(["User\n(Web Browser)"])
    UI["Streamlit UI\napp/app.py"]
    CS["Chat Service\napp/chat_service.py"]
    OR["OpenRouter\nFallback"]

    subgraph ADK ["Google ADK — Multi-Agent Orchestrator"]
        Root["refugeenav_orchestrator\n(Root Agent · Gemini 2.0 Flash)"]

        subgraph SubAgents ["Sub-Agents"]
            PA["procedure_agent\nUNHCR & ARRA procedures"]
            DA["document_agent\nDocument analysis & checklists"]
            LA["language_agent\nLegal glossary lookups"]
            RA["referral_agent\nLegal aid & NGO referrals"]
        end

        Root -->|"routes to"| PA
        Root -->|"routes to"| DA
        Root -->|"routes to"| LA
        Root -->|"routes to"| RA
    end

    subgraph MCP ["MCP Servers (StdioServerParameters)"]
        M1["unhcr_procedures\nserver.py"]
        M2["document_checklist\nserver.py"]
        M3["language\nserver.py"]
        M4["referral_network\nserver.py"]
    end

    User -->|"HTTP"| UI
    UI --> CS
    CS -->|"ADK Runner"| Root
    CS -->|"quota fallback"| OR
    PA -->|"McpToolset"| M1
    DA -->|"McpToolset"| M2
    LA -->|"McpToolset"| M3
    RA -->|"McpToolset"| M4
```

### Component Summary

| Component | Role |
|---|---|
| `app/agent.py` | Defines root orchestrator + 4 sub-agents with language-mirroring instructions |
| `app/chat_service.py` | ADK `Runner` + `InMemorySessionService` + OpenRouter fallback |
| `app/app.py` | Streamlit UI — chat, document upload, quick prompts |
| `app/mcp_servers/unhcr_procedures/` | MCP server: UNHCR registration steps, RSD process, appeals |
| `app/mcp_servers/document_checklist/` | MCP server: document identification, checklist generation (Gemini Vision) |
| `app/mcp_servers/language/` | MCP server: verified legal glossary (Amharic, Tigrinya, Somali, Arabic, Oromo) |
| `app/mcp_servers/referral_network/` | MCP server: NGO and legal aid directory with location and contact details |
| `app/app_utils/telemetry.py` | Cloud Trace + BigQuery observability exports |
| `tests/eval/` | ADK `AgentEvaluator` datasets and pytest runners |

---

## Key Concepts Demonstrated

| Course Concept | Where |
|---|---|
| Multi-agent system (ADK) | `app/agent.py` — orchestrator + 4 sub-agents with `McpToolset` |
| MCP Servers | `app/mcp_servers/` — 4 independent stdio servers |
| Security / Privacy | `InMemorySessionService`, no PII logging, session isolation |
| Deployability | `Dockerfile`, Cloud Run config, `agents-cli deploy` |
| Agent Evaluation | `tests/eval/` — `AgentEvaluator` with multilingual and tool-use datasets |
| Agents CLI | Scaffolded with `agents-cli scaffold create`, eval via `agents-cli eval run` |

---

## Project Structure

```
refugee_nav/
├── app/
│   ├── agent.py                    # ADK orchestrator + 4 sub-agents
│   ├── app.py                      # Streamlit UI
│   ├── chat_service.py             # ADK Runner + OpenRouter fallback
│   ├── fast_api_app.py             # ADK FastAPI deployment endpoint
│   ├── __init__.py                 # ASGI app with lifespan wrapper
│   ├── mcp_servers/
│   │   ├── unhcr_procedures/       # UNHCR & ARRA procedure knowledge base
│   │   ├── document_checklist/     # Document analysis with Gemini Vision
│   │   ├── language/               # Legal glossary (5 languages)
│   │   └── referral_network/       # NGO and legal aid directory
│   └── app_utils/
│       └── telemetry.py            # Cloud Trace + BigQuery observability
├── tests/
│   ├── unit/                       # Structural and instruction tests
│   └── eval/
│       ├── datasets/               # ADK eval datasets (multilingual, MCP tools)
│       └── test_agent_eval.py      # AgentEvaluator pytest runner
├── .streamlit/config.toml          # Streamlit theme
├── Dockerfile                      # Cloud Run deployment
├── pyproject.toml                  # Dependencies + pytest config
└── README.md
```

---

## Requirements

| Tool | Purpose |
|---|---|
| [uv](https://docs.astral.sh/uv/) | Python package manager |
| [google-agents-cli](https://pypi.org/project/google-agents-cli/) | ADK scaffold, playground, eval, deploy |
| GOOGLE_API_KEY | Gemini API key (free tier works) |
| OPENROUTER_API_KEY *(optional)* | Fallback when Gemini quota is reached |

---

## Quick Start

```bash
# 1. Clone and enter the project
git clone https://github.com/bilitade/refugee_nav.git
cd refugee_nav

# 2. Install agents-cli (if not already installed)
uv tool install google-agents-cli

# 3. Install project dependencies
agents-cli install

# 4. Configure API key
cp app/.env.example app/.env
# Edit app/.env and set GOOGLE_API_KEY=<your-key>

# 5. Launch the Streamlit demo
uv run streamlit run app/app.py --server.port 8080
```

Open [http://localhost:8080](http://localhost:8080) in your browser.

### Alternative: ADK Playground

```bash
agents-cli playground
```

---

## Running Evaluations

```bash
# Unit tests (fast, no API calls)
uv run pytest tests/unit -v

# ADK eval — multilingual behavior
uv run pytest tests/eval/test_agent_eval.py -m language_eval -v

# ADK eval — MCP tool usage
uv run pytest tests/eval/test_agent_eval.py -m mcp_eval -v

# Full eval suite
agents-cli eval run --dataset tests/eval/datasets/multilingual.test.json
```

---

## Deployment

### Cloud Run (Docker)

```bash
gcloud config set project <your-project-id>
gcloud run deploy refugeenav --source . --port 8080
```

### agents-cli

```bash
agents-cli deploy
```

---

## Observability

Built-in telemetry via `app/app_utils/telemetry.py`:

- **Cloud Trace** — distributed tracing per agent turn
- **BigQuery Agent Analytics** — conversation logs and tool-use metrics
- **Cloud Logging** — structured error and audit logs

---

## Privacy & Safety

- **No persistence**: `InMemorySessionService` — all session data is discarded when the conversation ends.
- **No PII collection**: Agents are instructed never to request or repeat personal identifiers (names, case numbers).
- **Emergency escalation**: Any message indicating immediate danger triggers UNHCR (+251-11-544-1400) and IRC (+251-11-557-4000) contact details before any other response.
- **Anti-fraud**: Agents proactively inform users that all UNHCR services are free and instruct them to report anyone requesting payment.

---

## License

Apache 2.0 — see [LICENSE](LICENSE).
