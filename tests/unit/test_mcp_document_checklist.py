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
Unit tests for the Document Checklist MCP server.

Tests the generate_checklist tool logic directly (no API key required).
The read_document tool requires Gemini Vision, so it is tested with a mock.
"""

import asyncio
import json
import pathlib
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[3]))

from app.mcp_servers.document_checklist import server as checklist_server


def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# Data integrity tests
# ---------------------------------------------------------------------------


class TestChecklistDataIntegrity:
    """Tests that checklists.json is well-formed."""

    def test_data_file_loads(self) -> None:
        assert checklist_server.DATA is not None
        assert "checklists" in checklist_server.DATA

    def test_initial_registration_checklist_exists(self) -> None:
        assert "initial_registration" in checklist_server.DATA["checklists"]

    def test_rsd_preparation_checklist_exists(self) -> None:
        assert "rsd_preparation" in checklist_server.DATA["checklists"]

    def test_default_checklist_exists(self) -> None:
        assert "default" in checklist_server.DATA["checklists"]

    def test_required_documents_are_lists(self) -> None:
        for key, checklist in checklist_server.DATA["checklists"].items():
            assert isinstance(checklist.get("required_documents"), list), (
                f"'{key}' missing required_documents list"
            )

    def test_notes_are_lists(self) -> None:
        for key, checklist in checklist_server.DATA["checklists"].items():
            if "notes" in checklist:
                assert isinstance(checklist["notes"], list)


# ---------------------------------------------------------------------------
# list_tools tests
# ---------------------------------------------------------------------------


class TestListTools:
    def test_returns_two_tools(self) -> None:
        tools = run(checklist_server.list_tools())
        assert len(tools) == 2

    def test_tool_names(self) -> None:
        tools = run(checklist_server.list_tools())
        names = {t.name for t in tools}
        assert "generate_checklist" in names
        assert "read_document" in names

    def test_tools_have_descriptions(self) -> None:
        tools = run(checklist_server.list_tools())
        for t in tools:
            assert t.description and len(t.description) > 10


# ---------------------------------------------------------------------------
# call_tool: generate_checklist tests
# ---------------------------------------------------------------------------


class TestGenerateChecklist:
    def _call(self, **kwargs):
        result = run(checklist_server.call_tool("generate_checklist", kwargs))
        assert len(result) == 1
        return json.loads(result[0].text)

    def test_initial_registration_returns_checklist(self) -> None:
        data = self._call(procedure_type="initial_registration")
        assert "checklist" in data
        assert len(data["checklist"]) > 0

    def test_rsd_preparation_returns_checklist(self) -> None:
        data = self._call(procedure_type="rsd_preparation")
        assert "checklist" in data
        assert len(data["checklist"]) > 0

    def test_unknown_procedure_falls_back_to_default(self) -> None:
        data = self._call(procedure_type="unknown_xyz")
        assert "checklist" in data  # falls back to default
        assert len(data["checklist"]) > 0

    def test_family_additions_added_for_size_gt_1(self) -> None:
        single = self._call(procedure_type="initial_registration", family_size=1)
        family = self._call(procedure_type="initial_registration", family_size=3)
        # Family case should have more items
        assert len(family["checklist"]) > len(single["checklist"])

    def test_has_unhcr_card_removes_registration_items(self) -> None:
        without_card = self._call(
            procedure_type="initial_registration", has_unhcr_card=False
        )
        with_card = self._call(
            procedure_type="initial_registration", has_unhcr_card=True
        )
        # Items with "registration" should be filtered out when card is held
        card_items_with_registration = [
            i for i in with_card["checklist"] if "registration" in i.lower()
        ]
        assert len(card_items_with_registration) == 0

    def test_procedure_field_matches_input(self) -> None:
        data = self._call(procedure_type="rsd_preparation")
        assert data["procedure"] == "rsd_preparation"

    def test_language_field_returned(self) -> None:
        data = self._call(procedure_type="initial_registration", language="so")
        assert data["language"] == "so"

    def test_language_defaults_to_en(self) -> None:
        data = self._call(procedure_type="initial_registration")
        assert data["language"] == "en"

    def test_notes_returned(self) -> None:
        data = self._call(procedure_type="initial_registration")
        assert "notes" in data
        assert isinstance(data["notes"], list)

    def test_deadline_returned(self) -> None:
        data = self._call(procedure_type="initial_registration")
        assert "deadline" in data


# ---------------------------------------------------------------------------
# call_tool: read_document tests (mocked)
# ---------------------------------------------------------------------------


class TestReadDocument:
    def test_missing_api_key_returns_fallback(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Without API key, should return a graceful fallback message."""
        monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
        result = run(
            checklist_server.call_tool(
                "read_document",
                {"image_base64": "dGVzdA==", "procedure_context": "rsd_preparation"},
            )
        )
        assert len(result) == 1
        data = json.loads(result[0].text)
        assert "validity_notes" in data or "document_type" in data

    def test_unknown_tool_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="Unknown tool"):
            run(checklist_server.call_tool("nonexistent", {}))
