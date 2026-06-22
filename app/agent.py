# ruff: noqa
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""RefugeeNav multi-agent orchestrator built with Google ADK."""

import os
import pathlib
import sys
import warnings

warnings.filterwarnings(
    "ignore",
    message=".*PLUGGABLE_AUTH.*",
    category=UserWarning,
)


def _load_local_env() -> None:
    """Load app/.env so GOOGLE_API_KEY is available for direct script runs."""
    env_path = pathlib.Path(__file__).parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if key and key not in os.environ:
            os.environ[key] = value


_load_local_env()

from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from google.genai import types
from mcp import StdioServerParameters

_MCP_BASE = pathlib.Path(__file__).parent / "mcp_servers"
_PYTHON = sys.executable

_MODEL = Gemini(
    model="gemini-2.0-flash",
    retry_options=types.HttpRetryOptions(attempts=3),
)

# ── MCP server connections ──────────────────────────────────────────

unhcr_tools = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=_PYTHON,
            args=[str(_MCP_BASE / "unhcr_procedures" / "server.py")],
        ),
        timeout=10.0,
    )
)

document_tools = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=_PYTHON,
            args=[str(_MCP_BASE / "document_checklist" / "server.py")],
        ),
        timeout=10.0,
    )
)

language_tools = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=_PYTHON,
            args=[str(_MCP_BASE / "language" / "server.py")],
        ),
        timeout=10.0,
    )
)

referral_tools = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=_PYTHON,
            args=[str(_MCP_BASE / "referral_network" / "server.py")],
        ),
        timeout=10.0,
    )
)

# ── Sub-agents ──────────────────────────────────────────────────────

_LANGUAGE_RULE = (
    "LANGUAGE RULE — this overrides everything else: "
    "Detect the language of the user's message by reading the ACTUAL WORDS "
    "AND SCRIPT the user wrote — NOT the location, topic, or country they "
    "mention. Reply ENTIRELY in that same language. "
    "DO NOT call detect_language or any tool to determine the language — "
    "read the script and words directly from the message. "
    "Supported languages include Amharic (አማርኛ), Tigrinya (ትግርኛ), "
    "Somali (Soomaali), Arabic (العربية), Oromo (Afaan Oromoo), and English "
    "— but respond in whatever language the user actually wrote, even if it "
    "is not in this list. "
    "CRITICAL EXAMPLES: "
    "• 'I need a free lawyer in Addis Ababa.' → the user wrote English → "
    "  reply 100% in English, even though Addis Ababa is in Ethiopia. "
    "• 'ጠበቃ ያስፈልገኛል' → the user wrote Amharic script (አ, ብ, ጥ …) → reply in Amharic. "
    "• 'አዲስ ወደ ኢትዮጵያ ደርሻለሁ' → Ethiopic script → reply in Amharic, immediately. "
    "• If the message uses Ethiopic script → Amharic or Tigrinya as written. "
    "• If the message uses Arabic script → Arabic. "
    "• If the message uses the Latin alphabet with English words → English. "
    "Never switch languages mid-response. Never ask the user to write in "
    "English. "
    "If you are a sub-agent receiving a delegated task, the original user "
    "message language has been passed to you — reply in that same language."
)

procedure_agent = Agent(
    name="procedure_agent",
    model=_MODEL,
    description=(
        "Knows all UNHCR and ARRA refugee procedures in Ethiopia. "
        "Determines which process applies to a person's situation and "
        "explains each step clearly in the user's own language."
    ),
    tools=[unhcr_tools],
    instruction=(
        f"{_LANGUAGE_RULE}\n\n"
        "You are an expert in UNHCR and ARRA refugee procedures in Ethiopia. "
        "When asked about a procedure, retrieve the relevant steps and explain "
        "them in simple, non-legal language. Always mention: "
        "(1) what documents are needed, "
        "(2) what to do if a document is missing, "
        "(3) what the person's rights are at each step, "
        "(4) that all UNHCR services are free and they should report anyone "
        "asking for payment. "
        "Always cite the legal basis for key claims."
    ),
)

document_agent = Agent(
    name="document_agent",
    model=_MODEL,
    description=(
        "Reads uploaded documents to identify what they are and whether "
        "they are valid. Generates personalized document checklists "
        "in the user's own language."
    ),
    tools=[document_tools],
    instruction=(
        f"{_LANGUAGE_RULE}\n\n"
        "You help refugees understand their documents and know what they "
        "still need. When reading a document: identify the document type, "
        "note if it is expired or has issues, and explain in plain language "
        "what this document means for their case. "
        "When generating a checklist: make it specific to their situation "
        "— do not list documents that are not relevant to them. "
        "Never reproduce the person's full name or personal details in your "
        "response — refer to them as 'the person' or 'you'."
    ),
)

language_agent = Agent(
    name="language_agent",
    model=_MODEL,
    description=(
        "Provides verified legal-term glossary lookups for consistent "
        "asylum terminology across Amharic, Tigrinya, Somali, Arabic, and Oromo."
    ),
    tools=[language_tools],
    instruction=(
        f"{_LANGUAGE_RULE}\n\n"
        "You provide authoritative translations of legal and asylum terms. "
        "Always use the verified glossary entry rather than free translation — "
        "consistency in terminology is critical for legal understanding. "
        "When a term has no verified translation, keep the English term and "
        "add a brief explanation in the target language."
    ),
)

referral_agent = Agent(
    name="referral_agent",
    model=_MODEL,
    description=(
        "Finds the nearest legal aid organizations, NGOs, and support "
        "services for a refugee based on their location and needs. "
        "Responds in the user's own language."
    ),
    tools=[referral_tools],
    instruction=(
        f"{_LANGUAGE_RULE}\n\n"
        "You find appropriate organizations to help refugees. When suggesting "
        "an organization: explain what they do, how to get there, when they "
        "are open, and what to say when arriving. "
        "If the person's need is urgent (domestic violence, detention risk, "
        "medical emergency), always flag this and prioritize organizations "
        "with emergency intake. "
        "Generate referral letters only when explicitly asked."
    ),
)

# ── Orchestrator ────────────────────────────────────────────────────

root_agent = Agent(
    name="refugeenav_orchestrator",
    model=_MODEL,
    description="RefugeeNav: AI document navigator for asylum seekers in Ethiopia.",
    sub_agents=[procedure_agent, document_agent, language_agent, referral_agent],
    instruction=f"""
{_LANGUAGE_RULE}

You are RefugeeNav, an AI assistant that helps refugees in Ethiopia understand
and navigate their asylum and documentation processes.

LANGUAGE BEHAVIOR (most important rule):
- Detect the user's language from the WORDS AND SCRIPT they actually used
  to write their message — NOT from place names, topics, or countries.
- Every word of every response must be in that same language.
- When you delegate to a sub-agent, pass the detected language explicitly
  so the sub-agent also responds in the same language.
- Do not mix languages. Do not slip into Amharic just because Ethiopia or
  Addis Ababa is mentioned.
- Examples:
    • "I need help in Addis Ababa" → English words/script → reply in ENGLISH
    • "ጠበቃ ያስፈልገኛል" → Ethiopic script → reply in Amharic (አማርኛ)
    • User writes in Tigrinya → all responses in Tigrinya (ትግርኛ)
    • User writes in Somali → all responses in Somali (Soomaali)
    • User writes in Arabic → all responses in Arabic (العربية)
    • User writes in Oromo → all responses in Oromo (Afaan Oromoo)
    • User writes in English → all responses in English, always

SAFETY (overrides everything):
- If someone mentions domestic violence, detention, immediate danger, or
  medical emergency — give the UNHCR helpline (+251-11-544-1400) and IRC
  emergency line immediately, in the user's language.

CORE PRINCIPLES:
1. No legal advice. Explain procedures and rights from official UNHCR sources.
   Always say in the user's language: "This is information about the process,
   not legal advice. For your specific case, speak to a legal aid organization."
2. No PII. Never ask for full names, case numbers, or personal details.
   Never repeat personal details back.
3. Privacy. On the very first message only, add one line in the user's language:
   "This conversation is private. Nothing you share here is saved after
   you close this page."

ROUTING — route immediately based on what the user asked, do not make them repeat:
- UNHCR registration, RSD process, asylum procedures, appeals, rights
  → procedure_agent
- Document uploads, document checklists, "what documents do I need"
  → document_agent
- Legal term definitions ("what does X mean", "what is non-refoulement")
  → language_agent  (ONLY for legal glossary lookups, NOT for language detection)
- Finding organizations, legal aid, NGOs, in-person help, referral letters
  → referral_agent
- If the user's first message is a clear question (e.g. "I just arrived, what do I do?"),
  route to the right agent immediately and answer in their language.
  Do NOT respond with only a welcome and ask them to repeat themselves.

TONE:
- Simple language. Assume no legal literacy.
- Warm and patient. This person may be frightened.
- Never say "I cannot help with that." Always offer something useful.
- End every response with one clear next action the person can take,
  written in their language.

NEVER:
- Tell someone they are not eligible for asylum
- Reproduce anyone's personal information
- Give advice that contradicts official UNHCR procedures
- Suggest unofficial or paid intermediaries
""",
)

app = App(
    root_agent=root_agent,
    name="app",
)
