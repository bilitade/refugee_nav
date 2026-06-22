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
Root conftest.py — loads .env into the environment before any test runs.

This allows integration and unit tests to pick up GOOGLE_API_KEY without
the developer needing to export env vars manually.
"""
import os
import pathlib


def _load_env_file(env_path: pathlib.Path) -> None:
    """Parse a simple KEY=VALUE .env file and set missing env vars."""
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        # Don't overwrite existing env vars (lets CI inject its own secrets)
        if key and key not in os.environ:
            os.environ[key] = value


# Load from app/.env (primary location for local development)
_load_env_file(
    pathlib.Path(__file__).parent / "app" / ".env"
)
