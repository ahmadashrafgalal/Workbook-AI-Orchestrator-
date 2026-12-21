"""Test configuration.

Unit tests need nothing external. Integration tests (tests/integration) need a Postgres
with pgvector at TEST_DATABASE_URL; they are skipped when it is not set:

    docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm api-test
"""

import os
import tempfile

# Settings must be in place before any workbook module is imported.
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("SECRET_KEY", "unit-test-signing-key-0123456789abcdef")
os.environ.setdefault("ENCRYPTION_KEY", "unit-test-encrypt-key-0123456789abcdef")
os.environ["REDIS_URL"] = ""
os.environ["OLLAMA_BASE_URL"] = ""
os.environ["LOG_JSON"] = "false"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["STORAGE_DIR"] = tempfile.mkdtemp(prefix="workbook-test-")
if os.environ.get("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
