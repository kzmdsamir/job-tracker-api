"""Test environment: explicit test env + dedicated non-production secret.

Set before any test module imports app.security, so production fail-closed
JWT validation never depends on a developer/CI shell secret.
"""

import os

os.environ["APP_ENV"] = "test"
os.environ.setdefault(
    "JWT_SECRET", "test-only-jwt-secret-at-least-32-characters"
)
