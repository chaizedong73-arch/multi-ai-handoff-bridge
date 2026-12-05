"""Isolated local-console security contracts; no model, network or real user data."""
import importlib
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND))


class SecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            "MULTI_AI_DATA_DIR": cls.tmp.name, "MULTI_AI_EVENTS": str(Path(cls.tmp.name) / "missing-events.jsonl"),
            "BRIDGE_PORT": "8765", "BRIDGE_API_TOKEN": "",
            "BRIDGE_ALLOWED_ORIGINS": "*,https://evil.example,http://localhost.evil:8765,http://localhost:9000",
        })
        cls.env.start()
        cls.saved = {name: sys.modules.pop(name, None) for name in ("main", "bridge_api", "config", "pc")}
        cls.main = importlib.import_module("main")
        cls.bridge = importlib.import_module("bridge_api")
        cls.client = TestClient(cls.main.app, base_url="http://127.0.0.1:8765", raise_server_exceptions=False)
        cls.auth = {"Authorization": "Bearer " + cls.main.API_TOKEN}

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        for name, value in cls.saved.items():
            sys.modules.pop(name, None)
            if value is not None:
                sys.modules[name] = value
        cls.env.stop()
        cls.tmp.cleanup()

    def assertNoPaths(self, response):
        for value in (self.tmp.name, str(self.bridge.EVENTS_PATH), "C:\\Users", "/home/", "/mnt/", "/Users/", "/root/"):
            self.assertNotIn(value, response.text)

    def test_health_has_no_state(self):
        self.assertEqual({"status": "ok", "auth_required": True}, self.client.get("/api/health").json())

    def test_cors_evil_rejected(self):
        for method in ("GET", "OPTIONS"):
            r = self.client.request(method, "/api/sessions", headers={
                "Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
            self.assertEqual(403, r.status_code)
            self.assertNotIn("access-control-allow-origin", r.headers)

    def test_cors_loopback_allowed(self):
        for origin in ("http://127.0.0.1:8765", "http://localhost:8765", "http://[::1]:8765", "http://localhost:9000"):
            r = self.client.options("/api/sessions", headers={"Origin": origin,
                "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"})
            self.assertEqual(200, r.status_code)
            self.assertEqual(origin, r.headers["access-control-allow-origin"])
            self.assertNotEqual("*", r.headers["access-control-allow-origin"])

    def test_optional_origins_filter(self):
        self.assertEqual(["http://127.0.0.1:8765", "http://localhost:8765", "http://[::1]:8765", "http://localhost:9000"],
                         self.main.ALLOWED_ORIGINS)
        for value in ("*", "null", "http://localhost@evil.example", "http://127.0.0.1:8765/", "http://localhost:99999"):
            self.assertFalse(self.main._local_origin(value))

    def test_dns_rebinding_and_malformed_host(self):
        for host in ("evil.example", "attacker.local", "localhost.evil", "127.0.0.1.evil:8765",
                     "localhost@evil.example", "127.1", "[::1].evil", "localhost:65536", "localhost:"):
            self.assertEqual(403, self.client.get("/api/health", headers={"Host": host}).status_code, host)
        for host in ("localhost", "127.0.0.1", "[::1]", "localhost:8765", "[::1]:8765"):
            self.assertEqual(200, self.client.get("/api/health", headers={"Host": host}).status_code)

    def test_duplicate_host_and_origin_rejected(self):
        self.assertEqual(403, self.client.get("/", headers=[("Host", "localhost"), ("Host", "evil.example")]).status_code)
        self.assertEqual(403, self.client.get("/", headers=[("Origin", "http://localhost:8765"),
                         ("Origin", "https://evil.example")]).status_code)

    def test_all_api_routes_require_token(self):
        for route in self.main.app.routes:
            if not getattr(route, "path", "").startswith("/api/") or route.path == "/api/health":
                continue
            for method in route.methods - {"HEAD", "OPTIONS"}:
                for headers in ({}, {"Authorization": "Bearer wrong"}):
                    with self.subTest(path=route.path, method=method):
                        r = self.client.request(method, route.path, headers=headers, json={})
                        self.assertEqual(401, r.status_code)
                        self.assertEqual({"error": "unauthorized"}, r.json())

    def test_console_token_authorizes_real_route(self):
        for path in ("/", "/index.html"):
            r = self.client.get(path)
            self.assertEqual(200, r.status_code)
            token = re.search(r'<meta name="bridge-api-token" content="([^"]+)">', r.text)[1]
            self.assertEqual(self.main.API_TOKEN, token)
            self.assertEqual("no-store", r.headers["cache-control"])
            self.assertEqual("DENY", r.headers["x-frame-options"])
            self.assertEqual("frame-ancestors 'none'", r.headers["content-security-policy"])
            with patch.dict(sys.modules, {"store": types.SimpleNamespace(list_sessions=lambda: ["synthetic-session"])}):
                result = self.client.get("/api/sessions", headers={"Authorization": "Bearer " + token})
            self.assertEqual(200, result.status_code)
            self.assertEqual(["synthetic-session"], result.json()["sessions"])

    def test_cross_site_console_rejected(self):
        for path in ("/", "/index.html"):
            r = self.client.get(path, headers={"Sec-Fetch-Site": "cross-site"})
            self.assertEqual(403, r.status_code)
            self.assertNotIn(self.main.API_TOKEN, r.text)

    def test_referer_mutations(self):
        for referer in ("https://evil.example/page", "http://localhost.evil:8765/", "bad"):
            r = self.client.post("/api/dispatch", json={"goal": "sample"}, headers={**self.auth, "Referer": referer})
            self.assertEqual(403, r.status_code)
        stub = types.SimpleNamespace(run_closed_loop=lambda *args, **kwargs: {"ok": True})
        with patch.dict(sys.modules, {"dispatch": stub}):
            for ref in ({}, {"Referer": "http://localhost:8765/console"}):
                r = self.client.post("/api/dispatch", json={"goal": "sample"}, headers={**self.auth, **ref})
                self.assertEqual(200, r.status_code)

    def test_valid_auth_shutdown_does_not_kill_test(self):
        with patch.object(self.bridge.threading, "Timer") as timer:
            r = self.client.post("/api/bridge/shutdown", headers=self.auth)
            self.assertEqual(200, r.status_code)
            timer.return_value.start.assert_called_once()

    def test_generated_token_persisted(self):
        token_file = Path(self.tmp.name) / "bridge-api.token"
        self.assertEqual(self.main.API_TOKEN, token_file.read_text())
        self.assertGreaterEqual(len(self.main.API_TOKEN), 43)
        if os.name == "posix":
            self.assertEqual(0o600, stat.S_IMODE(token_file.stat().st_mode))

    def test_env_token_takes_priority(self):
        with patch.dict(os.environ, {"BRIDGE_API_TOKEN": "configured-test-token"}):
            self.assertEqual("configured-test-token", self.main._load_api_token())
        self.assertEqual(self.main.API_TOKEN, (Path(self.tmp.name) / "bridge-api.token").read_text())

    def test_missing_files_404_sanitized(self):
        for path in ("/api/bridge/events/inspect", "/api/bridge/corpus/inspect"):
            r = self.client.get(path, headers=self.auth)
            self.assertEqual(404, r.status_code)
            self.assertNoPaths(r)

    def test_503_errors_sanitized(self):
        error = RuntimeError(r"C:\Users\sample\secret /home/sample/private /mnt/c/data /Users/sample /root/private")
        store = types.SimpleNamespace(list_sessions=Mock(side_effect=error), stats=Mock(side_effect=error),
            hybrid_search=Mock(side_effect=error), find_by_file=Mock(side_effect=error))
        with patch.dict(sys.modules, {"store": store}), self.assertLogs("bridge_api", level="ERROR"):
            for method, path, body in (("GET", "/api/sessions", None), ("GET", "/api/stats", None),
                    ("POST", "/api/search", {"query": "sample"}), ("POST", "/api/find_file", {"path": "sample"})):
                r = self.client.request(method, path, headers=self.auth, json=body)
                self.assertEqual(503, r.status_code)
                self.assertNoPaths(r)

    def test_500_errors_sanitized(self):
        error = RuntimeError(r"C:\Users\sample\secret /home/sample /mnt/private")
        with patch.dict(sys.modules, {"catchup": types.SimpleNamespace(catch_up=Mock(side_effect=error))}), \
                self.assertLogs("bridge_api", level="ERROR"):
            r = self.client.post("/api/bridge/catchup", headers=self.auth)
            self.assertEqual(500, r.status_code)
            self.assertNoPaths(r)
        # Exercise the uncaught exception boundary as well as explicit handlers.
        with patch.object(self.bridge, "EVENTS_PATH", Path(self.tmp.name)), self.assertLogs("bridge_api", level="ERROR"):
            r = self.client.get("/api/bridge/events/inspect", headers=self.auth)
            self.assertEqual(500, r.status_code)
            self.assertNoPaths(r)

    def test_background_error_sanitized(self):
        self.bridge._JOBS["test-error"] = {"phases": [], "startedAt": 0}
        error = RuntimeError(r"C:\Users\sample /home/sample /mnt/private")
        with patch.dict(sys.modules, {"catchup": types.SimpleNamespace(catch_up=Mock(side_effect=error))}), \
                self.assertLogs("bridge_api", level="ERROR"):
            self.bridge._brief_worker("test-error", {"catchup": True})
        r = self.client.get("/api/bridge/brief/status", params={"job_id": "test-error"}, headers=self.auth)
        self.assertEqual("operation_failed", r.json()["job"]["error"])
        self.assertNoPaths(r)

    def test_brief_containment(self):
        directory = Path(self.tmp.name) / "briefs"
        directory.mkdir(exist_ok=True)
        brief = directory / "sample.md"
        brief.write_text("synthetic brief", encoding="utf-8")
        outside = Path(self.tmp.name) / "outside.md"
        outside.write_text("private", encoding="utf-8")
        for path, status in ((brief, 200), (directory / "missing.md", 404), (outside, 403),
                             (directory / ".." / "outside.md", 403), (Path(str(directory) + "-other") / "sample.md", 403)):
            r = self.client.get("/api/bridge/brief/file", params={"path": str(path)}, headers=self.auth)
            self.assertEqual(status, r.status_code)
            if status != 200:
                self.assertNoPaths(r)

    def test_symlink_escape_rejected(self):
        directory = Path(self.tmp.name) / "briefs"
        directory.mkdir(exist_ok=True)
        target = Path(self.tmp.name) / "private.md"
        target.write_text("private", encoding="utf-8")
        link = directory / "escape.md"
        try:
            link.symlink_to(target)
        except OSError as error:
            self.skipTest("symlink unavailable: " + type(error).__name__)
        try:
            r = self.client.get("/api/bridge/brief/file", params={"path": str(link)}, headers=self.auth)
            self.assertEqual(403, r.status_code)
            self.assertNoPaths(r)
        finally:
            link.unlink()

    def test_frontend_helpers_attach_auth(self):
        for file in ("app.js", "bridge.js"):
            text = (BACKEND / "static" / file).read_text(encoding="utf-8")
            self.assertIn('meta[name="bridge-api-token"]', text)
            self.assertIn('headers.set("Authorization", `Bearer ${token}`)', text)

    def test_synthetic_grading_and_render(self):
        grader = importlib.import_module("eval_brief")
        for case in grader.CASES.values():
            facts = "\n".join(f"- fact events.jsonl:{line}" for line in case["MUST_FACT"])
            opens = "\n".join(f"- pending (线索词: pending) events.jsonl:{line}" for line in case["MUST_OPEN"])
            md = f"## ②\n{facts}\n## ④\n{opens}\n## ⑧\n- 2026-01-01 12:00 synthetic event\n"
            score = grader.grade(md, case)
            self.assertEqual(100.0, score["total"])
            self.assertIn("100.0", grader.render("synthetic.txt", score, case))

    def test_public_targets_anonymized(self):
        # Assemble terms to avoid seeding the forbidden names into the test file.
        forbidden = ("Bi" + "Du", "哔" + "嘟", "bili" + "soft", "Ob" + "sidian", "项目" + "主页.md",
                     "录音" + "记忆", "LoRA" + "-MGPO", "知乎" + "/Duck.ai", "抖" + "音", "STM" + "32", "F" + "DE")
        for rel in ("backend/eval_brief.py", "DEVLOG.md", "使用效果.md", "backend/handoff_brief.py", "backend/config.py"):
            text = (BACKEND.parent / rel).read_text(encoding="utf-8")
            for term in forbidden:
                self.assertNotIn(term, text, rel)


if __name__ == "__main__":
    unittest.main()
