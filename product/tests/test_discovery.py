"""Network-free tests of screening and complete public feed adapters."""
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import httpx

from discovery import DEFAULT_PREFS, EXAMPLE_BOARDS, assess, scan

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)
JOB = dict(company="Example", title="Sales Director", location="Bangalore, India",
           mode="Hybrid", description="Lead a regional team", url="https://example.org/jobs/1",
           posted=NOW.isoformat(), pay_min=80, pay_max=90)
GREENHOUSE = dict(id=123, title="Head of Sales", location={"name": "Bangalore (Hybrid)"},
                  content="&lt;p&gt;Regional sales&lt;/p&gt;", updated_at=NOW.isoformat())
ASHBY = dict(jobUrl="https://jobs.ashbyhq.com/kong/test-role", isListed=True,
             title="Regional Director, Sales", location="Bangalore", workplaceType="Hybrid",
             publishedAt=NOW.isoformat(), descriptionPlain="Lead a team")
LEVER = dict(id="sales-role", text="Account Director", categories={"location": "India"},
             descriptionPlain="Enterprise sales", workplaceType="remote",
             lists=[{"text": "Skills", "content": "<ul><li>Commercial leadership</li></ul>"}])
CLIENT = httpx.Client


class FixedDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW


def run_scan(reply, boards=EXAMPLE_BOARDS):
    def client(**kwargs):
        return CLIENT(transport=httpx.MockTransport(reply), **kwargs)

    with patch("discovery.httpx.Client", client), patch("discovery.datetime", FixedDateTime):
        return scan(boards, DEFAULT_PREFS)


class ScreeningTests(unittest.TestCase):
    def gate(self, prefs=None, **updates):
        with patch("discovery.datetime", FixedDateTime):
            return assess(dict(JOB, **updates), prefs or {})["gate"]

    def test_posting_boundaries_and_ambiguity(self):
        cutoff = NOW - timedelta(hours=24)
        self.assertEqual(self.gate(posted=cutoff.isoformat()), "Pass")
        self.assertEqual(self.gate(posted=(cutoff - timedelta(seconds=1)).isoformat()), "Skip")
        for bad in ("", "today", "2026-12-13", "2026-12-13T12:00", "2026-12-15T12:00Z"):
            self.assertEqual(self.gate(posted=bad), "Review")
        self.assertEqual(self.gate(deadline=cutoff.isoformat()), "Skip")
        self.assertEqual(self.gate(open=False), "Skip")

    def test_salary_rules(self):
        self.assertEqual(self.gate(), "Pass")
        self.assertEqual(self.gate(pay_min=70, pay_max=79.99999), "Skip")
        self.assertEqual(self.gate(pay_min=70, pay_max=80), "Review")
        self.assertEqual(self.gate(pay_min=None, pay_max=None, pay="90 OTE"), "Review")
        self.assertEqual(self.gate(pay_min=100, pay_max=99), "Review")
        self.assertEqual(self.gate(pay_min=float("nan")), "Review")

    def test_titles_and_locations(self):
        for title in ("Director Instrumentation", "Sales Intern", "Chief of Staff to CBO", "VP of HR"):
            self.assertEqual(self.gate(title=title), "Skip")
        for title in ("VP of Business Development", "Head of Alliances", "Client Partner, BFSI",
                      "Head of Sales", "GCC Sales Director", "Account Director", "SVP Marketing"):
            self.assertEqual(self.gate(title=title), "Pass")
        self.assertEqual(self.gate(location="Bengaluru", mode="On-site"), "Skip")
        self.assertEqual(self.gate(location="Mumbai"), "Skip")
        self.assertEqual(self.gate(location="India", mode="Remote"), "Pass")
        self.assertEqual(self.gate(location="India", mode="Hybrid"), "Review")
        self.assertEqual(self.gate(location="Bengaluru", mode="Unknown"), "Review")
        self.assertEqual(self.gate(location="Remote", mode="Remote"), "Review")
        self.assertEqual(self.gate(location="US only", mode="Remote"), "Skip")

    def test_custom_preferences(self):
        self.assertEqual(self.gate({"roles": ["Marketing"]}), "Skip")
        self.assertEqual(self.gate({"min_lpa": 91}), "Skip")
        self.assertEqual(self.gate({"cities": ["Pune"], "modes": ["On-site"]},
                                   location="Pune", mode="On-site"), "Pass")
        self.assertEqual(self.gate({"hours": 48}, posted=(NOW - timedelta(hours=36)).isoformat()), "Pass")


class DiscoveryTests(unittest.TestCase):
    def test_three_providers_and_provenance(self):
        def reply(req):
            self.assertEqual(req.method, "GET")
            return httpx.Response(200, json={
                "boards-api.greenhouse.io": {"jobs": [GREENHOUSE, GREENHOUSE]},
                "api.ashbyhq.com": {"jobs": [ASHBY, dict(ASHBY, isListed=False)]},
                "api.lever.co": [LEVER],
            }[req.url.host])

        result = run_scan(reply)
        self.assertEqual([r["fetched"] for r in result["reports"]], [2, 2, 1])
        self.assertEqual([r["matched"] for r in result["reports"]], [1, 1, 1])
        jobs = {j["source"]: j for j in result["jobs"]}
        for j in jobs.values():
            self.assertEqual(j["status"], "Needs my action")
            self.assertEqual(j["posted"], "")
            self.assertIsNone(j["pay_min"])
            self.assertTrue(j["url"].startswith("https://"))
        self.assertEqual(jobs["Greenhouse"]["req"], "123")
        self.assertEqual(jobs["Greenhouse"]["description"], "Regional sales")
        self.assertEqual(jobs["Ashby"]["mode"], "Hybrid")
        self.assertIn("Commercial leadership", jobs["Lever"]["description"])

    def test_undisclosed_and_republished_jobs(self):
        old = (NOW - timedelta(days=4)).isoformat()

        def reply(req):
            if req.url.host.startswith("boards-api"):
                rows = [dict(GREENHOUSE, first_published=NOW.isoformat()),
                        dict(GREENHOUSE, id=3, first_published=old)]
            else:
                rows = [dict(ASHBY, publishedAt=old), dict(ASHBY, isListed=False)]
            return httpx.Response(200, json={"jobs": rows})

        jobs = run_scan(reply, EXAMPLE_BOARDS[:2])["jobs"]
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["posted"], NOW.isoformat())
        self.assertEqual(jobs[0]["gate"], "Review")

    def test_host_and_slug_restrictions(self):
        def reply(req):
            self.assertEqual(req.url.host, "api.ashbyhq.com")
            return httpx.Response(200, json={"jobs": [dict(ASHBY, jobUrl="https://example.org/x/id")]})

        bad = dict(EXAMPLE_BOARDS[0], slug="../x?query")
        result = run_scan(reply, [bad, EXAMPLE_BOARDS[1]])
        self.assertFalse(result["jobs"])
        self.assertTrue(result["reports"][0]["error"])

    def test_failures_preserve_other_sources(self):
        def reply(req):
            if req.url.host.startswith("boards-api"):
                return httpx.Response(429)
            if req.url.host.startswith("api.ashby"):
                raise httpx.ReadTimeout("fixture")
            return httpx.Response(200, json=[LEVER])

        result = run_scan(reply)
        self.assertEqual(len(result["jobs"]), 1)
        self.assertIn("429", result["reports"][0]["error"])
        self.assertIn("timed out", result["reports"][1]["error"])
        self.assertIsNone(result["reports"][2]["error"])

    def test_oversized_and_corrupt_payloads(self):
        for response in (b"not json", b"{}" * 40):
            with patch("discovery._MAX_PAYLOAD", 50):
                result = run_scan(lambda req: httpx.Response(200, content=response), EXAMPLE_BOARDS[:1])
            self.assertTrue(result["reports"][0]["error"])
            self.assertFalse(result["jobs"])

    def test_pagination_and_retention_cap(self):
        offsets = []

        def reply(req):
            offsets.append(req.url.params["skip"])
            return httpx.Response(200, json=[
                dict(LEVER, id=str(i + int(offsets[-1]))) for i in range(100)
            ])

        result = run_scan(reply, EXAMPLE_BOARDS[-1:])
        self.assertEqual(offsets, ["0", "100", "200"])
        self.assertEqual(len(result["jobs"]), 50)
        self.assertEqual(result["reports"][0]["matched"], 300)
        self.assertIn("limit", result["reports"][0]["error"])

    def test_greenhouse_detail_lookup_bounded_and_failure_preserves_rows(self):
        paths = []

        def reply(req):
            paths.append(req.url.path)
            if req.url.path.endswith("/jobs"):
                return httpx.Response(200, json={"jobs": [dict(GREENHOUSE, id=i) for i in range(1, 6)]})
            number = int(req.url.path.split("/")[-1])
            return httpx.Response(200, json={"id": number, "first_published": NOW.isoformat()})

        result = run_scan(reply, EXAMPLE_BOARDS[:1])
        self.assertEqual(len(paths), 4)
        self.assertEqual(sum(bool(j["posted"]) for j in result["jobs"]), 3)
        self.assertEqual(len(result["jobs"]), 5)

        def blocked(req):
            return reply(req) if req.url.path.endswith("/jobs") else httpx.Response(429)

        partial = run_scan(blocked, EXAMPLE_BOARDS[:1])
        self.assertTrue(partial["reports"][0]["error"])
        self.assertEqual(len(partial["jobs"]), 5)
        self.assertTrue(all(j["gate"] == "Review" for j in partial["jobs"]))

    def test_base_salary_is_only_displayed(self):
        row = dict(LEVER, salaryRange=dict(interval="per-year", currency="INR", min=9000000, max=10000000))
        item = run_scan(lambda req: httpx.Response(200, json=[row]), EXAMPLE_BOARDS[-1:])["jobs"][0]
        self.assertIn("9,000,000", item["pay"])
        self.assertIsNone(item["pay_min"])
        self.assertIsNone(item["pay_max"])
