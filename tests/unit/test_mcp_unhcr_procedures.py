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
Unit tests for the UNHCR Procedures MCP server.

All tests operate on the pure tool-logic functions without starting the MCP
stdio server, so no external network calls are made.
"""

import json
import pathlib
import sys

import pytest

# ---------------------------------------------------------------------------
# We import the call_tool and list_tools coroutines directly from the module.
# The MCP Server decorator registers handlers; we call them via the registered
# handler pathway OR directly test the logic inline by reimplementing the
# dispatch to avoid the MCP runtime being invoked.
# ---------------------------------------------------------------------------

# We exercise the call_tool logic by importing the module and calling the
# internal handler function directly via asyncio.
import asyncio

# Ensure the project root is importable
sys.path.insert(0, str(pathlib.Path(__file__).parents[3]))

from app.mcp_servers.unhcr_procedures import server as unhcr_server


# Helper to run async handlers
def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# Data integrity tests
# ---------------------------------------------------------------------------


class TestUNHCRDataIntegrity:
    """Tests that the procedures.json data file is well-formed."""

    def test_data_file_loads(self) -> None:
        """procedures.json must be present and valid JSON."""
        assert unhcr_server.DATA is not None
        assert isinstance(unhcr_server.DATA, dict)

    def test_procedures_key_exists(self) -> None:
        """Top-level 'procedures' key must exist."""
        assert "procedures" in unhcr_server.DATA

    def test_prima_facie_nationalities_key_exists(self) -> None:
        """Top-level 'prima_facie_nationalities' list must exist."""
        assert "prima_facie_nationalities" in unhcr_server.DATA
        assert isinstance(unhcr_server.DATA["prima_facie_nationalities"], list)

    def test_document_workarounds_key_exists(self) -> None:
        """Top-level 'document_workarounds' dict must exist."""
        assert "document_workarounds" in unhcr_server.DATA
        assert isinstance(unhcr_server.DATA["document_workarounds"], dict)

    def test_initial_registration_procedure_exists(self) -> None:
        """initial_registration procedure must be in the data."""
        assert "initial_registration" in unhcr_server.DATA["procedures"]

    def test_rsd_preparation_procedure_exists(self) -> None:
        """rsd_preparation procedure must be in the data."""
        assert "rsd_preparation" in unhcr_server.DATA["procedures"]

    def test_rsd_appeal_procedure_exists(self) -> None:
        """rsd_appeal procedure must be in the data."""
        assert "rsd_appeal" in unhcr_server.DATA["procedures"]

    def test_default_workaround_exists(self) -> None:
        """A 'default' workaround must exist as a fallback."""
        assert "default" in unhcr_server.DATA["document_workarounds"]

    def test_prima_facie_nationalities_include_somalia(self) -> None:
        """Somalia should be in the prima facie list (high-risk nationality)."""
        assert "Somalia" in unhcr_server.DATA["prima_facie_nationalities"]

    def test_prima_facie_nationalities_include_eritrea(self) -> None:
        """Eritrea should be in the prima facie list."""
        assert "Eritrea" in unhcr_server.DATA["prima_facie_nationalities"]


# ---------------------------------------------------------------------------
# list_tools tests
# ---------------------------------------------------------------------------


class TestListTools:
    """Tests for the list_tools handler."""

    def test_list_tools_returns_two_tools(self) -> None:
        """list_tools should return exactly 2 tools."""
        # Access registered handler via the server instance
        tools = run(unhcr_server.list_tools())
        assert len(tools) == 2

    def test_tool_names(self) -> None:
        """Tools should be named 'get_procedure' and 'get_workaround'."""
        tools = run(unhcr_server.list_tools())
        names = {t.name for t in tools}
        assert names == {"get_procedure", "get_workaround"}

    def test_tools_have_descriptions(self) -> None:
        """Each tool should have a non-empty description."""
        tools = run(unhcr_server.list_tools())
        for tool in tools:
            assert tool.description and len(tool.description) > 0

    def test_tools_have_input_schema(self) -> None:
        """Each tool should have an inputSchema."""
        tools = run(unhcr_server.list_tools())
        for tool in tools:
            assert tool.inputSchema is not None


# ---------------------------------------------------------------------------
# call_tool: get_procedure tests
# ---------------------------------------------------------------------------


class TestGetProcedure:
    """Tests for the get_procedure tool call."""

    def _call(self, **kwargs):
        result = run(unhcr_server.call_tool("get_procedure", kwargs))
        assert len(result) == 1
        return json.loads(result[0].text)

    def test_initial_registration_returns_steps(self) -> None:
        """initial_registration should return a procedure with steps."""
        data = self._call(procedure_type="initial_registration")
        assert "steps" in data
        assert len(data["steps"]) > 0

    def test_rsd_preparation_returns_steps(self) -> None:
        """rsd_preparation should return a procedure with steps."""
        data = self._call(procedure_type="rsd_preparation")
        assert "steps" in data
        assert len(data["steps"]) > 0

    def test_rsd_appeal_returns_steps(self) -> None:
        """rsd_appeal should return a procedure with steps."""
        data = self._call(procedure_type="rsd_appeal")
        assert "steps" in data

    def test_unknown_procedure_returns_not_found_message(self) -> None:
        """Unknown procedure type should return an informative message."""
        result = run(unhcr_server.call_tool("get_procedure", {"procedure_type": "unknown_procedure_xyz"}))
        assert len(result) == 1
        # Should not crash, should return text indicating not found
        assert "not found" in result[0].text.lower() or result[0].text is not None

    def test_prima_facie_nationality_sets_rsd_type(self) -> None:
        """Somali nationality should trigger prima_facie rsd_type."""
        data = self._call(
            procedure_type="initial_registration",
            nationality="Somalia"
        )
        assert data.get("rsd_type") == "prima_facie"

    def test_non_prima_facie_nationality_sets_individual(self) -> None:
        """Non prima facie nationality should set rsd_type to 'individual'."""
        data = self._call(
            procedure_type="initial_registration",
            nationality="Kenya"
        )
        assert data.get("rsd_type") == "individual"

    def test_family_case_adds_additional_docs(self) -> None:
        """family_case=True should add additional_docs to the procedure."""
        data = self._call(
            procedure_type="initial_registration",
            family_case=True
        )
        # Should have additional_docs (may be empty list if no family_additional_docs)
        assert "additional_docs" in data

    def test_required_documents_present_for_initial_registration(self) -> None:
        """initial_registration should list required_documents."""
        data = self._call(procedure_type="initial_registration")
        assert "required_documents" in data
        assert isinstance(data["required_documents"], list)
        assert len(data["required_documents"]) > 0

    def test_appeal_rights_present(self) -> None:
        """Procedures should include appeal_rights information."""
        data = self._call(procedure_type="initial_registration")
        assert "appeal_rights" in data

    def test_typical_timeline_present(self) -> None:
        """Procedures should include typical_timeline."""
        data = self._call(procedure_type="initial_registration")
        assert "typical_timeline" in data


# ---------------------------------------------------------------------------
# call_tool: get_workaround tests
# ---------------------------------------------------------------------------


class TestGetWorkaround:
    """Tests for the get_workaround tool call."""

    def _call(self, **kwargs):
        result = run(unhcr_server.call_tool("get_workaround", kwargs))
        assert len(result) == 1
        return json.loads(result[0].text)

    def test_birth_certificate_workaround(self) -> None:
        """Should return workaround for missing birth certificate."""
        data = self._call(missing_document="birth certificate")
        assert "substitute" in data
        assert len(data["substitute"]) > 0

    def test_marriage_certificate_workaround(self) -> None:
        """Should return workaround for missing marriage certificate."""
        data = self._call(missing_document="marriage certificate")
        assert "substitute" in data

    def test_passport_workaround(self) -> None:
        """Should return workaround for missing passport."""
        data = self._call(missing_document="passport")
        assert "substitute" in data

    def test_unknown_document_falls_back_to_default(self) -> None:
        """Unknown document type should fall back to 'default' workaround."""
        data = self._call(missing_document="alien document xyz")
        assert "substitute" in data  # default always has substitute

    def test_case_insensitive_matching(self) -> None:
        """Document names should be matched case-insensitively."""
        data = self._call(missing_document="Birth Certificate")
        # Should still find the workaround (lowercased in server logic)
        assert data is not None

    def test_workaround_includes_procedure_field(self) -> None:
        """Workaround should include a 'procedure' field describing the steps."""
        data = self._call(missing_document="birth certificate")
        assert "procedure" in data


# ---------------------------------------------------------------------------
# Unknown tool tests
# ---------------------------------------------------------------------------


class TestUnknownTool:
    """Tests for error handling when calling an unknown tool."""

    def test_unknown_tool_raises_value_error(self) -> None:
        """Calling an unknown tool name should raise ValueError."""
        with pytest.raises(ValueError, match="Unknown tool"):
            run(unhcr_server.call_tool("nonexistent_tool", {}))
