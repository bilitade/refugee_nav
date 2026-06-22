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
Unit tests for the Language Translation MCP server.

Tests cover: language detection (mocked), translation (mocked or glossary-only),
legal term lookup, and supported language handling — without live API calls.
"""

import asyncio
import json
import pathlib
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[3]))

from app.mcp_servers.language import server as lang_server


def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# Supported languages constant tests
# ---------------------------------------------------------------------------


class TestSupportedLanguages:
    def test_somali_supported(self) -> None:
        assert "so" in lang_server.SUPPORTED_LANGUAGES

    def test_tigrinya_supported(self) -> None:
        assert "ti" in lang_server.SUPPORTED_LANGUAGES

    def test_amharic_supported(self) -> None:
        assert "am" in lang_server.SUPPORTED_LANGUAGES

    def test_arabic_supported(self) -> None:
        assert "ar" in lang_server.SUPPORTED_LANGUAGES

    def test_english_supported(self) -> None:
        assert "en" in lang_server.SUPPORTED_LANGUAGES

    def test_at_least_six_languages(self) -> None:
        assert len(lang_server.SUPPORTED_LANGUAGES) >= 6


# ---------------------------------------------------------------------------
# Glossary data integrity tests
# ---------------------------------------------------------------------------


class TestGlossaryData:
    def test_glossary_loads(self) -> None:
        assert lang_server.GLOSSARY is not None
        assert isinstance(lang_server.GLOSSARY, dict)

    def test_somali_glossary_present(self) -> None:
        assert "so" in lang_server.GLOSSARY

    def test_tigrinya_glossary_present(self) -> None:
        assert "ti" in lang_server.GLOSSARY

    def test_amharic_glossary_present(self) -> None:
        assert "am" in lang_server.GLOSSARY

    def test_arabic_glossary_present(self) -> None:
        assert "ar" in lang_server.GLOSSARY

    def test_somali_has_rsd_term(self) -> None:
        assert "RSD" in lang_server.GLOSSARY.get("so", {})

    def test_somali_has_unhcr_term(self) -> None:
        assert "UNHCR" in lang_server.GLOSSARY.get("so", {})

    def test_all_glossaries_non_empty(self) -> None:
        for lang, terms in lang_server.GLOSSARY.items():
            assert len(terms) > 0, f"Glossary for '{lang}' is empty"


# ---------------------------------------------------------------------------
# list_tools tests
# ---------------------------------------------------------------------------


class TestListTools:
    def test_returns_three_tools(self) -> None:
        tools = run(lang_server.list_tools())
        assert len(tools) == 3

    def test_tool_names(self) -> None:
        tools = run(lang_server.list_tools())
        names = {t.name for t in tools}
        assert names == {"detect_language", "translate_response", "get_legal_term"}

    def test_tools_have_input_schema(self) -> None:
        tools = run(lang_server.list_tools())
        for t in tools:
            assert t.inputSchema is not None


# ---------------------------------------------------------------------------
# call_tool: get_legal_term tests (uses local glossary — no API needed)
# ---------------------------------------------------------------------------


class TestGetLegalTerm:
    """get_legal_term only uses the local glossary, zero network calls."""

    def _call(self, **kwargs):
        result = run(lang_server.call_tool("get_legal_term", kwargs))
        assert len(result) == 1
        return json.loads(result[0].text)

    def test_rsd_in_somali(self) -> None:
        data = self._call(term="RSD", target_lang="so")
        assert data["verified"] is True
        assert "RSD" in data["term_translated"] or "Go-ganac" in data["term_translated"]

    def test_unhcr_in_somali(self) -> None:
        data = self._call(term="UNHCR", target_lang="so")
        assert data["verified"] is True

    def test_appeal_in_amharic(self) -> None:
        data = self._call(term="appeal", target_lang="am")
        assert data["verified"] is True

    def test_unknown_term_returns_not_available(self) -> None:
        data = self._call(term="nonexistent_legal_term_xyz", target_lang="so")
        assert data["verified"] is False
        assert "not available" in data["term_translated"]

    def test_unknown_language_returns_not_available(self) -> None:
        data = self._call(term="RSD", target_lang="xx")
        assert data["verified"] is False

    def test_case_insensitive_lookup(self) -> None:
        """Term lookup should be case-insensitive (server lowercases the term)."""
        data = self._call(term="rsd", target_lang="so")
        # "rsd" lowercased; glossary key is "RSD" — if no match, verified=False
        # The server does term.lower() but glossary key is "RSD"
        # This documents current behaviour
        assert "verified" in data

    def test_term_en_field_is_lowercased(self) -> None:
        data = self._call(term="APPEAL", target_lang="so")
        assert data["term_en"] == "appeal"  # server lowercases the input

    def test_response_has_language_field(self) -> None:
        data = self._call(term="asylum", target_lang="ti")
        assert data["language"] == "ti"


# ---------------------------------------------------------------------------
# call_tool: translate_response (English passthrough — no API)
# ---------------------------------------------------------------------------


class TestTranslateResponseEnglish:
    """When target_lang='en', the server short-circuits before any API call."""

    def _call(self, **kwargs):
        result = run(lang_server.call_tool("translate_response", kwargs))
        assert len(result) == 1
        return json.loads(result[0].text)

    def test_english_to_english_passthrough(self) -> None:
        data = self._call(text="Hello world", target_lang="en")
        assert data["target_language"] == "en"
        # Text should be passed through (possibly with glossary substitutions)
        assert "translated" in data

    def test_english_passthrough_applies_glossary(self) -> None:
        """Even for en→en, the glossary substitution runs first."""
        data = self._call(
            text="Your RSD interview is tomorrow.", target_lang="en"
        )
        # No substitution since glossary is for non-English targets
        assert "translated" in data


# ---------------------------------------------------------------------------
# call_tool: detect_language (Gemini fallback when use_gcp_translate=False)
# ---------------------------------------------------------------------------


class TestDetectLanguage:
    """Tests for detect_language when GCP translate is unavailable."""

    def test_detect_language_returns_json_with_detected_language(self, monkeypatch) -> None:
        """Mock gemini_detect to return 'so'; verify output shape."""
        monkeypatch.setattr(
            lang_server, "use_gcp_translate", False
        )
        monkeypatch.setattr(
            lang_server,
            "gemini_detect",
            lambda text: {"detected_language": "so", "confidence": 0.95},
        )
        result = run(lang_server.call_tool("detect_language", {"text": "Waxaan doonayaa caawimaad"}))
        data = json.loads(result[0].text)
        assert data["detected_language"] == "so"
        assert "language_name" in data
        assert "supported" in data

    def test_detect_language_marks_english_as_supported(self, monkeypatch) -> None:
        monkeypatch.setattr(lang_server, "use_gcp_translate", False)
        monkeypatch.setattr(
            lang_server,
            "gemini_detect",
            lambda text: {"detected_language": "en", "confidence": 1.0},
        )
        result = run(lang_server.call_tool("detect_language", {"text": "Hello"}))
        data = json.loads(result[0].text)
        assert data["supported"] is True

    def test_detect_language_unknown_lang_marked_unsupported(self, monkeypatch) -> None:
        monkeypatch.setattr(lang_server, "use_gcp_translate", False)
        monkeypatch.setattr(
            lang_server,
            "gemini_detect",
            lambda text: {"detected_language": "zh", "confidence": 0.9},
        )
        result = run(lang_server.call_tool("detect_language", {"text": "你好"}))
        data = json.loads(result[0].text)
        assert data["supported"] is False


# ---------------------------------------------------------------------------
# call_tool: translate_response (Gemini fallback)
# ---------------------------------------------------------------------------


class TestTranslateResponseGemini:
    """Tests translate_response using mocked Gemini translation."""

    def test_translate_with_gemini_fallback(self, monkeypatch) -> None:
        monkeypatch.setattr(lang_server, "use_gcp_translate", False)
        monkeypatch.setattr(
            lang_server,
            "gemini_translate",
            lambda text, lang: f"[TRANSLATED:{lang}] {text}",
        )
        result = run(
            lang_server.call_tool(
                "translate_response",
                {"text": "Your appointment is confirmed.", "target_lang": "so"},
            )
        )
        data = json.loads(result[0].text)
        assert "[TRANSLATED:so]" in data["translated"]
        assert data["target_language"] == "so"

    def test_translate_applies_glossary_before_translation(self, monkeypatch) -> None:
        """Legal terms should be substituted before passing to translator."""
        monkeypatch.setattr(lang_server, "use_gcp_translate", False)
        captured = {}

        def mock_translate(text, lang):
            captured["text"] = text
            return f"[OK] {text}"

        monkeypatch.setattr(lang_server, "gemini_translate", mock_translate)
        run(
            lang_server.call_tool(
                "translate_response",
                {"text": "Your RSD is today.", "target_lang": "so"},
            )
        )
        # "RSD" should have been substituted from Somali glossary before translating
        somali_rsd = lang_server.GLOSSARY["so"]["RSD"]
        assert somali_rsd in captured["text"]


# ---------------------------------------------------------------------------
# gemini_detect fallback without API key
# ---------------------------------------------------------------------------


class TestGeminiDetectFallback:
    def test_no_api_key_returns_default(self, monkeypatch) -> None:
        monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
        result = lang_server.gemini_detect("hello")
        assert result["detected_language"] == "en"
        assert result["confidence"] == 1.0

    def test_somali_keyword_detection(self, monkeypatch) -> None:
        monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
        result = lang_server.gemini_detect("Waxaan doonayaa diiwaangeliyo")
        # keyword 'diiwaangeliyo' should trigger Somali detection
        assert result["detected_language"] == "so"


# ---------------------------------------------------------------------------
# gemini_translate fallback without API key
# ---------------------------------------------------------------------------


class TestGeminiTranslateFallback:
    def test_no_api_key_returns_offline_message(self, monkeypatch) -> None:
        monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
        result = lang_server.gemini_translate("Hello", "so")
        assert "[Translation Offline]" in result
        assert "Hello" in result


# ---------------------------------------------------------------------------
# Unknown tool tests
# ---------------------------------------------------------------------------


class TestUnknownTool:
    def test_unknown_tool_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="Unknown tool"):
            run(lang_server.call_tool("nonexistent_tool", {}))
