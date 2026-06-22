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
Unit tests for the RefugeeNav ADK agent structure.

Verifies orchestrator configuration and MCP toolset wiring without
requiring a live model connection or running MCP servers.
"""

from google.adk.tools.mcp_tool import McpToolset

from app.agent import (
    app,
    document_agent,
    document_tools,
    language_agent,
    language_tools,
    procedure_agent,
    referral_agent,
    referral_tools,
    root_agent,
    unhcr_tools,
)


class TestRootAgentStructure:
    """Tests for the RefugeeNav orchestrator agent."""

    def test_orchestrator_name(self) -> None:
        assert root_agent.name == "refugeenav_orchestrator"

    def test_orchestrator_description(self) -> None:
        assert "RefugeeNav" in (root_agent.description or "")

    def test_orchestrator_has_four_sub_agents(self) -> None:
        assert len(root_agent.sub_agents) == 4

    def test_sub_agent_names(self) -> None:
        names = {agent.name for agent in root_agent.sub_agents}
        assert names == {
            "procedure_agent",
            "document_agent",
            "language_agent",
            "referral_agent",
        }

    def test_orchestrator_instruction_covers_safety(self) -> None:
        instruction = root_agent.instruction or ""
        assert "UNHCR helpline" in instruction
        assert "not legal advice" in instruction.lower() or "No legal advice" in instruction

    def test_app_export(self) -> None:
        assert app is not None
        assert app.root_agent is root_agent
        assert app.name == "app"


class TestSubAgentToolsets:
    """Tests that each sub-agent is wired to the correct MCP toolset."""

    def test_procedure_agent_has_unhcr_tools(self) -> None:
        assert len(procedure_agent.tools) == 1
        assert isinstance(procedure_agent.tools[0], McpToolset)
        assert procedure_agent.tools[0] is unhcr_tools

    def test_document_agent_has_document_tools(self) -> None:
        assert len(document_agent.tools) == 1
        assert isinstance(document_agent.tools[0], McpToolset)
        assert document_agent.tools[0] is document_tools

    def test_language_agent_has_language_tools(self) -> None:
        assert len(language_agent.tools) == 1
        assert isinstance(language_agent.tools[0], McpToolset)
        assert language_agent.tools[0] is language_tools

    def test_referral_agent_has_referral_tools(self) -> None:
        assert len(referral_agent.tools) == 1
        assert isinstance(referral_agent.tools[0], McpToolset)
        assert referral_agent.tools[0] is referral_tools

    def test_mcp_servers_point_to_correct_scripts(self) -> None:
        toolsets = [unhcr_tools, document_tools, language_tools, referral_tools]
        expected_suffixes = [
            "unhcr_procedures/server.py",
            "document_checklist/server.py",
            "language/server.py",
            "referral_network/server.py",
        ]
        for toolset, suffix in zip(toolsets, expected_suffixes, strict=True):
            params = toolset._connection_params  # noqa: SLF001
            # Access server_params for StdioConnectionParams
            assert params.server_params.args[-1].endswith(suffix)
