"""Offline checks. The tests never connect to your Supabase or Gemini project."""

import os
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
from fastapi import HTTPException
from fastapi.testclient import TestClient

os.environ.update(
    SUPABASE_URL="https://test.example.org", SUPABASE_PUBLISHABLE_KEY="test", GEMINI_API_KEY="test"
)
from app.dependencies import get_current_user, get_supabase_client
from app.schemas.auth import SignUpRequest
from app.services import gemini
from app.services.pdf import extract_pages, make_chunks
from main import app

UID = "11111111-1111-1111-1111-111111111111"
API = "/api/v1"


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()
        self.client = TestClient(app)
        app.dependency_overrides[get_supabase_client] = lambda: self.db
        self.addCleanup(app.dependency_overrides.clear)
        self.addCleanup(self.client.close)

    def login(self, role="employee"):
        app.dependency_overrides[get_current_user] = lambda: {"id": UID, "role": role}

    def test_signup_preserves_password(self):
        request = SignUpRequest(
            name="  Demo  ", email="test@example.com", password="  password  ", role="admin"
        )
        self.assertEqual(request.name, "Demo")
        self.assertEqual(request.password.get_secret_value(), "  password  ")
        self.assertNotIn("role", request.model_dump())

    def test_signup_creates_employee_profile(self):
        user = SimpleNamespace(id=UID, email="test@example.com")
        self.db.auth.sign_up.return_value = SimpleNamespace(
            user=user, session=SimpleNamespace(access_token="new-token")
        )
        r = self.client.post(
            API + "/auth/signup",
            json={
                "name": "Demo",
                "email": user.email,
                "password": "test-password",
                "role": "admin",
            },
        )
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["role"], "employee")
        self.db.postgrest.auth.assert_called_once_with("new-token")
        self.db.table().upsert.assert_called_once_with(
            {"id": UID, "email": user.email, "name": "Demo"},
            on_conflict="id",
            ignore_duplicates=True,
        )

    def test_retry_missing_profile(self):
        user = SimpleNamespace(id=UID, email="test@example.com", user_metadata={"name": "Demo"})
        self.db.auth.get_user.return_value.user = user
        profile = {"id": UID, "role": "employee", "name": "Demo"}
        self.db.table().select().eq().execute.side_effect = [
            SimpleNamespace(data=[]),
            SimpleNamespace(data=[profile]),
        ]
        self.assertEqual(get_current_user(self.db, "token"), profile)
        self.db.table().upsert.assert_called_once()

    def test_existing_admin_is_unchanged(self):
        self.db.auth.get_user.return_value.user.id = UID
        self.db.table().select().eq().execute().data = [{"id": UID, "role": "admin"}]
        self.assertEqual(get_current_user(self.db, "token")["role"], "admin")
        self.db.table().upsert.assert_not_called()

    def test_edit_includes_utc_timestamp(self):
        self.login("admin")
        self.db.table().update().eq().execute().data = [{"id": UID, "title": "Travel"}]
        r = self.client.patch(f"{API}/documents/{UID}", json={"title": "Travel"})
        self.assertEqual(r.status_code, 200)
        changes = self.db.table().update.call_args.args[0]
        self.assertEqual(
            datetime.fromisoformat(changes["updated_at"]).utcoffset().total_seconds(), 0
        )

    def test_scope(self):
        paths = app.openapi()["paths"]
        self.assertEqual(sum(len(ops) for ops in paths.values()), 20)
        self.assertIn("get", paths[API + "/auth/me"])

    def test_missing_token(self):
        r = self.client.get(API + "/documents")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["error"]["code"], "UNAUTHORIZED")

    def test_employee_cannot_manage_users(self):
        self.login()
        self.assertEqual(self.client.get(API + "/users").status_code, 403)

    def test_admin_cannot_demote_self(self):
        self.login("admin")
        r = self.client.patch(f"{API}/users/{UID}/role", json={"role": "employee"})
        self.assertEqual(r.status_code, 403)
        self.db.rpc.assert_not_called()

    def test_missing_conversation(self):
        self.login()
        self.db.table().select().eq().eq().execute().data = []
        r = self.client.post(API + "/chat", json={"conversation_id": UID, "question": "Why?"})
        self.assertEqual(r.status_code, 404)

    def test_conversation_turn(self):
        self.login()
        self.db.table().insert().execute().data = [{"id": UID, "role": "assistant"}]
        with patch("app.services.chat.search", return_value=[]):
            r = self.client.post(API + "/chat", json={"question": "Unknown?"})
        self.assertEqual(r.json()["answer"], gemini.FALLBACK)
        self.assertEqual(r.json()["sources"], [])
        saved = self.db.table().insert.call_args.args[0]
        self.assertEqual([m["role"] for m in saved], ["user", "assistant"])

    def test_empty_search_skips_gemini(self):
        self.login()
        self.db.table().select().eq().limit().execute().data = []
        with patch("httpx.post") as post:
            r = self.client.post(API + "/search", json={"query": "leave"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), [])
        post.assert_not_called()
        self.db.rpc.assert_not_called()

    def test_empty_filtered_search(self):
        self.login()
        docs = self.db.table().select().eq()
        docs.eq().eq().limit().execute().data = []
        with patch.object(gemini, "embed") as embed:
            r = self.client.post(API + "/search", json={
                "query": "leave", "document_id": UID, "category": "HR"
            })
        docs.eq.assert_called_with("category", "HR")
        docs.eq().eq.assert_called_with("id", UID)
        self.assertEqual(r.json(), [])
        embed.assert_not_called()

    def test_populated_search_still_matches_vectors(self):
        self.login()
        self.db.table().select().eq().limit().execute().data = [{"id": UID}]
        self.db.rpc().execute().data = [{"document_id": UID}]
        with patch.object(gemini, "embed", return_value=[[1.0] * 768]) as embed:
            r = self.client.post(API + "/search", json={"query": "leave"})
        self.assertEqual(r.json(), [{"document_id": UID}])
        self.assertEqual(self.db.rpc.call_args.args[0], "match_chunks")
        embed.assert_called_once()

    def test_failed_embedding_logs_only_status(self):
        self.login()
        self.db.table().select().eq().limit().execute().data = [{"id": UID}]
        failed = httpx.Response(429, text="private response", request=httpx.Request(
            "POST", "https://example.com/private-key"
        ))
        with patch("time.sleep"), patch("httpx.post", return_value=failed) as post, self.assertLogs(
            "app.services.gemini", level="WARNING"
        ) as logs:
            r = self.client.post(API + "/search", json={"query": "private query"})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(post.call_count, 3)
        self.assertIn("batchEmbedContents attempt 3/3 failed: HTTP 429", logs.output[-1])
        self.assertNotIn("private", str(logs.output) + r.text)

    def test_search_limit(self):
        self.login()
        r = self.client.post(API + "/search", json={"query": "travel", "top_k": 21})
        self.assertEqual(r.status_code, 422)

    def test_combined_request_limit(self):
        self.login("admin")
        files = [("files", ("a.pdf", b"x" * 2_000_000)), ("files", ("b.pdf", b"x" * 2_000_000))]
        r = self.client.post(API + "/documents", data={"category": "HR"}, files=files)
        self.assertEqual(r.status_code, 413)
        self.assertEqual(r.json()["error"]["code"], "REQUEST_TOO_LARGE")

    def test_fake_pdf(self):
        self.login("admin")
        r = self.client.post(
            API + "/documents", data={"category": "HR"}, files={"files": ("a.pdf", b"plain")}
        )
        self.assertEqual(r.status_code, 400)
        self.db.table.assert_not_called()

    def test_secret_not_in_validation_error(self):
        r = self.client.post(API + "/auth/signup", json={"password": "private"})
        self.assertEqual(r.status_code, 422)
        self.assertNotIn("private", r.text)


class PipelineTests(unittest.TestCase):
    def test_pdf_rejection(self):
        for content in [b"", b"plain", b"%PDF-incomplete", b"%PDF-broken\n%%EOF"]:
            with self.assertRaises(HTTPException):
                extract_pages(content)

    def test_chunk_overlap_and_page(self):
        chunks = make_chunks(["", "X" * 2000])
        self.assertEqual([row["page"] for row in chunks], [2, 2])
        self.assertEqual(len(chunks[1]["content"]), 380)

    def test_no_evidence(self):
        self.assertEqual(gemini.answer("Anything?", [], []), (gemini.FALLBACK, []))

    def test_invalid_citation(self):
        fake = gemini.Answer(answer="Guess", references=[2])
        with patch.object(gemini, "call_gemini", return_value=fake):
            self.assertEqual(
                gemini.answer("Why?", [], [{"title": "A", "content": "B"}]), (gemini.FALLBACK, [])
            )

    def test_gemini_retries(self):
        with (
            patch("time.sleep"),
            patch("httpx.post", side_effect=httpx.ReadTimeout("offline")) as post,
        ):
            with self.assertRaises(HTTPException) as error:
                gemini.embed(["Example"])
            self.assertEqual(error.exception.status_code, 503)
            self.assertEqual(post.call_count, 3)
