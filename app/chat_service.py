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

"""RefugeeNav chat backend — ADK primary, OpenRouter with MCP tools."""

import json
import os
import pathlib
import sys

import httpx
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types
from mcp import StdioServerParameters
from mcp.client.session import ClientSession
from mcp.client.stdio import stdio_client

from app.agent import app as adk_app
from app.agent import root_agent

# ── MCP server registry ───────────────────────────────────────────────────────

_MCP_BASE = pathlib.Path(__file__).parent / "mcp_servers"
_PYTHON = sys.executable

# server key → absolute path to server.py
_MCP_SERVER_SCRIPTS: dict[str, str] = {
    "unhcr_procedures":  str(_MCP_BASE / "unhcr_procedures"  / "server.py"),
    "document_checklist": str(_MCP_BASE / "document_checklist" / "server.py"),
    "language":           str(_MCP_BASE / "language"           / "server.py"),
    "referral_network":   str(_MCP_BASE / "referral_network"   / "server.py"),
}

# Populated lazily on first OpenRouter call with tools
_tool_server_map: dict[str, str] = {}        # tool_name → server_key
_cached_openai_tools: list[dict] | None = None  # OpenAI function-call format

_OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# Ordered dict: display label → OpenRouter model ID
OPENROUTER_MODEL_ALIASES: dict[str, str] = {
    "Gemini 2.5 Flash": "google/gemini-2.5-flash",
    "Gemini 2.5 Flash Lite": "google/gemini-2.5-flash-lite",
    "Gemini 2.0 Flash": "google/gemini-2.0-flash-001",
    "GPT-4o Mini": "openai/gpt-4o-mini",
    "Claude 3.5 Haiku": "anthropic/claude-3-5-haiku",
    "Llama 3.3 70B (free)": "meta-llama/llama-3.3-70b-instruct:free",
    "Mistral 7B (free)": "mistralai/mistral-7b-instruct:free",
}

_DEFAULT_OR_MODEL = "google/gemini-2.5-flash"

_SYSTEM_PROMPT = (root_agent.instruction or "").strip()

# Static tool-name → MCP server mapping (covers all known tools across 4 servers)
_KNOWN_TOOL_SERVERS: dict[str, str] = {
    "get_procedure":          "unhcr_procedures",
    "get_workaround":         "unhcr_procedures",
    "generate_checklist":     "document_checklist",
    "read_document":          "document_checklist",
    "detect_language":        "language",
    "translate_response":     "language",
    "get_legal_term":         "language",
    "find_organizations":     "referral_network",
    "generate_referral_letter": "referral_network",
}


def _server_for_tool(tool_name: str) -> str:
    """Return the MCP server key for a tool (dynamic map preferred, then static)."""
    return _tool_server_map.get(tool_name) or _KNOWN_TOOL_SERVERS.get(tool_name, "")


# Models that reliably support OpenAI-compatible function calling on OpenRouter
TOOLS_CAPABLE_MODELS: frozenset[str] = frozenset({
    "google/gemini-2.5-flash",
    "google/gemini-2.5-flash-lite",
    "google/gemini-2.0-flash-001",
    "openai/gpt-4o-mini",
    "anthropic/claude-3-5-haiku",
})


# ── MCP tool registry ─────────────────────────────────────────────────────────

async def _fetch_server_tools(server_key: str) -> list[dict]:
    """Start one MCP server subprocess, list its tools, return OpenAI schema list."""
    script = _MCP_SERVER_SCRIPTS[server_key]
    params = StdioServerParameters(command=_PYTHON, args=[script])
    try:
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.list_tools()
                openai_tools = []
                for t in result.tools:
                    _tool_server_map[t.name] = server_key
                    openai_tools.append({
                        "type": "function",
                        "function": {
                            "name": t.name,
                            "description": t.description or "",
                            "parameters": t.inputSchema,
                        },
                    })
                return openai_tools
    except Exception:
        return []


async def get_openai_tools() -> list[dict]:
    """Return all MCP tools as OpenAI function-call definitions (cached per process)."""
    global _cached_openai_tools
    if _cached_openai_tools is not None:
        return _cached_openai_tools
    all_tools: list[dict] = []
    for key in _MCP_SERVER_SCRIPTS:
        all_tools.extend(await _fetch_server_tools(key))
    _cached_openai_tools = all_tools
    return _cached_openai_tools


async def call_mcp_tool(tool_name: str, arguments: dict) -> str:
    """Execute a named MCP tool via its stdio server and return the result text."""
    # Ensure registry is populated
    if not _tool_server_map:
        await get_openai_tools()

    server_key = _tool_server_map.get(tool_name)
    if not server_key:
        return f"Tool not found: {tool_name}"

    script = _MCP_SERVER_SCRIPTS[server_key]
    params = StdioServerParameters(command=_PYTHON, args=[script])
    try:
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments)
                parts = [
                    item.text
                    for item in result.content
                    if hasattr(item, "text") and item.text
                ]
                return "\n".join(parts) if parts else "(empty result)"
    except Exception as exc:
        return f"Tool execution error ({tool_name}): {exc}"


def create_runner() -> tuple[Runner, InMemorySessionService]:
    """Return a new ADK Runner and session service.

    Call this once and cache the result (e.g. with @st.cache_resource) so that
    the in-memory session history persists across Streamlit reruns.
    """
    session_service = InMemorySessionService()
    runner = Runner(app=adk_app, session_service=session_service)
    return runner, session_service


EXAMPLE_PROMPTS = [
    # Amharic
    "አዲስ ወደ ኢትዮጵያ ደርሻለሁ። ምን ማድረግ አለብኝ?",
    # Tigrinya
    "ናብ ኢትዮጵያ ሓዲሽ ዝመጻእኩ ስደተኛ እየ። ምን ክገብር ኣለኒ?",
    # Somali
    "Waxaan u baahanahay in aan diiwaangeliyo UNHCR. Sidee?",
    # Arabic
    "أحتاج مساعدة في تسجيل اللاجئين في المفوضية",
    # Oromo
    "Anan baadhuu gargaarsa qabsa'umsa UNHCR barbaada",
    # English
    "I just arrived from Somalia. What do I need to do first?",
    "UNHCR rejected my claim. How do I appeal?",
    "Someone asked me to pay 500 birr to register. Is this correct?",
    "I need a free lawyer in Addis Ababa.",
    "My RSD interview is next week. What should I prepare?",
]


def is_quota_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(
        k in msg
        for k in ("429", "quota", "rate limit", "resource exhausted", "resource_exhausted")
    )


def _extract_text(event) -> str:
    if event.content and event.content.parts:
        return "".join(p.text or "" for p in event.content.parts if p.text)
    return ""


async def openrouter_chat(
    history: list[dict],
    new_message: str,
    model: str | None = None,
) -> tuple[str, list[dict]]:
    """Send a request to OpenRouter, running a full MCP tool-calling loop.

    For models in TOOLS_CAPABLE_MODELS, tool schemas are sent and any tool
    calls the model makes are executed against the real MCP servers before the
    final text response is returned.

    Args:
        history:     Previous turns as [{"role": ..., "content": ...}].
        new_message: The current user message.
        model:       OpenRouter model ID. Defaults to _DEFAULT_OR_MODEL.
    """
    api_key = os.environ.get("OPENROUTER_API_KEY", "")
    if not api_key:
        return (
            "No `OPENROUTER_API_KEY` configured. "
            "Add it to `app/.env` to use the OpenRouter provider.",
            [],
        )

    chosen = model or _DEFAULT_OR_MODEL
    steps: list[dict] = []

    messages: list[dict] = [{"role": "system", "content": _SYSTEM_PROMPT}]
    for turn in history or []:
        messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append({"role": "user", "content": new_message})

    headers = {
        "Authorization": f"Bearer {api_key}",
        "HTTP-Referer": "https://refugeenav.app",
        "X-OpenRouter-Title": "RefugeeNav",
        "Content-Type": "application/json",
    }

    # Only send tool definitions to models that reliably support function calling
    tools = await get_openai_tools() if chosen in TOOLS_CAPABLE_MODELS else []

    async with httpx.AsyncClient(timeout=90.0) as client:
        for _round in range(8):  # max tool-call rounds before giving up
            payload: dict = {"model": chosen, "messages": messages}
            if tools:
                payload["tools"] = tools

            resp = await client.post(_OPENROUTER_URL, headers=headers, json=payload)

            if not resp.is_success:
                try:
                    last_error = resp.json().get("error", {}).get("message", resp.text)
                except Exception:
                    last_error = resp.text or f"HTTP {resp.status_code}"
                return f"OpenRouter request failed ({chosen}): {last_error}", steps

            data = resp.json()
            choice = data["choices"][0]
            finish_reason = choice.get("finish_reason", "stop")
            msg = choice["message"]

            if finish_reason == "tool_calls" and msg.get("tool_calls"):
                messages.append(msg)
                for tc in msg["tool_calls"]:
                    fn_name = tc["function"]["name"]
                    server = _server_for_tool(fn_name)
                    steps.append({"type": "tool_call", "tool": fn_name, "server": server})
                    try:
                        fn_args = json.loads(tc["function"]["arguments"])
                    except json.JSONDecodeError:
                        fn_args = {}
                    tool_result = await call_mcp_tool(fn_name, fn_args)
                    steps.append({"type": "tool_result", "tool": fn_name})
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": tool_result,
                    })
            else:
                return msg.get("content") or "", steps

    return "Maximum tool-call rounds reached without a final response.", steps


async def adk_chat(
    message: str,
    image_path: str | None,
    session_state: dict,
    runner: Runner,
    session_service: InMemorySessionService,
) -> tuple[str, dict, list[dict]]:
    if "session_id" not in session_state:
        session = await session_service.create_session(
            app_name=adk_app.name, user_id="anon"
        )
        session_state["session_id"] = session.id

    parts: list = []
    if message.strip():
        parts.append(genai_types.Part(text=message))
    if image_path:
        with open(image_path, "rb") as f:
            parts.append(
                genai_types.Part(
                    inline_data=genai_types.Blob(
                        mime_type="image/jpeg", data=f.read()
                    )
                )
            )

    content = genai_types.Content(role="user", parts=parts)
    response_text = ""
    steps: list[dict] = []
    seen_agents: set[str] = set()

    async for event in runner.run_async(
        user_id="anon",
        session_id=session_state["session_id"],
        new_message=content,
    ):
        author = getattr(event, "author", None)

        # Agent routing — each new author is a routing decision
        if author and author not in seen_agents and author != "user":
            seen_agents.add(author)
            steps.append({"type": "agent", "name": author})

        # Tool calls and results inside event content parts
        ev_content = getattr(event, "content", None)
        if ev_content and ev_content.parts:
            for part in ev_content.parts:
                fn_call = getattr(part, "function_call", None)
                if fn_call:
                    server = _server_for_tool(fn_call.name)
                    steps.append({
                        "type": "tool_call",
                        "tool": fn_call.name,
                        "server": server,
                    })
                fn_resp = getattr(part, "function_response", None)
                if fn_resp:
                    steps.append({"type": "tool_result", "tool": fn_resp.name})

        if event.is_final_response():
            response_text = _extract_text(event)

    return response_text, session_state, steps


async def respond(
    message: str,
    image_path: str | None,
    history: list[dict],
    session_state: dict,
    runner: Runner,
    session_service: InMemorySessionService,
    provider: str = "google",
    model: str | None = None,
) -> tuple[str, dict, str, list[dict]]:
    """Return (reply, updated_session_state, model_status_label, activity_steps).

    Args:
        provider: ``"google"`` uses the ADK multi-agent pipeline (with MCP
                  tools); ``"openrouter"`` calls the OpenRouter API directly.
        model:    OpenRouter model ID when provider is ``"openrouter"``.
                  Ignored for the Google ADK path.
    """
    if not message.strip() and not image_path:
        return "", session_state, session_state.get("model_status", "Google Gemini (ADK)"), []

    # ── OpenRouter path ────────────────────────────────────────────────────
    if provider == "openrouter":
        chosen = model or _DEFAULT_OR_MODEL
        label = next(
            (k for k, v in OPENROUTER_MODEL_ALIASES.items() if v == chosen), chosen
        )
        try:
            reply, steps = await openrouter_chat(history, message, model=chosen)
            status = f"OpenRouter — {label}"
        except Exception as exc:
            status = "OpenRouter error"
            reply = f"OpenRouter request failed: {exc}"
            steps = []
        session_state["model_status"] = status
        return reply, session_state, status, steps

    # ── Google ADK path (with MCP tools) ──────────────────────────────────
    try:
        reply, session_state, steps = await adk_chat(
            message, image_path, session_state, runner, session_service
        )
        status = "Google Gemini (ADK)"
    except Exception as exc:
        steps = []
        if is_quota_error(exc):
            fallback = _DEFAULT_OR_MODEL
            status = "OpenRouter fallback (Gemini quota reached)"
            reply, steps = await openrouter_chat(history, message, model=fallback)
        else:
            status = "Error"
            reply = f"Unexpected error: {exc}"

    session_state["model_status"] = status
    return reply, session_state, status, steps
