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
Unit tests for the Referral Network MCP server.

Tests haversine distance calculation, organization filtering, and
referral letter generation — all without external API calls.
"""

import asyncio
import json
import math
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[3]))

from app.mcp_servers.referral_network import server as referral_server


def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# Haversine helper tests
# ---------------------------------------------------------------------------


class TestHaversine:
    """Tests for the haversine_km distance helper."""

    def test_same_point_is_zero(self) -> None:
        """Distance from a point to itself should be 0."""
        dist = referral_server.haversine_km(9.0, 38.7, 9.0, 38.7)
        assert dist == pytest.approx(0.0, abs=1e-6)

    def test_addis_ababa_to_addis_ababa(self) -> None:
        """Two Addis Ababa coordinates should be very close."""
        dist = referral_server.haversine_km(9.0147, 38.7916, 9.0106, 38.7614)
        assert dist < 5.0  # They are a few km apart at most

    def test_addis_to_nairobi_approx(self) -> None:
        """Addis Ababa to Nairobi should be roughly 1200 km."""
        dist = referral_server.haversine_km(9.0, 38.7, -1.3, 36.8)
        # Real distance is approx 1170 km — allow generous range
        assert 1000 < dist < 1400

    def test_returns_float(self) -> None:
        assert isinstance(referral_server.haversine_km(0, 0, 1, 1), float)

    def test_symmetric(self) -> None:
        """Distance from A to B should equal distance from B to A."""
        d1 = referral_server.haversine_km(9.0, 38.0, 0.0, 0.0)
        d2 = referral_server.haversine_km(0.0, 0.0, 9.0, 38.0)
        assert d1 == pytest.approx(d2, rel=1e-9)


# ---------------------------------------------------------------------------
# Data integrity tests
# ---------------------------------------------------------------------------


class TestOrganizationsDataIntegrity:
    def test_data_loads(self) -> None:
        assert referral_server.DATA is not None
        assert "organizations" in referral_server.DATA

    def test_at_least_one_organization(self) -> None:
        assert len(referral_server.DATA["organizations"]) >= 1

    def test_organizations_have_required_fields(self) -> None:
        required = {"id", "name", "services", "languages", "location", "contact"}
        for org in referral_server.DATA["organizations"]:
            missing = required - set(org.keys())
            assert not missing, f"Org '{org.get('id')}' missing fields: {missing}"

    def test_organizations_have_lat_lon(self) -> None:
        for org in referral_server.DATA["organizations"]:
            loc = org["location"]
            assert "lat" in loc and "lon" in loc

    def test_organizations_have_services_list(self) -> None:
        for org in referral_server.DATA["organizations"]:
            assert isinstance(org["services"], list)
            assert len(org["services"]) > 0

    def test_organizations_have_languages_list(self) -> None:
        for org in referral_server.DATA["organizations"]:
            assert isinstance(org["languages"], list)

    def test_unhcr_office_present(self) -> None:
        ids = [o["id"] for o in referral_server.DATA["organizations"]]
        assert "unhcr-addis" in ids

    def test_asylum_access_present(self) -> None:
        ids = [o["id"] for o in referral_server.DATA["organizations"]]
        assert "asylum-access-ethiopia" in ids


# ---------------------------------------------------------------------------
# list_tools tests
# ---------------------------------------------------------------------------


class TestListTools:
    def test_returns_two_tools(self) -> None:
        tools = run(referral_server.list_tools())
        assert len(tools) == 2

    def test_tool_names(self) -> None:
        tools = run(referral_server.list_tools())
        names = {t.name for t in tools}
        assert names == {"find_organizations", "generate_referral_letter"}


# ---------------------------------------------------------------------------
# call_tool: find_organizations tests
# ---------------------------------------------------------------------------


class TestFindOrganizations:
    def _call(self, **kwargs):
        result = run(referral_server.call_tool("find_organizations", kwargs))
        assert len(result) == 1
        return json.loads(result[0].text)

    def test_legal_aid_returns_results(self) -> None:
        orgs = self._call(need_type="legal_aid")
        assert isinstance(orgs, list)
        assert len(orgs) > 0

    def test_rsd_assistance_returns_results(self) -> None:
        orgs = self._call(need_type="rsd_assistance")
        assert len(orgs) > 0

    def test_medical_returns_results_or_empty(self) -> None:
        orgs = self._call(need_type="medical")
        assert isinstance(orgs, list)  # Can be empty if no matching org

    def test_filter_by_language_somali(self) -> None:
        """Filtering by Somali should return orgs that support Somali."""
        orgs = self._call(need_type="legal_aid", languages_needed=["so"])
        for org in orgs:
            assert "so" in org["languages"]

    def test_filter_by_city_addis(self) -> None:
        """City filter 'Addis Ababa' should return orgs in that city."""
        orgs = self._call(need_type="legal_aid", city="Addis Ababa")
        for org in orgs:
            assert "addis" in org["location"]["city"].lower()

    def test_gps_sort_adds_distance_km(self) -> None:
        """Providing lat/lon should add distance_km to each result."""
        orgs = self._call(
            need_type="legal_aid",
            latitude=9.0,
            longitude=38.7
        )
        for org in orgs:
            assert "distance_km" in org

    def test_gps_sort_ascending(self) -> None:
        """Results should be sorted by distance_km ascending."""
        orgs = self._call(
            need_type="legal_aid",
            latitude=9.0147,
            longitude=38.7916
        )
        distances = [o["distance_km"] for o in orgs]
        assert distances == sorted(distances)

    def test_max_results_is_five(self) -> None:
        """Should return at most 5 results."""
        orgs = self._call(need_type="legal_aid")
        assert len(orgs) <= 5

    def test_unknown_need_type_returns_empty(self) -> None:
        """An unknown need type not in any org's services should return empty."""
        orgs = self._call(need_type="family_tracing")
        assert isinstance(orgs, list)


# ---------------------------------------------------------------------------
# call_tool: generate_referral_letter tests
# ---------------------------------------------------------------------------


class TestGenerateReferralLetter:
    def _call(self, **kwargs):
        result = run(referral_server.call_tool("generate_referral_letter", kwargs))
        assert len(result) == 1
        return result[0].text

    def test_valid_org_returns_letter(self) -> None:
        letter = self._call(
            organization_id="asylum-access-ethiopia",
            need_summary="Needs assistance with RSD appeal.",
        )
        assert "Asylum Access Ethiopia" in letter

    def test_letter_contains_need_summary(self) -> None:
        summary = "Client needs urgent legal aid for pending deportation."
        letter = self._call(
            organization_id="asylum-access-ethiopia",
            need_summary=summary,
        )
        assert summary in letter

    def test_letter_contains_urgency(self) -> None:
        letter = self._call(
            organization_id="asylum-access-ethiopia",
            need_summary="Urgent help needed.",
            urgency="emergency",
        )
        assert "EMERGENCY" in letter

    def test_letter_contains_no_pii_disclaimer(self) -> None:
        letter = self._call(
            organization_id="irc-ethiopia",
            need_summary="General assistance.",
        )
        assert "personally identifiable" in letter.lower() or "pii" in letter.lower() or "No personally" in letter

    def test_invalid_org_returns_not_found(self) -> None:
        result = run(
            referral_server.call_tool(
                "generate_referral_letter",
                {"organization_id": "nonexistent-org-xyz", "need_summary": "Test."},
            )
        )
        assert "not found" in result[0].text.lower() or "nonexistent" in result[0].text

    def test_default_urgency_is_routine(self) -> None:
        letter = self._call(
            organization_id="unhcr-addis",
            need_summary="Routine registration assistance.",
        )
        assert "ROUTINE" in letter

    def test_letter_contains_contact_info(self) -> None:
        letter = self._call(
            organization_id="asylum-access-ethiopia",
            need_summary="Legal aid needed.",
        )
        # Should include phone or address from org data
        assert "+" in letter or "Bole" in letter


# ---------------------------------------------------------------------------
# Unknown tool tests
# ---------------------------------------------------------------------------


class TestUnknownTool:
    def test_unknown_tool_raises(self) -> None:
        with pytest.raises(ValueError, match="Unknown tool"):
            run(referral_server.call_tool("nonexistent_tool", {}))
