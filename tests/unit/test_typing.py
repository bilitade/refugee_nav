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
Unit tests for app.app_utils.typing (Feedback model).

Tests validate Pydantic model validation, default values, and field constraints.
"""

import pytest
from pydantic import ValidationError

from app.app_utils.typing import Feedback


class TestFeedbackModel:
    """Tests for the Feedback Pydantic model."""

    def test_minimal_valid_feedback(self) -> None:
        """Feedback with only required field 'score' should be valid."""
        fb = Feedback(score=3)
        assert fb.score == 3
        assert fb.text == ""
        assert fb.log_type == "feedback"
        assert fb.service_name == "refugeenav-proto"

    def test_score_integer(self) -> None:
        """Integer score should be accepted."""
        fb = Feedback(score=5)
        assert fb.score == 5

    def test_score_float(self) -> None:
        """Float score should be accepted (int | float)."""
        fb = Feedback(score=3.5)
        assert fb.score == 3.5

    def test_text_field(self) -> None:
        """Optional text feedback should be stored correctly."""
        fb = Feedback(score=4, text="Very helpful response")
        assert fb.text == "Very helpful response"

    def test_text_none_allowed(self) -> None:
        """text=None should be valid (str | None)."""
        fb = Feedback(score=2, text=None)
        assert fb.text is None

    def test_text_defaults_to_empty_string(self) -> None:
        """When text is omitted, it should default to empty string."""
        fb = Feedback(score=1)
        assert fb.text == ""

    def test_log_type_literal_default(self) -> None:
        """log_type should always be 'feedback'."""
        fb = Feedback(score=3)
        assert fb.log_type == "feedback"

    def test_service_name_literal_default(self) -> None:
        """service_name should always be 'refugeenav-proto'."""
        fb = Feedback(score=3)
        assert fb.service_name == "refugeenav-proto"

    def test_user_id_auto_generated(self) -> None:
        """user_id should be auto-generated UUID when not provided."""
        import re

        fb = Feedback(score=3)
        uuid_pattern = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
        assert re.match(uuid_pattern, fb.user_id)

    def test_session_id_auto_generated(self) -> None:
        """session_id should be auto-generated UUID when not provided."""
        import re

        fb = Feedback(score=3)
        uuid_pattern = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
        assert re.match(uuid_pattern, fb.session_id)

    def test_explicit_user_id(self) -> None:
        """Explicit user_id should be used instead of auto-generated."""
        fb = Feedback(score=3, user_id="test-user-123")
        assert fb.user_id == "test-user-123"

    def test_explicit_session_id(self) -> None:
        """Explicit session_id should be used instead of auto-generated."""
        fb = Feedback(score=3, session_id="test-session-456")
        assert fb.session_id == "test-session-456"

    def test_unique_user_ids_per_instance(self) -> None:
        """Two instances without explicit user_id should have different UUIDs."""
        fb1 = Feedback(score=1)
        fb2 = Feedback(score=2)
        assert fb1.user_id != fb2.user_id

    def test_unique_session_ids_per_instance(self) -> None:
        """Two instances without explicit session_id should have different UUIDs."""
        fb1 = Feedback(score=1)
        fb2 = Feedback(score=2)
        assert fb1.session_id != fb2.session_id

    def test_model_dump_contains_expected_keys(self) -> None:
        """model_dump() should contain all expected keys."""
        fb = Feedback(score=4, text="Good", user_id="u1", session_id="s1")
        data = fb.model_dump()
        assert set(data.keys()) == {
            "score", "text", "log_type", "service_name", "user_id", "session_id"
        }

    def test_model_dump_values_correct(self) -> None:
        """model_dump() values should match the field values."""
        fb = Feedback(score=5, text="Excellent", user_id="uid", session_id="sid")
        data = fb.model_dump()
        assert data["score"] == 5
        assert data["text"] == "Excellent"
        assert data["log_type"] == "feedback"
        assert data["service_name"] == "refugeenav-proto"
        assert data["user_id"] == "uid"
        assert data["session_id"] == "sid"

    def test_missing_score_raises_validation_error(self) -> None:
        """Omitting 'score' should raise a Pydantic ValidationError."""
        with pytest.raises(ValidationError):
            Feedback()  # type: ignore[call-arg]

    def test_score_string_raises_validation_error(self) -> None:
        """Non-numeric score should raise a ValidationError."""
        with pytest.raises(ValidationError):
            Feedback(score="not-a-number")  # type: ignore[arg-type]
