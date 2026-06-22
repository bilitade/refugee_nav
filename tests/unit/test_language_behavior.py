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
Unit tests — language-mirroring behaviour.

Verifies that the language rule is correctly embedded in every agent's
instruction without requiring a live model or MCP connection.
"""

import pytest

from app.agent import (
    _LANGUAGE_RULE,
    document_agent,
    language_agent,
    procedure_agent,
    referral_agent,
    root_agent,
)

# ---------------------------------------------------------------------------
# _LANGUAGE_RULE constant
# ---------------------------------------------------------------------------


class TestLanguageRuleContent:
    """The shared _LANGUAGE_RULE string must cover every supported language."""

    REQUIRED_PHRASES = [
        "Amharic",
        "Tigrinya",
        "Somali",
        "Arabic",
        "Oromo",
        "same language",
        "Never switch languages",
    ]

    def test_rule_is_non_empty(self) -> None:
        assert _LANGUAGE_RULE and len(_LANGUAGE_RULE) > 50

    @pytest.mark.parametrize("phrase", REQUIRED_PHRASES)
    def test_rule_contains_phrase(self, phrase: str) -> None:
        assert phrase in _LANGUAGE_RULE, (
            f"_LANGUAGE_RULE must mention '{phrase}'"
        )

    def test_rule_forbids_english_only(self) -> None:
        assert "Never ask" in _LANGUAGE_RULE or "Do not ask" in _LANGUAGE_RULE

    def test_rule_mentions_amharic_script(self) -> None:
        assert "አማርኛ" in _LANGUAGE_RULE

    def test_rule_mentions_tigrinya_script(self) -> None:
        assert "ትግርኛ" in _LANGUAGE_RULE

    def test_rule_mentions_somali_script(self) -> None:
        assert "Soomaali" in _LANGUAGE_RULE


# ---------------------------------------------------------------------------
# Root agent — language rule injection
# ---------------------------------------------------------------------------


class TestRootAgentLanguageInstruction:
    """The orchestrator must embed the language rule prominently."""

    def _instr(self) -> str:
        return root_agent.instruction or ""

    def test_language_rule_present(self) -> None:
        assert _LANGUAGE_RULE[:50] in self._instr()

    def test_amharic_example_in_instruction(self) -> None:
        assert "Amharic" in self._instr() or "አማርኛ" in self._instr()

    def test_tigrinya_example_in_instruction(self) -> None:
        assert "Tigrinya" in self._instr() or "ትግርኛ" in self._instr()

    def test_somali_example_in_instruction(self) -> None:
        assert "Somali" in self._instr() or "Soomaali" in self._instr()

    def test_arabic_example_in_instruction(self) -> None:
        assert "Arabic" in self._instr() or "العربية" in self._instr()

    def test_oromo_example_in_instruction(self) -> None:
        assert "Oromo" in self._instr() or "Afaan Oromoo" in self._instr()

    def test_language_rule_at_top_of_instruction(self) -> None:
        """Language rule must appear in the first 400 characters."""
        first_chunk = self._instr()[:400]
        assert "LANGUAGE RULE" in first_chunk or "same language" in first_chunk

    def test_instruction_forbids_english_only(self) -> None:
        instr = self._instr()
        assert "Do not ask" in instr or "Never ask" in instr


# ---------------------------------------------------------------------------
# Sub-agents — language rule injection
# ---------------------------------------------------------------------------


AGENTS_UNDER_TEST = [
    ("procedure_agent", procedure_agent),
    ("document_agent", document_agent),
    ("language_agent", language_agent),
    ("referral_agent", referral_agent),
]


class TestSubAgentLanguageInstructions:
    """Every sub-agent instruction must embed the shared language rule."""

    @pytest.mark.parametrize("name,agent", AGENTS_UNDER_TEST)
    def test_sub_agent_has_language_rule(self, name: str, agent) -> None:
        instr = agent.instruction or ""
        assert "LANGUAGE RULE" in instr, (
            f"{name} instruction must contain the LANGUAGE RULE header"
        )

    @pytest.mark.parametrize("name,agent", AGENTS_UNDER_TEST)
    def test_sub_agent_mentions_same_language(self, name: str, agent) -> None:
        instr = agent.instruction or ""
        assert "same language" in instr, (
            f"{name} must tell the model to reply in the same language"
        )

    @pytest.mark.parametrize("name,agent", AGENTS_UNDER_TEST)
    def test_sub_agent_mentions_amharic(self, name: str, agent) -> None:
        instr = agent.instruction or ""
        assert "Amharic" in instr or "አማርኛ" in instr, (
            f"{name} instruction must mention Amharic"
        )

    @pytest.mark.parametrize("name,agent", AGENTS_UNDER_TEST)
    def test_sub_agent_mentions_tigrinya(self, name: str, agent) -> None:
        instr = agent.instruction or ""
        assert "Tigrinya" in instr or "ትግርኛ" in instr, (
            f"{name} instruction must mention Tigrinya"
        )

    @pytest.mark.parametrize("name,agent", AGENTS_UNDER_TEST)
    def test_sub_agent_description_mentions_language(
        self, name: str, agent
    ) -> None:
        desc = agent.description or ""
        # Either description or instruction must signal multilingual capability
        instr = agent.instruction or ""
        assert "language" in desc.lower() or "language" in instr.lower(), (
            f"{name} must surface language capability in description or instruction"
        )


# ---------------------------------------------------------------------------
# Language rule consistency
# ---------------------------------------------------------------------------


class TestLanguageRuleConsistency:
    """All agents must share the *same* language rule text (no drift)."""

    def test_all_sub_agents_share_identical_rule_prefix(self) -> None:
        rule_prefix = _LANGUAGE_RULE[:80]
        for name, agent in AGENTS_UNDER_TEST:
            instr = agent.instruction or ""
            assert rule_prefix in instr, (
                f"{name}: instruction does not contain the canonical "
                f"_LANGUAGE_RULE prefix"
            )

    def test_root_agent_contains_rule_prefix(self) -> None:
        rule_prefix = _LANGUAGE_RULE[:80]
        instr = root_agent.instruction or ""
        assert rule_prefix in instr
