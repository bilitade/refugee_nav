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
Unit tests for app.app_utils.telemetry (setup_telemetry).
"""

import os

import pytest

from app.app_utils.telemetry import setup_telemetry


class TestSetupTelemetry:
    """Tests for the setup_telemetry() function."""

    def test_returns_none_when_no_bucket(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Without LOGS_BUCKET_NAME, should return None."""
        monkeypatch.delenv("LOGS_BUCKET_NAME", raising=False)
        result = setup_telemetry()
        assert result is None

    def test_returns_bucket_name_when_set(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When LOGS_BUCKET_NAME is set, should return the bucket name."""
        monkeypatch.setenv("LOGS_BUCKET_NAME", "my-test-bucket")
        result = setup_telemetry()
        assert result == "my-test-bucket"

    def test_no_content_mode_enabled_when_capture_set(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When bucket + capture var are set, OTEL env should be configured."""
        monkeypatch.setenv("LOGS_BUCKET_NAME", "my-bucket")
        monkeypatch.setenv("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "NO_CONTENT")
        setup_telemetry()
        assert (
            os.environ.get("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT")
            == "NO_CONTENT"
        )

    def test_telemetry_disabled_without_capture_var(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When capture_content is 'false', OTEL upload env should NOT be set."""
        monkeypatch.setenv("LOGS_BUCKET_NAME", "my-bucket")
        monkeypatch.setenv(
            "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "false"
        )
        monkeypatch.delenv("OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT", raising=False)
        setup_telemetry()
        # Upload format should NOT have been set automatically
        assert os.environ.get("OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT") is None

    def test_no_crash_without_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """setup_telemetry() should not raise exceptions in any env config."""
        monkeypatch.delenv("LOGS_BUCKET_NAME", raising=False)
        monkeypatch.delenv(
            "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", raising=False
        )
        # Should complete without raising
        setup_telemetry()
