"""HTTP integration tests. Each test owns a fresh database and uses synthetic data."""
import io
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from threading import Event
from unittest.mock import patch

from fastapi.testclient import TestClient
from openpyxl import load_workbook

import app


PASSWORD = "password-for-test-client-only"
HEADERS = {"X-Hyper-Agent": "1"}
PROFILE = {
    "name": "Example Applicant",
    "headline": "Sales Director",
    "contact": "candidate@example.org",
    "resume": "Experience\nLed enterprise sales and grew software revenue in India.",
}


def job(req="S001"):
    return {
        "company": "Example Ltd", "title": "Sales Director", "req": req,
        "location": "Bengaluru", "mode": "Hybrid", "source": "Manual",
        "posted": datetime.now(timezone.utc).isoformat(),
        "url": "https://jobs.example.org/open/" + req, "pay_min": 85, "pay_max": 100,
        "description": "Lead enterprise sales and grow software revenue in India.",
    }


class AppTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.dict(os.environ, HYPER_PASSWORD=PASSWORD,
                                      OPENAI_MODEL="", OPENAI_API_KEY=""))
        stack.enter_context(patch.object(app, "DB", directory / "test.sqlite3"))
        stack.enter_context(patch.object(app, "SEED", directory / "input.csv"))
        stack.enter_context(patch.dict(app.SESSION, clear=True))
        stack.enter_context(patch.dict(app.FAILED, clear=True))
        # Keep background polling from racing explicit scheduled-run tests.
        stack.enter_context(patch.object(app, "tick"))
        self.scan = stack.enter_context(patch.object(app.discovery, "scan", return_value={
            "jobs": [dict(job(), status="New", gate="Pass")],
            "reports": [{"company": "Example Ltd", "provider": "Greenhouse",
                         "fetched": 1, "matched": 1, "error": None}],
        }))
        self.openai = stack.enter_context(patch.object(
            app.materials.httpx, "post", side_effect=AssertionError("Unexpected outbound AI call")
        ))
        self.c = stack.enter_context(TestClient(app.app, base_url="https://testserver", headers=HEADERS))
        login = self.c.post("/api/login", json={"password": PASSWORD})
        self.assertEqual(login.status_code, 200)
        self.assertIn("httponly", login.headers["set-cookie"].lower())
        self.assertIn("secure", login.headers["set-cookie"].lower())

    def state(self):
        return self.c.get("/api/state").json()

    def add(self, req="S001"):
        result = self.c.post("/api/jobs", json=job(req))
        self.assertEqual(result.status_code, 200, result.text)
        return "/api/jobs/" + str(result.json()["id"])

    def test_session_mutation_headers_and_logout(self):
        self.assertEqual(self.c.get("/api/state").headers["cache-control"], "no-store")
        no_header = self.c.build_request("POST", "/api/jobs", json=job())
        del no_header.headers["X-Hyper-Agent"]
        self.assertEqual(self.c.send(no_header).status_code, 403)
        bad = self.c.post("/api/jobs", json=job(), headers={"sec-fetch-site": "cross-site"})
        self.assertEqual(bad.status_code, 403)
        self.assertEqual(self.state()["jobs"], [])
        token = self.c.cookies.get("hyper")
        self.assertEqual(self.c.post("/api/logout").status_code, 200)
        # Replaying an old cookie after sign-out must not restore access.
        self.c.cookies.set("hyper", token)
        for path in ("/api/state", "/api/export.xlsx", "/api/profile", "/api/jobs/1/resume.pdf"):
            self.assertEqual(self.c.get(path).status_code, 401)
        self.assertEqual(self.c.post("/api/scan").status_code, 401)
        self.scan.assert_not_called()
        self.assertEqual(self.c.post("/api/login", json={"password": "incorrect"}).status_code, 401)

    def test_manual_check_status_history_and_stale_client(self):
        path = self.add()
        self.assertEqual(self.c.post("/api/jobs", json=job()).status_code, 409)
        initial = self.c.get(path).json()
        self.assertEqual(initial["checks"]["gate"], "Pass")
        self.assertEqual(initial["job"]["status"], "New")
        version = initial["job"]["version"]
        data = {"version": version, "status": "Submitted"}
        self.assertEqual(self.c.post(path + "/status", json=data).status_code, 422)
        self.assertEqual(self.c.post(path + "/status", json=dict(data, note="Ref 64")).status_code, 200)
        self.assertEqual(self.c.post(path + "/status", json=dict(data, note="Ref 55")).status_code, 409)
        self.assertEqual(self.c.put(path, json=dict(job(), version=version)).status_code, 409)
        result = self.c.get(path).json()
        self.assertEqual(result["job"]["evidence"], "Ref 64")
        self.assertEqual(result["events"][0]["detail"], "Ref 64")
        self.assertNotIn("evidence", self.state()["jobs"][0])

    def test_simultaneous_adds_enforce_unique_requisitions(self):
        data = job()
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: self.c.post("/api/jobs", json=data), range(2)))
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        self.assertEqual(len(self.state()["jobs"]), 1)
        self.add("S002")
        self.assertEqual(len(self.state()["jobs"]), 2)

    def test_unsafe_links_and_invalid_pay(self):
        for fields in ({"url": "javascript:alert(1)"}, {"url": "https://user@example.org/"},
                       {"pay_min": 100, "pay_max": 84}, {"pay_min": -1}):
            response = self.c.post("/api/jobs", json=dict(job(), **fields))
            self.assertEqual(response.status_code, 422)
        self.assertFalse(self.state()["jobs"])

    def test_import_is_atomic_and_export_can_be_reimported(self):
        rows = (b"Employer,Title,Requisition ID,Latest status,Confirmation or blocker\n"
                b"Fictional,Sales Director,005,Submitted,Ref 5\n"
                b"Fictional,VP Sales,006,Submitted,\n")
        route = "/api/import?filename=tracker.csv"
        self.assertEqual(self.c.post(route, content=rows + b"Missing title,,,,\n").status_code, 422)
        self.assertEqual(self.state()["jobs"], [])
        self.assertEqual(self.c.post(route, content=rows).json()["added"], 2)
        self.assertEqual(self.c.post(route, content=rows).json()["duplicates"], 2)
        app.SEED.write_bytes(rows)
        self.assertEqual(self.c.post("/api/seed").json()["added"], 0)
        jobs = self.state()["jobs"]
        self.assertEqual({j["req"]: j["status"] for j in jobs},
                         {"005": "Submitted", "006": "Unconfirmed"})
        response = self.c.get("/api/export.xlsx")
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response.headers["content-disposition"])
        book = load_workbook(io.BytesIO(response.content), read_only=True)
        self.assertEqual(book["Applications"].max_row, 3)
        book.close()
        again = self.c.post("/api/import?filename=roundtrip.xlsx", content=response.content)
        self.assertEqual(again.json()["duplicates"], 2)
        self.assertEqual(len(self.state()["jobs"]), 2)

    def test_drafts_require_profile_and_reset_when_profile_changes(self):
        path = self.add()
        version = self.c.get(path).json()["job"]["version"]
        form = {"version": version}
        self.assertEqual(self.c.post(path + "/draft", json=form).status_code, 422)
        self.assertEqual(self.c.put("/api/profile", json=PROFILE).status_code, 200)
        denied = self.c.post(path + "/draft", json=dict(form, use_ai=True))
        self.assertEqual(denied.status_code, 422)
        response = self.c.post(path + "/draft", json=form)
        self.assertEqual(response.status_code, 200, response.text)
        detail = self.c.get(path).json()
        self.assertEqual(detail["pack"]["method"], "Keyword coverage")
        self.assertIsNotNone(detail["job"]["score"])
        self.assertEqual(detail["job"]["status"], "New")
        for kind, magic in [("resume.pdf", b"%PDF"), ("letter.docx", b"PK")]:
            response = self.c.get(path + "/" + kind)
            self.assertEqual(response.status_code, 200)
            self.assertIn("attachment", response.headers["content-disposition"])
            self.assertTrue(response.content.startswith(magic))
        self.assertEqual(self.c.get(path + "/private.txt").status_code, 422)
        self.c.put("/api/profile", json=dict(PROFILE, headline="Sales Lead"))
        self.assertIsNone(self.c.get(path).json()["pack"])
        self.assertIsNone(self.state()["jobs"][0].get("score"))
        self.assertEqual(self.c.get(path + "/resume.pdf").status_code, 404)
        self.openai.assert_not_called()

    def test_editing_job_invalidates_only_its_draft(self):
        self.c.put("/api/profile", json=PROFILE)
        paths = [self.add("A"), self.add("B")]
        for path in paths:
            version = self.c.get(path).json()["job"]["version"]
            self.c.post(path + "/draft", json={"version": version}).raise_for_status()
        version = self.c.get(paths[0]).json()["job"]["version"]
        changed = dict(job("A"), version=version, description="Updated description")
        self.c.put(paths[0], json=changed).raise_for_status()
        self.assertIsNone(self.c.get(paths[0]).json()["pack"])
        self.assertIsNotNone(self.c.get(paths[1]).json()["pack"])

    def test_scan_repeated_and_scheduled_slot_runs_once(self):
        prefs = self.state()["prefs"]
        self.assertFalse(prefs["scheduled"])
        slot = "2030-01-01 10:00"
        app.scan_now(slot)
        self.scan.assert_not_called()
        invalid = dict(prefs, scheduled=True, times=["27:70"])
        self.assertEqual(self.c.put("/api/prefs", json=invalid).status_code, 422)
        valid = dict(prefs, scheduled=True, times=["10:00"])
        self.c.put("/api/prefs", json=valid).raise_for_status()
        self.assertEqual(app.scan_now(slot)["added"], 1)
        app.scan_now(slot)
        self.scan.assert_called_once()
        self.assertEqual(self.c.post("/api/scan").json()["duplicates"], 1)
        self.assertEqual(len(self.state()["jobs"]), 1)
        self.assertEqual(len(self.state()["runs"]), 2)

    def test_scan_overlap_and_failure_recovery(self):
        started, release = Event(), Event()

        def delayed_failure(*_):
            started.set()
            release.wait(timeout=5)
            raise RuntimeError("synthetic provider error")

        self.scan.side_effect = delayed_failure
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.c.post, "/api/scan")
            try:
                self.assertTrue(started.wait(timeout=4))
                self.assertEqual(self.c.post("/api/scan").status_code, 409)
            finally:
                release.set()
            result = pending.result()
        self.assertTrue(result.json()["error"])
        self.assertNotIn("synthetic provider error", result.text)
        self.scan.side_effect = None
        self.assertEqual(self.c.post("/api/scan").json()["added"], 1)

    def test_login_throttles_incorrect_passwords_and_blocks_plain_http(self):
        self.c.post("/api/logout").raise_for_status()
        self.assertEqual(self.c.post("http://workspace.example.org/api/login",
                                     json={"password": PASSWORD}).status_code, 403)
        for _ in range(8):
            self.assertEqual(self.c.post("/api/login", json={"password": "bad"}).status_code, 401)
        self.assertEqual(self.c.post("/api/login", json={"password": "bad"}).status_code, 429)

    def test_ai_is_explicit_and_server_credentials_stay_private(self):
        with patch.dict(os.environ, OPENAI_API_KEY="never-send-this-to-browser", OPENAI_MODEL="test"):
            path = self.add()
            self.c.put("/api/profile", json=PROFILE).raise_for_status()
            version = self.c.get(path).json()["job"]["version"]
            self.c.post(path + "/draft", json={"version": version}).raise_for_status()
            self.openai.assert_not_called()
            self.assertTrue(self.state()["ai"])
            for route in (path, "/api/profile", "/api/state"):
                self.assertNotIn("never-send-this-to-browser", self.c.get(route).text)

    def test_active_scan_cannot_overwrite_tracked_submission(self):
        path = self.add()
        version = self.c.get(path).json()["job"]["version"]
        self.c.post(path + "/status", json={"version": version, "status": "Submitted",
                                            "note": "Receipt A42"}).raise_for_status()
        self.assertEqual(self.c.post("/api/scan").json()["duplicates"], 1)
        result = self.c.get(path).json()
        self.assertEqual(result["job"]["status"], "Submitted")
        self.assertEqual(result["job"]["evidence"], "Receipt A42")

    def test_review_docx_before_save(self):
        import docx
        doc = docx.Document()
        doc.add_paragraph("Example résumé")
        doc.add_paragraph("I sold enterprise software.")
        data = io.BytesIO()
        doc.save(data)
        result = self.c.post("/api/profile/extract?filename=profile.docx", content=data.getvalue())
        self.assertEqual(result.json()["text"], "Example résumé\nI sold enterprise software.")
        self.assertEqual(self.c.get("/api/profile").json()["resume"], "")
        self.assertEqual(self.c.post("/api/profile/extract?filename=a.docx", content=b"x").status_code, 422)

    def test_n8n_greenhouse_output_is_reassessed(self):
        path = "/api/import?filename=greenhouse.json"
        item = {"job": {**job(), "id": "1777", "source": "greenhouse", "open": True,
                        "posted_verified": False, "mode": "hybrid"}, "gate": "PASS"}
        self.assertEqual(self.c.post(path, json=[{"json":item}]).json()["added"], 1)
        self.assertEqual(self.c.post(path, json=item).json()["duplicates"], 1)
        self.assertEqual(self.state()["jobs"][0]["status"], "Needs my action")
        item["job"]["source"] = "fixture"
        self.assertEqual(self.c.post(path, json=item).status_code, 422)
        self.assertEqual(self.c.post(path, json={"nodes":[]}).status_code, 422)
