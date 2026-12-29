"""Exercise actual log formatting with simulated provider responses."""

import io
import logging
import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient

os.environ.update(
    SUPABASE_URL="https://test.example.org",
    SUPABASE_PUBLISHABLE_KEY="test",
    GEMINI_API_KEY="test",
    LOG_LEVEL="INFO",
)

from app.config.logging import configure_logging, request_id
from app.dependencies import get_current_user, get_supabase_client
from main import app


class LoggingTests(unittest.TestCase):
    def setUp(self):
        self.stream = io.StringIO()
        self.logger = logging.getLogger("app")
        previous = self.logger.handlers, self.logger.level
        self.addCleanup(setattr, self.logger, "handlers", previous[0])
        self.addCleanup(self.logger.setLevel, previous[1])
        configure_logging("DEBUG")
        self.logger.handlers[0].setStream(self.stream)
        self.db = MagicMock()
        app.dependency_overrides[get_supabase_client] = lambda: self.db
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_request_id_and_sensitive_inputs(self):
        r = self.client.post(
            "/api/v1/auth/signup?query=private-query",
            headers={"Authorization": "Bearer private-token", "X-Request-ID": "private-user-id"},
            json={"email": "private-email@example.com", "password": "private-pw"},
        )
        self.assertEqual(r.status_code, 422)
        lines = self.stream.getvalue()
        self.assertIn(f"[{r.headers['X-Request-ID']}]", lines)
        self.assertIn("POST /api/v1/auth/signup status=422", lines)
        self.assertIn("duration_ms=", lines)
        self.assertNotIn("private-", lines)
        self.assertEqual(request_id.get(), "-")

    def test_batch_upload_logs_provider_reason_without_content(self):
        app.dependency_overrides[get_current_user] = lambda: {"role": "admin", "id": "admin"}
        self.db.table().select().eq().execute().data = []
        self.db.table().insert().execute().data = [{"id": "abc", "title": "private-title"}]
        provider = httpx.Response(
            403,
            json={
                "error": {
                    "status": "PERMISSION_DENIED",
                    "message": "private-message",
                    "details": [
                        {"reason": "API_KEY_SERVICE_BLOCKED"},
                        {"reason": "private-detail"},
                    ],
                }
            },
            request=httpx.Request("POST", "https://example.org/?key=private-key"),
        )
        files = [("files", (f"private-{n}.pdf", b"private-bytes")) for n in range(4)]
        with (
            patch("app.services.documents.extract_pages", return_value=["private-content"]),
            patch("httpx.post", return_value=provider),
            patch("time.sleep"),
        ):
            r = self.client.post("/api/v1/documents", data={"category": "HR"}, files=files)
        self.assertEqual(r.status_code, 201)
        self.assertEqual([item["status_code"] for item in r.json()], [503] * 4)
        lines = self.stream.getvalue()
        self.assertEqual(
            lines.count("attempt 3/3 failed: HTTP 403 PERMISSION_DENIED API_KEY_SERVICE_BLOCKED"), 4
        )
        self.assertIn("Upload failed file=4/4 status=503", lines)
        self.assertNotIn("private-", lines)
        self.assertTrue(all(r.headers["X-Request-ID"] in line for line in lines.splitlines()))
        self.assertNotIn("PERMISSION_DENIED", r.text)

    def test_unexpected_error_stays_private(self):
        self.db.rpc.side_effect = RuntimeError("private-database-detail")
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 503)
        self.assertIn("error=RuntimeError", self.stream.getvalue())
        self.assertNotIn("private-", self.stream.getvalue() + r.text)

    def test_level_and_no_duplicate_output(self):
        configure_logging("WARNING")
        self.logger.handlers[0].setStream(self.stream)
        self.db.rpc().execute.return_value = SimpleNamespace(data=1)
        successful = self.client.get("/health")
        failed = self.client.get("/api/v1/documents")
        self.assertNotEqual(successful.headers["X-Request-ID"], failed.headers["X-Request-ID"])
        self.assertNotIn("GET /health", self.stream.getvalue())
        self.assertEqual(self.stream.getvalue().count("status=401"), 1)
