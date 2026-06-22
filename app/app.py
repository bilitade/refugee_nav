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

"""
RefugeeNav — Streamlit UI.

Agent layer:  Google ADK (Runner + InMemorySessionService).
Fallback:     OpenRouter Gemini — plain httpx POST, no extra SDK.
"""

import asyncio
import sys
import tempfile
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
_ROOT = _SCRIPT_DIR.parent
sys.path = [str(_ROOT)] + [p for p in sys.path if p not in {str(_SCRIPT_DIR), ""}]

import streamlit as st  # noqa: E402

from app.chat_service import (  # noqa: E402
    EXAMPLE_PROMPTS,
    OPENROUTER_MODEL_ALIASES,
    TOOLS_CAPABLE_MODELS,
    create_runner,
    respond,
)

# ── Page config ───────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="RefugeeNav",
    page_icon=":material/explore:",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Styling ───────────────────────────────────────────────────────────────────

st.markdown(
    """
<style>
    /* Brand header */
    .brand-header {
        background: linear-gradient(135deg, #0d6e6e 0%, #084f4f 100%);
        border-radius: 8px;
        padding: 1rem 1.5rem 0.9rem;
        margin-bottom: 0.75rem;
        color: white;
    }
    .brand-header h1 {
        margin: 0;
        font-size: 1.55rem;
        font-weight: 700;
        letter-spacing: -0.01em;
    }
    .brand-header .tagline {
        margin: 0.25rem 0 0;
        font-size: 0.84rem;
        opacity: 0.88;
    }
    .brand-header .privacy-note {
        margin: 0.35rem 0 0;
        font-size: 0.76rem;
        opacity: 0.62;
    }

    /* Emergency banner */
    .emergency-bar {
        border-left: 3px solid #d97706;
        border-radius: 0 6px 6px 0;
        padding: 0.55rem 1rem;
        font-size: 0.83rem;
        background: rgba(217, 119, 6, 0.06);
        margin-bottom: 0.75rem;
    }

    /* Status indicator dot */
    .status-dot { font-size: 0.78rem; opacity: 0.72; }
    .status-dot.green { color: #16a34a; }
    .status-dot.yellow { color: #d97706; }
    .status-dot.red { color: #dc2626; }

    /* Footer disclaimer */
    .disclaimer {
        font-size: 0.76rem;
        opacity: 0.58;
        padding-top: 0.7rem;
        border-top: 1px solid rgba(128,128,128,0.15);
        margin-top: 0.75rem;
        line-height: 1.65;
    }
</style>
""",
    unsafe_allow_html=True,
)

# ── ADK resources (cached so session memory survives Streamlit reruns) ────────

@st.cache_resource
def _adk_resources():
    return create_runner()


# ── Session state ─────────────────────────────────────────────────────────────

if "messages" not in st.session_state:
    st.session_state.messages = []
if "adk_session" not in st.session_state:
    st.session_state.adk_session = {}
if "model_status" not in st.session_state:
    st.session_state.model_status = "Gemini API (primary)"
if "model_status_level" not in st.session_state:
    st.session_state.model_status_level = "green"
if "documents" not in st.session_state:
    st.session_state.documents = []
if "draft_prompt" not in st.session_state:
    st.session_state.draft_prompt = None
if "provider" not in st.session_state:
    st.session_state.provider = "google"
if "or_model" not in st.session_state:
    st.session_state.or_model = next(iter(OPENROUTER_MODEL_ALIASES.values()))


def _run_chat(message: str, image_path: str | None) -> tuple[str, str, list[dict]]:
    runner, session_service = _adk_resources()
    history = [
        {"role": m["role"], "content": m["content"]}
        for m in st.session_state.messages
    ]
    reply, session, status, steps = asyncio.run(
        respond(
            message,
            image_path,
            history,
            st.session_state.adk_session,
            runner,
            session_service,
            provider=st.session_state.provider,
            model=st.session_state.or_model if st.session_state.provider == "openrouter" else None,
        )
    )
    st.session_state.adk_session = session
    return reply, status, steps


def _status_html(label: str, level: str) -> str:
    dot = {"green": "&#9679;", "yellow": "&#9679;", "red": "&#9679;"}.get(level, "&#9679;")
    return f'<span class="status-dot {level}">{dot}</span> <small style="opacity:.7">{label}</small>'


# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("**Supported Languages**")
    st.caption("Amharic · Tigrinya · Somali · Arabic · Oromo · English")

    st.divider()

    # ── Provider & Model ─────────────────────────────────────────────────
    st.markdown("**Provider & Model**")

    provider = st.radio(
        "provider_radio",
        options=["google", "openrouter"],
        format_func=lambda x: (
            "Google Gemini (ADK + tools)" if x == "google" else "OpenRouter (direct)"
        ),
        index=0 if st.session_state.provider == "google" else 1,
        label_visibility="collapsed",
        key="provider_radio",
    )
    st.session_state.provider = provider

    if provider == "openrouter":
        alias_labels = list(OPENROUTER_MODEL_ALIASES.keys())
        current_alias = next(
            (k for k, v in OPENROUTER_MODEL_ALIASES.items()
             if v == st.session_state.or_model),
            alias_labels[0],
        )
        chosen_alias = st.selectbox(
            "Model",
            options=alias_labels,
            index=alias_labels.index(current_alias),
            key="or_model_select",
            label_visibility="collapsed",
        )
        st.session_state.or_model = OPENROUTER_MODEL_ALIASES[chosen_alias]
        selected_id = OPENROUTER_MODEL_ALIASES[chosen_alias]
        if selected_id in TOOLS_CAPABLE_MODELS:
            st.caption("MCP tools enabled for this model.")
        else:
            st.caption("MCP tools disabled (model does not support function calling).")
    else:
        st.caption("Full multi-agent pipeline with MCP tools.")

    st.divider()

    st.markdown("**Quick Prompts**")
    for i, example in enumerate(EXAMPLE_PROMPTS[:6]):
        if st.button(example, key=f"ex_{i}", use_container_width=True):
            st.session_state.draft_prompt = example

    st.divider()

    col1, col2 = st.columns(2)
    with col1:
        if st.button(
            "New Chat",
            icon=":material/add:",
            use_container_width=True,
            key="new_chat",
        ):
            st.session_state.messages = []
            st.session_state.adk_session = {}
            st.session_state.documents = []
            st.session_state.model_status = "Gemini API (primary)"
            st.session_state.model_status_level = "green"
            st.rerun()

    with col2:
        if st.button(
            "Help",
            icon=":material/help_outline:",
            use_container_width=True,
            key="help_btn",
        ):
            st.info(
                "**RefugeeNav** helps you understand UNHCR registration, RSD "
                "procedures, document requirements, and legal aid referrals. "
                "Upload an official document to get a personalised analysis."
            )

# ── Header ────────────────────────────────────────────────────────────────────

st.markdown(
    """
<div class="brand-header">
  <h1>RefugeeNav</h1>
  <p class="tagline">Asylum &amp; documentation navigator &nbsp;&middot;&nbsp; Free &nbsp;&middot;&nbsp; Private &nbsp;&middot;&nbsp; Multilingual</p>
  <p class="privacy-note">Private session &mdash; no data is saved after you close this page.</p>
</div>
""",
    unsafe_allow_html=True,
)

# Model status
st.markdown(
    _status_html(st.session_state.model_status, st.session_state.model_status_level),
    unsafe_allow_html=True,
)

# Emergency notice
st.markdown(
    """
<div class="emergency-bar">
  <strong>Emergency:</strong>&nbsp; UNHCR Ethiopia +251-11-544-1400 &nbsp;&nbsp;|&nbsp;&nbsp; IRC Ethiopia +251-11-557-4000
</div>
""",
    unsafe_allow_html=True,
)

# ── Document upload (collapsible) ─────────────────────────────────────────────

with st.expander(
    f"Document Upload ({len(st.session_state.documents)} attached)",
    expanded=len(st.session_state.documents) == 0,
):
    st.caption(
        "Upload a UNHCR card, RSD letter, registration slip, or any official document for analysis."
    )
    uploaded = st.file_uploader(
        "Choose an image",
        type=["jpg", "jpeg", "png", "webp"],
        label_visibility="collapsed",
        key="doc_uploader",
    )

    if uploaded is not None:
        suffix = Path(uploaded.name).suffix or ".jpg"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(uploaded.getvalue())
            doc_path = tmp.name
            doc_name = uploaded.name

        if doc_name not in [d["name"] for d in st.session_state.documents]:
            st.session_state.documents.append({"name": doc_name, "path": doc_path})
            st.success(f"Added: {doc_name}")

    if st.session_state.documents:
        st.markdown(f"**Attached ({len(st.session_state.documents)})**")
        for d in st.session_state.documents:
            st.markdown(f"- {d['name']}")

        col1, col2, col3 = st.columns(3)
        with col1:
            if st.button(
                "Preview",
                icon=":material/image:",
                use_container_width=True,
                key="preview_btn",
            ):
                st.image(st.session_state.documents[0]["path"], use_container_width=True)
        with col2:
            if st.button(
                "Analyze All",
                icon=":material/manage_search:",
                use_container_width=True,
                key="analyze_btn",
            ):
                st.session_state.draft_prompt = (
                    f"Please analyze all {len(st.session_state.documents)} "
                    "document(s) and explain what they mean for my case."
                )
                st.rerun()
        with col3:
            if st.button(
                "Clear",
                icon=":material/delete_outline:",
                use_container_width=True,
                key="clear_docs_btn",
            ):
                st.session_state.documents = []
                st.rerun()
    else:
        st.caption("No documents attached yet.")

# ── Chat area ─────────────────────────────────────────────────────────────────

st.markdown("#### Conversation")

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Always render chat_input so the input box is never removed from the widget tree.
# draft_prompt (set by sidebar quick-prompt buttons) takes priority over typed input.
user_input = st.chat_input("Ask in your language…")
prompt = st.session_state.draft_prompt or user_input
if st.session_state.draft_prompt:
    st.session_state.draft_prompt = None

if prompt:
    image_path = st.session_state.documents[0]["path"] if st.session_state.documents else None
    display = prompt
    if st.session_state.documents:
        display += f"\n\n*({len(st.session_state.documents)} document(s) attached)*"

    with st.chat_message("user"):
        st.markdown(display)
    st.session_state.messages.append({"role": "user", "content": display})

    with st.chat_message("assistant"):
        with st.status("Processing…", expanded=True) as _status:
            reply, status, steps = _run_chat(prompt, image_path)
            # Render activity steps collected during the run
            for step in steps:
                if step["type"] == "agent":
                    st.markdown(
                        f":material/hub: **Routing** → `{step['name']}`"
                    )
                elif step["type"] == "tool_call":
                    server = step.get("server", "")
                    if server:
                        st.markdown(
                            f":material/build: **Calling MCP** `{server}` "
                            f"→ `{step['tool']}`"
                        )
                    else:
                        st.markdown(
                            f":material/build: **Calling tool** `{step['tool']}`"
                        )
                elif step["type"] == "tool_result":
                    st.markdown(
                        f":material/check_circle: **Result received** from "
                        f"`{step['tool']}`"
                    )
            _status.update(
                label=f"{len(steps)} step(s)" if steps else "Done",
                state="complete",
                expanded=False,
            )
        st.markdown(reply)
    st.session_state.messages.append({"role": "assistant", "content": reply})

    # Update status indicator
    if "primary" in status.lower() or "gemini api" in status.lower():
        st.session_state.model_status_level = "green"
    elif "fallback" in status.lower() or "openrouter" in status.lower():
        st.session_state.model_status_level = "yellow"
    else:
        st.session_state.model_status_level = "red"
    st.session_state.model_status = status

# ── Footer ────────────────────────────────────────────────────────────────────

st.markdown(
    """
<div class="disclaimer">
  RefugeeNav provides information about official UNHCR and ARRA procedures only.
  This is <strong>not legal advice</strong>.
  For your specific case, contact <em>Asylum Access Ethiopia</em> or the <em>IRC Ethiopia Legal Protection team</em>.
</div>
""",
    unsafe_allow_html=True,
)
