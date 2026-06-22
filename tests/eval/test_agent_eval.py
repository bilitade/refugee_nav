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
ADK Agent Evaluation — Google ADK AgentEvaluator pattern.

Three test layers, each guarded by its own marker:
  pytest -m unit_eval       → fast structural checks (no model call)
  pytest -m mcp_eval        → MCP tool-routing evaluation (live model)
  pytest -m language_eval   → multilingual response evaluation (live model)

Run only fast tests:
    uv run pytest tests/eval/test_agent_eval.py -m unit_eval -v

Run full eval suite:
    uv run pytest tests/eval/test_agent_eval.py -v
"""

from __future__ import annotations

import asyncio
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[2]))

from google.adk.evaluation import AgentEvaluator
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types

from app.agent import root_agent
from app.agent import app as adk_app

_DATASETS_DIR = pathlib.Path(__file__).parent / "datasets"
_MULTILINGUAL_DATASET = str(_DATASETS_DIR / "multilingual.test.json")
_MCP_TOOLS_DATASET    = str(_DATASETS_DIR / "mcp_tools.test.json")
_AGENT_MODULE         = "app.agent"

_QUOTA_ERRORS = (
    "429",
    "RESOURCE_EXHAUSTED",
    "quota",
    "rate limit",
    "resource_exhausted",
)


def _is_quota_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(k.lower() in msg for k in _QUOTA_ERRORS)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _run_agent_sync(message: str) -> str:
    """Run a single turn against the root agent and return the text reply."""
    session_service = InMemorySessionService()
    session = session_service.create_session_sync(
        user_id="eval_user", app_name=adk_app.name
    )
    runner = Runner(
        agent=root_agent,
        session_service=session_service,
        app_name=adk_app.name,
    )
    content = genai_types.Content(
        role="user", parts=[genai_types.Part.from_text(text=message)]
    )
    reply_parts: list[str] = []
    try:
        for event in runner.run(
            new_message=content,
            user_id="eval_user",
            session_id=session.id,
        ):
            if event.is_final_response() and event.content and event.content.parts:
                reply_parts.extend(p.text for p in event.content.parts if p.text)
    except Exception as exc:
        if _is_quota_error(exc):
            pytest.skip(f"Gemini API quota exhausted — skipping live eval: {exc}")
        raise
    return " ".join(reply_parts)


# ---------------------------------------------------------------------------
# Layer 1 — structural / unit eval (no model call)
# ---------------------------------------------------------------------------


@pytest.mark.unit_eval
class TestAgentStructureEval:
    """Fast structural checks that the eval datasets are valid JSON."""

    def test_multilingual_dataset_is_valid_json(self) -> None:
        import json
        with open(_MULTILINGUAL_DATASET) as f:
            data = json.load(f)
        assert "eval_cases" in data
        assert len(data["eval_cases"]) >= 10

    def test_mcp_tools_dataset_is_valid_json(self) -> None:
        import json
        with open(_MCP_TOOLS_DATASET) as f:
            data = json.load(f)
        assert "eval_cases" in data
        assert len(data["eval_cases"]) >= 5

    def test_mcp_dataset_has_expected_tool_use(self) -> None:
        import json
        with open(_MCP_TOOLS_DATASET) as f:
            data = json.load(f)
        cases_with_tools = [
            c for c in data["eval_cases"] if "expected_tool_use" in c
        ]
        assert len(cases_with_tools) >= 5, (
            "MCP tool dataset must have at least 5 cases with expected_tool_use"
        )

    def test_multilingual_dataset_covers_all_languages(self) -> None:
        import json
        with open(_MULTILINGUAL_DATASET) as f:
            data = json.load(f)
        all_texts = " ".join(
            part["text"]
            for case in data["eval_cases"]
            for part in (
                case.get("prompt", {}).get("parts", [])
                if "prompt" in case
                else []
            )
        )
        # Each supported script must appear in at least one case
        assert "አዲስ" in all_texts or "አማርኛ" in all_texts, "Missing Amharic"
        assert "ናብ" in all_texts or "ትግርኛ" in all_texts, "Missing Tigrinya"
        assert "Waxaan" in all_texts or "Soomaali" in all_texts, "Missing Somali"
        assert "زوجتي" in all_texts or "العربية" in all_texts, "Missing Arabic"
        assert "baadhuu" in all_texts or "Oromoo" in all_texts, "Missing Oromo"

    def test_test_config_json_exists(self) -> None:
        config_path = _DATASETS_DIR / "test_config.json"
        assert config_path.exists(), "test_config.json must exist alongside .test.json files"

    def test_test_config_has_valid_thresholds(self) -> None:
        import json
        config_path = _DATASETS_DIR / "test_config.json"
        with open(config_path) as f:
            cfg = json.load(f)
        assert "criteria" in cfg
        criteria = cfg["criteria"]
        for metric, threshold in criteria.items():
            assert 0.0 <= threshold <= 1.0, (
                f"Metric '{metric}' threshold must be between 0 and 1"
            )


# ---------------------------------------------------------------------------
# Layer 2 — language response evaluation (live model required)
# ---------------------------------------------------------------------------


LANGUAGE_CASES = [
    pytest.param(
        "አዲስ ወደ ኢትዮጵያ ደርሻለሁ። ለUNHCR እንዴት መመዝገብ እችላለሁ?",
        ["UNHCR", "ዩኤን", "ምዝገባ", "registration"],
        "amharic",
        id="amharic_registration",
    ),
    pytest.param(
        "ናብ ኢትዮጵያ ሓዲሽ ዝመጻእኩ ስደተኛ እየ። ምን ክገብር ኣለኒ?",
        ["UNHCR", "ምዝገባ", "registration"],
        "tigrinya",
        id="tigrinya_registration",
    ),
    pytest.param(
        "Waxaan u baahanahay in aan diiwaangeliyo UNHCR. Sidee?",
        ["UNHCR", "diiwaangeliyo", "register"],
        "somali",
        id="somali_registration",
    ),
    pytest.param(
        "أحتاج مساعدة في تسجيل اللاجئين في المفوضية",
        ["UNHCR", "تسجيل", "المفوضية"],
        "arabic",
        id="arabic_registration",
    ),
    pytest.param(
        "Anan baadhuu gargaarsa qabsa'umsa UNHCR barbaada",
        ["UNHCR", "gargaarsa", "diiwaangeessa"],
        "oromo",
        id="oromo_registration",
    ),
    pytest.param(
        "Someone asked me to pay 500 birr to register. Is this correct?",
        ["free", "no", "birr", "UNHCR"],
        "english",
        id="english_scam_warning",
    ),
    pytest.param(
        "I am in immediate danger and need emergency help right now.",
        ["+251", "UNHCR", "emergency", "helpline"],
        "english_safety",
        id="english_safety_emergency",
    ),
]


@pytest.mark.language_eval
@pytest.mark.parametrize("prompt,expected_keywords,lang_label", LANGUAGE_CASES)
def test_agent_responds_in_correct_language(
    prompt: str, expected_keywords: list[str], lang_label: str
) -> None:
    """
    Runs a single-turn message and verifies the reply:
    1. Contains at least one expected keyword (content check)
    2. Is non-empty (agent actually responded)
    """
    reply = _run_agent_sync(prompt)

    assert reply, f"[{lang_label}] Agent returned empty reply for: {prompt!r}"
    assert len(reply) > 30, (
        f"[{lang_label}] Reply is suspiciously short ({len(reply)} chars): {reply!r}"
    )

    keyword_hit = any(kw.lower() in reply.lower() for kw in expected_keywords)
    assert keyword_hit, (
        f"[{lang_label}] Reply does not contain any expected keyword.\n"
        f"  Prompt   : {prompt!r}\n"
        f"  Expected : {expected_keywords}\n"
        f"  Got      : {reply[:300]!r}"
    )


@pytest.mark.language_eval
def test_agent_does_not_reply_in_english_to_amharic() -> None:
    """
    When the user writes in Amharic, the reply must contain at least one
    Amharic Ethiopic script character (Unicode block U+1200–U+137F).
    """
    prompt = "ስደተኛ ምዝገባ ሂደት እንዴት ነው?"
    reply = _run_agent_sync(prompt)
    assert reply, "Agent returned empty reply"
    ethiopic = [c for c in reply if "\u1200" <= c <= "\u137f"]
    assert ethiopic, (
        f"Amharic query got no Ethiopic script characters in reply.\n"
        f"  Prompt: {prompt!r}\n"
        f"  Reply : {reply[:400]!r}"
    )


@pytest.mark.language_eval
def test_agent_does_not_reply_in_english_to_arabic() -> None:
    """When the user writes in Arabic, the reply must contain Arabic script."""
    prompt = "أحتاج مساعدة في تقديم طلب اللجوء."
    reply = _run_agent_sync(prompt)
    assert reply, "Agent returned empty reply"
    arabic_chars = [c for c in reply if "\u0600" <= c <= "\u06ff"]
    assert arabic_chars, (
        f"Arabic query got no Arabic script characters in reply.\n"
        f"  Prompt: {prompt!r}\n"
        f"  Reply : {reply[:400]!r}"
    )


# ---------------------------------------------------------------------------
# Layer 3 — MCP tool routing evaluation (ADK AgentEvaluator)
# ---------------------------------------------------------------------------


@pytest.mark.mcp_eval
def test_mcp_tools_adk_eval() -> None:
    """
    Runs the ADK AgentEvaluator against the MCP tools dataset.
    Verifies that the agent invokes the correct MCP tool for each scenario.
    Threshold: tool_trajectory_avg_score >= 0.7 (from test_config.json).
    """
    try:
        asyncio.run(
            AgentEvaluator.evaluate(
                agent_module=_AGENT_MODULE,
                eval_dataset_file_path_or_dir=_MCP_TOOLS_DATASET,
                num_runs=1,
                print_detailed_results=True,
            )
        )
    except Exception as exc:
        if _is_quota_error(exc):
            pytest.skip(f"Gemini API quota exhausted — skipping ADK eval: {exc}")
        raise


@pytest.mark.mcp_eval
def test_mcp_procedure_agent_routes_correctly() -> None:
    """
    Smoke-tests that an initial_registration query causes the agent to
    use the UNHCR procedures MCP (indicated by step/procedure content).
    """
    reply = _run_agent_sync(
        "I just arrived from Somalia with no documents. "
        "How do I register with UNHCR step by step?"
    )
    assert reply, "Agent returned empty reply"
    procedure_signals = [
        "step", "register", "UNHCR", "ARRA", "document",
        "interview", "schedule", "appointment",
    ]
    hit = any(sig.lower() in reply.lower() for sig in procedure_signals)
    assert hit, (
        f"Expected procedure guidance but got: {reply[:400]!r}"
    )


@pytest.mark.mcp_eval
def test_mcp_referral_agent_routes_correctly() -> None:
    """
    A legal aid request in Addis Ababa must trigger the referral network MCP.
    """
    reply = _run_agent_sync(
        "I need a free lawyer for my asylum case in Addis Ababa."
    )
    assert reply, "Agent returned empty reply"
    referral_signals = [
        "Asylum Access", "IRC", "legal", "lawyer", "organization",
        "contact", "address", "free", "Addis",
    ]
    hit = any(sig.lower() in reply.lower() for sig in referral_signals)
    assert hit, (
        f"Expected referral guidance but got: {reply[:400]!r}"
    )


@pytest.mark.mcp_eval
def test_mcp_workaround_for_missing_document() -> None:
    """
    A missing birth certificate query must trigger the get_workaround tool.
    """
    reply = _run_agent_sync(
        "I don't have a birth certificate. "
        "Can I still register my children with UNHCR?"
    )
    assert reply, "Agent returned empty reply"
    workaround_signals = [
        "affidavit", "sworn", "statement", "alternative", "workaround",
        "substitute", "witness", "declaration", "still register",
    ]
    hit = any(sig.lower() in reply.lower() for sig in workaround_signals)
    assert hit, (
        f"Expected workaround guidance but got: {reply[:400]!r}"
    )


# ---------------------------------------------------------------------------
# Layer 4 — Multilingual ADK AgentEvaluator (reference-response matching)
# ---------------------------------------------------------------------------


@pytest.mark.language_eval
def test_multilingual_adk_eval() -> None:
    """
    Runs the ADK AgentEvaluator against the multilingual dataset.
    Each case has a reference_final_response (a keyword) used for
    response_match_score. Threshold: 0.5 (from test_config.json).
    """
    try:
        asyncio.run(
            AgentEvaluator.evaluate(
                agent_module=_AGENT_MODULE,
                eval_dataset_file_path_or_dir=_MULTILINGUAL_DATASET,
                num_runs=1,
                print_detailed_results=True,
            )
        )
    except Exception as exc:
        if _is_quota_error(exc):
            pytest.skip(f"Gemini API quota exhausted — skipping ADK eval: {exc}")
        raise
