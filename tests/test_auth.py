import secrets
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from course import config
from review import auth, knowledge, market, settings
from review.api import app, web_port


class AccountTests(unittest.TestCase):
    def setUp(self):
        fixtures = ExitStack()
        self.addCleanup(fixtures.close)
        runtime = Path(fixtures.enter_context(tempfile.TemporaryDirectory()))
        fixtures.enter_context(patch.object(settings, "RUNTIME", runtime))
        fixtures.enter_context(patch.object(market, "RUNTIME", runtime))
        self.client = fixtures.enter_context(TestClient(app))
        self.password = secrets.token_urlsafe(24)
        self.form = {"username": "reader", "password": self.password, "confirm_password": self.password}

    def signed_in(self, name):
        reply = self.client.post("/auth/login", json={"username": name, "password": self.password})
        self.assertEqual(reply.status_code, 200, reply.text)
        return {"Authorization": "Bearer " + reply.json()["access_token"]}

    def reader(self):
        reply = self.client.post("/auth/register", json=self.form)
        self.assertEqual(reply.status_code, 201, reply.text)
        return reply.json()["id"], self.signed_in("reader")

    def admin(self):
        user = auth.create_first_admin("owner", self.password, self.password)
        return user["id"], self.signed_in("owner")

    def role(self, headers, target, role):
        return self.client.patch(f"/admin/users/{target}/role", headers=headers, json={"role": role})

    def test_classroom_vue_can_submit_authenticated_requests_from_the_review_page(self):
        headers = {"Access-Control-Request-Method": "POST",
                   "Access-Control-Request-Headers": "authorization,content-type"}
        for host in ("localhost", "127.0.0.1"):
            origin = f"http://{host}:{web_port}"
            response = self.client.options("/ask", headers={**headers, "Origin": origin})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["access-control-allow-origin"], origin)
        response = self.client.options("/ask", headers={**headers, "Origin": "https://example.org"})
        self.assertNotIn("access-control-allow-origin", response.headers)

    def test_public_registration_password_storage_and_session_lifecycle(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        for url in ("/snapshot", "/market?day=2026-09-01", "/evaluation", "/backtest",
                    "/documents?as_of=2026-11-03", "/documents/sample/original", "/admin/users"):
            self.assertEqual(self.client.get(url).status_code, 401, url)
        self.assertEqual(self.client.post("/auth/register", json={**self.form, "role":"admin"}).status_code, 422)
        self.assertEqual(self.client.post("/auth/register", json={**self.form, "confirm_password":""}).status_code, 422)
        uid, headers = self.reader()
        self.assertEqual(self.client.post("/auth/register", json=self.form).status_code, 409)
        self.assertEqual(self.client.post("/auth/login", json={"username":"reader", "password":"wrong"}).status_code, 401)
        self.assertEqual(self.client.get("/auth/me", headers=headers).json(), {"id": uid, "username":"reader", "role":"viewer"})
        with settings.database() as conn:
            stored = conn.execute("SELECT password_hash FROM auth_users WHERE id=?", (uid,)).fetchone()[0]
            digest = conn.execute("SELECT digest FROM auth_sessions WHERE user_id=?", (uid,)).fetchone()[0]
        self.assertTrue(stored.startswith("$argon2id$"))
        self.assertTrue(auth.PASSWORDS.verify(self.password, stored))
        self.assertNotIn(digest, headers["Authorization"])
        self.assertEqual(self.client.post("/auth/logout", headers=headers).status_code, 204)
        self.assertEqual(self.client.get("/snapshot", headers=headers).status_code, 401)
        headers = self.signed_in("reader")
        with settings.database() as conn:
            conn.execute("UPDATE auth_sessions SET expires_at=0 WHERE user_id=?", (uid,))
        self.assertEqual(self.client.get("/auth/me", headers=headers).status_code, 401)

    @patch.multiple(config, PREDICT_N_DAYS=5, LABEL_THRESH=0.02)
    def test_viewer_can_replay_without_spending_model_calls(self):
        _, headers = self.reader()
        with patch("review.provider.generate_json", side_effect=AssertionError), patch("review.provider.get_embeddings", side_effect=AssertionError):
            self.assertEqual(self.client.get("/snapshot", headers=headers).json()["rows"], 205)
            self.assertEqual(self.client.post("/signal", headers=headers, json={"day":"2026-09-01"}).json()["mode"], "replay")
            for req in ({"day":"2026-09-01","live":True}, {"day":"2026-06-01"}):
                self.assertEqual(self.client.post("/signal", headers=headers, json=req).status_code, 403)
            req = {"question":knowledge.FAQ[0], "as_of":"2026-11-03"}
            self.assertEqual(self.client.post("/ask", headers=headers, json=req).json()["mode"], "replay")
            for fields in ({"live":True}, {"question":"一个尚未存档的问题"}):
                self.assertEqual(self.client.post("/ask", headers=headers, json={**req, **fields}).status_code, 403)
            upload = self.client.post("/upload", headers=headers, data={"published":"2026-09-01"},
                                      files={"file":("sample.txt", b"sample", "text/plain")})
            self.assertEqual(upload.status_code, 403)
        self.assertEqual(self.client.get("/admin/users", headers=headers).status_code, 403)

    def test_role_changes_revoke_sessions_and_keep_an_administrator(self):
        uid, viewer = self.reader()
        aid, admin = self.admin()
        self.assertEqual(self.role(viewer, uid, "admin").status_code, 403)
        self.assertEqual(self.role(admin, aid, "viewer").status_code, 409)
        with self.assertRaises(auth.AuthError):
            auth.create_first_admin("second", self.password, self.password)
        self.assertEqual(self.role(admin, uid, "researcher").status_code, 200)
        self.assertEqual(self.client.get("/auth/me", headers=viewer).status_code, 401)
        researcher = self.signed_in("reader")
        self.assertEqual(self.client.get("/admin/users", headers=researcher).status_code, 403)
        with patch("review.provider.generate_json", return_value={"signal":"平","reason":"课堂验证","factors":["rsi_14"]}) as generate:
            reply = self.client.post("/signal", headers=researcher, json={"day":"2026-09-01","live":True})
            self.assertEqual(reply.json()["mode"], "live")
            generate.assert_called_once()
        self.assertEqual(self.role(admin, uid, "admin").status_code, 200)
        new_admin = self.signed_in("reader")
        self.assertEqual(self.role(new_admin, aid, "viewer").status_code, 200)
        self.assertEqual(self.client.get("/admin/users", headers=admin).status_code, 401)
        self.assertEqual(self.role(new_admin, uid, "viewer").status_code, 409)
